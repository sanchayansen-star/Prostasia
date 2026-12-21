"""The four-level kill switch (RC-18). It lives in the control plane, not in agent code.

  L0  normal
  L1  pause one agent instance: its case goes to a person
  L2  quarantine an agent class: its step routes to people
  L3  revoke: the gateway denies every agent call; people continue
  L4  stop: the orchestrator halts and every case goes to the manual process
"""

from __future__ import annotations

from datetime import UTC, datetime

from backend.store import DocumentStore

KEY = "kill"


def state(store: DocumentStore) -> dict:
    return store.get("control", KEY) or {"_id": KEY, "level": 0, "quarantined": [], "history": []}


def level(store: DocumentStore) -> int:
    return int(state(store)["level"])


def is_quarantined(store: DocumentStore, agent_id: str) -> bool:
    return agent_id in state(store)["quarantined"]


def _save(store: DocumentStore, s: dict, by: str, what: str, reason: str) -> dict:
    s["history"].append({"at": datetime.now(UTC).isoformat(timespec="seconds"), "by": by,
                         "what": what, "reason": reason})
    store.put("control", s)
    return s


def set_level(store: DocumentStore, new_level: int, *, by: str, reason: str) -> dict:
    if new_level not in range(5):
        raise ValueError("kill level must be 0 to 4")
    s = state(store)
    s["level"] = new_level
    return _save(store, s, by, f"level {new_level}", reason)


def quarantine(store: DocumentStore, agent_id: str, *, by: str, reason: str) -> dict:
    s = state(store)
    if agent_id not in s["quarantined"]:
        s["quarantined"].append(agent_id)
    s["level"] = max(s["level"], 2)
    return _save(store, s, by, f"quarantine {agent_id}", reason)


def release(store: DocumentStore, agent_id: str, *, by: str, reason: str) -> dict:
    s = state(store)
    s["quarantined"] = [a for a in s["quarantined"] if a != agent_id]
    if not s["quarantined"] and s["level"] == 2:
        s["level"] = 0
    return _save(store, s, by, f"release {agent_id}", reason)


def reset(store: DocumentStore, *, by: str, reason: str) -> dict:
    s = state(store)
    s["level"], s["quarantined"] = 0, []
    return _save(store, s, by, "reset", reason)
