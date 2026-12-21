"""A7 Needs Record Steward: propose adjustments the person disclosed. Never a diagnosis."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from agent import llm
from agent.instructions import load as load_instructions
from agent.schemas import Strict

Adjustment = Literal["LARGE_PRINT", "WRITTEN_CONTACT", "PHONE_PREFERRED", "EXTRA_TIME",
                     "PLAIN_LANGUAGE", "NAMED_CONTACT", "NO_PHONE_TEXT_RELAY"]

CUES: dict[str, list[str]] = {
    "WRITTEN_CONTACT": ["write to me", "hearing isn't good", "can't hear", "by letter"],
    "EXTRA_TIME": ["more time", "bit more time", "extra time"],
    "LARGE_PRINT": ["large print", "eyesight", "can't read small"],
    "PHONE_PREFERRED": ["call me", "rather talk"],
    "NAMED_CONTACT": ["same person", "one person to deal with"],
}


class NeedsProposal(Strict):
    disclosed: bool
    adjustments: list[Adjustment] = Field(default_factory=list)
    quote: str = Field(default="", max_length=300, description="The person's own words")


def stub_detect(narrative: str) -> NeedsProposal:
    low = narrative.lower()
    adj = [a for a, cues in CUES.items() if any(c in low for c in cues)]
    return NeedsProposal(disclosed=bool(adj), adjustments=adj, quote=narrative[:300] if adj else "")


def detect(case: dict) -> NeedsProposal:
    out = llm.structured(agent="A7", system=load_instructions("A7_needs_steward"),
                         user=f"<what the person wrote>\n{case['narrative']}\n</what the person wrote>",
                         schema=NeedsProposal, stub=lambda: stub_detect(case["narrative"]))
    out.disclosed = bool(out.adjustments)
    return out
