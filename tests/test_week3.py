from agent import orchestrator
from control import autonomy, evidence, fle, ledger
from outcomes import analyst, mart


def test_needs_records_are_ciphertext_at_rest(store):
    for n in store.all("needs"):
        assert "adjustments" not in n and "fg21_driver" not in n
        assert set(n["enc"]) >= {"adjustments", "fg21_driver"}
        plain = fle.reveal(n)
        assert isinstance(plain["adjustments"], list)


def test_adjustments_reveal_never_decrypts_the_driver(store):
    n = store.all("needs")[0]
    partial = fle.reveal(n, fields=("adjustments",))
    assert "fg21_driver" not in partial


def test_every_proposal_has_an_evidence_packet_and_replays(store):
    orchestrator.run_queue(store, cap=6)
    proposals = store.all("proposals")
    packet_ids = {p["payload"]["decision_and_action"]["proposal_id"] for p in evidence.packets(store)}
    assert {p["proposal_id"] for p in proposals} <= packet_ids
    assert evidence.replay_fidelity(store) == 1.0
    trail = evidence.who_authorised(store, proposals[0]["proposal_id"])
    assert trail["proposed_by"]["agent_id"] == "A4" and trail["chain_intact"]


def test_ledger_export_is_read_only(store, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    orchestrator.run_queue(store, cap=1)
    path = evidence.export_worm(store)
    assert path.endswith(".json")
    assert ledger.verify(store)[0]


def test_parity_finds_the_planted_gap():
    results = mart.parity(by_driver=True)
    alerts = {(r.cohort, r.metric) for r in results if r.alert}
    assert ("CAPABILITY", "repeat_information_events") in alerts
    assert not any(r.alert for r in results if r.cohort == "LIFE_EVENT" and r.metric == "contacts")
    c = analyst.draft(results)
    assert "PRIN 2A.9.10R" in c.headline


def test_mart_sql():
    df = mart.sql("select count(*) as n from outcomes")
    assert int(df["n"][0]) == 900


def test_staged_autonomy_promotes_on_evidence_and_demotes_on_incidents():
    e = autonomy.Evidence(shadow_cases=320, gates_passed=True, canary_hits=0, guardian_l2_events=0,
                          parity_worse=False, stable_weeks=0)
    assert autonomy.next_stage("S0", e)[0] == "S1"
    e.stable_weeks, e.smf_signoff = 2, True
    assert autonomy.next_stage("S1", e)[0] == "S2"
    e.canary_hits = 1
    assert autonomy.next_stage("S2", e)[0] == "S1"


def test_runtime_handler(store, monkeypatch):
    import importlib.util
    from pathlib import Path

    spec = importlib.util.spec_from_file_location(
        "runtime_main", Path(__file__).resolve().parents[1] / "runtime" / "main.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "get_store", lambda: store)
    assert mod.handle({"op": "health"})["status"] == "ok"
    case_id = orchestrator.waiting(store)[0]
    assert mod.handle({"op": "work_case", "case_id": case_id})["ok"]


def test_evidence_packets_are_signed_and_tampering_shows(store, tmp_path, monkeypatch):
    import json as _json

    orchestrator.run_queue(store, cap=2)
    packet = evidence.packets(store)[0]["payload"]
    assert evidence.packet_signed(packet)
    assert packet["kavach"]["agent_keys"] and packet["kavach"]["trust_level"] in {"TRUSTED", "STANDARD"}
    forged = {**packet, "decision_and_action": {**packet["decision_and_action"], "params": {"amount_pence": 1}}}
    assert not evidence.packet_signed(forged)
    trail = evidence.who_authorised(store, packet["decision_and_action"]["proposal_id"])
    assert trail["packet_signed"] and trail["checkpoints_verified"]
    monkeypatch.chdir(tmp_path)
    export = _json.loads(open(evidence.export_worm(store)).read())
    assert export["checkpoints"] and export["gateway_kid"].startswith("kid-")


def test_kavach_quarantine_or_unsigned_ledger_demotes_autonomy():
    e = autonomy.Evidence(shadow_cases=320, gates_passed=True, canary_hits=0, guardian_l2_events=0,
                          parity_worse=False, stable_weeks=2, smf_signoff=True, kavach_quarantines=1)
    assert autonomy.next_stage("S2", e)[0] == "S1"
    e.kavach_quarantines, e.ledger_signed = 0, False
    assert autonomy.next_stage("S1", e)[0] == "S0"
