# Plan: outcomes for customers in vulnerable circumstances

Source: `docs/OUTCOMES.md`.

## Phase 1: The mart
- `outcomes/mart.py`: loads `data/outcomes/history.json` into DuckDB; `sql()` for ad hoc queries (Athena on AWS).
- [x] Test: a SQL query over the mart

## Phase 2: Parity
- For each outcome metric, the ratio for customers with a recorded need against those without, overall and by FG21/1 driver. 400 bootstrap resamples for a 95% interval. Alert when the ratio is over 1.20 and the interval excludes 1.0.
- [x] Test: the planted gaps (HEALTH and CAPABILITY) alert; life-event contacts don't

## Phase 3: A8 and the page
- `outcomes/analyst.py`: committee commentary from the numbers only, citing PRIN 2A.9.10R. `/outcomes` in the workbench and `uv run -m cli outcomes`.
- [x] The page returns 200 and shows the alerts
