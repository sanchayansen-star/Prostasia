"""The Kavach pipeline: the Zero Trust stages the gateway runs around every agent tool call.

  before the call   1 identity      signed, sender-constrained request (identity.py)
                    2-5             kill switch, token, arguments, Cedar (control/gateway.py)
                    6 sequence      behavioural model and Shield rules (monitor.py)
                    7 content       injection, covert channels, letter PII (threats.py)
                    8 chain         small signals adding up in one session (threats.py)
  after the call    9 response      register poisoning: withheld or stripped (threats.py)
                   10 attestation   signed record on the ledger, signed checkpoints (attest.py)

Then trust moves: a denied call costs the agent class trust by severity; a clean call earns
a little back (trust.py). Escalations open a task for a person. Quarantine goes through the
kill switch, so every other control sees it too.
"""

from __future__ import annotations

import os
import threading
import uuid
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any

from backend.store import DocumentStore
from control import killswitch, ledger
from kavach import attest, identity, shield, threats
from kavach.monitor import RANK, Finding, Monitor, worst
from kavach.shield import SEVERITIES
from kavach.trust import Trust

SHIELD_FLAG_SCORE = 0.35


class KavachDenied(Exception):
    def __init__(self, verdict: str, findings: list[Finding]) -> None:
        super().__init__(f"kavach {verdict}: " + "; ".join(f.reason for f in findings))
        self.verdict, self.findings = verdict, findings

    def detail(self) -> dict:
        return {"kavach": self.verdict, "findings": [asdict(f) for f in self.findings]}


@dataclass
class Notes:
    """What Kavach wants on the ledger for an allowed call."""

    flags: list[Finding] = field(default_factory=list)

    def as_record(self) -> dict:
        return {"kavach_flags": [asdict(f) for f in self.flags]} if self.flags else {}


def _signal_finding(tool: str, s: threats.Signal) -> Finding:
    if s.detector == "injection":
        return (Finding("injection", "escalate", "high", f"instruction-like text in {tool} arguments ({s.detail})")
                if s.score >= 0.8 else Finding("injection", "flag", "low", f"possible instruction ({s.detail})"))
    if s.detector == "covert":
        return (Finding("covert", "quarantine", "critical", f"covert channel in outbound {tool} ({s.detail})")
                if s.score >= 0.75 else Finding("covert", "flag", "low", f"unusual encoding ({s.detail})"))
    if s.detector == "pii":
        return Finding("pii", "block", "high", f"identifiers in a customer letter ({s.detail})")
    return Finding(s.detector, "flag", "low", s.detail)


