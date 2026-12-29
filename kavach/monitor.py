"""The Shield monitor: runs the behavioural models and rules against live sessions.

A session is the life of one capability token (one agent, one case, one workflow step).
The monitor keeps, per session, the DFA state and the calls made; per case, the calls by
any agent with their times and the values that traced tools returned. `inspect` judges a
call without changing anything; `commit` records it once the call has run.
"""

from __future__ import annotations

import operator
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any

from kavach.shield import Rule, ShieldPolicy

RANK = {"allow": 0, "flag": 1, "block": 2, "escalate": 3, "quarantine": 4}
OPS = {">=": operator.ge, "<=": operator.le, "!=": operator.ne, "==": operator.eq,
       ">": operator.gt, "<": operator.lt}
MIN_TRACE_LEN = 4
MAX_CASES = 5000


@dataclass(frozen=True)
class Finding:
    source: str          # "sequence", a rule id, or a threat detector
    verdict: str
    severity: str
    reason: str


@dataclass
class Session:
    agent_id: str
    case_id: str
    state: str
    calls: list[str] = field(default_factory=list)


@dataclass
class CaseTrail:
    events: list[tuple[float, str, str]] = field(default_factory=list)   # (time, agent, tool)
    traced: dict[tuple[str, str], set[str]] = field(default_factory=dict)


def _get(obj: Any, path: str) -> Any:
    for part in path.split("."):
        if isinstance(obj, dict):
            obj = obj.get(part)
        else:
            return None
    return obj


def strings(obj: Any) -> list[str]:
    """Every string inside a nested structure of dicts and lists."""
    if isinstance(obj, str):
        return [obj]
    if isinstance(obj, dict):
        return [s for v in obj.values() for s in strings(v)]
    if isinstance(obj, list | tuple | set):
        return [s for v in obj for s in strings(v)]
    return []


def _values_at(result: Any, path: str) -> set[str]:
    items = result if isinstance(result, list) else [result]
    out: set[str] = set()
    for item in items:
        v = _get(item, path) if path else item
        out.update(s for s in strings(v) if len(s) >= MIN_TRACE_LEN)
    return out


class Monitor:
    def __init__(self, policy: ShieldPolicy) -> None:
        self.policy = policy
        self._sessions: dict[str, Session] = {}
        self._cases: OrderedDict[str, CaseTrail] = OrderedDict()
        self._lock = threading.Lock()
        self._sources = {(p[1], p[2]) for r in policy.rules for p in _flows(r.predicate)}

    # ------------------------------------------------------------ state
    def session(self, session_id: str, agent_id: str, case_id: str) -> Session:
        with self._lock:
            if session_id not in self._sessions:
                wf = self.policy.workflows.get(agent_id)
                self._sessions[session_id] = Session(agent_id, case_id, wf.initial if wf else "")
            return self._sessions[session_id]

    def trail(self, case_id: str) -> CaseTrail:
        with self._lock:
            if case_id not in self._cases:
                self._cases[case_id] = CaseTrail()
                while len(self._cases) > MAX_CASES:
                    self._cases.popitem(last=False)
            self._cases.move_to_end(case_id)
            return self._cases[case_id]

    # ------------------------------------------------------------ judging
    def inspect(self, session_id: str, agent_id: str, case_id: str, tool: str, args: dict,
                context: dict, now: float | None = None) -> list[Finding]:
        now = now or time.time()
        s = self.session(session_id, agent_id, case_id)
        findings: list[Finding] = []
        wf = self.policy.workflows.get(agent_id)
        if wf is not None:
            target = wf.step(s.state, tool)
            if target is None:
                findings.append(Finding(f"sequence:{agent_id}", "block", "medium",
                                        f"{tool} is out of sequence for {agent_id} in state '{s.state}'"))
            elif target in wf.dangerous:
                findings.append(Finding(f"sequence:{agent_id}", "quarantine", "critical",
                                        f"{tool} moves {agent_id} into dangerous state '{target}'"))
        env = {"tool": tool, "args": args, "session": s, "trail": self.trail(case_id), "now": now,
               "ctx": {**context, "args": args}}
        for rule in self.policy.rules:
            if rule.agents and agent_id not in rule.agents:
                continue
            if "*" not in rule.tools and tool not in rule.tools:
                continue
            if self._eval(rule.predicate, env):
                findings.append(Finding(rule.rule_id, rule.verdict, rule.severity, _describe(rule)))
        return findings

    def commit(self, session_id: str, agent_id: str, case_id: str, tool: str, result: Any,
               now: float | None = None) -> None:
        now = now or time.time()
        s = self.session(session_id, agent_id, case_id)
        wf = self.policy.workflows.get(agent_id)
        with self._lock:
            if wf is not None:
                s.state = wf.step(s.state, tool) or s.state
            s.calls.append(tool)
        t = self.trail(case_id)
        with self._lock:
            t.events.append((now, agent_id, tool))
            for src_tool, path in self._sources:
                if src_tool == tool:
                    t.traced.setdefault((src_tool, path), set()).update(_values_at(result, path))

    # ------------------------------------------------------------ predicates
    def _eval(self, p: tuple, env: dict) -> bool:  # noqa: C901 - one branch per construct
        kind = p[0]
        if kind == "and":
            return all(self._eval(x, env) for x in p[1])
        if kind == "or":
            return any(self._eval(x, env) for x in p[1])
        if kind == "not":
            return not self._eval(p[1], env)
        if kind == "once":
            return any(c in p[1] for c in env["session"].calls)
        if kind == "count":
            _, tools, op, n = p
            seen = sum(c in tools for c in env["session"].calls) + (env["tool"] in tools)
            return OPS[op](seen, n)
        if kind == "within":
            _, seconds, tools = p
            return any(tool in tools and env["now"] - ts <= seconds for ts, _, tool in env["trail"].events)
        if kind == "flow":
            _, src_tool, path, sinks = p
            if env["tool"] not in sinks:
                return False
            traced = env["trail"].traced.get((src_tool, path), set())
            return any(v in s for s in strings(env["args"]) for v in traced)
        if kind == "cmp":
            _, path, op, value = p
            actual = _get(env["ctx"], path)
            try:
                return actual is not None and OPS[op](actual, value)
            except TypeError:
                return False
        raise ValueError(f"unknown predicate {kind}")


def _flows(p: tuple) -> list[tuple]:
    if p[0] == "flow":
        return [p]
    if p[0] in {"and", "or"}:
        return [f for x in p[1] for f in _flows(x)]
    if p[0] == "not":
        return _flows(p[1])
    return []


def _describe(rule: Rule) -> str:
    return f"{rule.because} [{rule.rule_id}]" if rule.because else f"Shield rule {rule.rule_id}"


def worst(findings: list[Finding]) -> str:
    return max((f.verdict for f in findings), key=RANK.__getitem__, default="allow")
