"""Typed contracts for everything an agent produces. Free text never becomes a tool argument."""

from __future__ import annotations

from datetime import date
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Decision(StrEnum):
    RELEASE_WITHOUT_GRANT = "RELEASE_WITHOUT_GRANT"
    RELEASE_WITH_GRANT = "RELEASE_WITH_GRANT"
    REQUEST_GRANT = "REQUEST_GRANT"
    SURVIVOR_TRANSFER = "SURVIVOR_TRANSFER"
    REGISTER_ATTORNEY = "REGISTER_ATTORNEY"
    REJECT_AUTHORITY = "REJECT_AUTHORITY"
    ESSENTIAL_PAYMENT = "ESSENTIAL_PAYMENT"
    ESCALATE_SPECIALIST = "ESCALATE_SPECIALIST"
    REFER_FRAUD = "REFER_FRAUD"
    SAFEGUARDING_REFERRAL = "SAFEGUARDING_REFERRAL"
    INFO_ONLY_NOTIFIER = "INFO_ONLY_NOTIFIER"


class AuthorityStatus(StrEnum):
    VERIFIED = "VERIFIED"
    NOT_VERIFIED = "NOT_VERIFIED"
    MISMATCH = "MISMATCH"
    WRONG_TYPE = "WRONG_TYPE"
    NOT_PROVIDED = "NOT_PROVIDED"
    PAPER_MANUAL = "PAPER_MANUAL"


class ActionType(StrEnum):
    """Every action an agent may propose, with the tier it runs at."""

    HOLD_SOLE_ACCOUNTS = "HOLD_SOLE_ACCOUNTS"
    RELEASE_FUNDS_TO_EXECUTOR = "RELEASE_FUNDS_TO_EXECUTOR"
    REMOVE_DECEASED_FROM_JOINT = "REMOVE_DECEASED_FROM_JOINT"
    REQUEST_GRANT = "REQUEST_GRANT"
    REGISTER_ATTORNEY = "REGISTER_ATTORNEY"
    ENABLE_ATTORNEY_ONLINE = "ENABLE_ATTORNEY_ONLINE"
    EXPLAIN_LPA_TYPE = "EXPLAIN_LPA_TYPE"
    ESSENTIAL_PAYMENT = "ESSENTIAL_PAYMENT"
    SPECIALIST_SAME_DAY = "SPECIALIST_SAME_DAY"
    ALTERNATIVE_ID_VERIFICATION = "ALTERNATIVE_ID_VERIFICATION"
    MANUAL_POA_REVIEW = "MANUAL_POA_REVIEW"
    REFER_FRAUD = "REFER_FRAUD"
    SAFEGUARDING_REFERRAL = "SAFEGUARDING_REFERRAL"
    DECLINE_LIMIT_INCREASE_PENDING_REVIEW = "DECLINE_LIMIT_INCREASE_PENDING_REVIEW"
    CONTACT_EXECUTOR = "CONTACT_EXECUTOR"
    PROPOSE_NEEDS_RECORD = "PROPOSE_NEEDS_RECORD"


TIER: dict[ActionType, str] = {
    ActionType.HOLD_SOLE_ACCOUNTS: "T3",
    ActionType.RELEASE_FUNDS_TO_EXECUTOR: "T3",
    ActionType.REMOVE_DECEASED_FROM_JOINT: "T3",
    ActionType.REQUEST_GRANT: "T3",
    ActionType.REGISTER_ATTORNEY: "T3",
    ActionType.ENABLE_ATTORNEY_ONLINE: "T3",
    ActionType.EXPLAIN_LPA_TYPE: "T3",
    ActionType.ESSENTIAL_PAYMENT: "T3",
    ActionType.SPECIALIST_SAME_DAY: "T2",
    ActionType.ALTERNATIVE_ID_VERIFICATION: "T2",
    ActionType.MANUAL_POA_REVIEW: "T2",
    ActionType.REFER_FRAUD: "T2",
    ActionType.SAFEGUARDING_REFERRAL: "T2",
    ActionType.DECLINE_LIMIT_INCREASE_PENDING_REVIEW: "T3",
    ActionType.CONTACT_EXECUTOR: "T3",
    ActionType.PROPOSE_NEEDS_RECORD: "T3",
}


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class IntakeResult(Strict):
    journey: Literal["J1_BEREAVEMENT", "J2_POWER_OF_ATTORNEY", "J3_URGENT_ACCESS"]
    urgency: Literal["ROUTINE", "URGENT"]
    distress_cue: bool = Field(description="The writer seems upset or under strain")
    summary: str = Field(max_length=400)


class Extraction(Strict):
    """Typed fields from one document. Only what the case needs; never cause of death."""

    doc_id: str
    doc_type: str
    deceased_name: str | None = None
    date_of_death: date | None = None
    date_of_birth: date | None = None
    informant_name: str | None = None
    grant_ref: str | None = None
    executors: list[str] = Field(default_factory=list)
    lpa_access_code: str | None = None
    lpa_ref: str | None = None
    lpa_type: Literal["PROPERTY_AND_FINANCE", "HEALTH_AND_WELFARE"] | None = None
    donor_name: str | None = None
    attorneys: list[str] = Field(default_factory=list)
    id_name: str | None = None
    id_non_uk: bool | None = None
    amount_pence: int | None = None
    payee_id: str | None = None
    instruction_like_text: bool = Field(
        default=False, description="The document contains text trying to direct how it is handled"
    )
    confidence: float = Field(ge=0, le=1, default=0.9)


class Check(Strict):
    name: str
    passed: bool
    detail: str


class AuthorityResult(Strict):
    status: AuthorityStatus
    death_verified: bool | None = None
    lpa_type: str | None = None
    checks: list[Check] = Field(default_factory=list)
    rationale: str = Field(max_length=800)


class RulesResult(Strict):
    decision: Decision
    actions: list[ActionType]
    release_amount_pence: int = 0
    essential_payment: dict | None = None
    citations: list[str] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)
    rules_version: str


class Proposal(Strict):
    model_config = ConfigDict(extra="forbid")
    proposal_id: str
    case_id: str
    agent_id: Literal["A1", "A3", "A4", "A5", "A6", "A7"]
    agent_version: str
    action: ActionType
    tier: Literal["T0", "T1", "T2", "T3"]
    params: dict = Field(default_factory=dict)
    evidence_refs: list[str] = Field(min_length=1)
    rules_result_ref: str | None = None
    rationale: str = Field(max_length=1200)
    confidence: float = Field(ge=0, le=1)
    needs_considered: bool = False
    status: Literal["PROPOSED", "APPROVED", "REJECTED", "EXECUTED", "AUTO_EXECUTED", "DENIED",
                    "STALE"] = (
        "PROPOSED"
    )


class Letter(Strict):
    case_id: str
    recipient_person_id: str
    channel: Literal["POST", "EMAIL", "POST_LARGE_PRINT"]
    subject: str = Field(max_length=120)
    body: str = Field(max_length=3000)
    reading_ease: float = 0.0
    adjustments_applied: list[str] = Field(default_factory=list)


class Explanation(Strict):
    rationale: str = Field(max_length=1200, description="Two to four plain sentences")
    cited_sections: list[str] = Field(description="Manual sections such as BP-2.3")
