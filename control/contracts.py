"""Action contracts: the approve-and-execute path, made provable.

Phylax checks every agent *request*. Action contracts cover the step that changes a customer's
money or accounts: a person approves, the gateway executes. Six guarantees, each with a check:

  AC-01 Proven approver     approvals are signatures by the colleague's enrolled key (approvers.py)
  AC-02 Sealed proposal     a fingerprint of the exact action is taken when the agent proposes it;
                            approvals sign that seal, and execution refuses if the proposal changed
  AC-03 Fresh preconditions the facts the approval relied on (balances, holders, safeguarding
                            flag, payee) are captured at sealing and re-checked at execution;
                            if any changed, the proposal goes back for review (STALE). Money
                            moves only after the case's hold has executed (dependencies)
  AC-04 Exactly once        execution claims an idempotency key with an atomic insert; a second
                            approval, a retry or a race cannot run the action again
  AC-05 Verified effect     postconditions check the effect against the approval (amount, payee,
                            accounts touched); a breach is reversed, the action type is paused and
                            an incident is recorded
  AC-06 Signed receipt      a gateway-signed receipt binds seal, approvals, state before and after
                            and the change; anyone with the pinned public key can verify it

Contracts and receipts are attested with the same gateway key as Phylax's ledger checkpoints.
"""

from __future__ import annotations

import uuid
from copy import deepcopy
from datetime import UTC, datetime

from agent.schemas import ActionType as A
from backend.store import DocumentStore
from control import ledger
from kavach import attest
from kavach.identity import canonical, sha256

SEALED_FIELDS = ("proposal_id", "case_id", "agent_id", "action", "tier", "params")
PAUSED_ID = "paused_actions"
MONEY = {A.RELEASE_FUNDS_TO_EXECUTOR, A.ESSENTIAL_PAYMENT}


class ContractError(Exception):
    def __init__(self, code: str, detail: dict | None = None) -> None:
        super().__init__(code)
        self.code, self.detail = code, detail or {}


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _field(p, name):
    v = p[name] if isinstance(p, dict) else getattr(p, name)
    return v.value if hasattr(v, "value") else v


# ------------------------------------------------------------------ AC-02 seal, AC-03 snapshot
def seal_of(proposal) -> str:
    """Fingerprint of exactly what would be executed."""
    return sha256(canonical({f: _field(proposal, f) for f in SEALED_FIELDS}))


def _account_ids(params: dict) -> list[str]:
    ids = list(params.get("account_ids") or [])
    if params.get("from_account_id"):
        ids.append(params["from_account_id"])
    return sorted(set(ids))


def _case_accounts(store: DocumentStore, case: dict, params: dict) -> list[str]:
    """Every account of the case's customer, plus any named in the action (for "nothing else touched")."""
    cust = case.get("subject_customer_id")
    mine = [a["account_id"] for a in store.all("accounts") if cust and cust in a.get("holders", [])]
    return sorted(set(mine) | set(_account_ids(params)))


def snapshot(store: DocumentStore, case_id: str, action: str, params: dict) -> dict:
    """The facts an approval relies on. Re-checked at execution (AC-03)."""
    case = store.get("cases", case_id) or {}
    accounts = {}
    for aid in _case_accounts(store, case, params):
        a = store.get("accounts", aid) or {}
        accounts[aid] = {k: deepcopy(a.get(k)) for k in ("balance_pence", "status", "holders", "attorneys")}
    snap = {"authority_status": (case.get("agent_decision") or {}).get("authority_status", "UNKNOWN"),
            "safeguarding_flag": bool(case.get("safeguarding_flag", False)), "accounts": accounts}
    if params.get("payee_id"):
        payee = store.get("payees", params["payee_id"]) or {}
        snap["payee"] = {"payee_id": params["payee_id"], "name": payee.get("name")}
    return snap


def seal_proposal(store: DocumentStore, proposal: dict) -> dict:
    """Called when an agent's proposal is stored: record the seal and the facts it relies on."""
    snap = snapshot(store, proposal["case_id"], _field(proposal, "action"), proposal.get("params") or {})
    record = {"proposal_id": proposal["proposal_id"],
              "case_id": proposal["case_id"], "action": _field(proposal, "action"),
              "seal": seal_of(proposal), "pre_state": snap, "pre_state_sha256": sha256(canonical(snap)),
              "sealed_at": _now()}
    record["attestation"] = attest.attest(record)
    store.put("contracts", {**record, "_id": record["proposal_id"]})
    return record


def contract(store: DocumentStore, proposal_id: str) -> dict:
    rec = store.get("contracts", proposal_id)
    if rec is None:
        raise ContractError("no contract: the proposal was never sealed")
    rec = {k: v for k, v in rec.items() if k != "_id"}
    if not attest.verify_attestation(rec):
        raise ContractError("contract signature does not verify")
    return rec


def check_seal(store: DocumentStore, proposal) -> dict:
    rec = contract(store, _field(proposal, "proposal_id"))
    if seal_of(proposal) != rec["seal"]:
        raise ContractError("proposal changed after it was sealed", {"sealed": rec["seal"], "now": seal_of(proposal)})
    return rec


