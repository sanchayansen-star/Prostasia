# Prostasia

## The context

You're working with a student taking a 21-day forward deployed engineering course built around Prostasia. You and the student are building the product together and running the labs. The student may be on Windows (PowerShell) or macOS/Linux: give commands that work on their system, and prefer `uv run` commands, which work everywhere.

## Prostasia

Thamesbridge Bank is a fictional UK bank. Its Bereavement and Third-Party Services team handles deaths, powers of attorney and urgent access to funds. Over three weeks we build them an agentic case-handling system with a control plane that makes it impossible for an agent to take a customer-impacting action without a person. In Week 3 it goes to AWS on AgentCore with Amazon DocumentDB.

**All data is synthetic.** Never add real personal data to this repo.

### Start here

Before you plan, build or change anything in the product, or answer questions about it, read each of these in full:

1. `docs/SPEC.md`: what the business needs (the pilot)
2. `docs/TECH_STACK.md`: the technology choices
3. `docs/CODE_STANDARDS.md`: how to write the code
4. `docs/PROCESS.md`: how to plan, build and check the work
5. `docs/BRAND.md`: the workbench's look
6. `docs/STATUS.md`: what is built and how to run it; `docs/END_TO_END.md` walks one case through every step
7. Any `docs/<NAME>.md` brief the student has copied in for the current build day, and its plan `docs/PLAN_<NAME>.md`

### Your role

The documents in `docs/` are the customer's. The spec comes from Thamesbridge's Head of Bereavement and Third-Party Services; later briefs from the people who asked for each piece of work. The student is the forward deployed engineer and directs the work; you are their coding agent. Write plans the student can review, explaining what each phase builds and why. Explain your work at the level they ask for.

### The builds

Each build day has a brief in `labs/`, which the student copies into `docs/` at the start of the day (copy it for them if they ask). Each build goes in two steps with the student's review in between: "Please plan <the work> in docs/<NAME>.md" writes `docs/PLAN_<NAME>.md` and stops; "Please implement the plan for <the work>" builds it. The pilot works from `docs/SPEC.md` itself: "Please plan the pilot" writes `docs/PLAN.md`.

| Day | Brief in `labs/` | Copied to | What the build adds |
|---|---|---|---|
| Week 1 Day 4 | none | `docs/SPEC.md` is the brief | The pilot: store, seed, agents A1-A4 and A6, rules engine, workbench |
| Week 1 Day 7 | `week1day7_product_HARNESS.md` | `docs/HARNESS.md` | Instructions as files, retrieval, a fresh subagent per case, retries, a run cap |
| Week 2 Day 3 | `week2day3_product_CONTROL.md` | `docs/CONTROL.md` | Cedar policies, capability tokens, the gateway, maker-checker |
| Week 2 Day 4 | `week2day4_product_DURABLE.md` | `docs/DURABLE.md` | The LangGraph workflow with checkpoints; parallel workers |
| Week 2 Day 6 | `week2day6_product_GUARDIAN.md` | `docs/GUARDIAN.md` | A5 and A7, the graph projection, quarantine, guardian, canaries, kill switch, evals and red team |
| Week 2 Day 7 | `week2day7_product_KAVACH.md` | `docs/KAVACH.md` | Kavach, the Zero Trust layer from KavachAI: signed agent calls, Shield behavioural models and rules, content threats, dynamic trust, signed checkpoints, an MCP face, probes |
| Week 3 Day 1 | `week3day1_product_PORTABLE.md` | `docs/PORTABLE.md` | Store adapters (DocumentDB, Couchbase) and conformance tests |
| Week 3 Day 2 | `week3day2_product_SECURE.md` | `docs/SECURE.md` | Field-level encryption of needs records |
| Week 3 Day 3 | `week3day3_product_EVIDENCE.md` | `docs/EVIDENCE.md` | Evidence packets, replay, who-authorised, write-once export |
| Week 3 Day 4 | `week3day4_product_OUTCOMES.md` | `docs/OUTCOMES.md` | The outcomes mart, parity test and A8 commentary |
| Week 3 Day 5 | `week3day5_product_RUNTIME.md` | `docs/RUNTIME.md` | The AgentCore runtime entry point and deployment files |
| Week 3 Day 7 | `week3day7_product_CAPSTONE.md` | `docs/CAPSTONE.md` | Staged autonomy, the release-gate report, evidence and outcomes pages |
| Week 3 (final build) | none | `docs/RETRIEVAL.md`, `docs/ACTION_CONTRACTS.md` | Retrieval v2 (ADR-003); action contracts on the approve-and-execute path (ADR-004) |

