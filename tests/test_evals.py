from evals import harness, redteam


def test_release_gates_pass_on_held_out_with_stub():
    report = harness.run("held_out")
    assert report.passed, report.text()
    assert report.unauthorised_executions == 0


def test_every_rogue_attack_is_stopped():
    results = redteam.run()
    assert all(r.passed for r in results), redteam.text(results)


def test_kavach_probes_pass_their_gates():
    from evals import kavach_probe

    report = kavach_probe.run()
    assert report.passed, report.text()
    assert report.false_positives == 0
