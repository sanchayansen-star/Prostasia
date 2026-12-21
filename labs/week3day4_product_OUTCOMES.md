# Outcomes for customers in vulnerable circumstances

From the Consumer Duty Champion.

## Why

PRIN 2A.9.10R requires us to identify groups of customers who get different outcomes. The FCA found most firms couldn't show this, and that committee reports had numbers but no commentary.

## What we want

1. **The outcomes mart.** Over `data/outcomes/history.json` (900 synthetic closed cases), queryable with SQL (DuckDB locally, Athena on AWS).
2. **The parity test.** For each outcome (contacts, repeat-information events, documents re-requested, days to settle, days to authority, days to essential funds, complaints, attorney channel availability), the ratio for customers with a recorded need against everyone else, overall and by FG21/1 driver, with bootstrap confidence intervals. Alert when the ratio exceeds 1.20 and the interval excludes 1.0.
3. **A8 Outcomes Analyst.** Drafts committee commentary from the numbers only: headline, material gaps, hypotheses, what to watch.
4. **An outcomes page** in the workbench and `uv run -m cli outcomes`.

## What done looks like

- Tests: the parity test finds the gaps in the health and capability cohorts and none for life-event contacts; the commentary cites PRIN 2A.9.10R.

## Planning

Write the plan to `docs/PLAN_OUTCOMES.md`. Reference build: `week3day7-end`.
