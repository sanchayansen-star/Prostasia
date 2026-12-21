# Working with a coding agent

You are the forward deployed engineer; the agent is your team. The pattern is always the same:

1. **The brief.** The customer's need is in `docs/`. For later builds, copy the day's brief from `labs/` into `docs/` ("Please copy labs/week2day3_product_CONTROL.md to docs/CONTROL.md").
2. **Plan.** "Please plan the control plane in docs/CONTROL.md." The agent writes `docs/PLAN_CONTROL.md` and stops.
3. **Review.** Read the plan as if you'd be accountable for it, because you are. Does every phase have checks you can see? Is there anything that lets an agent act without a person? Ask for changes.
4. **Implement.** "Please implement the plan for the control plane." The agent builds phase by phase, checks its own work, and commits.
5. **Check.** `uv run -m cli check`, then try it yourself: run the agents, open the workbench.

## Habits that help

- Keep the agent on one build at a time. Start a fresh session for each build day.
- When it goes off course, stop it early and point at the document it missed.
- Ask "how did you check that?" whenever a claim matters.
- Never accept a green run that was bought by lowering a threshold or skipping a test. `AGENTS.md` forbids this; hold the agent to it.
- If you're stuck, the `-end` branches are the reference. Ask the agent to compare: "What does week2day7-end do differently in control/gateway.py?"
