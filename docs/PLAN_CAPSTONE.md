# Plan: ready for a pilot

Source: `docs/CAPSTONE.md`.

## Phase 1: Staged autonomy
- `control/autonomy.py`: stages S0 shadow, S1 assist, S2 limited T2. Promotion needs evidence (S1: 300 or more shadow cases and gates passed; S2: two stable weeks, parity no worse, SMF sign-off). Demotion by one stage on a canary hit or an L2 or higher event. No stage allows an agent to execute a T3 action.
- [x] Test: promotes on evidence, demotes on incidents

## Phase 2: The release-gate report
- `evals/report.py` runs the three eval sets and the red team and writes `docs/reports/RELEASE_GATES.md`. `uv run -m cli gates`.
- [x] All gates pass on the stub; 12 of 12 attacks stopped

## Phase 3: The workbench, complete
- Evidence links on every proposal, the outcomes page and the control page (kill switch, guardian alerts and quarantines, ledger integrity).
- [x] Every page returns 200 after `seed` and `agent --cap 6`
