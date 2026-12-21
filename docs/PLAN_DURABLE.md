# Plan: durable cases

Source: `docs/DURABLE.md`.

## Phase 1: The workflow as a graph
- `agent/flow.py`: a LangGraph `StateGraph` with nodes intake, extract, verify, safeguard, needs, entitle, comms, in that fixed order. Each node mints a token for its agent and uses `CaseTools` through the gateway.
- [x] `uv run -m agent CASE-0001` runs through the graph

## Phase 2: Checkpoints
- A SQLite checkpointer under `.prostasia/`, keyed by case id. A crashed run resumes from the last completed node.
- [x] Test: a crash in the entitlement node resumes without re-running intake

## Phase 3: Guards
- Before each node: kill-switch level, quarantine, and a step budget (12). A failed guard leaves the case for a person with the reason.
- [x] Test: a quarantined agent halts the case

## Phase 4: Parallel workers and the person's step
- `run_queue(workers=4)` with a thread pool; each case is claimed before it is worked.
- Proposals wait in the store for approval in the workbench, not in the graph.
- [x] Test: parallel workers work every case once
