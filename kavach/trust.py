"""Dynamic trust (KZ-07): each agent class earns and loses trust, and its powers follow.

  TRUSTED      >= 0.80   normal working
  STANDARD     >= 0.50   normal working (the starting point is 0.70)
  RESTRICTED   >= 0.20   internal T2 proposals no longer run on their own; a person decides
  QUARANTINED  <  0.20   the agent class is quarantined through the kill switch (L2)

A blocked, escalated or quarantined call costs trust by severity. A flag costs nothing: a
flag is about the case, not the agent. Each clean call earns a little back, up to a cap,
so an agent cannot bank goodwill to spend on a bad day.
"""

from __future__ import annotations

import threading
from datetime import UTC, datetime

from backend.store import DocumentStore
from control import killswitch, ledger
from kavach.shield import SEVERITIES

DOC = "kavach_trust"
START, CAP, RECOVERY = 0.70, 0.90, 0.005
LEVELS = ((0.80, "TRUSTED"), (0.50, "STANDARD"), (0.20, "RESTRICTED"), (0.0, "QUARANTINED"))


def level_for(score: float) -> str:
    return next(name for floor, name in LEVELS if score >= floor)


class Trust:
    def __init__(self, store: DocumentStore) -> None:
        self.store = store
        self._lock = threading.Lock()

    def _doc(self) -> dict:
        return self.store.get("control", DOC) or {"_id": DOC, "agents": {}}

    def score(self, agent_id: str) -> float:
        return self._doc()["agents"].get(agent_id, {}).get("score", START)

    def level(self, agent_id: str) -> str:
        return level_for(self.score(agent_id))

    def table(self) -> dict[str, dict]:
        return self._doc()["agents"]

    def _adjust(self, agent_id: str, change, why: str | None) -> tuple[float, float]:
        with self._lock:
            doc = self._doc()
            a = doc["agents"].setdefault(agent_id, {"score": START, "history": []})
            old = a["score"]
            new = change(old)
            if new == old and why is None:
                return old, old
            a["score"], a["level"] = round(new, 4), level_for(new)
            if why:
                a["history"] = (a["history"] + [{"at": datetime.now(UTC).isoformat(timespec="seconds"),
                                                 "from": old, "to": a["score"], "why": why}])[-20:]
            self.store.put("control", doc)
        return old, a["score"]

    def penalise(self, agent_id: str, severity: str, why: str) -> str:
        old, new = self._adjust(agent_id, lambda s: max(0.0, s - SEVERITIES[severity]), why)
        if level_for(old) != level_for(new):
            ledger.append(self.store, "kavach_trust", {"agent_id": agent_id, "from": level_for(old),
                                                       "to": level_for(new), "score": new, "why": why})
        if level_for(new) == "QUARANTINED" and not killswitch.is_quarantined(self.store, agent_id):
            killswitch.quarantine(self.store, agent_id, by="kavach", reason=f"trust {new:.2f}: {why}")
        return level_for(new)

    def reward(self, agent_id: str) -> None:
        self._adjust(agent_id, lambda s: max(s, min(CAP, s + RECOVERY)), None)

    def reset(self, agent_id: str, *, by: str, reason: str) -> None:
        self._adjust(agent_id, lambda s: START, f"reset by {by}: {reason}")
        ledger.append(self.store, "kavach_trust", {"agent_id": agent_id, "to": level_for(START),
                                                   "score": START, "why": f"reset by {by}: {reason}"})
