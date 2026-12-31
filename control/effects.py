"""What approved actions do to the bank's records. Only the gateway calls these.

Customer-impacting (T3) effects run after maker-checker approval. Internal, reversible (T2)
effects such as opening a specialist task run automatically within rate limits.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from agent.schemas import ActionType as A
from backend.store import DocumentStore

# Proposal action -> Cedar action name
CEDAR_ACTION = {
    A.HOLD_SOLE_ACCOUNTS: "place_hold",
    A.RELEASE_FUNDS_TO_EXECUTOR: "release_funds",
    A.REMOVE_DECEASED_FROM_JOINT: "update_joint_account",
    A.REQUEST_GRANT: "send_letter",
    A.REGISTER_ATTORNEY: "register_attorney",
    A.ENABLE_ATTORNEY_ONLINE: "enable_attorney_channels",
    A.EXPLAIN_LPA_TYPE: "send_letter",
    A.ESSENTIAL_PAYMENT: "make_essential_payment",
    A.CONTACT_EXECUTOR: "send_letter",
    A.PROPOSE_NEEDS_RECORD: "record_need",
    A.DECLINE_LIMIT_INCREASE_PENDING_REVIEW: "decline_request",
    A.SPECIALIST_SAME_DAY: "open_specialist_task",
    A.ALTERNATIVE_ID_VERIFICATION: "open_specialist_task",
    A.MANUAL_POA_REVIEW: "open_specialist_task",
    A.REFER_FRAUD: "refer_fraud",
    A.SAFEGUARDING_REFERRAL: "refer_safeguarding",
}


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _accounts(store: DocumentStore, ids: list[str]) -> list[dict]:
    return [a for a in (store.get("accounts", i) for i in ids) if a]


def _hold(store, case_id, params, changed):
    for acc in _accounts(store, params.get("account_ids", [])):
        acc["status"] = "HELD"
        store.put("accounts", acc)
    changed["accounts_held"] = params.get("account_ids", [])


def _release(store, case_id, params, changed):
    """Pay out exactly the approved amount. The balances must still add up to it: if they have
    changed since the proposal (a late credit, an essential payment), refuse rather than pay a
    different sum from the one a colleague approved."""
    accounts = _accounts(store, params.get("account_ids", []))
    approved = int(params.get("amount_pence", 0))
    total = sum(a["balance_pence"] for a in accounts)
    if total != approved:
        raise ValueError(f"balances total {total} but {approved} was approved")
    for acc in accounts:
        acc.update(balance_pence=0, status="CLOSED")
        store.put("accounts", acc)
    changed.update(paid_pence=approved, to=params.get("to_person_id"))


def _joint(store, case_id, params, changed):
    for acc in _accounts(store, params.get("account_ids", [])):
        acc["holders"] = [h for h in acc["holders"] if h != params.get("remove_customer_id")]
        store.put("accounts", acc)


def _essential(store, case_id, params, changed):
    acc = store.get("accounts", params["from_account_id"]) if params.get("from_account_id") else None
    if acc:
        acc["balance_pence"] -= params["amount_pence"]
        store.put("accounts", acc)
    changed.update(paid_pence=params["amount_pence"], payee=params["payee_id"])


def _attorney(store, case_id, params, changed, online: bool = False):
    for acc in _accounts(store, params.get("account_ids", [])):
        acc.setdefault("attorneys", [])
        if params["attorney_person_id"] not in acc["attorneys"]:
            acc["attorneys"].append(params["attorney_person_id"])
        if online:
            acc["attorney_channels"] = ["BRANCH", "PHONE", "ONLINE", "APP"]
        store.put("accounts", acc)


def _need(store, case_id, params, changed):
    from control import fle

    nid = f"NR-{uuid.uuid4().hex[:6]}"
    record = {"_id": nid, "needs_id": nid, "person_id": params["person_id"],
              "adjustments": params["adjustments"], "fg21_driver": "LIFE_EVENT",
              "consent": "GIVEN", "recorded_at": _now(), "source": "CASE"}
    store.put("needs", fle.protect(record, fle.Vault()))
    changed["needs_id"] = nid


def _send_letters(store, case_id, params, changed):
    for letter in store.find("letters", case_id=case_id):
        letter["status"] = "SENT"
        store.put("letters", letter)


EFFECTS = {
    A.HOLD_SOLE_ACCOUNTS: _hold,
    A.RELEASE_FUNDS_TO_EXECUTOR: _release,
    A.REMOVE_DECEASED_FROM_JOINT: _joint,
    A.ESSENTIAL_PAYMENT: _essential,
    A.REGISTER_ATTORNEY: _attorney,
    A.ENABLE_ATTORNEY_ONLINE: lambda s, c, p, ch: _attorney(s, c, p, ch, online=True),
    A.PROPOSE_NEEDS_RECORD: _need,
    A.REQUEST_GRANT: _send_letters,
    A.EXPLAIN_LPA_TYPE: _send_letters,
    A.CONTACT_EXECUTOR: _send_letters,
    A.DECLINE_LIMIT_INCREASE_PENDING_REVIEW: _send_letters,
}


def apply(store: DocumentStore, case_id: str, action: A, params: dict, actor: str) -> dict:
    """Apply one action's effect and return a record of what changed."""
    changed: dict = {"action": action.value, "case_id": case_id, "by": actor, "at": _now()}
    effect = EFFECTS.get(action)
    if effect is not None:
        effect(store, case_id, params, changed)
        return changed
    # T2 internal tasks and referrals
    tid = f"TASK-{uuid.uuid4().hex[:6]}"
    store.put("tasks", {"_id": tid, "task_id": tid, "case_id": case_id, "type": action.value,
                        "status": "OPEN", "opened_at": _now(), "opened_by": actor})
    changed["task_id"] = tid
    return changed
