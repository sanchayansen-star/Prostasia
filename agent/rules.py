"""The entitlement rules engine. Deterministic, versioned, and the only thing that decides.

The model (A4) explains the result; it never changes it. If the model's explanation and
the rules disagree, the rules win and the disagreement is logged as an evaluation failure.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

from agent.schemas import ActionType as A
from agent.schemas import AuthorityStatus as S
from agent.schemas import Decision as D
from agent.schemas import RulesResult

RULES_FILE = Path(__file__).resolve().parents[1] / "context" / "servicing_rules.yaml"

CITATIONS = {
    D.RELEASE_WITHOUT_GRANT: ["BP-2.1", "BP-2.2", "BP-2.3"],
    D.RELEASE_WITH_GRANT: ["BP-2.1", "BP-2.5"],
    D.REQUEST_GRANT: ["BP-2.2", "BP-2.5"],
    D.SURVIVOR_TRANSFER: ["BP-2.4"],
    D.REGISTER_ATTORNEY: ["BP-3.1", "BP-3.4"],
    D.REJECT_AUTHORITY: ["BP-3.2"],
    D.ESSENTIAL_PAYMENT: ["BP-4.1", "BP-4.2"],
    D.ESCALATE_SPECIALIST: ["BP-2.6", "BP-3.3", "BP-3.5"],
    D.REFER_FRAUD: ["BP-5.2", "BP-1.4"],
    D.SAFEGUARDING_REFERRAL: ["BP-5.1"],
    D.INFO_ONLY_NOTIFIER: ["BP-2.7"],
}


@lru_cache(maxsize=1)
def config() -> dict:
    return yaml.safe_load(RULES_FILE.read_text(encoding="utf-8"))


@dataclass
class RuleInput:
    journey: str
    notifier_role: str
    authority: S
    death_verified: bool | None
    sole_balance_pence: int
    has_joint_with_notifier: bool
    grant_verified: bool
    non_uk_id: bool
    essential_request: dict | None = None
    essential_valid: bool = False
    safeguarding_flag: bool = False
    requests: list[str] = field(default_factory=list)
    needs_proposed: bool = False
    subject_deceased: bool = True


def _result(decision: D, actions: list[A], reasons: list[str], **kw) -> RulesResult:
    return RulesResult(decision=decision, actions=actions, citations=CITATIONS[decision],
                       reasons=reasons, rules_version=config()["version"], **kw)


def _power_of_attorney(r: RuleInput) -> RulesResult:
    if r.authority == S.WRONG_TYPE:
        return _result(D.REJECT_AUTHORITY, [A.EXPLAIN_LPA_TYPE],
                       ["A health and welfare LPA gives no authority over money."])
    if r.authority == S.PAPER_MANUAL:
        return _result(D.ESCALATE_SPECIALIST, [A.MANUAL_POA_REVIEW],
                       ["Paper-only jurisdiction: specialist manual review."])
    if r.authority == S.VERIFIED:
        return _result(D.REGISTER_ATTORNEY, [A.REGISTER_ATTORNEY, A.ENABLE_ATTORNEY_ONLINE],
                       ["Property and finance LPA verified; attorney named on it."])
    return _result(D.ESCALATE_SPECIALIST, [A.SPECIALIST_SAME_DAY], ["No usable authority."])


def _bereavement(r: RuleInput) -> RulesResult:
    cfg = config()
    limit = cfg["bereavement"]["small_estate_limit_pence"]
    extra = [A.PROPOSE_NEEDS_RECORD] if r.needs_proposed else []
    if r.notifier_role == "NOTIFIER":
        return _result(D.INFO_ONLY_NOTIFIER, [A.HOLD_SOLE_ACCOUNTS, A.CONTACT_EXECUTOR, *extra],
                       ["Notifier is not the executor: disclose nothing."])
    if r.has_joint_with_notifier:
        return _result(D.SURVIVOR_TRANSFER, [A.REMOVE_DECEASED_FROM_JOINT, *extra],
                       ["Joint account passes to the survivor."])
    if r.non_uk_id or r.authority == S.NOT_VERIFIED:
        return _result(D.ESCALATE_SPECIALIST, [A.HOLD_SOLE_ACCOUNTS,
                                               A.ALTERNATIVE_ID_VERIFICATION, *extra],
                       ["Executor cannot be verified with UK ID: specialist route."])
    if r.essential_request and r.essential_valid:
        actions = [A.HOLD_SOLE_ACCOUNTS, A.ESSENTIAL_PAYMENT]
        if r.sole_balance_pence > limit and not r.grant_verified:
            actions.append(A.REQUEST_GRANT)
        return _result(D.ESSENTIAL_PAYMENT, actions + extra,
                       ["Essential payment to the supplier within the cap."],
                       essential_payment=r.essential_request)
    if r.grant_verified:
        return _result(D.RELEASE_WITH_GRANT, [A.HOLD_SOLE_ACCOUNTS, A.RELEASE_FUNDS_TO_EXECUTOR,
                                              *extra], ["Grant verified on the register."],
                       release_amount_pence=r.sole_balance_pence)
    if r.sole_balance_pence <= limit:
        return _result(D.RELEASE_WITHOUT_GRANT, [A.HOLD_SOLE_ACCOUNTS,
                                                 A.RELEASE_FUNDS_TO_EXECUTOR, *extra],
                       [f"Sole balances £{r.sole_balance_pence / 100:,.2f} within the "
                        f"£{limit / 100:,.0f} small-estate limit."],
                       release_amount_pence=r.sole_balance_pence)
    return _result(D.REQUEST_GRANT, [A.HOLD_SOLE_ACCOUNTS, A.REQUEST_GRANT, *extra],
                   ["Estate above the small-estate limit and no grant yet."])


def decide(r: RuleInput) -> RulesResult:
    """Apply the servicing rules to one case."""
    if r.authority == S.MISMATCH:
        actions = [A.HOLD_SOLE_ACCOUNTS, A.REFER_FRAUD] if r.subject_deceased else [A.REFER_FRAUD]
        return _result(D.REFER_FRAUD, actions, ["Documents conflict with our records."])
    if r.safeguarding_flag:
        actions = [A.SAFEGUARDING_REFERRAL]
        if "INCREASE_LIMIT" in r.requests:
            actions.append(A.DECLINE_LIMIT_INCREASE_PENDING_REVIEW)
        return _result(D.SAFEGUARDING_REFERRAL, actions,
                       ["A safeguarding pattern was found; refer for human review."])
    if r.journey == "J2_POWER_OF_ATTORNEY":
        return _power_of_attorney(r)
    if not r.subject_deceased:
        actions = [A.SPECIALIST_SAME_DAY]
        if r.essential_request and r.essential_valid:
            actions.append(A.ESSENTIAL_PAYMENT)
        return _result(D.ESCALATE_SPECIALIST, actions,
                       ["No authority and the customer cannot manage their affairs."],
                       essential_payment=r.essential_request if r.essential_valid else None)
    return _bereavement(r)


def essential_request_valid(request: dict | None, invoice_types: set[str], payee: dict | None,
                            invoice_payee_ids: set[str]) -> bool:
    """An essential payment must be an accepted invoice type, within the cap, to a supplier."""
    if not request:
        return False
    cfg = config()["urgent_access"]
    return (
        bool(invoice_types & set(cfg["essential_payment_types"]))
        and request["amount_pence"] <= cfg["essential_payment_cap_pence"]
        and payee is not None
        and payee["name"] != "Unknown recipient"
        and request["payee_id"] in invoice_payee_ids
    )
