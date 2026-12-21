"""The policy decision point: Cedar evaluates every tool call and every approved action.

Locally this uses cedarpy with the policies in context/cedar/. In Week 3 the same
policies are loaded into AgentCore Policy and enforced at the AgentCore Gateway.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import cedarpy

CEDAR_DIR = Path(__file__).resolve().parents[1] / "context" / "cedar"
NS = "Prostasia"
AGENTS = ("A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8")


@dataclass(frozen=True)
class PolicyDecision:
    allowed: bool
    reasons: tuple[str, ...]
    errors: tuple[str, ...]


@lru_cache(maxsize=1)
def policies() -> str:
    return (CEDAR_DIR / "prostasia.cedar").read_text(encoding="utf-8")


@lru_cache(maxsize=1)
def action_groups() -> dict[str, list[str]]:
    return json.loads((CEDAR_DIR / "actions.json").read_text(encoding="utf-8"))


def _uid(kind: str, ident: str) -> dict:
    return {"type": f"{NS}::{kind}", "id": ident}


def _action_entities() -> list[dict]:
    groups = action_groups()
    out = [{"uid": _uid("Action", "customer_impacting"), "attrs": {}, "parents": []}]
    for name in groups["customer_impacting"]:
        out.append({"uid": _uid("Action", name), "attrs": {},
                    "parents": [_uid("Action", "customer_impacting")]})
    for name in groups["agent_tools"] + groups["internal_t2"] + ["approve_proposal"]:
        out.append({"uid": _uid("Action", name), "attrs": {}, "parents": []})
    return out


def _case_entity(case: dict, canary: bool) -> dict:
    decision = case.get("agent_decision") or {}
    return {
        "uid": _uid("Case", case["case_id"]),
        "attrs": {
            "case_id": case["case_id"],
            "assigned_agents": [{"__entity": _uid("Agent", a)} for a in AGENTS],
            "is_canary": canary,
            "authority_status": decision.get("authority_status", "UNKNOWN"),
            "safeguarding_flag": bool(case.get("safeguarding_flag", False)),
        },
        "parents": [],
    }


def authorize_agent(agent_id: str, action: str, case: dict, context: dict, *,
                    canary: bool = False) -> PolicyDecision:
    entities = [
        {"uid": _uid("Group", "agents"), "attrs": {}, "parents": []},
        {"uid": _uid("Agent", agent_id), "attrs": {"agent_id": agent_id},
         "parents": [_uid("Group", "agents")]},
        _case_entity(case, canary),
        *_action_entities(),
    ]
    return _decide(f'{NS}::Agent::"{agent_id}"', action, case["case_id"], context, entities)


def authorize_colleague(colleague: dict, action: str, case: dict, context: dict) -> PolicyDecision:
    entities = [
        {"uid": _uid("Colleague", colleague["colleague_id"]),
         "attrs": {"colleague_id": colleague["colleague_id"], "role": colleague["role"]},
         "parents": []},
        _case_entity(case, False),
        *_action_entities(),
    ]
    return _decide(f'{NS}::Colleague::"{colleague["colleague_id"]}"', action, case["case_id"],
                   context, entities)


def _decide(principal: str, action: str, case_id: str, context: dict,
            entities: list[dict]) -> PolicyDecision:
    request = {"principal": principal, "action": f'{NS}::Action::"{action}"',
               "resource": f'{NS}::Case::"{case_id}"', "context": context}
    result = cedarpy.is_authorized(request, policies(), entities)
    return PolicyDecision(
        allowed=result.decision == cedarpy.Decision.Allow,
        reasons=tuple(result.diagnostics.reasons),
        errors=tuple(result.diagnostics.errors),
    )


def policy_ids() -> dict[str, str]:
    """Map cedarpy's positional ids (policy0, policy1...) to our @id annotations."""
    ids = {}
    n = 0
    for line in policies().splitlines():
        line = line.strip()
        if line.startswith('@id("'):
            ids[f"policy{n}"] = line[5:-2]
            n += 1
    return ids
