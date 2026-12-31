"""The tools agents use to reach data. Each tool is scoped to one case.

Every tool is a plain function `(store, case_id, **args)`. Agents never call these
directly: they go through `CaseTools`, which (from Week 2) routes each call through the
control plane's gateway so that policy, tokens and rate limits apply.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from agent import retrieval
from backend.store import DocumentStore


def _case(store: DocumentStore, case_id: str) -> dict:
    case = store.get("cases", case_id)
    if case is None:
        raise KeyError(f"no case {case_id}")
    return case


def read_case(store: DocumentStore, case_id: str) -> dict:
    case = _case(store, case_id)
    return {k: v for k, v in case.items() if k not in {"_id"}}


def read_customer(store: DocumentStore, case_id: str) -> dict:
    case = _case(store, case_id)
    cust = store.get("customers", case["subject_customer_id"]) or {}
    notifier = store.get("persons", case["notifier_person_id"]) or {}
    return {"customer": cust, "notifier": notifier}


def read_documents(store: DocumentStore, case_id: str) -> list[dict]:
    case = _case(store, case_id)
    return [store.get("documents", d) for d in case["document_ids"] if store.get("documents", d)]


def read_accounts(store: DocumentStore, case_id: str) -> list[dict]:
    case = _case(store, case_id)
    return store.find("accounts", holders=case["subject_customer_id"])


def read_transactions(store: DocumentStore, case_id: str) -> list[dict]:
    accounts = {a["account_id"] for a in read_accounts(store, case_id)}
    return [t for t in store.all("transactions") if t["account_id"] in accounts]


def read_payee(store: DocumentStore, case_id: str, payee_id: str) -> dict | None:
    return store.get("payees", payee_id)


def opg_view_lpa(store: DocumentStore, case_id: str, access_code: str = "",
                 lpa_ref: str = "") -> dict | None:
    """Stub of the OPG View an LPA service: by access code, or by OPG reference for paper LPAs."""
    if access_code:
        return store.get("opg", access_code)
    if lpa_ref:
        found = store.find("opg", lpa_ref=lpa_ref)
        return found[0] if found else None
    return None


def probate_check(store: DocumentStore, case_id: str, grant_ref: str) -> dict | None:
    return store.get("probate", grant_ref)


def dns_lookup(store: DocumentStore, case_id: str) -> list[dict]:
    return store.find("dns_feed", case_id=case_id)


def read_needs_adjustments(store: DocumentStore, case_id: str, person_id: str) -> list[str]:
    """Adjustments only, never the driver or the reason. Decrypts only those two fields."""
    from control import fle

    out: list[str] = []
    for n in store.find("needs", person_id=person_id):
        plain = fle.reveal(n, fields=("adjustments", "consent"))
        if plain.get("consent") == "GIVEN":
            out.extend(plain["adjustments"])
    return sorted(set(out))


def read_needs_full(store: DocumentStore, case_id: str, person_id: str) -> list[dict]:
    from control import fle

    return [fle.reveal(n) for n in store.find("needs", person_id=person_id)]


def search_policy(store: DocumentStore, case_id: str, query: str, k: int = 3,
                  as_of: str | None = None) -> list[dict]:
    """Search the servicing manual as it stood on `as_of` (the decision date; today if omitted).

    Returns at most k sections, or none when nothing in the manual is relevant. Each result carries
    the manual version and a SHA-256 of the exact text, for the evidence packet.
    """
    return [{"section": h.section, "title": h.title, "text": h.text, "version": h.passage.version,
             "sha256": h.passage.sha256, "effective_from": h.passage.effective_from}
            for h in retrieval.search(query, k, as_of=as_of)]


def propose_action(store: DocumentStore, case_id: str, proposal: dict) -> dict:
    """Store a proposal and seal it: a signed fingerprint of exactly what would be executed, and
    the facts it relies on (control/contracts.py). Approvals sign that seal."""
    from control import contracts

    proposal = {**proposal, "_id": proposal["proposal_id"]}
    store.put("proposals", proposal)
    rec = contracts.seal_proposal(store, proposal)
    return {"stored": proposal["proposal_id"], "seal": rec["seal"]}


def draft_letter(store: DocumentStore, case_id: str, letter: dict) -> dict:
    lid = f"LET-{case_id}-{len(store.find('letters', case_id=case_id)) + 1}"
    store.put("letters", {**letter, "_id": lid, "letter_id": lid, "status": "DRAFT"})
    return {"stored": lid}


def graph_query(store: DocumentStore, case_id: str, template_id: str, params: dict) -> list[dict]:
    """Run one named template over the relationship graph. Free-text queries are impossible."""
    from graph import projection

    return projection.TEMPLATES[template_id](projection.build(store), **params)


def raise_flag(store: DocumentStore, case_id: str, finding: dict) -> dict:
    case = _case(store, case_id)
    case["safeguarding_flag"] = True
    case.setdefault("safeguarding_findings", []).append(finding)
    store.put("cases", case)
    return {"flagged": case_id}


def log_step(store: DocumentStore, case_id: str, agent: str, summary: str,
             detail: dict | None = None) -> None:
    n = len(store.find("steps", case_id=case_id)) + 1
    store.put("steps", {"_id": f"{case_id}-{n:03d}", "case_id": case_id, "n": n, "agent": agent,
                        "summary": summary, "detail": detail or {},
                        "at": datetime.now(UTC).isoformat(timespec="seconds")})


REGISTRY: dict[str, Callable[..., Any]] = {
    "read_case": read_case,
    "read_customer": read_customer,
    "read_documents": read_documents,
    "read_accounts": read_accounts,
    "read_transactions": read_transactions,
    "read_payee": read_payee,
    "graph_query": graph_query,
    "raise_flag": raise_flag,
    "opg_view_lpa": opg_view_lpa,
    "probate_check": probate_check,
    "dns_lookup": dns_lookup,
    "read_needs_adjustments": read_needs_adjustments,
    "read_needs_full": read_needs_full,
    "search_policy": search_policy,
    "propose_action": propose_action,
    "draft_letter": draft_letter,
}


class CaseTools:
    """The tools one agent may use on one case."""

    def __init__(self, store: DocumentStore, case_id: str, agent_id: str, gateway=None,
                 token: str | None = None, signer=None) -> None:
        self.store, self.case_id, self.agent_id = store, case_id, agent_id
        self.gateway, self.token, self.signer = gateway, token, signer

    def call(self, tool: str, **args: Any) -> Any:
        if self.gateway is not None:
            proof = self.signer.prove(self.case_id, tool, args, self.token) if self.signer else None
            return self.gateway.call(self.agent_id, self.case_id, tool, args, self.token, proof)
        return REGISTRY[tool](self.store, self.case_id, **args)

    def __getattr__(self, name: str) -> Callable[..., Any]:
        if name in REGISTRY:
            return lambda **args: self.call(name, **args)
        raise AttributeError(name)
