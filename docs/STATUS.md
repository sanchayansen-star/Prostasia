# Status

## Built so far

The product skeleton: a FastAPI app with a health check (`backend/main.py`), an agent entry point that reports its provider (`agent/__main__.py`), and the course CLI with `check` and `generate`.

The data, the manual, the servicing rules and the Cedar policies are in place in `data/` and `context/`.

## How to run

```bash
uv sync
uv run -m agent                 # prints the provider; the agents arrive with the pilot
uv run -m cli check             # ruff and pytest
uv run -m cli generate          # regenerate the synthetic data from its seed
```

## Next

Week 1 Day 4: the pilot, from `docs/SPEC.md`.
