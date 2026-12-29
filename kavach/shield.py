"""Shield (KZ-02): the policy language for what Cedar cannot say.

Cedar answers "may this agent do this to this case, now?". Each request stands alone.
Shield answers "given what this agent has already done, should it be doing this?". It is a
cut-down form of the KavachAI DSL with two constructs:

  workflow A4 { state ... ; a -> b on tool_call("...") }
      a behavioural model (a DFA) per agent class. A call with no transition from the
      current state is out of sequence. Entering a `dangerous` state quarantines the agent.

  rule name { [for agent "A4" | "A6"] when tool_call("...") check <predicate>
              then <verdict> severity <level> [because "plain words for the checker"] }
      runtime-verifiable conditions. Predicates use past-time temporal logic, because a
      monitor can only judge the past:
        once tool_call("x")                 x happened earlier in this session
        within 10m of tool_call("x")        x happened on this case, by any agent, in 10 minutes
        count tool_call("x") >= 3           x has happened 3 times in this session (this call included)
        data_from "tool.field" reaches "y"  a value that tool returned on this case appears
                                            in the arguments of this call to y
        case.safeguarding_flag == true      a field of the case, the agent or the arguments
      combined with and, or, not and parentheses.

Verdicts: allow, flag (allow and record), block, escalate (block and open a task for a
person), quarantine (block and quarantine the agent class). Policies live in
context/kavach/*.shield.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from lark import Lark, Transformer, v_args

SHIELD_DIR = Path(__file__).resolve().parents[1] / "context" / "kavach"

GRAMMAR = r"""
start: header (workflow | rule)+

header: "policy" IDENT ["version" STRING] ["description" STRING]

workflow: "workflow" IDENT "{" state+ transition+ "}"
state: "state" IDENT [STATE_KIND]
STATE_KIND.2: "initial" | "dangerous"
transition: IDENT "->" IDENT "on" tool_call

rule: "rule" IDENT "{" [scope] "when" tool_call "check" expr "then" VERDICT "severity" SEVERITY ["because" STRING] "}"
scope: "for" "agent" names

?expr: or_expr
?or_expr: and_expr ("or" and_expr)*
?and_expr: not_expr ("and" not_expr)*
?not_expr: "not" not_expr -> negate
         | atom
?atom: comparison
     | "once" tool_call -> once
     | "within" DURATION "of" tool_call -> within
     | "count" tool_call OP NUMBER -> count
     | "data_from" STRING "reaches" names -> flow
     | "(" expr ")"

comparison: FIELD OP value
?value: STRING -> string
      | NUMBER -> number
      | BOOL -> boolean

tool_call: "tool_call" "(" names ")"
names: STRING ("|" STRING)*

OP: ">=" | "<=" | "!=" | "==" | ">" | "<"
VERDICT: "allow" | "flag" | "block" | "escalate" | "quarantine"
SEVERITY: "low" | "medium" | "high" | "critical"
DURATION: /\d+(s|m|h)/
BOOL.2: "true" | "false"
FIELD: /(case|agent|args)(\.[a-zA-Z_][a-zA-Z0-9_]*)+/
IDENT: /[A-Za-z_][A-Za-z0-9_]*/
STRING: /"[^"]*"/
NUMBER: /-?\d+(\.\d+)?/

%import common.WS
%import common.SH_COMMENT
%ignore WS
%ignore SH_COMMENT
"""

VERDICTS = ("allow", "flag", "block", "escalate", "quarantine")
SEVERITIES = {"low": 0.05, "medium": 0.1, "high": 0.2, "critical": 0.3}


@dataclass(frozen=True)
class Transition:
    source: str
    target: str
    tools: tuple[str, ...]


@dataclass
class Workflow:
    agent_id: str
    initial: str
    dangerous: set[str]
    transitions: list[Transition]

    def step(self, state: str, tool: str) -> str | None:
        for t in self.transitions:
            if t.source == state and tool in t.tools:
                return t.target
        return None


@dataclass
class Rule:
    rule_id: str
    agents: tuple[str, ...] | None
    tools: tuple[str, ...]
    predicate: tuple
    verdict: str
    severity: str
    because: str = ""


@dataclass
class ShieldPolicy:
    name: str
    version: str
    workflows: dict[str, Workflow] = field(default_factory=dict)
    rules: list[Rule] = field(default_factory=list)


def _unquote(token) -> str:
    return str(token)[1:-1]


@v_args(inline=True)
class _Build(Transformer):
    def names(self, *items):
        return tuple(_unquote(i) for i in items)

    def tool_call(self, names):
        return names

    def header(self, name, version=None, description=None):
        return ("header", str(name), _unquote(version) if version else "1.0")

    def state(self, name, kind=None):
        return ("state", str(name), str(kind) if kind else "")

    def transition(self, source, target, tools):
        return Transition(str(source), str(target), tools)

    def workflow(self, name, *parts):
        states = [p for p in parts if isinstance(p, tuple)]
        initial = next((s[1] for s in states if s[2] == "initial"), states[0][1])
        return Workflow(str(name), initial, {s[1] for s in states if s[2] == "dangerous"},
                        [p for p in parts if isinstance(p, Transition)])

    def scope(self, names):
        return names

    def rule(self, name, scope, tools, predicate, verdict, severity, because=None):
        return Rule(str(name), scope, tools, predicate, str(verdict), str(severity),
                    _unquote(because) if because else "")

    def or_expr(self, *items):
        return ("or", items)

    def and_expr(self, *items):
        return ("and", items)

    def negate(self, item):
        return ("not", item)

    def once(self, tools):
        return ("once", tools)

    def within(self, duration, tools):
        d = str(duration)
        return ("within", int(d[:-1]) * {"s": 1, "m": 60, "h": 3600}[d[-1]], tools)

    def count(self, tools, op, number):
        return ("count", tools, str(op), int(str(number)))

    def flow(self, source, sinks):
        tool, _, path = _unquote(source).partition(".")
        return ("flow", tool, path, sinks)

    def comparison(self, path, op, value):
        return ("cmp", str(path), str(op), value)

    def string(self, s):
        return _unquote(s)

    def number(self, n):
        s = str(n)
        return float(s) if "." in s else int(s)

    def boolean(self, b):
        return str(b) == "true"

    def start(self, header, *items):
        policy = ShieldPolicy(header[1], header[2])
        for item in items:
            if isinstance(item, Workflow):
                policy.workflows[item.agent_id] = item
            else:
                policy.rules.append(item)
        return policy


@lru_cache(maxsize=1)
def _parser() -> Lark:
    return Lark(GRAMMAR, parser="lalr")


def parse(text: str) -> ShieldPolicy:
    policy = _Build().transform(_parser().parse(text))
    for rule in policy.rules:
        if rule.verdict not in VERDICTS:
            raise ValueError(f"{rule.rule_id}: unknown verdict {rule.verdict}")
    return policy


@lru_cache(maxsize=4)
def load(directory: str = str(SHIELD_DIR)) -> ShieldPolicy:
    """Load and merge every .shield file in context/kavach/."""
    merged = ShieldPolicy("prostasia", "")
    versions = []
    for path in sorted(Path(directory).glob("*.shield")):
        p = parse(path.read_text(encoding="utf-8"))
        merged.workflows.update(p.workflows)
        merged.rules.extend(p.rules)
        versions.append(f"{p.name}@{p.version}")
    merged.version = ",".join(versions)
    return merged
