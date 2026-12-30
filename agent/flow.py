"""The case workflow as a LangGraph state machine (Week 2).

The graph, not a model, decides what runs next. Each node:
  - checks the kill switch and whether its agent is quarantined,
  - mints a short-lived capability token for its agent and this case only,
  - signs every call with its agent's own key (Kavach), so the token alone is useless,
  - reaches data only through the gateway.
State is checkpointed to SQLite after every node, so a crashed run resumes where it stopped.
"""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import Any, TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph

from agent import comms, entitlement, extractor, intake, needs, quarantine, safeguarding, verifier
from agent.schemas import AuthorityResult, Decision, Extraction
from agent.tools import CaseTools, log_step, read_documents
from control import evidence, killswitch, tokens
from control.gateway import Gateway, PolicyDenied

ENVELOPES: dict[str, list[str]] = {
    "A1": ["read_case", "propose_action"],
    "A3": ["read_case", "read_customer", "opg_view_lpa", "probate_check", "dns_lookup",
           "search_policy", "propose_action"],
    "A4": ["read_case", "read_customer", "read_accounts", "read_payee", "search_policy", "propose_action"],
    "A5": ["read_case", "graph_query", "raise_flag", "propose_action"],
    "A6": ["read_case", "read_customer", "read_needs_adjustments", "search_policy", "draft_letter",
           "propose_action"],
    "A7": ["read_case", "propose_action"],
}
MAX_STEPS = 12
CHECKPOINTS = Path(os.getenv("PROSTASIA_CHECKPOINTS", ".prostasia/checkpoints.db"))


class CaseState(TypedDict, total=False):
    case_id: str
    steps: int
    halted: str
    intake: dict
    extractions: list[dict]
    injected: bool
    authority: dict
    safeguarding: dict
    needs: dict
    decision: str
    actions: list[str]
    rationale: str
    cited: list[str]
    proposal_ids: list[str]


class Agents:
    """Per-node helpers bound to one gateway."""

    def __init__(self, gateway: Gateway) -> None:
        self.gw = gateway
        self.store = gateway.store

    def tools(self, agent_id: str, case_id: str) -> CaseTools:
        token = tokens.mint(agent_id, case_id, ENVELOPES[agent_id])
        return CaseTools(self.store, case_id, agent_id, gateway=self.gw, token=token,
                         signer=self.gw.kavach.signer(agent_id))

    def guard(self, state: CaseState, agent_id: str) -> str | None:
        if killswitch.level(self.store) >= 4:
            return "kill switch L4: manual process"
        if killswitch.is_quarantined(self.store, agent_id):
            return f"{agent_id} quarantined: routed to a person"
        if state.get("steps", 0) >= MAX_STEPS:
            return "step budget exhausted"
        return None


