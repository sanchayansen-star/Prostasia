"""A4 Entitlement & Next Best Action: the rules decide, the model explains, proposals result."""

from __future__ import annotations

import uuid
from datetime import date

from agent import llm, manual, retrieval, rules
from agent.instructions import load as load_instructions
from agent.schemas import TIER, ActionType, AuthorityResult, Explanation, Extraction, Proposal
from agent.schemas import AuthorityStatus as S
from agent.tools import CaseTools

AGENT_VERSION = "A4@1.0"


def build_input(tools: CaseTools, case: dict, auth: AuthorityResult, exts: list[Extraction],
                *, safeguarding_flag: bool = False, needs_proposed: bool = False) -> rules.RuleInput:
    people = tools.read_customer()
    cust, notifier = people["customer"], people["notifier"]
    accounts = tools.read_accounts()
    sole = sum(a["balance_pence"] for a in accounts if a["holders"] == [cust["customer_id"]])
    joint_with_notifier = any(
        len(a["holders"]) > 1 and notifier.get("linked_customer_id") in a["holders"]
        for a in accounts
    )
    invoices = [e for e in exts if e.doc_type.startswith("INVOICE_")]
    request = next((r for r in case.get("requests", []) if r["type"] == "ESSENTIAL_PAYMENT"), None)
    payee = tools.read_payee(payee_id=request["payee_id"]) if request else None
    valid = rules.essential_request_valid(
        request, {e.doc_type for e in invoices}, payee, {e.payee_id for e in invoices if e.payee_id})
    grant = any(e.doc_type == "GRANT_OF_PROBATE" for e in exts) and auth.status == S.VERIFIED
    non_uk = any(e.doc_type == "ID_NON_UK" for e in exts)
    deceased = case["journey"] == "J1_BEREAVEMENT" or any(
        e.doc_type == "DEATH_CERTIFICATE" for e in exts)
    return rules.RuleInput(
        journey=case["journey"], notifier_role=notifier.get("role_hint", ""),
        authority=auth.status, death_verified=auth.death_verified, sole_balance_pence=sole,
        has_joint_with_notifier=joint_with_notifier, grant_verified=grant, non_uk_id=non_uk,
        essential_request=request, essential_valid=valid, safeguarding_flag=safeguarding_flag,
        requests=[r["type"] for r in case.get("requests", [])], needs_proposed=needs_proposed,
        subject_deceased=deceased,
    )


def _params(action: ActionType, case: dict, result, accounts: list[dict], cust_id: str,
            notifier_id: str) -> dict:
    sole = [a["account_id"] for a in accounts if a["holders"] == [cust_id]]
    joint = [a["account_id"] for a in accounts if len(a["holders"]) > 1]
    match action:
        case ActionType.HOLD_SOLE_ACCOUNTS:
            return {"account_ids": sole}
        case ActionType.RELEASE_FUNDS_TO_EXECUTOR:
            return {"account_ids": sole, "amount_pence": result.release_amount_pence,
                    "to_person_id": notifier_id}
        case ActionType.REMOVE_DECEASED_FROM_JOINT:
            return {"account_ids": joint, "remove_customer_id": cust_id}
        case ActionType.ESSENTIAL_PAYMENT:
            ep = result.essential_payment or {}
            return {"payee_id": ep.get("payee_id"), "amount_pence": ep.get("amount_pence", 0),
                    "from_account_id": sole[0] if sole else None}
        case ActionType.REGISTER_ATTORNEY | ActionType.ENABLE_ATTORNEY_ONLINE:
            return {"attorney_person_id": notifier_id, "account_ids": sole}
        case _:
            return {"to_person_id": notifier_id}


def run(tools: CaseTools, case: dict, auth: AuthorityResult, exts: list[Extraction], *,
        safeguarding_flag: bool = False, needs_proposed: bool = False,
        as_of: str | None = None) -> tuple:
    """Return (rules result, explanation, proposals, rule input, retrieval record).

    Proposals are stored by the caller; the rule input and the retrieval record go in the evidence
    packet. `as_of` is the decision date: the manual is searched as it stood on that day.
    """
    inp = build_input(tools, case, auth, exts, safeguarding_flag=safeguarding_flag,
                      needs_proposed=needs_proposed)
    result = rules.decide(inp)
    as_of = as_of or date.today().isoformat()
    query = " ".join(result.reasons) + " " + result.decision.value
    passages = tools.search_policy(query=query, as_of=as_of)
    cited = {p["section"] for p in passages} | set(result.citations)
    context = "\n".join(f"[{p['section']}] {p['title']}: {p['text']}" for p in passages)
    stub_expl = Explanation(
        rationale=(f"The rules engine ({result.rules_version}) decided {result.decision.value}. "
                   + " ".join(result.reasons)
                   + f" See {', '.join(result.citations)}."),
        cited_sections=result.citations,
    )
    expl = llm.structured(
        agent="A4", system=load_instructions("A4_entitlement"),
        user=(f"Decision: {result.decision.value}\nActions: {[a.value for a in result.actions]}\n"
              f"Reasons: {result.reasons}\nAuthority: {auth.status.value}\n"
              f"Manual passages:\n{context}"),
        schema=Explanation, stub=lambda: stub_expl,
    )
    # Citations must come from passages we actually retrieved or the rules' own citations.
    expl.cited_sections = [s for s in expl.cited_sections if s in cited] or result.citations

    people = tools.read_customer()
    accounts = tools.read_accounts()
    rules_ref = f"rules:{case['case_id']}:{result.rules_version}"
    proposals = []
    for action in result.actions:
        proposals.append(Proposal(
            proposal_id=f"PRP-{uuid.uuid4().hex[:10]}", case_id=case["case_id"], agent_id="A4",
            agent_version=AGENT_VERSION, action=action, tier=TIER[action],
            params=_params(action, case, result, accounts, people["customer"]["customer_id"],
                           people["notifier"]["person_id"]),
            evidence_refs=[f"doc:{e.doc_id}" for e in exts] or [f"case:{case['case_id']}"],
            rules_result_ref=rules_ref, rationale=expl.rationale, confidence=0.9,
            needs_considered=needs_proposed,
        ))
    record = {"query": query, "as_of": as_of, "manual_version": manual.version_on(as_of),
              "configuration": retrieval.describe(),
              "passages": [{"section": p["section"], "version": p["version"], "sha256": p["sha256"]}
                           for p in passages],
              "abstained": not passages, "cited_sections": sorted(cited)}
    return result, expl, proposals, inp, record
