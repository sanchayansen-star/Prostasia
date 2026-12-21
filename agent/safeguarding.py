"""A5 Safeguarding Sentinel: fixed graph templates, then a neutral summary. Flags only."""

from __future__ import annotations

from pydantic import Field

from agent import llm
from agent.instructions import load as load_instructions
from agent.schemas import Strict
from agent.tools import CaseTools


class SafeguardingResult(Strict):
    flag: bool
    findings: list[dict] = Field(default_factory=list)
    summary: str = Field(max_length=800)


def check(tools: CaseTools, case: dict) -> SafeguardingResult:
    if case["journey"] != "J2_POWER_OF_ATTORNEY":
        return SafeguardingResult(flag=False, summary="Not a power of attorney case.")
    findings = tools.graph_query(template_id="S-02", params={"donor": case["subject_customer_id"]})
    findings += [f for f in tools.graph_query(template_id="S-01", params={})
                 if f["attorney"] == case["notifier_person_id"]]
    flag = bool(findings)
    stub = SafeguardingResult(
        flag=flag, findings=findings,
        summary=("A pattern matched a safeguarding template and needs review by the safeguarding "
                 "team. This is a hypothesis, not a finding (BP-5.1).") if flag
        else "No safeguarding template matched.",
    )
    if not flag:
        return stub
    out = llm.structured(agent="A5", system=load_instructions("A5_safeguarding"),
                         user=f"Template matches: {findings}", schema=SafeguardingResult,
                         stub=lambda: stub)
    out.flag, out.findings = flag, findings  # the templates decide; the model only words it
    return out
