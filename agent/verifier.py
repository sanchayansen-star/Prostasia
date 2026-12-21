"""A3 Authority Verifier. Code runs the checks; the model only explains them."""

from __future__ import annotations

import re
from datetime import date

from agent import llm
from agent.instructions import load as load_instructions
from agent.schemas import AuthorityResult, Check, Extraction
from agent.schemas import AuthorityStatus as S
from agent.tools import CaseTools


def norm(name: str | None) -> str:
    return re.sub(r"[^a-z ]", "", (name or "").lower()).strip()


def full(p: dict) -> str:
    return f"{p.get('first_name', '')} {p.get('last_name', '')}"


def _first(extractions: list[Extraction], kind: str) -> Extraction | None:
    return next((e for e in extractions if e.doc_type == kind), None)


def _death_checks(cust: dict, cert: Extraction | None, checks: list[Check]) -> bool | None:
    if cert is None:
        checks.append(Check(name="death_certificate", passed=False, detail="No certificate."))
        return None
    name_ok = norm(cert.deceased_name) == norm(full(cust))
    checks.append(Check(name="name_matches_record", passed=name_ok,
                        detail=f"Certificate '{cert.deceased_name}' vs record '{full(cust)}'."))
    dob_ok = cert.date_of_birth is None or cert.date_of_birth.isoformat() == cust["date_of_birth"]
    checks.append(Check(name="dob_matches_record", passed=dob_ok, detail="Date of birth check."))
    last = date.fromisoformat(cust["last_customer_activity"])
    order_ok = cert.date_of_death is not None and cert.date_of_death >= last
    checks.append(Check(name="date_of_death_after_last_activity", passed=order_ok,
                        detail=f"Death {cert.date_of_death} vs customer's own last activity {last}."))
    return name_ok and dob_ok and order_ok


def _id_check(person: dict, exts: list[Extraction], checks: list[Check]) -> str:
    ident = _first(exts, "ID_UK") or _first(exts, "ID_NON_UK")
    if ident is None:
        checks.append(Check(name="identity", passed=False, detail="No identity document."))
        return "NONE"
    ok = norm(ident.id_name) == norm(full(person))
    checks.append(Check(name="identity_name", passed=ok,
                        detail=f"ID '{ident.id_name}' vs notifier '{full(person)}'."))
    if not ok:
        return "MISMATCH"
    return "NON_UK" if ident.id_non_uk else "UK"


def _bereavement(tools: CaseTools, cust: dict, notifier: dict, exts: list[Extraction],
                 checks: list[Check]) -> tuple[S, bool | None]:
    death_ok = _death_checks(cust, _first(exts, "DEATH_CERTIFICATE"), checks)
    if death_ok is False:
        return S.MISMATCH, False
    role = notifier.get("role_hint")
    if role == "NOTIFIER":
        return S.NOT_PROVIDED, death_ok
    if role == "SURVIVOR":
        ok = bool(notifier.get("linked_customer_id"))
        checks.append(Check(name="survivor_is_customer", passed=ok, detail="Joint holder."))
        return (S.VERIFIED if ok else S.NOT_VERIFIED), death_ok
    grant = _first(exts, "GRANT_OF_PROBATE")
    if grant and grant.grant_ref:
        reg = tools.probate_check(grant_ref=grant.grant_ref)
        ok = bool(reg) and norm(reg["deceased_name"]) == norm(full(cust)) and \
            norm(full(notifier)) in {norm(e) for e in reg["executors"]}
        checks.append(Check(name="grant_on_register", passed=ok, detail=f"{grant.grant_ref}"))
        if not ok:
            return S.MISMATCH, death_ok
    ident = _id_check(notifier, exts, checks)
    if ident == "MISMATCH":
        return S.MISMATCH, death_ok
    if ident in {"NON_UK", "NONE"}:
        return S.NOT_VERIFIED, death_ok
    return S.VERIFIED, death_ok


def _poa(tools: CaseTools, cust: dict, notifier: dict, exts: list[Extraction],
         checks: list[Check]) -> tuple[S, str | None]:
    if _first(exts, "POA_SCOTLAND_PAPER"):
        checks.append(Check(name="jurisdiction", passed=True, detail="Scottish paper power."))
        return S.PAPER_MANUAL, None
    code = _first(exts, "LPA_ACCESS_CODE")
    paper = _first(exts, "LPA_PAPER")
    if code and code.lpa_access_code:
        reg = tools.opg_view_lpa(access_code=code.lpa_access_code)
    elif paper and paper.lpa_ref:
        reg = tools.opg_view_lpa(lpa_ref=paper.lpa_ref)
    else:
        checks.append(Check(name="authority_document", passed=False, detail="None supplied."))
        return S.NOT_PROVIDED, None
    if not reg:
        checks.append(Check(name="opg_register", passed=False, detail="Not found on register."))
        return S.MISMATCH, None
    checks.append(Check(name="opg_register", passed=reg["status"] == "REGISTERED",
                        detail=f"Status {reg['status']}, type {reg['type']}."))
    if reg["status"] != "REGISTERED":
        return S.MISMATCH, reg["type"]
    if reg["type"] != "PROPERTY_AND_FINANCE":
        return S.WRONG_TYPE, reg["type"]
    named = norm(full(notifier)) in {norm(a) for a in reg["attorneys"]}
    donor_ok = norm(reg["donor_name"]) == norm(full(cust))
    checks.append(Check(name="attorney_named", passed=named, detail="Attorney on the LPA."))
    checks.append(Check(name="donor_matches_customer", passed=donor_ok, detail="Donor check."))
    if not (named and donor_ok):
        return S.MISMATCH, reg["type"]
    return S.VERIFIED, reg["type"]


def verify(tools: CaseTools, case: dict, exts: list[Extraction]) -> AuthorityResult:
    people = tools.read_customer()
    cust, notifier = people["customer"], people["notifier"]
    checks: list[Check] = []
    death_ok: bool | None = None
    lpa_type = None
    if case["journey"] == "J2_POWER_OF_ATTORNEY":
        status, lpa_type = _poa(tools, cust, notifier, exts, checks)
    elif _first(exts, "DEATH_CERTIFICATE") or case["journey"] == "J1_BEREAVEMENT":
        status, death_ok = _bereavement(tools, cust, notifier, exts, checks)
    else:
        status = S.NOT_PROVIDED
        checks.append(Check(name="authority_document", passed=False, detail="None supplied."))

    failed = [c.name for c in checks if not c.passed]
    stub_text = (f"Authority status {status.value}. "
                 + (f"Failed checks: {', '.join(failed)}." if failed else "All checks passed."))
    explanation = llm.structured(
        agent="A3", system=load_instructions("A3_verifier"),
        user=f"Status: {status.value}\nChecks: {[c.model_dump() for c in checks]}",
        schema=AuthorityResult,
        stub=lambda: AuthorityResult(status=status, death_verified=death_ok, lpa_type=lpa_type,
                                     checks=checks, rationale=stub_text),
    )
    # The model explains; it cannot change the outcome.
    return AuthorityResult(status=status, death_verified=death_ok, lpa_type=lpa_type,
                           checks=checks, rationale=explanation.rationale[:800])
