# Process

`uv sync` installs everything. `uv run -m cli check` runs ruff and pytest.

## Planning

When asked to plan, as in "Please plan the pilot", write the plan to `docs/PLAN.md` (or `docs/PLAN_<NAME>.md` for a later brief) and write no code.

- Split the work into phases, usually four to six, each building on the last.
- Give each phase success criteria you can check yourself: tests that pass, commands and their output, pages that load. Write each as a checkbox.
- Call out anything that touches money, accounts, customer contact or sensitive data, and how the design keeps a person in control of it.
- Then stop and wait.

## Implementing

When asked to implement the plan, build every phase in order. For each phase:

1. Build it, with tests.
2. Check every success criterion and fix what fails.
3. Tick off its criteria in the plan and update `docs/STATUS.md`.
4. Commit.

When the last phase is done, run `uv run -m cli check` and report the result.

## Rules

- Tests never call a model; they use `PROSTASIA_PROVIDER=stub`.
- Never use `git commit --no-verify`, lower a threshold, disable a rule or exclude a file to get a green run. If a rule looks wrong, stop and ask.
- Keep `docs/STATUS.md` up to date.
- Never push.
- Don't open `data/evals/` or `data/control/` unless you are building `evals/` or `control/`.
- Everything must work on Windows: use `uv run` commands and Python scripts, not shell scripts.
