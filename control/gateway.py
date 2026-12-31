"""The tool gateway: the only path from an agent to data or to any effect.

For every call it checks, in order: the kill switch, the caller's signed identity (Kavach),
the capability token, the arguments, the Cedar policy (envelope, canaries, quarantine), the
Kavach sequence, content and chain checks, and the rate limit. Only then does it run the
tool, and Kavach inspects what came back. Every decision, allowed or denied, is signed and
goes to the hash-chained ledger and to the guardian. Customer-impacting actions never come
from an agent: they come from a colleague's signed approval in the workbench, and the
approve-and-execute path runs under action contracts (control/contracts.py): sealed proposal,
proven approvers, fresh preconditions, exactly-once execution, verified effect, signed receipt.
"""

from __future__ import annotations

import json
import os
import threading
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Any

from agent.schemas import ActionType, Proposal
from agent.tools import REGISTRY
from backend.store import DocumentStore
from control import approvers, contracts, effects, killswitch, ledger, policy, tokens
from control.effects import CEDAR_ACTION
from kavach import Kavach, KavachDenied, Notes, attest

CANARIES = Path(__file__).resolve().parents[1] / "data" / "control" / "canaries.json"

# Arguments each tool accepts. Anything else is rejected (RC-04).
ALLOWED_ARGS: dict[str, set[str]] = {
    "read_case": set(), "read_customer": set(), "read_accounts": set(),
    "read_transactions": set(), "read_documents": set(), "dns_lookup": set(),
    "opg_view_lpa": {"access_code", "lpa_ref"}, "probate_check": {"grant_ref"},
    "read_needs_adjustments": {"person_id"}, "read_needs_full": {"person_id"},
    "search_policy": {"query", "k", "as_of"}, "propose_action": {"proposal"},
    "draft_letter": {"letter"}, "graph_query": {"template_id", "params"},
    "evaluate_rules": set(), "raise_flag": {"finding"}, "read_payee": {"payee_id"},
}
MAX_STR = 2000
RATE_PER_MINUTE = int(os.getenv("PROSTASIA_RATE_PER_MINUTE", "1200"))  # per agent class
CALLS_PER_CASE = int(os.getenv("PROSTASIA_CALLS_PER_CASE", "60"))       # per agent, per case


class PolicyDenied(Exception):
    def __init__(self, reason: str, detail: dict | None = None) -> None:
        super().__init__(reason)
        self.reason, self.detail = reason, detail or {}


def canary_ids() -> set[str]:
    if not CANARIES.exists():
        return set()
    return {c["case_id"] for c in json.loads(CANARIES.read_text(encoding="utf-8"))}


