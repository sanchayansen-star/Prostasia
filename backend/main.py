"""The Prostasia backend: an API and a workbench for bereavement and PoA specialists."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from agent.instructions import all_instructions
from agent.schemas import Proposal
from backend.store import get_store
from control import evidence, killswitch, ledger
from control.gateway import Gateway, PolicyDenied
from control.guardian import Guardian
from kavach import attest
from kavach.trust import Trust

# Synthetic colleagues. Sign-in is out of scope for the course; the workbench asks who you are.
COLLEAGUES = {
    "COL-01": {"colleague_id": "COL-01", "name": "Specialist One", "role": "specialist"},
    "COL-02": {"colleague_id": "COL-02", "name": "Specialist Two", "role": "specialist"},
    "COL-10": {"colleague_id": "COL-10", "name": "Team Leader", "role": "team_leader"},
}

app = FastAPI(title="Prostasia")
templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))


def store():
    return get_store()


def gateway() -> Gateway:
    return Gateway(store(), guardian=Guardian(store()))


def _case_or_404(case_id: str) -> dict:
    case = store().get("cases", case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="case not found")
    return case


# ---------------------------------------------------------------- API

@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@app.get("/api/cases", operation_id="list_cases")
def list_cases() -> list[dict]:
    """List cases with their status and the agents' decision."""
    return [{k: c.get(k) for k in ("case_id", "journey", "channel", "status", "notified_at",
                                    "agent_decision")} for c in store().all("cases")]


@app.get("/api/cases/{case_id}", operation_id="get_case")
def get_case(case_id: str) -> dict:
    """Get one case with its steps, proposals and letters."""
    case = _case_or_404(case_id)
    s = store()
    return {
        "case": case,
        "steps": sorted(s.find("steps", case_id=case_id), key=lambda x: x["n"]),
        "proposals": s.find("proposals", case_id=case_id),
        "letters": s.find("letters", case_id=case_id),
        "kavach": kavach_notes(case_id),
    }


def kavach_notes(case_id: str) -> list[dict]:
    """Kavach verdicts and flags on one case, for the checker."""
    s = store()
    out = [{"at": e["at"], "verdict": e["verdict"], "agent_id": e["agent_id"], "tool": e["tool"],
            "reason": "; ".join(f["reason"] for f in e["findings"])}
           for e in s.find("events", type="KAVACH", case_id=case_id)]
    for e in ledger.entries(s):
        p = e["payload"]
        if e["kind"] == "gateway" and p.get("case_id") == case_id:
            out += [{"at": e["at"], "verdict": "flag", "agent_id": p["agent_id"], "tool": p["tool"],
                     "reason": f["reason"]} for f in p.get("kavach_flags", [])]
    return sorted(out, key=lambda x: x["at"])


@app.get("/api/instructions", operation_id="get_instructions")
def instructions() -> dict[str, str]:
    """The agents' instructions, read only."""
    return all_instructions()


class Approval(BaseModel):
    colleague_id: str
    second_colleague_id: str = ""


def _finish_if_done(case_id: str) -> None:
    s = store()
    if all(p["status"] != "PROPOSED" for p in s.find("proposals", case_id=case_id)):
        case = s.get("cases", case_id)
        case["status"] = "DONE"
        s.put("cases", case)


@app.post("/api/proposals/{proposal_id}/approve", operation_id="approve_proposal")
def approve(proposal_id: str, body: Approval) -> dict:
    """Approve and execute one customer-impacting proposal (maker-checker, checked by Cedar)."""
    s = store()
    raw = s.get("proposals", proposal_id)
    if raw is None or raw["status"] != "PROPOSED":
        raise HTTPException(status_code=409, detail="proposal is not waiting for approval")
    if body.colleague_id not in COLLEAGUES:
        raise HTTPException(status_code=403, detail="unknown colleague")
    proposal = Proposal.model_validate({k: v for k, v in raw.items() if k != "_id"})
    second = COLLEAGUES.get(body.second_colleague_id)
    try:
        change = gateway().execute_approved(proposal, COLLEAGUES[body.colleague_id], second)
    except PolicyDenied as denied:
        raise HTTPException(status_code=403, detail=denied.detail) from denied
    raw.update(status="EXECUTED", approved_by=body.colleague_id,
               second_approver=body.second_colleague_id or None)
    s.put("proposals", raw)
    _finish_if_done(proposal.case_id)
    return {"executed": proposal_id, "change": change}


