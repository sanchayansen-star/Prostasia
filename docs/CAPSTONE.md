# Ready for a pilot

From the Accountable Senior Manager (SMF), with Model Risk.

## What we want

1. **Staged autonomy.** S0 shadow, S1 assist, S2 limited T2, with promotion on evidence (300+ shadow cases and release gates for S1; two stable weeks, parity not worse and SMF sign-off for S2) and automatic demotion on a canary hit, an L2 event, a Kavach quarantine, or a ledger that does not verify against the pinned gateway key. There is no stage at which an agent executes a T3 action.
2. **The release-gate report.** `uv run -m cli gates` runs every eval set, the red team and the Kavach probes, and writes `docs/reports/RELEASE_GATES.md` for the second line, with Kavach false blocks and ledger signing per set.
3. **The workbench, complete.** Evidence links on every proposal, the outcomes page and the control page.

## What done looks like

- Tests for promotion and demotion.
- `docs/reports/RELEASE_GATES.md` shows every gate passed on the stub.
- `docs/STATUS.md` describes the finished product.

## Planning

Write the plan to `docs/PLAN_CAPSTONE.md`. Reference build: `week3day7-end`.