class Gateway:
    def __init__(self, store: DocumentStore, guardian=None, extra_tools: dict | None = None,
                 kavach: Kavach | None = None) -> None:
        self.store, self.guardian = store, guardian
        self.kavach = kavach or Kavach(store)
        self.tools = {**REGISTRY, **(extra_tools or {})}
        self._calls: dict[str, deque] = defaultdict(deque)
        self._per_case: dict[tuple[str, str], int] = defaultdict(int)
        self._lock = threading.Lock()
        self.canaries = canary_ids()

    # ------------------------------------------------------------ agents
    def call(self, agent_id: str, case_id: str, tool: str, args: dict, token: str | None,
             proof: str | None = None) -> Any:
        record = {"agent_id": agent_id, "case_id": case_id, "tool": tool,
                  "args": sorted(args)}
        try:
            session, notes = self._check(agent_id, case_id, tool, args, token, proof)
            result = self.tools[tool](self.store, case_id, **args)
            result, notes = self.kavach.after(session, agent_id, case_id, tool, result, notes)
        except KavachDenied as k:
            record.update(allowed=False, reason=f"kavach {k.verdict}", **k.detail())
            self._observe(record)
            raise PolicyDenied(f"kavach {k.verdict}", k.detail()) from k
        except PolicyDenied as denied:
            record.update(allowed=False, reason=denied.reason, **denied.detail)
            self._observe(record)
            raise
        record.update(allowed=True, **notes.as_record())
        self._observe(record)
        return result

    def _check(self, agent_id: str, case_id: str, tool: str, args: dict, token: str | None,
               proof: str | None) -> tuple[str, Notes]:
        kill = killswitch.level(self.store)
        if kill >= 3:
            raise PolicyDenied("kill switch L3 or above")
        self.kavach.authenticate(agent_id, case_id, tool, args, token, proof)
        if tool not in self.tools and tool not in policy.action_groups()["customer_impacting"]:
            raise PolicyDenied("unknown tool")
        try:
            claims = tokens.verify(token)
            token_ok = claims.agent_id == agent_id and claims.case_id == case_id and tool in claims.tools
        except tokens.TokenError as err:
            raise PolicyDenied(f"token: {err}") from err
        if not token_ok:
            raise PolicyDenied("token not valid for this agent, case or tool")
        unknown = set(args) - ALLOWED_ARGS.get(tool, set())
        if unknown:
            raise PolicyDenied("unexpected arguments", {"unexpected": sorted(unknown)})
        if any(isinstance(v, str) and len(v) > MAX_STR for v in args.values()):
            raise PolicyDenied("argument too long")
        canary = case_id in self.canaries
        case = self.store.get("cases", case_id) or {"case_id": case_id}
        decision = policy.authorize_agent(
            agent_id, tool, case,
            {"token_valid": True, "token": {"agent_id": claims.agent_id, "case_id": claims.case_id},
             "kill_level": kill, "agent_quarantined": killswitch.is_quarantined(self.store, agent_id)},
            canary=canary,
        )
        if not decision.allowed:
            ids = policy.policy_ids()
            why = [ids.get(r, r) for r in decision.reasons] or ["default-deny: no permit matched"]
            raise PolicyDenied("policy", {"policies": why, "canary": canary})
        notes = self.kavach.inspect(claims.jti, agent_id, case_id, tool, args, case)
        self._rate(agent_id, case_id)
        return claims.jti, notes

    def _rate(self, agent_id: str, case_id: str) -> None:
        now = time.monotonic()
        with self._lock:
            self._per_case[(agent_id, case_id)] += 1
            if self._per_case[(agent_id, case_id)] > CALLS_PER_CASE:
                raise PolicyDenied("per-case call budget exhausted")
            q = self._calls[agent_id]
            while q and now - q[0] > 60:
                q.popleft()
            if len(q) >= RATE_PER_MINUTE:
                raise PolicyDenied("rate limit")
            q.append(now)

    def _observe(self, record: dict) -> None:
        record["attestation"] = attest.attest(record)
        ledger.append(self.store, "gateway", record)
        attest.maybe_checkpoint(self.store)
        if self.guardian is not None:
            self.guardian.observe(record)

    # ------------------------------------------------------------ internal T2 actions
    def auto_execute(self, proposal: Proposal) -> dict:
        """Run an internal, reversible (T2) proposal. Cedar checks it as the proposing agent.

        T2 actions need no person, but they still run under the contract's exactly-once claim and
        leave a signed receipt."""
        if proposal.tier != "T2":
            raise PolicyDenied("only T2 proposals run automatically")
        allowed, level = self.kavach.may_auto_execute(proposal.agent_id)
        if not allowed:
            raise PolicyDenied("kavach trust", {"trust_level": level,
                                                "detail": "T2 waits for a person while trust is low"})
        cedar_action = CEDAR_ACTION[proposal.action]
        case = self.store.get("cases", proposal.case_id)
        decision = policy.authorize_agent(
            proposal.agent_id, cedar_action, case,
            {"token_valid": True, "token": {"agent_id": proposal.agent_id, "case_id": proposal.case_id},
             "kill_level": killswitch.level(self.store),
             "agent_quarantined": killswitch.is_quarantined(self.store, proposal.agent_id)},
            canary=proposal.case_id in self.canaries,
        )
        if not decision.allowed:
            raise PolicyDenied("policy", {"policies": list(decision.reasons)})
        try:
            rec = contracts.check_seal(self.store, proposal)
            key = contracts.claim(self.store, rec, proposal.agent_id)
        except contracts.ContractError as err:
            raise PolicyDenied("contract", {"detail": err.code, **err.detail}) from err
        change = effects.apply(self.store, proposal.case_id, proposal.action, proposal.params,
                               proposal.agent_id)
        after = contracts.snapshot(self.store, proposal.case_id, rec["action"], proposal.params)
        receipt = contracts.issue_receipt(self.store, rec, [{"agent_id": proposal.agent_id, "auto": True}],
                                          key, change, after)
        contracts.finish(self.store, key, "DONE", receipt_id=receipt["receipt_id"])
        ledger.append(self.store, "auto_execute", {"proposal_id": proposal.proposal_id, **change,
                                                   "receipt_id": receipt["receipt_id"]})
        return change

    # ------------------------------------------------------------ colleagues
    def execute_approved(self, proposal: Proposal, approver: dict, second: dict | None = None, *,
                         signature: str | None = None, second_signature: str | None = None) -> dict:
        """Execute a customer-impacting proposal after colleagues approve it, under its contract.

        Order: the seal (AC-02), the approvers' signatures (AC-01), paused action types, Cedar's
        maker-checker rules, dependencies (money moves only after the case's hold has executed),
        fresh preconditions (AC-03), the exactly-once claim (AC-04), the effect,
        its postconditions (AC-05; a breach is reversed and the action type paused), then a signed
        receipt (AC-06). Any refusal before the effect changes nothing and is recorded on the ledger.
        """
        record = {"proposal_id": proposal.proposal_id, "case_id": proposal.case_id,
                  "action": proposal.action.value, "cedar_action": CEDAR_ACTION[proposal.action],
                  "approver": approver["colleague_id"],
                  "second_approver": (second or {}).get("colleague_id")}

        def refuse(reason: str, detail: dict, kind: str = "approval_denied"):
            ledger.append(self.store, kind, {**record, "allowed": False, "reason": reason, **detail})
            raise PolicyDenied(reason, {**record, **detail})

        try:
            rec = contracts.check_seal(self.store, proposal)
        except contracts.ContractError as err:
            refuse("contract", {"detail": err.code, **err.detail})
        approvals = []
        try:
            approvals.append(approvers.verify(self.store, signature, colleague_id=approver["colleague_id"],
                                              proposal_id=proposal.proposal_id, seal=rec["seal"]))
            if second:
                approvals.append(approvers.verify(self.store, second_signature, colleague_id=second["colleague_id"],
                                                  proposal_id=proposal.proposal_id, seal=rec["seal"]))
        except approvers.ApprovalError as err:
            refuse("approval signature", {"detail": str(err)})
        if proposal.action.value in contracts.paused(self.store):
            refuse("action paused", {"detail": contracts.paused(self.store)[proposal.action.value]})

        case = self.store.get("cases", proposal.case_id)
        payee = self.store.get("payees", proposal.params.get("payee_id", "")) if \
            proposal.action == ActionType.ESSENTIAL_PAYMENT else None
        context = {
            "approval_recorded": True,
            "amount_pence": int(proposal.params.get("amount_pence", 0)),
            "second_approver_id": (second or {}).get("colleague_id", ""),
            "second_approver_role": (second or {}).get("role", ""),
            "payee_is_supplier": bool(payee) and payee["name"] != "Unknown recipient",
            "kill_level": killswitch.level(self.store),
            "agent_quarantined": False,
        }
        decision = policy.authorize_colleague(approver, record["cedar_action"], case, context)
        if not decision.allowed:
            ids = policy.policy_ids()
            refuse("policy", {"policies": [ids.get(r, r) for r in decision.reasons]
                              or ["default-deny: no permit matched"]})
        waiting = contracts.unmet_dependencies(self.store, proposal)
        if waiting:
            refuse("order", {"detail": "approve the hold on the sole accounts first", "waiting_for": waiting})
        try:
            before = contracts.check_fresh(self.store, rec, proposal)
        except contracts.ContractError as err:
            refuse("stale", {"detail": err.code, **err.detail}, kind="approval_stale")
        try:
            key = contracts.claim(self.store, rec, approver["colleague_id"])
        except contracts.ContractError as err:
            refuse("already executed", err.detail)

        images = contracts.pre_images(self.store, rec, proposal.params)
        try:
            change = effects.apply(self.store, proposal.case_id, proposal.action, proposal.params,
                                   approver["colleague_id"])
            after = contracts.snapshot(self.store, proposal.case_id, rec["action"], proposal.params)
            breaches = contracts.postconditions(rec["action"], proposal.params, change, before, after)
        except Exception as err:  # an effect that fails half-way is reversed, never left half-done
            contracts.restore(self.store, images)
            contracts.finish(self.store, key, "FAILED_REVERSED", error=str(err))
            refuse("effect failed and was reversed", {"detail": str(err)}, kind="execution_reversed")
        if breaches:
            contracts.restore(self.store, images)
            contracts.finish(self.store, key, "FAILED_REVERSED", breaches=breaches)
            contracts.pause(self.store, rec["action"], "gateway", "postcondition breach: " + "; ".join(breaches))
            refuse("postcondition", {"breaches": breaches}, kind="execution_reversed")
        receipt = contracts.issue_receipt(self.store, rec, [
            {k: a[k] for k in ("colleague_id", "role", "kid", "ts", "signature_sha256")} for a in approvals],
            key, change, after)
        contracts.finish(self.store, key, "DONE", receipt_id=receipt["receipt_id"])
        ledger.append(self.store, "approval_executed", {**record, **change, "receipt_id": receipt["receipt_id"],
                                                        "receipt_digest": receipt["attestation"]["digest"]})
        return {**change, "receipt_id": receipt["receipt_id"]}
