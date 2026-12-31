"""Action contracts end to end (H8): run the queue, approve every proposal in review order through the
API (signed approvals in the demo build), then verify every contract and receipt.

Gates: every proposal executes (none refused, none stale in review order), every execution has a
receipt, and every contract and receipt verifies with the pinned gateway key.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class SweepReport:
    proposals: int
    executed: int
    refused: list[dict] = field(default_factory=list)
    verify: dict = field(default_factory=dict)

    @property
    def passed(self) -> bool:
        return not self.refused and self.verify.get("ok", False)


def run() -> SweepReport:
    from fastapi.testclient import TestClient

    from agent import orchestrator
    from backend import main
    from backend.seed import seed
    from backend.store import SQLiteStore
    from control import contracts

    store = SQLiteStore(":memory:")
    seed(store)
    orchestrator.run_queue(store)
    original = main.store
    main.store = lambda: store
    try:
        client = TestClient(main.app)
        executed, refused = 0, []
        for case in store.all("cases"):
            for p in client.get(f"/api/cases/{case['case_id']}").json()["proposals"]:
                if p["status"] != "PROPOSED":
                    continue
                big = p["params"].get("amount_pence", 0) > 1_000_000 or case.get("safeguarding_flag")
                r = client.post(f"/api/proposals/{p['proposal_id']}/approve",
                                json={"colleague_id": "COL-01", "second_colleague_id": "COL-10" if big else ""})
                if r.status_code == 200:
                    executed += 1
                else:
                    refused.append({"proposal_id": p["proposal_id"], "action": p["action"], "status": r.status_code})
        return SweepReport(len(store.all("proposals")), executed, refused, contracts.verify_all(store))
    finally:
        main.store = original
