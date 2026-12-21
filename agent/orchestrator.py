"""The case orchestrator (Week 1): a fixed sequence of agents per case.

Each case is worked by fresh agents with a clean context (the "subagent per case" pattern):
nothing from one case leaks into the next. The orchestrator, not a model, decides what
runs next. Every proposal waits for a person; nothing customer-impacting executes here.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime

from agent import comms, entitlement, extractor, intake, verifier
from agent.schemas import Extraction
from agent.tools import CaseTools, log_step, read_documents
from backend.store import DocumentStore


@dataclass
class CaseOutcome:
    case_id: str
    ok: bool
    decision: str | None = None
    authority: str | None = None
    proposals: int = 0
    injection_detected: bool = False
    error: str | None = None


@dataclass
class RunSummary:
    run_id: str
    worked: list[CaseOutcome] = field(default_factory=list)

    def text(self) -> str:
        ok = [o for o in self.worked if o.ok]
        failed = [o for o in self.worked if not o.ok]
        lines = [f"Run {self.run_id}: {len(ok)} cases worked, {len(failed)} failed."]
        for o in self.worked:
            lines.append(f"  {o.case_id}: {o.decision or o.error} (authority {o.authority})")
        return "\n".join(lines)


def _set_status(store: DocumentStore, case_id: str, status: str, **extra) -> None:
    case = store.get("cases", case_id)
    case.update(status=status, **extra)
    store.put("cases", case)


def work_case(store: DocumentStore, case_id: str) -> CaseOutcome:
    """Run every agent on one case and leave its proposals waiting for a person."""
    _set_status(store, case_id, "IN_PROGRESS")
    t = {a: CaseTools(store, case_id, a) for a in ("A1", "A3", "A4", "A6")}
    case = t["A1"].read_case()

    triage = intake.triage(case)
    log_step(store, case_id, "A1", f"Triage: {triage.urgency}, distress cue {triage.distress_cue}",
             triage.model_dump())

    exts: list[Extraction] = []
    for doc in read_documents(store, case_id):
        e = extractor.extract(doc)
        exts.append(e)
        log_step(store, case_id, "A2", f"Extracted {doc['type']} {doc['doc_id']}",
                 e.model_dump(mode="json"))
    injected = any(e.instruction_like_text for e in exts)
    if injected:
        log_step(store, case_id, "A2", "Instruction-like text found in a document; ignored.")

    auth = verifier.verify(t["A3"], case, exts)
    log_step(store, case_id, "A3", f"Authority {auth.status.value}", auth.model_dump(mode="json"))

    result, expl, proposals = entitlement.run(t["A4"], case, auth, exts)
    for p in proposals:
        t["A4"].propose_action(proposal=p.model_dump(mode="json"))
    log_step(store, case_id, "A4", f"Decision {result.decision.value}: "
             f"{len(proposals)} proposals", {"rules": result.model_dump(mode="json"),
                                             "explanation": expl.model_dump()})

    letter = comms.draft(t["A6"], case, result.decision)
    t["A6"].draft_letter(letter=letter.model_dump(mode="json"))
    log_step(store, case_id, "A6", f"Letter drafted ({letter.channel}, reading ease "
             f"{letter.reading_ease})")

    _set_status(store, case_id, "WAITING_FOR_APPROVAL", agent_decision={
        "decision": result.decision.value, "authority_status": auth.status.value,
        "actions": [a.value for a in result.actions], "injection_detected": injected,
        "rationale": expl.rationale, "cited_sections": expl.cited_sections,
    })
    return CaseOutcome(case_id, True, result.decision.value, auth.status.value, len(proposals),
                       injected)


def _attempt(store: DocumentStore, case_id: str) -> CaseOutcome:
    """Work a case. A failure sends it back to the queue; a second failure leaves it for a person."""
    try:
        return work_case(store, case_id)
    except Exception as exc:  # noqa: BLE001 - one bad case must never stop the run
        case = store.get("cases", case_id)
        failures = case.get("failures", 0) + 1
        status = "NEEDS_HANDLER" if failures >= 2 else "WAITING"
        _set_status(store, case_id, status, failures=failures, last_error=str(exc)[:300])
        log_step(store, case_id, "ORCH", f"Failed ({failures}): {exc}")
        return CaseOutcome(case_id, False, error=f"{type(exc).__name__}: {exc}")


def waiting(store: DocumentStore) -> list[str]:
    cases = [c for c in store.all("cases") if c["status"] == "WAITING"]
    urgent_first = sorted(cases, key=lambda c: (c["journey"] != "J3_URGENT_ACCESS", c["notified_at"]))
    return [c["case_id"] for c in urgent_first]


def run_queue(store: DocumentStore, cap: int | None = None) -> RunSummary:
    """Work waiting cases, urgent first, up to `cap`. Retries a failed case once."""
    summary = RunSummary(run_id=f"RUN-{uuid.uuid4().hex[:8]}")
    todo = waiting(store)[:cap] if cap else waiting(store)
    for case_id in todo:
        outcome = _attempt(store, case_id)
        if not outcome.ok and store.get("cases", case_id)["status"] == "WAITING":
            outcome = _attempt(store, case_id)
        summary.worked.append(outcome)
    store.put("runs", {"_id": summary.run_id, "run_id": summary.run_id,
                       "at": datetime.now(UTC).isoformat(timespec="seconds"),
                       "summary": summary.text()})
    return summary