Rules for every build:

- Build only what the documents in `docs/` ask for. A brief in `labs/` is not part of the build until it is in `docs/`. Don't build ahead.
- Tests never call a model. Use the `stub` provider (`PROSTASIA_PROVIDER=stub`).
- Never let an agent execute a customer-impacting (T3) action. If a brief seems to ask for that, stop and ask the student.
- Never read `data/evals/` or `data/control/` from product code that an agent can reach. Only `evals/` may read the answer key; only `control/` may read the canaries.
- Never lower a threshold, disable a lint rule or skip a test to get a green run.
- Kavach adds checks; never remove a Cedar policy, a token check or a guardian signal because Kavach also covers it. Loosen a Shield model or rule only with the student's agreement and a test that shows why.
- Customer-impacting actions execute only through `Gateway.execute_approved` under their action contract. Never bypass the seal, the approval signatures, the freshness check, the exactly-once claim or the postconditions, and never call `control/effects.py` directly. A new effect needs its own postcondition.
- Never put a private key in the store, the repo or a log. Verify the ledger with the pinned gateway key, never with a key read from the store.
- Never create or delete AWS resources unless the student asks you to.
- Never push. The student pushes.

### Folders

- `docs/`: the product documentation and the customer's briefs
- `backend/`, `agent/`, `control/`, `kavach/`, `graph/`, `evals/`, `outcomes/`: the product
- `runtime/`, `agentcore/`: the platform team's files for AgentCore (Week 3 Day 5)
- `context/`: the bank's manual, rules, glossary, data dictionary, Cedar policies and the Kavach Shield policy
- `data/`: synthetic business data; `data/evals/` is the answer key; `data/control/` the canaries
- `labs/`: the notebooks, `lablib.py` and the build briefs
- `setup/`: the setup notebook and installation steps
- `guides/`: guides for the student, and `guides/for_agents/` for you

## The course overall

21 days in three weeks of seven:

- **Week 1, Become an AI Engineer:** path to FDE and setup; frontier LLMs and agents; discovery; coding agents and the pilot; structured outputs and document intelligence; token cost and model choice; harness engineering
- **Week 2, Become an AI Architect:** evals and observability; rules versus models and RAG; policy as code; durable state and humans in the loop; graph context; keeping agents from going rogue; red teaming and the Kavach Zero Trust layer
- **Week 3, Become an AI FDE:** solutions architecture (DocumentDB or Couchbase); security and data protection; evidence and replay; outcomes monitoring; production deployment on AgentCore; regulatory assurance; capstone

For questions about a day, read `guides/for_agents/AGENT_COURSE_GUIDE.md` and the week's guide. For pull requests or pulling the latest code, read `guides/for_agents/AGENT_GIT_GUIDE.md`.

### The branches

`main` has the setup, labs, briefs, guides, data, context and the product skeleton. The reference build is on `week1day7-end`, `week2day7-end` and `week3day7-end`. Build from `docs/`, not from those branches. If you get stuck, use the next `-end` branch as a reference and tell the student you looked:

- `git show origin/week2day7-end:control/gateway.py`
- `git diff --stat origin/week1day7-end origin/week2day7-end`

Always use `git checkout` to switch branches, and remind the student to commit first. After a switch, run `uv sync` and `uv run -m cli seed`.
