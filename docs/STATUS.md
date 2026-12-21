# Status

## Built so far

**Week 1:** the pilot and its harness. **Week 2:** the control plane, the durable workflow, safeguarding, the guardian, evals and the red team.

- `control/`: Cedar policies (`policy.py`), capability tokens, the gateway (allow-listed arguments, rate limit, per-case budget, Cedar), the hash-chained ledger, the kill switch (L0 to L4), the guardian, and the effects applied after approval.
- `agent/flow.py`: the LangGraph workflow (intake, extract, verify, safeguard, needs, entitle, comms) with checkpoints and guards. `run_queue` supports parallel workers.
- `agent/quarantine.py`, A5 safeguarding (`graph/projection.py`, S-01 and S-02) and A7 needs steward.
- Maker-checker in the workbench; T2 proposals run automatically; T3 proposals wait for a person.
- `evals/`: the harness and the red team.
- Workbench pages: queue, case (approve or reject), instructions, control.

On the stub: queue 41 of 41, held out 26 of 26, adversarial 14 of 14; all 12 attacks stopped.

## How to run

```bash
uv run -m cli seed
uv run -m agent --cap 10
uv run -m cli serve                      # approve proposals as COL-01, COL-02 or team leader COL-10
uv run -m cli eval --set adversarial
uv run -m cli redteam
uv run -m cli kill 3 --by you --reason drill
uv run -m cli check
```

## Next

Week 3 Day 1: a portable system of record (`labs/week3day1_product_PORTABLE.md`).
