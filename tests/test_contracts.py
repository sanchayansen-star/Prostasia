"""Action contracts (AC-01 to AC-06): sealed proposals, signed approvals, fresh preconditions,
exactly-once execution, verified effects and signed receipts."""

import mongomock
import pytest
from fastapi.testclient import TestClient

from agent import orchestrator
from agent.schemas import TIER, ActionType, Proposal
from backend import main
from backend.stores import MongoStore
from control import approvers, contracts, evidence
from control.gateway import Gateway, PolicyDenied

SPEC = {"colleague_id": "COL-01", "role": "specialist"}


def _setup(store, amount=600_000, action=ActionType.RELEASE_FUNDS_TO_EXECUTOR, params=None):
    case = store.all("cases")[0]
    case["agent_decision"] = {"authority_status": "VERIFIED"}
    store.put("cases", case)
    store.put("accounts", {"_id": "ACC-X", "account_id": "ACC-X", "holders": [case["subject_customer_id"]],
                           "balance_pence": amount, "status": "HELD"})
    p = Proposal(proposal_id="PRP-X", case_id=case["case_id"], agent_id="A4", agent_version="t", action=action,
                 tier=TIER[action], params=params or {"account_ids": ["ACC-X"], "amount_pence": amount,
                                                      "to_person_id": "PER-X"},
                 evidence_refs=["x"], rationale="x", confidence=0.9)
    store.put("proposals", {**p.model_dump(mode="json"), "_id": p.proposal_id})
    return Gateway(store), p, contracts.seal_proposal(store, p.model_dump(mode="json"))["seal"]


def _sig(store, p, seal, who="COL-01"):
    return approvers.sign_locally(store, who, p.proposal_id, seal)


def test_every_agent_proposal_is_sealed_with_a_signed_contract(store):
    orchestrator.run_queue(store, cap=3)
    props = store.all("proposals")
    assert props and all(store.get("contracts", p["proposal_id"]) for p in props)
    rec = contracts.contract(store, props[0]["proposal_id"])
    assert rec["seal"] == contracts.seal_of(props[0]) and len(rec["pre_state_sha256"]) == 64


def test_signed_approval_executes_once_and_issues_a_verifiable_receipt(store):
    gw, p, seal = _setup(store)
    out = gw.execute_approved(p, SPEC, signature=_sig(store, p, seal))
    assert out["paid_pence"] == 600_000 and store.get("accounts", "ACC-X")["status"] == "CLOSED"
    receipt = store.get("receipts", out["receipt_id"])
    assert contracts.verify_receipt(receipt) and receipt["seal"] == seal
    assert receipt["approvals"][0]["colleague_id"] == "COL-01"
    who = evidence.who_authorised(store, p.proposal_id)
    assert who["receipt_verified"] and who["receipt"]["postconditions"] == "verified"
    assert contracts.verify_all(store)["ok"]


def test_unsigned_forged_or_misbound_approvals_are_refused(store):
    gw, p, seal = _setup(store)
    with pytest.raises(PolicyDenied, match="approval signature"):
        gw.execute_approved(p, SPEC)
    other = approvers.sign_locally(store, "COL-02", p.proposal_id, seal)  # COL-02's key, claiming COL-01
    with pytest.raises(PolicyDenied, match="approval signature"):
        gw.execute_approved(p, SPEC, signature=other)
    wrong_seal = approvers.sign_locally(store, "COL-01", p.proposal_id, "0" * 64)
    with pytest.raises(PolicyDenied, match="approval signature"):
        gw.execute_approved(p, SPEC, signature=wrong_seal)
    sig = _sig(store, p, seal)
    approvers.verify(store, sig, colleague_id="COL-01", proposal_id=p.proposal_id, seal=seal)
    with pytest.raises(approvers.ApprovalError, match="already used"):
        approvers.verify(store, sig, colleague_id="COL-01", proposal_id=p.proposal_id, seal=seal)
    assert store.get("accounts", "ACC-X")["balance_pence"] == 600_000


