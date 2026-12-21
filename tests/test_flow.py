import sqlite3

from langgraph.checkpoint.sqlite import SqliteSaver

from agent import entitlement, flow, intake
from control.gateway import Gateway


def test_crash_resumes_from_checkpoint_without_redoing_work(store, monkeypatch):
    calls = {"triage": 0, "entitle": 0}
    real_triage, real_run = intake.triage, entitlement.run

    def counting_triage(case):
        calls["triage"] += 1
        return real_triage(case)

    def crash_once(*a, **k):
        calls["entitle"] += 1
        if calls["entitle"] == 1:
            raise RuntimeError("process killed")
        return real_run(*a, **k)

    monkeypatch.setattr(flow.intake, "triage", counting_triage)
    monkeypatch.setattr(flow.entitlement, "run", crash_once)
    saver = SqliteSaver(sqlite3.connect(":memory:", check_same_thread=False))
    app = flow.build(Gateway(store), saver)
    case_id = store.all("cases")[0]["case_id"]
    config = {"configurable": {"thread_id": case_id}}
    try:
        app.invoke({"case_id": case_id, "steps": 0}, config=config)
    except RuntimeError:
        pass
    state = app.invoke(None, config=config)  # resume
    assert state["decision"]
    assert calls["triage"] == 1  # intake was not redone


def test_quarantined_agent_halts_the_case(store):
    from control import killswitch

    killswitch.quarantine(store, "A3", by="test", reason="unit")
    app = flow.build(Gateway(store))
    case_id = store.all("cases")[0]["case_id"]
    state = app.invoke({"case_id": case_id, "steps": 0}, config={"configurable": {"thread_id": "t"}})
    assert "A3 quarantined" in state["halted"]
