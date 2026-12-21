# Plan: the harness

Source: `docs/HARNESS.md`.

## Phase 1: Instructions as files
- `agent/instructions/A1_intake.md` and the others, loaded at run time; written from the manual, never from `data/evals/`.
- [x] The `/instructions` page shows them; changing a file changes the next run

## Phase 2: Retrieval
- `agent/retrieval.py`: BM25 and a hashed-vector index over `context/bank_procedures.md` sections, fused with Reciprocal Rank Fusion.
- A4 cites only sections it retrieved or the rules engine named.
- [x] Test: retrieval returns the expected section

## Phase 3: A fresh subagent per case
- Each case gets new agent instances and a `CaseTools` bound to its case id; tools take no case id argument, so nothing can reach another case and nothing carries over.
- [x] `CaseTools(store, case_id, agent_id)` is created per case in the orchestrator

## Phase 4: Retries, the run cap and ordering
- Retries with exponential backoff (tenacity) around model calls. A case that fails is retried once, then marked `NEEDS_HANDLER` with the reason.
- `--cap N`; J3 first, then oldest notification first. A run summary with model calls, tokens and cost.
- [x] Tests: cap respected; urgent first; a failing case retried then left for a person while the rest finish
- [x] `uv run -m cli check` green
