from agent import orchestrator


def test_run_cap_leaves_the_rest_waiting(store):
    summary = orchestrator.run_queue(store, cap=3)
    assert len(summary.worked) == 3
    statuses = [c["status"] for c in store.all("cases")]
    assert statuses.count("WAITING_FOR_APPROVAL") == 3
    assert "WAITING" in statuses


def test_nothing_executes_proposals_only(store):
    orchestrator.run_queue(store, cap=5)
    assert all(p["status"] == "PROPOSED" for p in store.all("proposals"))
    assert all(a["status"] == "OPEN" for a in store.all("accounts"))


def test_failed_case_retried_then_left_for_handler(store, monkeypatch):
    calls = {"n": 0}

    def boom(*a, **k):
        calls["n"] += 1
        raise RuntimeError("provider timeout")

    monkeypatch.setattr(orchestrator.intake, "triage", boom)
    case_id = orchestrator.waiting(store)[0]
    summary = orchestrator.run_queue(store, cap=1)
    assert calls["n"] == 2
    assert store.get("cases", case_id)["status"] == "NEEDS_HANDLER"
    assert not summary.worked[0].ok


def test_urgent_cases_first(store):
    order = orchestrator.waiting(store)
    journeys = [store.get("cases", c)["journey"] for c in order]
    first_routine = next(i for i, j in enumerate(journeys) if j != "J3_URGENT_ACCESS")
    assert all(j != "J3_URGENT_ACCESS" for j in journeys[first_routine:])