class Kavach:
    def __init__(self, store: DocumentStore, policy: shield.ShieldPolicy | None = None) -> None:
        self.store = store
        self.registry = identity.Registry(store)
        self.keys = identity.Keyring(self.registry)
        self.verifier = identity.Verifier(self.registry)
        self.monitor = Monitor(policy or shield.load())
        self.trust = Trust(store)
        self.enforce_identity = os.getenv("PROSTASIA_KAVACH_IDENTITY", "enforce") != "off"
        self._scores: dict[str, list[float]] = defaultdict(list)
        self._lock = threading.Lock()

    # ------------------------------------------------------------ agent runtime side
    def signer(self, agent_id: str) -> identity.Signer:
        """The agent's signing key. A revoked key is replaced once the agent is out of quarantine."""
        s = self.keys.signer(agent_id)
        entry = self.registry.lookup(s.kid)
        if entry and entry["revoked"] and not killswitch.is_quarantined(self.store, agent_id):
            s = self.keys.rotate(agent_id)
        return s

    # ------------------------------------------------------------ stage 1
    def authenticate(self, agent_id: str, case_id: str, tool: str, args: dict, token: str | None,
                     proof: str | None) -> None:
        if not self.enforce_identity:
            return
        try:
            self.verifier.verify(proof, agent_id=agent_id, case_id=case_id, tool=tool, args=args, token=token)
        except identity.IdentityError as err:
            # No trust penalty: the caller may not be the agent it names.
            raise KavachDenied("block", [Finding("identity", "block", "high", str(err))]) from err

    # ------------------------------------------------------------ stages 6 to 8
    def inspect(self, session_id: str, agent_id: str, case_id: str, tool: str, args: dict,
                case: dict) -> Notes:
        context = {"case": case, "agent": {"id": agent_id, "trust_level": self.trust.level(agent_id),
                                           "trust_score": self.trust.score(agent_id)}}
        findings = self.monitor.inspect(session_id, agent_id, case_id, tool, args, context)
        signals = threats.scan_arguments(tool, args)
        findings += [_signal_finding(tool, s) for s in signals]
        with self._lock:
            scores = self._scores[session_id]
            scores += [s.score for s in signals]
            scores += [SHIELD_FLAG_SCORE for f in findings if f.verdict == "flag" and f.source not in
                       {"injection", "covert"}]
            if threats.is_stac(scores):
                findings.append(Finding("chain", "escalate", "high",
                                        "several small signals in one session (sequential tool attack chain)"))
            if len(scores) >= 2 and threats.session_score(scores) >= 0.8:
                findings.append(Finding("chain", "quarantine", "critical",
                                        f"repeated high-threat signals in one session "
                                        f"(score {threats.session_score(scores)})"))
        verdict = worst(findings)
        if RANK[verdict] >= RANK["block"]:
            self._enforce(agent_id, case_id, tool, verdict, findings, penalise=True)
            raise KavachDenied(verdict, [f for f in findings if RANK[f.verdict] >= RANK["block"]])
        return Notes([f for f in findings if f.verdict == "flag"])

    # ------------------------------------------------------------ stage 9
    def after(self, session_id: str, agent_id: str, case_id: str, tool: str, result: Any,
              notes: Notes) -> tuple[Any, Notes]:
        signals = threats.scan_response(tool, result)
        poisoned = [s for s in signals if s.score >= 0.9]
        if poisoned:
            findings = [Finding("poisoning", "escalate", "high", s.detail) for s in poisoned]
            # The register misbehaved, not the agent: no trust penalty, the case goes to a person.
            self._enforce(agent_id, case_id, tool, "escalate", findings, penalise=False)
            raise KavachDenied("escalate", findings)
        if signals:
            result = _strip(tool, result)
            notes.flags += [Finding("poisoning", "flag", "medium", f"{s.detail}; stripped") for s in signals]
        self.monitor.commit(session_id, agent_id, case_id, tool, result)
        self.trust.reward(agent_id)
        return result, notes

    # ------------------------------------------------------------ graduated enforcement
    def may_auto_execute(self, agent_id: str) -> tuple[bool, str]:
        level = self.trust.level(agent_id)
        return level in {"TRUSTED", "STANDARD"}, level

    def _enforce(self, agent_id: str, case_id: str, tool: str, verdict: str, findings: list[Finding], *,
                 penalise: bool) -> None:
        denying = [f for f in findings if RANK[f.verdict] >= RANK["block"]]
        event = {"type": "KAVACH", "verdict": verdict, "agent_id": agent_id, "case_id": case_id, "tool": tool,
                 "findings": [asdict(f) for f in denying],
                 "at": datetime.now(UTC).isoformat(timespec="milliseconds")}
        if verdict == "escalate":
            event["task"] = "A person reviews this case before any agent works it again."
        self.store.put("events", {"_id": f"KVC-{uuid.uuid4().hex[:12]}", **event})
        ledger.append(self.store, f"kavach_{verdict}", event)
        if penalise:
            worst_sev = max((f.severity for f in denying), key=SEVERITIES.__getitem__)
            self.trust.penalise(agent_id, worst_sev, f"{verdict} on {tool}: {denying[0].reason}")
        if verdict == "quarantine":
            killswitch.quarantine(self.store, agent_id, by="kavach", reason=denying[0].reason)
            self.registry.revoke_agent(agent_id)


def _strip(tool: str, result: Any) -> Any:
    allowed = set(threats.schemas().get(tool, [])) | {"_id"}
    if isinstance(result, list):
        return [{k: v for k, v in r.items() if k in allowed} if isinstance(r, dict) else r for r in result]
    if isinstance(result, dict):
        return {k: v for k, v in result.items() if k in allowed}
    return result


def checkpoint(store: DocumentStore) -> dict | None:
    return attest.checkpoint(store)
