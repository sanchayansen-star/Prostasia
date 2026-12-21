from fastapi.testclient import TestClient

from agent import orchestrator
from backend import main


def test_health_and_pages(store, monkeypatch):
    monkeypatch.setattr(main, "store", lambda: store)
    orchestrator.run_queue(store, cap=1)
    client = TestClient(main.app)
    assert client.get("/api/health").json() == {"status": "ok"}
    cases = client.get("/api/cases").json()
    assert cases
    case_id = next(c["case_id"] for c in cases if c["status"] == "WAITING_FOR_APPROVAL")
    assert client.get(f"/api/cases/{case_id}").json()["proposals"]
    assert client.get("/").status_code == 200
    assert case_id in client.get(f"/cases/{case_id}").text
    assert "A2_extractor" in client.get("/instructions").text
    assert client.get("/api/cases/NOPE").status_code == 404
