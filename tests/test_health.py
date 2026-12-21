"""The skeleton's tests: the service starts, and the synthetic data is complete and consistent."""

import json
from pathlib import Path

from fastapi.testclient import TestClient

from backend.main import app

DATA = Path(__file__).resolve().parents[1] / "data"


def test_health():
    response = TestClient(app).get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_data_is_present():
    cases = json.loads((DATA / "cases.json").read_text())
    labels = json.loads((DATA / "evals" / "labels.json").read_text())
    assert len(cases) == 41
    assert {c["case_id"] for c in cases} == {lab["case_id"] for lab in labels}


def test_every_document_reference_resolves():
    cases = json.loads((DATA / "cases.json").read_text())
    docs = {d["doc_id"] for d in json.loads((DATA / "documents.json").read_text())}
    for case in cases:
        assert set(case["document_ids"]) <= docs, case["case_id"]
