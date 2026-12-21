# The agents' harness

From the Head of Bereavement and Third-Party Services, with our engineering lead.

## Where we are

The pilot (`docs/STATUS.md`) prepares cases, but our code does a lot of the organising and a failure on one case can leave it stuck. Before we add controls in Week 2, we want the agents' working arrangements to be solid.

## What we want

1. **Instructions we can read and version.** Each agent's instructions live in their own file (`agent/instructions/A1_intake.md` and so on), loaded at run time and shown read-only in the workbench. Write them from the manual, never from `data/evals/`.
2. **The manual, looked up the way a specialist would.** A4 retrieves the sections it needs (hybrid BM25 and vector search with Reciprocal Rank Fusion) instead of being handed the whole manual, and may cite only sections it retrieved or the rules engine named.
3. **A fresh start for each case.** Each case is worked by agents with a clean context. Nothing from one family's case can reach another's.
4. **Problems put right automatically.** Model calls retry with backoff. A case that fails goes back in the queue; a case that fails twice is left for a person. One bad case never stops the run.
5. **Runs we can cap and order.** `uv run -m agent --cap 5` works five cases, urgent journeys (J3) first, then oldest first. `uv run -m agent CASE-0007` works one case. The run ends with a summary and the model cost.
6. **A typed answer every time.** Every model answer is forced through a tool whose schema is the Pydantic model, validated before use.

## What stays the same

Agents never act. The rules engine decides. Tests never call a model.

## What done looks like

- `uv run -m cli check` is green, with tests for: the run cap, urgent-first ordering, a failed case retried then left for a person, and retrieval returning the right section for a known question.
- After `uv run -m cli seed`, `uv run -m agent --cap 5` works five cases on the stub and prints a summary with cost.
- `docs/STATUS.md` describes the product as it now is.

## Planning

Follow `docs/PROCESS.md`, writing the plan to `docs/PLAN_HARNESS.md`. Reference build: `week1day7-end`.
