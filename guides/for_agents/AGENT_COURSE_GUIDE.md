# The course, for coding agents

Read this when the student asks about the course: what a day covers, what they should have done, or what comes next. Then read the guide for the week.

## Shape

21 days, three weeks of seven. Each day has a notebook (`setup/setup.ipynb` for Day 1, then `labs/weekNdayM.ipynb`). Build days also have a brief in `labs/`, which the student copies into `docs/` and builds with you (plan, review, implement). Reference builds: `week1day7-end`, `week2day7-end`, `week3day7-end`.

| Week | Theme | Builds |
|---|---|---|
| 1 | Become an AI Engineer | the pilot (Day 4, from `docs/SPEC.md`); the harness (Day 7) |
| 2 | Become an AI Architect | control plane (Day 10); durable workflow (Day 11); guardian, safeguarding, evals, red team (Day 13); Kavach Zero Trust layer (Day 14) |
| 3 | Become an AI FDE | portable store (Day 15); encryption (Day 16); evidence (Day 17); outcomes (Day 18); runtime (Day 19); capstone (Day 21) |

## How to help

- Explain concepts in terms of Prostasia: a bereavement case, an attorney, a release of funds.
- When the student runs a lab cell that needs a build they haven't done, say which build day it needs and offer to help them build it, or to check out the reference branch.
- When asked "what should I have by now?", compare their tree with the relevant `-end` branch using `git diff --stat`.
- Don't do the exercises for them unless they ask. Offer a hint first.
- Never change `data/evals/`, `data/control/`, a threshold or a test to make something pass.

## Providers and cost

Labs use `LAB_PROVIDER`; the product uses `PROSTASIA_PROVIDER`. Both default to `stub`. If the student is worried about cost, remind them everything runs on `stub` and `noisy`, and that `openrouter/free` is free.
