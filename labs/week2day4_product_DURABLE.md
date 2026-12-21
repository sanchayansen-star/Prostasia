# Durable cases

From the Head of Bereavement and Third-Party Services, with our engineering lead.

## Why

Cases wait: for a grant, a specialist, a second approver. Runs get interrupted. We can't have a case half-done and forgotten, or done twice.

## What we want

1. **The workflow as a state machine.** The agents run as a fixed LangGraph graph: intake, extract, verify, (from Day 6: safeguard, needs), entitle, communicate. The graph, not a model, decides what runs next.
2. **Checkpoints.** State is saved after every node (SQLite checkpointer). A run that dies resumes from the last checkpoint without redoing finished work.
3. **Guards on every node.** Before each node: the kill-switch level, whether the agent is quarantined, and a step budget. If any fails, the case goes to a person with the reason recorded.
4. **Parallel workers.** `run_queue(workers=4)` works cases in parallel; each case is worked once.
5. **People approve in the workbench, not in the graph.** Proposals wait in the store, so a specialist can approve days later from any machine.

## What done looks like

- Tests: a crash in the entitlement node resumes without re-running intake; a quarantined agent halts the case with the reason; parallel workers work every case once.
- `docs/STATUS.md` describes the workflow.

## Planning

Write the plan to `docs/PLAN_DURABLE.md`. Reference build: `week2day7-end`.