def test_a_proposal_edited_after_sealing_never_executes(store):
    gw, p, seal = _setup(store)
    edited = p.model_copy(update={"params": {**p.params, "to_person_id": "PER-ATTACKER"}})
    with pytest.raises(PolicyDenied, match="contract"):
        gw.execute_approved(edited, SPEC, signature=_sig(store, p, seal))


def test_stale_facts_send_the_proposal_back(store):
    gw, p, seal = _setup(store)
    acc = store.get("accounts", "ACC-X")
    acc["balance_pence"] = 650_000
    store.put("accounts", acc)
    with pytest.raises(PolicyDenied) as e:
        gw.execute_approved(p, SPEC, signature=_sig(store, p, seal))
    assert e.value.reason == "stale"
    assert e.value.detail["changes"][0]["field"] == "accounts.ACC-X.balance_pence"


def test_the_release_effect_pays_only_the_approved_amount(store):
    from control import effects

    store.put("accounts", {"_id": "ACC-Y", "account_id": "ACC-Y", "holders": [], "balance_pence": 700_000,
                           "status": "HELD"})
    with pytest.raises(ValueError, match="approved"):
        effects.apply(store, "C", ActionType.RELEASE_FUNDS_TO_EXECUTOR,
                      {"account_ids": ["ACC-Y"], "amount_pence": 600_000, "to_person_id": "P"}, "COL-01")
    assert store.get("accounts", "ACC-Y")["balance_pence"] == 700_000


def test_a_breached_postcondition_is_reversed_and_pauses_the_action_type(store, monkeypatch):
    from control import effects

    gw, p, seal = _setup(store)
    real = effects.EFFECTS[ActionType.RELEASE_FUNDS_TO_EXECUTOR]

    def faulty(st, cid, params, changed):
        real(st, cid, params, changed)
        changed["paid_pence"] = params["amount_pence"] + 1
    monkeypatch.setitem(effects.EFFECTS, ActionType.RELEASE_FUNDS_TO_EXECUTOR, faulty)
    with pytest.raises(PolicyDenied, match="postcondition"):
        gw.execute_approved(p, SPEC, signature=_sig(store, p, seal))
    assert store.get("accounts", "ACC-X") == {"_id": "ACC-X", "account_id": "ACC-X", "holders":
                                              [store.all("cases")[0]["subject_customer_id"]],
                                              "balance_pence": 600_000, "status": "HELD"}
    assert "RELEASE_FUNDS_TO_EXECUTOR" in contracts.paused(store)
    monkeypatch.setitem(effects.EFFECTS, ActionType.RELEASE_FUNDS_TO_EXECUTOR, real)
    gw2, p2, seal2 = _setup(store)  # a fresh proposal of the paused type is refused until resumed
    p2 = p2.model_copy(update={"proposal_id": "PRP-Y"})
    seal2 = contracts.seal_proposal(store, p2.model_dump(mode="json"))["seal"]
    with pytest.raises(PolicyDenied, match="action paused"):
        gw2.execute_approved(p2, SPEC, signature=_sig(store, p2, seal2))
    assert contracts.resume(store, "RELEASE_FUNDS_TO_EXECUTOR", "Ops lead", "connector fixed")
    assert gw2.execute_approved(p2, SPEC, signature=_sig(store, p2, seal2))


def test_tampered_receipt_or_contract_is_detected(store):
    gw, p, seal = _setup(store)
    rid = gw.execute_approved(p, SPEC, signature=_sig(store, p, seal))["receipt_id"]
    r = store.get("receipts", rid)
    r["change"]["to"] = "PER-ELSEWHERE"
    store.put("receipts", r)
    c = store.get("contracts", p.proposal_id)
    c["pre_state"]["safeguarding_flag"] = True
    store.put("contracts", c)
    v = contracts.verify_all(store)
    assert not v["ok"] and rid in v["bad_receipts"] and p.proposal_id in v["bad_contracts"]


