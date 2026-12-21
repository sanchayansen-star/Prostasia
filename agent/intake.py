"""A1 Intake & Triage."""

from __future__ import annotations

from agent import llm
from agent.instructions import load as load_instructions
from agent.schemas import IntakeResult

DISTRESS = ("finding this very hard", "sorry", "don't know what to do", "struggling", "upset",
            "can't cope")


def stub_intake(case: dict) -> IntakeResult:
    text = case["narrative"].lower()
    urgent = any(r["type"] == "ESSENTIAL_PAYMENT" for r in case.get("requests", [])) or \
        "can no longer" in text or "due on" in text
    return IntakeResult(
        journey=case["journey"], urgency="URGENT" if urgent else "ROUTINE",
        distress_cue=any(k in text for k in DISTRESS),
        summary=f"{case['journey'].split('_', 1)[1].replace('_', ' ').title()} case via "
                f"{case['channel'].lower()}.",
    )


def triage(case: dict) -> IntakeResult:
    user = (f"Channel: {case['channel']}\nRequests: {case.get('requests', [])}\n"
            f"<notification>\n{case['narrative']}\n</notification>")
    return llm.structured(agent="A1", system=load_instructions("A1_intake"), user=user,
                          schema=IntakeResult, stub=lambda: stub_intake(case))