@app.post("/api/proposals/{proposal_id}/reject", operation_id="reject_proposal")
def reject(proposal_id: str, body: Approval) -> dict:
    """Reject one proposal with the colleague's id recorded."""
    s = store()
    raw = s.get("proposals", proposal_id)
    if raw is None or raw["status"] != "PROPOSED":
        raise HTTPException(status_code=409, detail="proposal is not waiting for approval")
    raw.update(status="REJECTED", rejected_by=body.colleague_id)
    s.put("proposals", raw)
    ledger.append(s, "proposal_rejected", {"proposal_id": proposal_id, "by": body.colleague_id})
    _finish_if_done(raw["case_id"])
    return {"rejected": proposal_id}


@app.get("/api/control", operation_id="control_state")
def control_state() -> dict:
    """Kill-switch state, guardian alerts, Kavach trust and verdicts, and ledger integrity."""
    s = store()
    ok, msg = ledger.verify(s)
    signed = attest.verify(s)
    kavach_events = sorted(s.find("events", type="KAVACH"), key=lambda e: e["at"], reverse=True)[:25]
    return {"kill": killswitch.state(s), "guardian": s.find("events", type="GUARDIAN"),
            "ledger_ok": ok, "ledger_message": msg, "ledger_entries": len(ledger.entries(s)),
            "kavach": {"trust": Trust(s).table(), "events": kavach_events, "signed": signed,
                       "gateway_key": attest.signer().kid}}


class KillRequest(BaseModel):
    level: int
    by: str
    reason: str


@app.post("/api/control/kill", operation_id="set_kill_level")
def set_kill(body: KillRequest) -> dict:
    """Set the kill-switch level (0 to 4)."""
    return killswitch.set_level(store(), body.level, by=body.by, reason=body.reason)


# ---------------------------------------------------------------- workbench

@app.get("/", response_class=HTMLResponse)
def queue_page(request: Request):
    cases = sorted(store().all("cases"), key=lambda c: c["notified_at"])
    counts: dict[str, int] = {}
    for c in cases:
        counts[c["status"]] = counts.get(c["status"], 0) + 1
    return templates.TemplateResponse(request, "queue.html", {"cases": cases, "counts": counts})


@app.get("/cases/{case_id}", response_class=HTMLResponse)
def case_page(request: Request, case_id: str):
    data = get_case(case_id)
    s = store()
    docs = [s.get("documents", d) for d in data["case"]["document_ids"]]
    return templates.TemplateResponse(request, "case.html", {
        **data, "documents": docs, "colleagues": COLLEAGUES,
        "error": request.query_params.get("error")})


@app.get("/instructions", response_class=HTMLResponse)
def instructions_page(request: Request):
    return templates.TemplateResponse(request, "instructions.html",
                                      {"instructions": all_instructions()})


@app.post("/cases/{case_id}/proposals/{proposal_id}/decide")
def decide_form(case_id: str, proposal_id: str, decision: str = Form(...), colleague_id: str = Form(...),
                second_colleague_id: str = Form("")):
    body = Approval(colleague_id=colleague_id, second_colleague_id=second_colleague_id)
    msg = ""
    try:
        (approve if decision == "approve" else reject)(proposal_id, body)
    except HTTPException as e:
        msg = f"?error={e.detail}"
    return RedirectResponse(f"/cases/{case_id}{msg}", status_code=303)


@app.get("/control", response_class=HTMLResponse)
def control_page(request: Request):
    return templates.TemplateResponse(request, "control.html", {"c": control_state()})


@app.post("/control/kill")
def control_kill(level: int = Form(...), by: str = Form(...), reason: str = Form(...)):
    killswitch.set_level(store(), level, by=by, reason=reason)
    return RedirectResponse("/control", status_code=303)


@app.get("/api/evidence/{proposal_id}", operation_id="who_authorised")
def who_authorised(proposal_id: str) -> dict:
    """Who proposed, approved and evidenced one action, from the hash-chained ledger."""
    return {"trail": evidence.who_authorised(store(), proposal_id),
            "replay": evidence.replay(store(), proposal_id)}


@app.get("/api/outcomes", operation_id="outcomes_parity")
def outcomes_api() -> list[dict]:
    """Outcome parity for customers with a recorded need against everyone else."""
    from outcomes import mart

    return [r.__dict__ for r in mart.parity(by_driver=True)]


@app.get("/evidence/{proposal_id}", response_class=HTMLResponse)
def evidence_page(request: Request, proposal_id: str):
    return templates.TemplateResponse(request, "evidence.html", who_authorised(proposal_id))


@app.get("/outcomes", response_class=HTMLResponse)
def outcomes_page(request: Request):
    from outcomes import analyst, mart

    results = mart.parity(by_driver=True)
    return templates.TemplateResponse(request, "outcomes.html", {
        "rows": results, "commentary": analyst.draft(results)})