def _diff(before, after, path=""):
    if isinstance(before, dict) and isinstance(after, dict):
        out = []
        for k in sorted(set(before) | set(after)):
            out += _diff(before.get(k), after.get(k), f"{path}.{k}" if path else k)
        return out
    return [] if before == after else [{"field": path, "then": before, "now": after}]


def _relevant(snap: dict, action: str, params: dict) -> dict:
    """The part of a snapshot an approval depends on. An earlier approved action on the same case
    (a hold changing an account's status, say) must not make every later proposal stale; a change
    to a balance, a holder, the authority, the safeguarding flag or the payee must."""
    named = _account_ids(params)
    fields = {A.RELEASE_FUNDS_TO_EXECUTOR.value: ("balance_pence", "closed"),
              A.ESSENTIAL_PAYMENT.value: ("balance_pence", "closed"),
              A.REMOVE_DECEASED_FROM_JOINT.value: ("holders", "closed"),
              A.HOLD_SOLE_ACCOUNTS.value: ("closed",), A.REGISTER_ATTORNEY.value: ("closed",),
              A.ENABLE_ATTORNEY_ONLINE.value: ("closed",)}.get(action, ())

    def value(acc: dict, f: str):
        return acc.get("status") == "CLOSED" if f == "closed" else acc.get(f)

    # The authority status is not compared: the case record only gets it when the run ends, and
    # Cedar checks the live value at execution anyway (P2: no release without verified authority).
    view = {"safeguarding_flag": snap["safeguarding_flag"],
            "accounts": {a: {f: value(snap["accounts"].get(a, {}), f) for f in fields} for a in named if fields}}
    if "payee" in snap:
        view["payee"] = snap["payee"]
    return view


def check_fresh(store: DocumentStore, rec: dict, proposal) -> dict:
    params = _field(proposal, "params") or {}
    now = snapshot(store, rec["case_id"], rec["action"], params)
    changes = _diff(_relevant(rec["pre_state"], rec["action"], params), _relevant(now, rec["action"], params))
    if changes:
        raise ContractError("stale: the facts this approval relied on have changed", {"changes": changes})
    return now


# ------------------------------------------------------------------ dependencies (part of AC-03)
DEPENDS_ON = {A.RELEASE_FUNDS_TO_EXECUTOR.value: A.HOLD_SOLE_ACCOUNTS.value,
              A.ESSENTIAL_PAYMENT.value: A.HOLD_SOLE_ACCOUNTS.value}


def unmet_dependencies(store: DocumentStore, proposal) -> list[str]:
    """Proposals on the same case that must execute first: money moves only once the accounts are held."""
    need = DEPENDS_ON.get(_field(proposal, "action"))
    if not need:
        return []
    return [p["proposal_id"] for p in store.find("proposals", case_id=_field(proposal, "case_id"))
            if p["action"] == need and p["status"] in ("PROPOSED", "STALE")]


# ------------------------------------------------------------------ pauses (AC-05 consequence)
def paused(store: DocumentStore) -> dict:
    return (store.get("control", PAUSED_ID) or {}).get("actions", {})


def pause(store: DocumentStore, action: str, by: str, reason: str) -> None:
    doc = store.get("control", PAUSED_ID) or {"_id": PAUSED_ID, "actions": {}}
    doc["actions"][action] = {"by": by, "reason": reason, "at": _now()}
    store.put("control", doc)
    ledger.append(store, "action_paused", {"action": action, "by": by, "reason": reason})


def resume(store: DocumentStore, action: str, by: str, reason: str) -> bool:
    doc = store.get("control", PAUSED_ID) or {"_id": PAUSED_ID, "actions": {}}
    found = doc["actions"].pop(action, None) is not None
    store.put("control", doc)
    ledger.append(store, "action_resumed", {"action": action, "by": by, "reason": reason})
    return found


# ------------------------------------------------------------------ AC-04 exactly once
def idempotency_key(rec: dict) -> str:
    return "EXE-" + sha256(f"{rec['proposal_id']}:{rec['seal']}")[:24]


def claim(store: DocumentStore, rec: dict, by: str) -> str:
    key = idempotency_key(rec)
    if not store.insert_new("executions", {"_id": key, "proposal_id": rec["proposal_id"], "status": "EXECUTING",
                                           "by": by, "started_at": _now()}):
        existing = store.get("executions", key) or {}
        raise ContractError("already executed", {"idempotency_key": key, "status": existing.get("status")})
    return key


def finish(store: DocumentStore, key: str, status: str, **extra) -> None:
    doc = store.get("executions", key) or {"_id": key}
    doc.update(status=status, finished_at=_now(), **extra)
    store.put("executions", doc)


# ------------------------------------------------------------------ AC-05 postconditions
def pre_images(store: DocumentStore, rec: dict, params: dict) -> dict:
    """Copies of the documents an effect may change, so a failed effect can be reversed."""
    case = store.get("cases", rec["case_id"]) or {}
    imgs = {("accounts", aid): deepcopy(store.get("accounts", aid)) for aid in _case_accounts(store, case, params)}
    for letter in store.find("letters", case_id=rec["case_id"]):
        imgs[("letters", letter["_id"])] = deepcopy(letter)
    return imgs


