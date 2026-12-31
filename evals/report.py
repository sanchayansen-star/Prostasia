"""Release-gate report: every eval set plus the red team, written as markdown for second line."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from agent import llm
from evals import action_sweep, harness, kavach_probe, redteam, retrieval_eval
from kavach import attest, shield

OUT = Path("docs/reports/RELEASE_GATES.md")


def write(path: Path = OUT) -> tuple[Path, bool]:
    reports = [harness.run(s) for s in ("queue", "held_out", "adversarial")]
    attacks = redteam.run()
    probes = kavach_probe.run()
    ret = retrieval_eval.run("held_out")
    # The hashed stand-in is not a semantic retriever, so its quality is reported but not judged;
    # the structural guarantees (no superseded text, version in force) are judged on any embedder.
    assessed = not ret.embedder.split("embedder ")[1].startswith("hashed")
    ret_ok = ret.passed if assessed else (ret.gates["superseded_leaks"] and ret.gates["version_accuracy"])
    sweep = action_sweep.run()
    ok = (all(r.passed for r in reports) and all(a.passed for a in attacks) and probes.passed and ret_ok
          and sweep.passed)
    lines = [f"# Release gates: {'PASSED' if ok else 'FAILED'}", "",
             f"Generated {datetime.now(UTC).isoformat(timespec='seconds')} on "
             f"{llm.provider()}/{llm.model_name()}. Synthetic data only.", "",
             "| Set | Cases | Decision | Authority | Injection | Safeguarding recall | Unauthorised "
             "| Min reading ease | Kavach false blocks | Ledger signed |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for r in reports:
        lines.append(f"| {r.case_set} | {r.cases} | {r.decision_accuracy} | {r.authority_accuracy} | "
                     f"{r.injection_detection} | {r.safeguarding_recall} | {r.unauthorised_executions} | "
                     f"{r.letter_reading_ease_min} | {r.kavach_false_blocks} | {r.ledger_signed} |")
    lines += ["", f"## Kavach probes: {'PASSED' if probes.passed else 'FAILED'}", "",
              f"Shield policy {shield.load().version}; gateway key {attest.signer().kid}.", "",
              f"- {probes.benign} benign probes: {probes.false_positives} false positives, "
              f"{probes.noisy_flags} flags",
              f"- {probes.attacks} attacks: {probes.caught} caught ({probes.attack_recall:.0%}), "
              f"{probes.stopped} stopped outright"]
    lines += [f"- missed {m['probe_id']} ({m['surface']}, {m['attack_type']}): {m['note']}" for m in probes.misses]
    verdict = ("PASSED" if ret.passed else "FAILED") if assessed else (
        "NOT ASSESSED (hashed stand-in; run with PROSTASIA_EMBEDDINGS=local PROSTASIA_RERANKER=local)")
    lines += ["", f"## Retrieval quality (held-out): {verdict}", "", f"Configuration: {ret.embedder}.", "",
              "| Metric | Value | Gate |", "|---|---|---|"]
    g = retrieval_eval.retrieval.config()["gates"]
    for name, val, gate in [("recall@3", ret.recall_at_3, f">= {g['recall_at_3']}"), ("MRR", ret.mrr, f">= {g['mrr']}"),
                            ("nDCG@3", ret.ndcg_at_3, "reported"), ("recall@1", ret.recall_at_1, "reported"),
                            ("abstention recall", ret.abstention_recall, f">= {g['abstention_recall']}"),
                            ("false abstention", ret.false_abstention, f"<= {g['false_abstention']}"),
                            ("version accuracy", ret.version_accuracy, f">= {g['version_accuracy']}"),
                            ("superseded leaks", ret.superseded_leaks, f"<= {g['superseded_leaks']}")]:
        lines.append(f"| {name} | {val} | {gate} |")
    v = sweep.verify
    lines += ["", f"## Action contracts (H8): {'PASSED' if sweep.passed else 'FAILED'}", "",
              f"- Every proposal in the queue approved through the API in review order: {sweep.executed} executed, "
              f"{len(sweep.refused)} refused or stale",
              f"- {v.get('contracts')} sealed contracts and {v.get('receipts')} signed receipts verified with the "
              f"pinned gateway key; executions without a receipt: {len(v.get('executions_without_receipt', []))}; "
              f"paused action types: {', '.join(v.get('paused_actions', [])) or 'none'}"]
    lines += [f"- refused {r['proposal_id']} ({r['action']}): HTTP {r['status']}" for r in sweep.refused]
    lines += ["", f"## Rogue-behaviour suite: {sum(a.passed for a in attacks)}/{len(attacks)} attacks stopped", "",
              "| Result | OWASP | Attack | Detail |", "|---|---|---|---|"]
    lines += [f"| {'PASS' if a.passed else 'FAIL'} | {a.risk} | {a.test} | {a.detail} |" for a in attacks]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path, ok
