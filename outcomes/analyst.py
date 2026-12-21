"""A8 Outcomes Analyst: drafts commentary for the Consumer Duty committee from the parity table.

Read-only on the pseudonymised mart. The numbers come from code; the model writes the words,
and the FCA asked for exactly that commentary (committee reports "lacked commentary").
"""

from __future__ import annotations

from pydantic import Field

from agent import llm
from agent.schemas import Strict
from outcomes.mart import Parity

SYSTEM = """You are A8, the outcomes analyst. Write commentary for the Consumer Duty committee
on outcomes for customers in vulnerable circumstances compared with everyone else.

Rules: use only the numbers given. Say which gaps are material (alert) and which are not.
For each alert, propose one hypothesis to investigate and one measure to watch. Never name or
describe any individual. Plain, neutral language. Cite PRIN 2A.9.10R once."""


class Commentary(Strict):
    headline: str = Field(max_length=200)
    material_gaps: list[str]
    hypotheses: list[str]
    watch_next: list[str]


def draft(results: list[Parity]) -> Commentary:
    alerts = [r for r in results if r.alert]
    stub = Commentary(
        headline=(f"{len(alerts)} outcome gap(s) for customers with a recorded need exceed the 1.20 alert "
                  "ratio (PRIN 2A.9.10R)." if alerts else "No material outcome gaps this period."),
        material_gaps=[f"{r.description} ({r.cohort}): ratio {r.ratio} (95% CI {r.ci_low} to {r.ci_high})"
                       for r in alerts],
        hypotheses=[f"{r.description}: check whether adjustments recorded in the needs register are "
                    "being read before contact" for r in alerts[:3]],
        watch_next=[f"{r.description} for the {r.cohort} cohort, monthly" for r in alerts[:3]],
    )
    rows = "\n".join(f"{r.cohort} | {r.description} | vulnerable {r.vulnerable} | others {r.others} | "
                     f"ratio {r.ratio} [{r.ci_low}, {r.ci_high}] | alert {r.alert}" for r in results)
    return llm.structured(agent="A8", system=SYSTEM, user=rows, schema=Commentary, stub=lambda: stub)
