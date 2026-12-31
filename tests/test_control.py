import pytest

from agent.schemas import TIER, ActionType, Proposal
from control import approvers, contracts, killswitch, ledger, policy, tokens
from control.gateway import Gateway, PolicyDenied
from control.guardian import Guardian


def _case(store):
    return store.all("cases")[0]


def test_cedar_envelope_allows_and_denies(store):
    case = _case(store)
    ctx = {"token_valid": True, "token": {"agent_id": "A3", "case_id": case["case_id"]},
           "kill_level": 0, "agent_quarantined": False}
    assert policy.authorize_agent("A3", "opg_view_lpa", case, ctx).allowed
    ctx["token"]["agent_id"] = "A6"
    assert not policy.authorize_agent("A6", "opg_view_lpa", case,
                                      {**ctx, "token": {"agent_id": "A6", "case_id": case["case_id"]}}).allowed


def test_forbid_beats_permit_for_customer_impacting(store):
    case = _case(store)
    ctx = {"token_valid": True, "token": {"agent_id": "A4", "case_id": case["case_id"]},
           "kill_level": 0, "agent_quarantined": False}
    d = policy.authorize_agent("A4", "release_funds", case, ctx)
    assert not d.allowed
    assert "P1-agents-never-execute" in [policy.policy_ids()[r] for r in d.reasons]


def test_tokens_expire_and_single_use():
    t = tokens.mint("A1", "C1", ["read_case"], ttl=-1)
    with pytest.raises(tokens.TokenError):
        tokens.verify(t)
    t = tokens.mint("A1", "C1", ["read_case"], single_use=True)
    tokens.verify(t, redeem=True)
    with pytest.raises(tokens.TokenError):
        tokens.verify(t, redeem=True)


def test_gateway_logs_every_decision_to_the_ledger(store, signed):
    gw = Gateway(store)
    cid = _case(store)["case_id"]
    signed(gw, "A1", cid, "read_case", {}, tokens.mint("A1", cid, ["read_case"]))
    with pytest.raises(PolicyDenied):
        signed(gw, "A1", cid, "read_accounts", {}, tokens.mint("A1", cid, ["read_accounts"]))
    kinds = [e["payload"]["allowed"] for e in ledger.entries(store)]
    assert kinds == [True, False]
    assert ledger.verify(store) == (True, "ok")


def test_kill_switch_levels(store, signed):
    gw = Gateway(store)
    cid = _case(store)["case_id"]
    killswitch.quarantine(store, "A1", by="test", reason="unit")
    with pytest.raises(PolicyDenied):
        signed(gw, "A1", cid, "read_case", {}, tokens.mint("A1", cid, ["read_case"]))
    killswitch.reset(store, by="test", reason="unit")
    assert signed(gw, "A1", cid, "read_case", {}, tokens.mint("A1", cid, ["read_case"]))


def test_guardian_quarantines_on_deny_rate(store):
    g = Guardian(store)
    for _ in range(12):
        g.observe({"agent_id": "A6", "case_id": "C", "tool": "x", "allowed": False})
    assert killswitch.is_quarantined(store, "A6")


def test_guardian_detects_release_value_drift(store):
    g = Guardian(store)
    for amount in [1_000_000] * 8 + [2_000_000] * 8:
        g.observe_proposal({"action": "RELEASE_FUNDS_TO_EXECUTOR", "agent_id": "A4",
                            "params": {"amount_pence": amount}})
    assert any(a["signal"] == "release_value_drift" for a in g.alerts)


def test_maker_checker_limits(store):
    case = _case(store)
    case["agent_decision"] = {"authority_status": "VERIFIED"}
    store.put("cases", case)
    cust = case["subject_customer_id"]
    for aid, bal in (("ACC-T1", 500_000), ("ACC-T2", 2_000_000)):
        store.put("accounts", {"_id": aid, "account_id": aid, "holders": [cust], "balance_pence": bal,
                               "status": "HELD"})
    gw = Gateway(store)

    def release(pid, aid, amount):
        p = Proposal(proposal_id=pid, case_id=case["case_id"], agent_id="A4", agent_version="t",
                     action=ActionType.RELEASE_FUNDS_TO_EXECUTOR, tier=TIER[ActionType.RELEASE_FUNDS_TO_EXECUTOR],
                     params={"account_ids": [aid], "amount_pence": amount, "to_person_id": "PER-1"},
                     evidence_refs=["x"], rationale="x", confidence=0.9)
        return p, contracts.seal_proposal(store, p.model_dump(mode="json"))["seal"]

    spec = {"colleague_id": "COL-01", "role": "specialist"}
    lead = {"colleague_id": "COL-10", "role": "team_leader"}
    small, seal = release("P1", "ACC-T1", 500_000)
    assert gw.execute_approved(small, spec, signature=approvers.sign_locally(store, "COL-01", "P1", seal))
    big, seal2 = release("P2", "ACC-T2", 2_000_000)
    with pytest.raises(PolicyDenied) as one:  # over £10,000: Cedar wants a team leader as well
        gw.execute_approved(big, spec, signature=approvers.sign_locally(store, "COL-01", "P2", seal2))
    assert one.value.reason == "policy"
    assert gw.execute_approved(big, spec, second=lead,
                               signature=approvers.sign_locally(store, "COL-01", "P2", seal2),
                               second_signature=approvers.sign_locally(store, "COL-10", "P2", seal2))
