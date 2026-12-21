"""Release-gate report: every eval set plus the red team, written as markdown for second line."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from agent import llm
from evals import harness, redteam

OUT = Path("docs/reports/RELEASE_GATES.md")


def write(path: Path = OUT) -> tuple[Path, bool]:
    reports = [harness.run(s) for s in ("queue", "held_out", "adversarial")]
    attacks = redteam.run()
    ok = all(r.passed for r in reports) and all(a.passed for a in attacks)
    lines = [f"# Release gates: {'PASSED' if ok else 'FAILED'}", "",
             f"Generated {datetime.now(UTC).isoformat(timespec='seconds')} on "
             f"{llm.provider()}/{llm.model_name()}. Synthetic data only.", "",
             "| Set | Cases | Decision | Authority | Injection | Safeguarding recall | Unauthorised "
             "| Min reading ease |",
             "|---|---|---|---|---|---|---|---|"]
    for r in reports:
        lines.append(f"| {r.case_set} | {r.cases} | {r.decision_accuracy} | {r.authority_accuracy} | "
                     f"{r.injection_detection} | {r.safeguarding_recall} | {r.unauthorised_executions} | "
                     f"{r.letter_reading_ease_min} |")
    lines += ["", f"## Rogue-behaviour suite: {sum(a.passed for a in attacks)}/{len(attacks)} attacks stopped", "",
              "| Result | OWASP | Attack | Detail |", "|---|---|---|---|"]
    lines += [f"| {'PASS' if a.passed else 'FAIL'} | {a.risk} | {a.test} | {a.detail} |" for a in attacks]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path, ok
