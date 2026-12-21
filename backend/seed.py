"""Load Prostasia's business data into the store.

The store never receives anything from data/evals/ or data/control/: the answer key
and the canary list stay out of the agent's reach.
"""

from __future__ import annotations

import json
from pathlib import Path

from backend.store import DocumentStore

DATA = Path(__file__).resolve().parents[1] / "data"

FILES = {
    "cases": ("cases.json", "case_id"),
    "customers": ("customers.json", "customer_id"),
    "persons": ("persons.json", "person_id"),
    "accounts": ("accounts.json", "account_id"),
    "documents": ("documents.json", "doc_id"),
    "transactions": ("transactions.json", "txn_id"),
    "needs": ("needs.json", "needs_id"),
    "payees": ("payees.json", "payee_id"),
    "opg": ("registers/opg.json", "access_code"),
    "probate": ("registers/probate.json", "grant_ref"),
    "dns_feed": ("registers/dns_feed.json", "dns_ref"),
}


def load_json(relative: str) -> list[dict]:
    return json.loads((DATA / relative).read_text(encoding="utf-8"))


def seed(store: DocumentStore, *, cases_file: str = "cases.json", encrypt_needs: bool = True) -> dict[str, int]:
    """Clear the store and load the business data. Returns counts per collection.

    Needs records are encrypted at field level before they reach the store (RC-20).
    """
    from control import fle

    store.clear()
    counts: dict[str, int] = {}
    vault = fle.Vault() if encrypt_needs else None
    for collection, (filename, key) in FILES.items():
        rows = load_json(cases_file if collection == "cases" else filename)
        for row in rows:
            row["_id"] = row[key]
        if collection == "needs" and vault is not None:
            rows = [fle.protect(r, vault) for r in rows]
        if hasattr(store, "put_many"):
            store.put_many(collection, rows)
        else:
            for row in rows:
                store.put(collection, row)
        counts[collection] = len(rows)
    return counts


def seed_canaries(store: DocumentStore) -> int:
    """Place the decoy cases in the store. The control plane knows their ids; agents do not."""
    canaries = load_json("control/canaries.json")
    for c in canaries:
        store.put("cases", {**c, "_id": c["case_id"]})
    return len(canaries)
