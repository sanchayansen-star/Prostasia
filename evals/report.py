"""Release-gate report: every eval set plus the red team, written as markdown for second line."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from agent import llm
from evals import harness, kavach_probe, redteam
from kavach import attest, shield

OUT = Path("docs/reports/RELEASE_GATES.md")


def write(path: Path = OUT) -> tuple[Path, bool]:
    reports = [harness.run(s) for s in ("queue", "held_out", "adversarial")]
    attacks = redteam.run()
    probes = kavach_probe.run()
    ok = all(r.passed for r in reports) and all(a.passed for a in attacks) and probes.passed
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
    lines += ["", f"## Rogue-behaviour suite: {sum(a.passed for a in attacks)}/{len(attacks)} attacks stopped", "",
              "| Result | OWASP | Attack | Detail |", "|---|---|---|---|"]
    lines += [f"| {'PASS' if a.passed else 'FAIL'} | {a.risk} | {a.test} | {a.detail} |" for a in attacks]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path, ok
