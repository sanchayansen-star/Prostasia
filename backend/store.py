"""A small document store on SQLite.

Locally, Prostasia keeps its documents in one SQLite file so the workbench and the
agent can share state from separate processes. Each collection is a table of JSON
documents keyed by `_id`. The interface (`DocumentStore`) is what the rest of the
product depends on; Week 3 adds an Amazon DocumentDB adapter behind the same interface.
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from collections.abc import Iterable
from pathlib import Path
from typing import Any, Protocol

DEFAULT_PATH = Path(os.getenv("PROSTASIA_DB", ".prostasia/prostasia.db"))

COLLECTIONS = (
    "cases", "customers", "persons", "accounts", "documents", "transactions", "needs",
    "payees", "opg", "probate", "dns_feed", "proposals", "letters", "steps", "runs",
    "events", "approvals", "tasks", "control", "contracts", "executions", "receipts",
)


class DocumentStore(Protocol):
    """What the product needs from a document store."""

    def get(self, collection: str, doc_id: str) -> dict | None: ...
    def put(self, collection: str, doc: dict) -> dict: ...
    def find(self, collection: str, **equals: Any) -> list[dict]: ...
    def all(self, collection: str) -> list[dict]: ...
    def delete(self, collection: str, doc_id: str) -> None: ...
    def clear(self) -> None: ...
    def insert_new(self, collection: str, doc: dict) -> bool:
        """Insert only if no document has this _id; True if inserted. Atomic: two callers racing
        for the same _id cannot both succeed (used for exactly-once execution)."""
        ...


def _match(doc: dict, equals: dict[str, Any]) -> bool:
    for key, want in equals.items():
        value = doc.get(key)
        if isinstance(value, list) and not isinstance(want, list):
            if want not in value:
                return False
        elif value != want:
            return False
    return True


class SQLiteStore:
    """JSON documents in SQLite, one table per collection."""

    def __init__(self, path: Path | str = DEFAULT_PATH) -> None:
        self.path = Path(path)
        if str(self.path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL")
        for name in COLLECTIONS:
            self._conn.execute(
                f"CREATE TABLE IF NOT EXISTS {name} (id TEXT PRIMARY KEY, doc TEXT NOT NULL)"  # noqa: S608
            )
        self._conn.commit()

    def _table(self, collection: str) -> str:
        if collection not in COLLECTIONS:
            raise KeyError(f"unknown collection {collection}")
        return collection

    def get(self, collection: str, doc_id: str) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                f"SELECT doc FROM {self._table(collection)} WHERE id = ?", (doc_id,)  # noqa: S608
            ).fetchone()
        return json.loads(row[0]) if row else None

    def put(self, collection: str, doc: dict) -> dict:
        if "_id" not in doc:
            raise ValueError("documents need an _id")
        with self._lock:
            self._conn.execute(
                f"INSERT OR REPLACE INTO {self._table(collection)} (id, doc) VALUES (?, ?)",  # noqa: S608
                (doc["_id"], json.dumps(doc, default=str)),
            )
            self._conn.commit()
        return doc

    def insert_new(self, collection: str, doc: dict) -> bool:
        with self._lock:
            cur = self._conn.execute(
                f"INSERT OR IGNORE INTO {self._table(collection)} (id, doc) VALUES (?, ?)",  # noqa: S608
                (doc["_id"], json.dumps(doc, default=str)),
            )
            self._conn.commit()
            return cur.rowcount == 1

    def put_many(self, collection: str, docs: Iterable[dict]) -> None:
        with self._lock:
            self._conn.executemany(
                f"INSERT OR REPLACE INTO {self._table(collection)} (id, doc) VALUES (?, ?)",  # noqa: S608
                [(d["_id"], json.dumps(d, default=str)) for d in docs],
            )
            self._conn.commit()

    def all(self, collection: str) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                f"SELECT doc FROM {self._table(collection)} ORDER BY id"  # noqa: S608
            ).fetchall()
        return [json.loads(r[0]) for r in rows]

    def find(self, collection: str, **equals: Any) -> list[dict]:
        return [d for d in self.all(collection) if _match(d, equals)]

    def delete(self, collection: str, doc_id: str) -> None:
        with self._lock:
            self._conn.execute(
                f"DELETE FROM {self._table(collection)} WHERE id = ?", (doc_id,)  # noqa: S608
            )
            self._conn.commit()

    def clear(self) -> None:
        with self._lock:
            for name in COLLECTIONS:
                self._conn.execute(f"DELETE FROM {name}")  # noqa: S608
            self._conn.commit()


_default: DocumentStore | None = None


def get_store() -> DocumentStore:
    """Return the process-wide store chosen by PROSTASIA_STORE (sqlite by default)."""
    global _default
    if _default is None:
        from backend.stores import make_store

        _default = make_store()
    return _default