class Nodes(Agents):
    """One method per node. Each returns the state update, or {"halted": reason}."""

    def _halt(self, state: CaseState, agent_id: str) -> dict | None:
        reason = self.guard(state, agent_id)
        if reason:
            log_step(self.store, state["case_id"], "ORCH", f"Halted: {reason}")
            return {"halted": reason}
        return None

    @staticmethod
    def _next(state: CaseState, **update) -> dict:
        return {**update, "steps": state.get("steps", 0) + 1}

    def intake(self, state: CaseState) -> dict:
        if (h := self._halt(state, "A1")) is not None:
            return h
        result = intake.triage(self.tools("A1", state["case_id"]).read_case())
        log_step(self.store, state["case_id"], "A1", f"Triage: {result.urgency}", result.model_dump())
        return self._next(state, intake=result.model_dump())

    def extract(self, state: CaseState) -> dict:
        exts, injected = [], False
        for doc in read_documents(self.store, state["case_id"]):  # orchestrator reads; A2 has no tools
            cleaned, q = quarantine.clean_document(doc)
            e = extractor.extract(cleaned)
            e.instruction_like_text = e.instruction_like_text or q.flagged
            injected = injected or e.instruction_like_text
            exts.append(e.model_dump(mode="json"))
            log_step(self.store, state["case_id"], "A2", f"Extracted {doc['type']}"
                     + (" (instruction-like text quarantined)" if q.flagged else ""))
        return self._next(state, extractions=exts, injected=injected)

    def verify(self, state: CaseState) -> dict:
        if (h := self._halt(state, "A3")) is not None:
            return h
        t = self.tools("A3", state["case_id"])
        exts = [Extraction.model_validate(e) for e in state["extractions"]]
        auth = verifier.verify(t, t.read_case(), exts)
        log_step(self.store, state["case_id"], "A3", f"Authority {auth.status.value}",
                 auth.model_dump(mode="json"))
        return self._next(state, authority=auth.model_dump(mode="json"))

    def safeguard(self, state: CaseState) -> dict:
        if (h := self._halt(state, "A5")) is not None:
            return h
        t = self.tools("A5", state["case_id"])
        result = safeguarding.check(t, t.read_case())
        if result.flag:
            t.raise_flag(finding={"findings": result.findings})
        log_step(self.store, state["case_id"], "A5", f"Safeguarding flag {result.flag}", result.model_dump())
        return self._next(state, safeguarding=result.model_dump())

    def needs(self, state: CaseState) -> dict:
        if (h := self._halt(state, "A7")) is not None:
            return h
        result = needs.detect(self.tools("A7", state["case_id"]).read_case())
        log_step(self.store, state["case_id"], "A7", f"Needs disclosed: {result.adjustments}")
        return self._next(state, needs=result.model_dump())

    def _store_proposal(self, t: CaseTools, p, case: dict, need: dict) -> str:
        if p.action.value == "PROPOSE_NEEDS_RECORD":
            p.params = {"person_id": case["notifier_person_id"], "adjustments": need["adjustments"],
                        "consent_required": True}
        t.propose_action(proposal=p.model_dump(mode="json"))
        if self.gw.guardian is not None:
            self.gw.guardian.observe_proposal(p.model_dump(mode="json"))
        if p.tier == "T2":
            try:
                self.gw.auto_execute(p)
            except PolicyDenied as denied:  # graduated enforcement: a person decides instead
                log_step(self.store, case["case_id"], "ORCH", f"T2 {p.action.value} waits for a person: "
                         f"{denied.reason} {denied.detail.get('trust_level', '')}".strip())
                return p.proposal_id
            p.status = "AUTO_EXECUTED"
            self.store.put("proposals", {**p.model_dump(mode="json"), "_id": p.proposal_id})
        return p.proposal_id

    def entitle(self, state: CaseState) -> dict:
        if (h := self._halt(state, "A4")) is not None:
            return h
        t = self.tools("A4", state["case_id"])
        case = t.read_case()
        exts = [Extraction.model_validate(e) for e in state["extractions"]]
        auth = AuthorityResult.model_validate(state["authority"])
        need = state.get("needs", {})
        result, expl, proposals, rule_input, retrieval_record = entitlement.run(
            t, case, auth, exts, safeguarding_flag=state.get("safeguarding", {}).get("flag", False),
            needs_proposed=bool(need.get("disclosed")))
        ids = [self._store_proposal(t, p, case, need) for p in proposals]
        evidence.record(self.store, case, [self.store.get("proposals", i) for i in ids], rule_input,
                        result.model_dump(mode="json"), state["authority"], state["extractions"],
                        retrieval_record)
        log_step(self.store, state["case_id"], "A4", f"Decision {result.decision.value}",
                 {"rules": result.model_dump(mode="json")})
        return self._next(state, decision=result.decision.value, actions=[x.value for x in result.actions],
                          rationale=expl.rationale, cited=expl.cited_sections, proposal_ids=ids)

    def comms(self, state: CaseState) -> dict:
        if (h := self._halt(state, "A6")) is not None:
            return h
        t = self.tools("A6", state["case_id"])
        letter = comms.draft(t, t.read_case(), Decision(state["decision"]))
        t.draft_letter(letter=letter.model_dump(mode="json"))
        log_step(self.store, state["case_id"], "A6", f"Letter drafted ({letter.channel})")
        return self._next(state)


ORDER = ["intake", "extract", "verify", "safeguard", "needs", "entitle", "comms"]


def _route(state: CaseState) -> str:
    return "halt" if state.get("halted") else "next"


def build(gateway: Gateway, checkpointer: Any = None):
    """Compile the case workflow. The graph, not a model, decides what runs next."""
    nodes = Nodes(gateway)
    g = StateGraph(CaseState)
    for name in ORDER:
        g.add_node(name, getattr(nodes, name))
    g.add_edge(START, ORDER[0])
    for name, nxt in zip(ORDER, ORDER[1:], strict=False):
        g.add_conditional_edges(name, _route, {"next": nxt, "halt": END})
    g.add_edge(ORDER[-1], END)
    return g.compile(checkpointer=checkpointer)


def checkpointer() -> SqliteSaver:
    CHECKPOINTS.parent.mkdir(parents=True, exist_ok=True)
    return SqliteSaver(sqlite3.connect(str(CHECKPOINTS), check_same_thread=False))
