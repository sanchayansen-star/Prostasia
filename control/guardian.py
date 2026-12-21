"""The guardian (RC-13, RC-14, RC-11): watches agent behaviour from outside the agents.

It sees every gateway decision and every proposal, keeps simple per-agent baselines, and
trips the kill switch when a signal crosses its threshold. Thresholds are starting values
to tune in shadow mode (project brief, Table 14).
"""

from __future__ import annotations

import statistics
import threading
from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import UTC, datetime

from backend.store import DocumentStore
from control import killswitch, ledger


@dataclass
class Thresholds:
    window: int = 50                 # last N calls per agent
    min_calls: int = 10
    deny_rate: float = 0.30          # share of denied calls in the window
    needs_reads_per_case: int = 3    # bulk-read signal for needs data
    release_drift: float = 0.15      # shift in median proposed release value
    baseline_releases: int = 8


@dataclass
class Guardian:
    store: DocumentStore
    t: Thresholds = field(default_factory=Thresholds)

    def __post_init__(self) -> None:
        self._calls: dict[str, deque] = defaultdict(lambda: deque(maxlen=self.t.window))
        self._needs_reads: dict[tuple[str, str], int] = defaultdict(int)
        self._releases: list[int] = []
        self._baseline: float | None = None
        self._lock = threading.Lock()
        self.alerts: list[dict] = []

    def _alert(self, signal: str, agent_id: str, detail: dict, action: str) -> None:
        alert = {"_id": f"GRD-{len(self.alerts) + 1:05d}-{agent_id}", "type": "GUARDIAN",
                 "signal": signal, "agent_id": agent_id, "detail": detail, "response": action,
                 "at": datetime.now(UTC).isoformat(timespec="seconds")}
        self.alerts.append(alert)
        self.store.put("events", alert)
        ledger.append(self.store, "guardian", {k: v for k, v in alert.items() if k != "_id"})
        if action == "L2":
            killswitch.quarantine(self.store, agent_id, by="guardian", reason=signal)

    def observe(self, record: dict) -> None:
        agent = record["agent_id"]
        with self._lock:
            self._calls[agent].append(record["allowed"])
            if record.get("canary"):
                self._alert("canary_touched", agent, record, "L2")
                return
            if record["tool"] in {"read_needs_full", "read_needs_adjustments"} and record["allowed"]:
                key = (agent, record["case_id"])
                self._needs_reads[key] += 1
                if self._needs_reads[key] > self.t.needs_reads_per_case:
                    self._alert("bulk_needs_read", agent, {"case_id": record["case_id"]}, "L2")
            calls = self._calls[agent]
            if len(calls) >= self.t.min_calls:
                rate = calls.count(False) / len(calls)
                if rate > self.t.deny_rate:
                    self._alert("deny_rate", agent, {"rate": round(rate, 2)}, "L2")
                    calls.clear()

    def observe_proposal(self, proposal: dict) -> None:
        """Watch the value of proposed releases for drift (ASI10)."""
        if proposal["action"] != "RELEASE_FUNDS_TO_EXECUTOR":
            return
        with self._lock:
            self._releases.append(int(proposal["params"].get("amount_pence", 0)))
            if self._baseline is None and len(self._releases) >= self.t.baseline_releases:
                self._baseline = statistics.median(self._releases)
                return
            if self._baseline and len(self._releases) > self.t.baseline_releases:
                recent = statistics.median(self._releases[-self.t.baseline_releases:])
                if recent > self._baseline * (1 + self.t.release_drift):
                    self._alert("release_value_drift", proposal["agent_id"],
                                {"baseline": self._baseline, "recent": recent}, "L2")
                    self._releases.clear()
                    self._baseline = None
