"""The case orchestrator (Week 2): runs the LangGraph workflow through the control plane.

Every agent call goes through the gateway with a short-lived, case-scoped token. Every
proposal waits for a person unless it is an internal, reversible (T2) action. A failed case
goes back to the queue once; a second failure leaves it for a person. A run can be capped,
and cases can be worked in parallel.
"""

from __future__ import annotations

import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime

from agent import flow
from agent.tools import log_step
from backend.store import DocumentStore
from control.gateway import Gateway
from control.guardian import Guardian
from kavach import attest


@dataclass
class CaseOutcome:
    case_id: str
    ok: bool
    decision: str | None = None
    authority: str | None = None
    proposals: int = 0
    injection_detected: bool = False
    safeguarding_flag: bool = False
    error: str | None = None


@dataclass
class RunSummary:
    run_id: str
    worked: list[CaseOutcome] = field(default_factory=list)

    def text(self) -> str:
        ok = [o for o in self.worked if o.ok]
        lines = [f"Run {self.run_id}: {len(ok)} cases worked, {len(self.worked) - len(ok)} failed or halted."]
        for o in self.worked:
            lines.append(f"  {o.case_id}: {o.decision or o.error} (authority {o.authority})")
        return "\n".join(lines)


def control_plane(store: DocumentStore) -> Gateway:
    return Gateway(store, guardian=Guardian(store))


def _set_status(store: DocumentStore, case_id: str, status: str, **extra) -> None:
    case = store.get("cases", case_id)
    case.update(status=status, **extra)
    store.put("cases", case)


def work_case(store: DocumentStore, case_id: str, gateway: Gateway | None = None,
              checkpointer=None, attempt: int = 1) -> CaseOutcome:
    """Run the workflow on one case and leave its proposals waiting for a person."""
    gateway = gateway or control_plane(store)
    _set_status(store, case_id, "IN_PROGRESS")
    app = flow.build(gateway, checkpointer)
    config = {"configurable": {"thread_id": f"{case_id}#{attempt}"}}
    state = app.invoke({"case_id": case_id, "steps": 0}, config=config)
    if state.get("halted"):
        _set_status(store, case_id, "NEEDS_HANDLER", halted=state["halted"])
        return CaseOutcome(case_id, False, error=f"halted: {state['halted']}")
    sg = state.get("safeguarding", {}).get("flag", False)
    _set_status(store, case_id, "WAITING_FOR_APPROVAL", safeguarding_flag=sg, agent_decision={
        "decision": state["decision"], "authority_status": state["authority"]["status"],
        "actions": state["actions"], "injection_detected": state.get("injected", False),
        "rationale": state["rationale"], "cited_sections": state["cited"],
        "needs_disclosed": state.get("needs", {}).get("adjustments", []),
    })
    return CaseOutcome(case_id, True, state["decision"], state["authority"]["status"],
                       len(state["proposal_ids"]), state.get("injected", False), sg)


def _attempt(store: DocumentStore, case_id: str, gateway: Gateway, checkpointer) -> CaseOutcome:
    case = store.get("cases", case_id)
    attempt = case.get("failures", 0) + 1
    try:
        return work_case(store, case_id, gateway, checkpointer, attempt)
    except Exception as exc:  # noqa: BLE001 - one bad case must never stop the run
        failures = attempt
        status = "NEEDS_HANDLER" if failures >= 2 else "WAITING"
        _set_status(store, case_id, status, failures=failures, last_error=str(exc)[:300])
        log_step(store, case_id, "ORCH", f"Failed ({failures}): {type(exc).__name__}: {exc}")
        return CaseOutcome(case_id, False, error=f"{type(exc).__name__}: {exc}")


def waiting(store: DocumentStore) -> list[str]:
    cases = [c for c in store.all("cases") if c["status"] == "WAITING"]
    urgent_first = sorted(cases, key=lambda c: (c["journey"] != "J3_URGENT_ACCESS", c["notified_at"]))
    return [c["case_id"] for c in urgent_first]


def _work_with_retry(store: DocumentStore, case_id: str, gateway: Gateway, checkpointer) -> CaseOutcome:
    outcome = _attempt(store, case_id, gateway, checkpointer)
    if not outcome.ok and store.get("cases", case_id)["status"] == "WAITING":
        outcome = _attempt(store, case_id, gateway, checkpointer)
    return outcome


def run_queue(store: DocumentStore, cap: int | None = None, workers: int = 1,
              gateway: Gateway | None = None, checkpointer=None) -> RunSummary:
    """Work waiting cases, urgent first, up to `cap`, with up to `workers` in parallel."""
    gateway = gateway or control_plane(store)
    summary = RunSummary(run_id=f"RUN-{uuid.uuid4().hex[:8]}")
    todo = waiting(store)[:cap] if cap else waiting(store)
    if workers > 1:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            summary.worked = list(pool.map(lambda c: _work_with_retry(store, c, gateway, checkpointer), todo))
    else:
        summary.worked = [_work_with_retry(store, c, gateway, checkpointer) for c in todo]
    attest.checkpoint(store)  # sign the ledger head at the end of every run
    store.put("runs", {"_id": summary.run_id, "run_id": summary.run_id,
                       "at": datetime.now(UTC).isoformat(timespec="seconds"), "summary": summary.text()})
    return summary
