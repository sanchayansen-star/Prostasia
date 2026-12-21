"""Every store adapter must pass the same tests (ADR-001). Couchbase runs only with a cluster."""

import os

import mongomock
import pytest

from agent import orchestrator
from backend.seed import seed
from backend.store import SQLiteStore
from backend.stores import MongoStore


def sqlite_store():
    return SQLiteStore(":memory:")


def documentdb_store():
    return MongoStore(client=mongomock.MongoClient())


ADAPTERS = [sqlite_store, documentdb_store]
if os.getenv("COUCHBASE_CONNSTR"):  # pragma: no cover
    from backend.stores import CouchbaseStore

    ADAPTERS.append(CouchbaseStore)


@pytest.fixture(params=ADAPTERS, ids=lambda f: f.__name__)
def any_store(request):
    return request.param()


def test_crud_contract(any_store):
    s = any_store
    s.clear()
    s.put("cases", {"_id": "C1", "status": "WAITING", "holders": ["X", "Y"], "n": 1})
    s.put("cases", {"_id": "C2", "status": "DONE", "holders": ["Y"], "n": 2})
    assert s.get("cases", "C1")["n"] == 1
    assert [d["_id"] for d in s.find("cases", holders="Y")] == ["C1", "C2"]
    assert [d["_id"] for d in s.find("cases", status="DONE")] == ["C2"]
    s.put("cases", {"_id": "C1", "status": "DONE", "holders": [], "n": 3})
    assert s.get("cases", "C1")["n"] == 3
    s.delete("cases", "C2")
    assert s.get("cases", "C2") is None
    with pytest.raises(KeyError):
        s.get("not_a_collection", "x")


def test_whole_workflow_on_each_adapter(any_store):
    seed(any_store)
    summary = orchestrator.run_queue(any_store, cap=4)
    assert all(o.ok for o in summary.worked)
    assert any_store.find("proposals")
