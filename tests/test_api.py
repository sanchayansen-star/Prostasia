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


def test_maker_checker_through_the_api(store, monkeypatch):
    monkeypatch.setattr(main, "store", lambda: store)
    orchestrator.run_queue(store)
    client = TestClient(main.app)
    release = next(p for p in store.all("proposals") if p["action"] == "RELEASE_FUNDS_TO_EXECUTOR"
                   and p["params"]["amount_pence"] > 1_000_000)
    pid = release["proposal_id"]
    denied = client.post(f"/api/proposals/{pid}/approve", json={"colleague_id": "COL-01"})
    assert denied.status_code == 403  # over £10,000 with one approver: Cedar refuses
    hold = next(p for p in store.find("proposals", case_id=release["case_id"]) if p["action"] == "HOLD_SOLE_ACCOUNTS")
    assert client.post(f"/api/proposals/{hold['proposal_id']}/approve",
                       json={"colleague_id": "COL-01"}).status_code == 200
    ok = client.post(f"/api/proposals/{pid}/approve",
                     json={"colleague_id": "COL-01", "second_colleague_id": "COL-10"})
    assert ok.status_code == 200
    assert all(store.get("accounts", a)["status"] == "CLOSED" for a in release["params"]["account_ids"])
    assert client.post(f"/api/proposals/{pid}/approve", json={"colleague_id": "COL-01"}).status_code == 409
    assert client.get("/api/control").json()["ledger_ok"]
    assert client.get("/control").status_code == 200