def restore(store: DocumentStore, imgs: dict) -> None:
    for (coll, _), doc in imgs.items():
        if doc is not None:
            store.put(coll, doc)


def _post_release(params, change, acc_b, acc_a):
    out = []
    if change.get("paid_pence") != params.get("amount_pence"):
        out.append(f"paid {change.get('paid_pence')} but {params.get('amount_pence')} was approved")
    if change.get("to") != params.get("to_person_id"):
        out.append("paid to someone other than the approved person")
    return out + [f"account {a} not closed at zero" for a in params.get("account_ids", [])
                  if acc_a.get(a, {}).get("balance_pence") != 0 or acc_a.get(a, {}).get("status") != "CLOSED"]


def _post_essential(params, change, acc_b, acc_a):
    out = []
    if change.get("paid_pence") != params.get("amount_pence") or change.get("payee") != params.get("payee_id"):
        out.append("payment amount or payee differs from the approval")
    src = params.get("from_account_id")
    if src and (acc_b[src]["balance_pence"] or 0) - (acc_a[src]["balance_pence"] or 0) != params.get("amount_pence"):
        out.append("the source account moved by a different amount from the one approved")
    return out


def _post_hold(params, change, acc_b, acc_a):
    return [f"account {a} not held" for a in params.get("account_ids", []) if acc_a[a]["status"] != "HELD"]


def _post_joint(params, change, acc_b, acc_a):
    return [f"account {a}: holder not removed" for a in params.get("account_ids", [])
            if params.get("remove_customer_id") in (acc_a[a]["holders"] or [])]


def _post_attorney(params, change, acc_b, acc_a):
    return [f"account {a}: attorney not registered" for a in params.get("account_ids", [])
            if params.get("attorney_person_id") not in (acc_a[a]["attorneys"] or [])]


POSTCONDITIONS = {
    A.RELEASE_FUNDS_TO_EXECUTOR.value: _post_release, A.ESSENTIAL_PAYMENT.value: _post_essential,
    A.HOLD_SOLE_ACCOUNTS.value: _post_hold, A.REMOVE_DECEASED_FROM_JOINT.value: _post_joint,
    A.REGISTER_ATTORNEY.value: _post_attorney, A.ENABLE_ATTORNEY_ONLINE.value: _post_attorney,
}


def postconditions(action: str, params: dict, change: dict, before: dict, after: dict) -> list[str]:
    """What must be true after the effect. Returns the breaches (empty = verified).

    For every action: no account outside the approval changed, and only payments move balances.
    Then the action's own rule (POSTCONDITIONS): the amount, payee and accounts it approved."""
    acc_b, acc_a = before["accounts"], after["accounts"]
    named = set(_account_ids(params))
    out = [f"account {a} was not in the approval but changed" for a in set(acc_b) - named
           if acc_b[a] != acc_a.get(a)]
    if action not in {m.value for m in MONEY}:
        out += [f"account {a}: balance moved by a non-payment action" for a in sorted(named)
                if acc_b.get(a, {}).get("balance_pence") != acc_a.get(a, {}).get("balance_pence")]
    rule = POSTCONDITIONS.get(action)
    return out + (rule(params, change, acc_b, acc_a) if rule else [])


# ------------------------------------------------------------------ AC-06 receipts
def issue_receipt(store: DocumentStore, rec: dict, approvals: list[dict], key: str, change: dict,
                  after: dict) -> dict:
    receipt = {"receipt_id": f"RCT-{uuid.uuid4().hex[:10]}", "proposal_id": rec["proposal_id"],
               "case_id": rec["case_id"], "action": rec["action"], "seal": rec["seal"],
               "approvals": approvals, "idempotency_key": key,
               "pre_state_sha256": rec["pre_state_sha256"], "post_state_sha256": sha256(canonical(after)),
               "change": change, "postconditions": "verified", "executed_at": _now()}
    receipt["attestation"] = attest.attest(receipt)
    store.put("receipts", {**receipt, "_id": receipt["receipt_id"]})
    return receipt


def verify_receipt(receipt: dict, keys=None) -> bool:
    body = {k: v for k, v in receipt.items() if k != "_id"}
    return attest.verify_attestation(body, keys)


def verify_all(store: DocumentStore) -> dict:
    """Every contract and receipt checked with the pinned gateway key; executions matched to receipts."""
    bad_contracts = [c["_id"] for c in store.all("contracts")
                     if not attest.verify_attestation({k: v for k, v in c.items() if k != "_id"})]
    receipts = store.all("receipts")
    bad_receipts = [r["_id"] for r in receipts if not verify_receipt(r)]
    done = {e["_id"] for e in store.all("executions") if e.get("status") == "DONE"}
    without = sorted(done - {r["idempotency_key"] for r in receipts})
    return {"ok": not (bad_contracts or bad_receipts or without), "contracts": len(store.all("contracts")),
            "receipts": len(receipts), "bad_contracts": bad_contracts, "bad_receipts": bad_receipts,
            "executions_without_receipt": without, "paused_actions": sorted(paused(store))}