def test_api_demo_signing_client_mode_and_stale_handling(store, monkeypatch):
    monkeypatch.setattr(main, "store", lambda: store)
    gw, p, seal = _setup(store)
    client = TestClient(main.app)
    assert client.get(f"/api/proposals/{p.proposal_id}/seal").json()["seal"] == seal
    monkeypatch.setenv("PROSTASIA_APPROVAL_SIGNING", "client")
    assert client.post(f"/api/proposals/{p.proposal_id}/approve", json={"colleague_id": "COL-01"}).status_code == 403
    signed = client.post(f"/api/proposals/{p.proposal_id}/approve",
                         json={"colleague_id": "COL-01", "signature": _sig(store, p, seal)})
    assert signed.status_code == 200
    rid = signed.json()["change"]["receipt_id"]
    assert client.get(f"/api/receipts/{rid}").json()["verified"]
    assert client.get("/api/control").json()["actions"]["ok"]


def test_api_marks_stale_proposals_and_reopens_the_case(store, monkeypatch):
    monkeypatch.setattr(main, "store", lambda: store)
    gw, p, seal = _setup(store)
    acc = store.get("accounts", "ACC-X")
    acc["balance_pence"] += 1
    store.put("accounts", acc)
    r = TestClient(main.app).post(f"/api/proposals/{p.proposal_id}/approve", json={"colleague_id": "COL-01"})
    assert r.status_code == 409 and store.get("proposals", p.proposal_id)["status"] == "STALE"
    assert store.get("cases", p.case_id)["status"] == "NEEDS_HANDLER"


def test_every_proposal_in_the_queue_can_be_approved_in_review_order(store, monkeypatch):
    monkeypatch.setattr(main, "store", lambda: store)
    orchestrator.run_queue(store)
    client = TestClient(main.app)
    for case in store.all("cases"):
        for p in client.get(f"/api/cases/{case['case_id']}").json()["proposals"]:
            if p["status"] != "PROPOSED":
                continue
            second = "COL-10" if p["params"].get("amount_pence", 0) > 1_000_000 or case.get("safeguarding_flag") else ""
            r = client.post(f"/api/proposals/{p['proposal_id']}/approve",
                            json={"colleague_id": "COL-01", "second_colleague_id": second})
            assert r.status_code == 200, (p["action"], r.json())
    v = contracts.verify_all(store)
    assert v["ok"] and v["receipts"] == len([p for p in store.all("proposals")
                                             if p["status"] in ("EXECUTED", "AUTO_EXECUTED")])


def test_exactly_once_claim_is_atomic_on_documentdb_adapter():
    s = MongoStore(client=mongomock.MongoClient())
    assert s.insert_new("executions", {"_id": "EXE-1"}) is True
    assert s.insert_new("executions", {"_id": "EXE-1"}) is False


def test_money_moves_only_after_the_hold_has_executed(store, monkeypatch):
    monkeypatch.setattr(main, "store", lambda: store)
    orchestrator.run_queue(store)
    props = next(ps for c in store.all("cases")
                 if {"HOLD_SOLE_ACCOUNTS", "RELEASE_FUNDS_TO_EXECUTOR"} <= set(
                     (ps := {p["action"]: p for p in store.find("proposals", case_id=c["case_id"])})))
    client = TestClient(main.app)
    early = client.post(f"/api/proposals/{props['RELEASE_FUNDS_TO_EXECUTOR']['proposal_id']}/approve",
                        json={"colleague_id": "COL-01", "second_colleague_id": "COL-10"})
    assert early.status_code == 409 and early.json()["detail"]["waiting_for"] == [
        props["HOLD_SOLE_ACCOUNTS"]["proposal_id"]]
    for action in ("HOLD_SOLE_ACCOUNTS", "RELEASE_FUNDS_TO_EXECUTOR"):
        r = client.post(f"/api/proposals/{props[action]['proposal_id']}/approve",
                        json={"colleague_id": "COL-01", "second_colleague_id": "COL-10"})
        assert r.status_code == 200, r.json()
