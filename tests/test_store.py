from backend.store import SQLiteStore


def test_put_get_find_delete():
    s = SQLiteStore(":memory:")
    s.put("cases", {"_id": "C1", "status": "WAITING", "tags": ["a", "b"]})
    assert s.get("cases", "C1")["status"] == "WAITING"
    assert len(s.find("cases", tags="a")) == 1
    assert s.find("cases", status="DONE") == []
    s.delete("cases", "C1")
    assert s.get("cases", "C1") is None


def test_seed_keeps_answer_key_out(store):
    assert store.all("cases")
    assert all("decision" not in c for c in store.all("cases"))
    assert all(c["status"] != "CANARY" for c in store.all("cases"))
