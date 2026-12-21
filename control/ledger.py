"""A hash-chained audit ledger (RC-17). Each entry carries the hash of the one before it,
so any edit or deletion breaks the chain and `verify()` finds it."""

from __future__ import annotations

import hashlib
import json
import threading
from datetime import UTC, datetime

from backend.store import DocumentStore

GENESIS = "0" * 64
_lock = threading.Lock()


def _hash(entry: dict) -> str:
    body = {k: v for k, v in entry.items() if k not in {"_id", "hash"}}
    return hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()


def entries(store: DocumentStore) -> list[dict]:
    return sorted(store.find("events", ledger=True), key=lambda e: e["seq"])


def append(store: DocumentStore, kind: str, payload: dict) -> dict:
    with _lock:
        head = store.get("control", "ledger_head") or {"_id": "ledger_head", "seq": 0, "hash": GENESIS}
        prev, seq = head["hash"], head["seq"] + 1
        entry = {"_id": f"LED-{seq:07d}", "ledger": True, "seq": seq, "kind": kind,
                 "at": datetime.now(UTC).isoformat(timespec="milliseconds"),
                 "prev_hash": prev, "payload": payload}
        entry["hash"] = _hash(entry)
        store.put("events", entry)
        store.put("control", {"_id": "ledger_head", "seq": seq, "hash": entry["hash"]})
        return entry


def verify(store: DocumentStore) -> tuple[bool, str]:
    prev = GENESIS
    for e in entries(store):
        if e["prev_hash"] != prev:
            return False, f"chain broken before {e['_id']}"
        if _hash(e) != e["hash"]:
            return False, f"entry {e['_id']} was altered"
        prev = e["hash"]
    return True, "ok"
