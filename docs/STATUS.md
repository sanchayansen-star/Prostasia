# Status

## Built so far

**The pilot (Week 1 Day 4) and the harness (Week 1 Day 7).**

- `backend/store.py`: a JSON document store on SQLite, shared by the agents and the workbench.
- `backend/seed.py`: loads Thamesbridge's records (never `data/evals/` or `data/control/`).
- `agent/`: A1 intake, A2 extractor, A3 verifier, A4 entitlement (rules engine decides, model explains with citations), A6 communications. Instructions in `agent/instructions/`. Retrieval over the manual. A fresh set of agents per case, retries, a run cap, urgent cases first.
- `backend/main.py`: the read-only workbench: queue, case pages, instructions.
- Every agent output is a Pydantic model. Agents only propose.

On the stub provider, 38 of 41 queue cases match the specialists' decisions. The 3 misses are attorney-misuse cases that need safeguarding checks (Week 2).

## How to run

```bash
uv run -m cli seed            # reset and load the data
uv run -m agent --cap 5       # work five cases, urgent first
uv run -m agent CASE-0007     # work one case
uv run -m cli serve           # http://localhost:8000
uv run -m cli check           # ruff and pytest
```

## Next

Week 2 Day 3: the control plane (`labs/week2day3_product_CONTROL.md`).
