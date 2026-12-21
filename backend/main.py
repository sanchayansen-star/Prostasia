"""The Prostasia backend: an API and a workbench for bereavement and PoA specialists."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from agent.instructions import all_instructions
from backend.store import get_store

app = FastAPI(title="Prostasia")
templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))


def store():
    return get_store()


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
    }


@app.get("/api/instructions", operation_id="get_instructions")
def instructions() -> dict[str, str]:
    """The agents' instructions, read only."""
    return all_instructions()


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
    return templates.TemplateResponse(request, "case.html", {**data, "documents": docs})


@app.get("/instructions", response_class=HTMLResponse)
def instructions_page(request: Request):
    return templates.TemplateResponse(request, "instructions.html",
                                      {"instructions": all_instructions()})
