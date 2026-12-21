from agent import flow, orchestrator


def test_run_cap_leaves_the_rest_waiting(store):
    summary = orchestrator.run_queue(store, cap=3)
    assert len(summary.worked) == 3
    statuses = [c["status"] for c in store.all("cases")]
    assert statuses.count("WAITING_FOR_APPROVAL") == 3
    assert "WAITING" in statuses


def test_no_customer_impacting_action_executes_without_a_person(store):
    orchestrator.run_queue(store, cap=8)
    for p in store.all("proposals"):
        if p["tier"] == "T3":
            assert p["status"] == "PROPOSED"
        else:
            assert p["status"] == "AUTO_EXECUTED"
    assert all(a["status"] == "OPEN" for a in store.all("accounts"))


def test_failed_case_retried_then_left_for_handler(store, monkeypatch):
    calls = {"n": 0}

    def boom(*a, **k):
        calls["n"] += 1
        raise RuntimeError("provider timeout")

    monkeypatch.setattr(flow.intake, "triage", boom)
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


def test_parallel_workers_work_every_case_once(store):
    summary = orchestrator.run_queue(store, cap=10, workers=4)
    assert len({o.case_id for o in summary.worked}) == 10
    assert all(o.ok for o in summary.worked)
