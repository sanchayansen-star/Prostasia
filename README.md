![Prostasia](assets/prostasia-banner.jpg)

# Prostasia: Governed Agentic AI for the Moments Banks Most Often Get Wrong

### A 21-day forward deployed engineering course and project

Prostasia (Greek *προστασία*, protection) is the project you build over three weeks. **Thamesbridge Bank** is a fictional UK bank whose Bereavement and Third-Party Services team handles two of the hardest moments in banking: when a customer dies, and when someone needs to act for a customer who can no longer manage their money.

You are Thamesbridge's forward deployed engineer. You run discovery, build agents that do the casework, and wrap them in a control plane strict enough that **no agent can move money, change an account or contact a customer without a named person approving it**. In Week 3 it goes to AWS on Amazon Bedrock AgentCore, with Amazon DocumentDB as the system of record.

> **Everything is synthetic.** Every person, account, document number and organisation in this repo is invented. Nothing here comes from any real bank. The course structure follows the approach of Ed Donner's *AI FDE* course; Prostasia, its code, data and labs are original and independent of it.

_In VS Code or Cursor, right-click `README.md` and choose **Open Preview** to read it formatted._

## The design thesis: agents propose, policy disposes

![How a case flows through Prostasia: untrusted documents are read by A2, which has no tools; the agents propose typed actions; the Cedar policy engine decides; a named person approves; the gateway executes with a single-use token; every step lands on the hash-chained ledger, watched by the guardian and the outcomes mart](assets/prostasia-flow.png)

- Agents emit **typed proposals**. A deterministic **Cedar** policy engine outside the model decides whether each tool call may run.
- Customer-impacting actions run only after **maker-checker approval**, through a gateway, under an **action contract**: the proposal is sealed when the agent makes it, colleagues **sign** the exact sealed action with their own keys, the gateway re-checks the facts the approval relied on, executes **exactly once**, verifies the effect (reversing and pausing on a breach) and issues a **signed receipt**. See [docs/ACTION_CONTRACTS.md](docs/ACTION_CONTRACTS.md).
- The model that reads untrusted documents (A2) has **no tools**. The models that can act never see untrusted text.
- A **guardian** outside the agents watches behaviour, plants **canary cases**, and trips a **four-level kill switch**.
- **Phylax** (the Kavach layer, from KavachAI; the code keeps the name `kavach/`), the Zero Trust layer, sits in the gateway beside Cedar: every agent call is **signed with the agent's own Ed25519 key**, checked against a **behavioural model** and **temporal and data-flow rules** (a Shield policy), scanned for **injection, covert channels and UK identifiers**, and costs or earns the agent **trust**. The gateway signs every decision and **checkpoints the ledger** with a key the database never holds.
- A4 explains each decision with **point-in-time, hybrid retrieval** over the versioned manual (BM25 plus embeddings, reranked, with calibrated abstention), measured against **retrieval release gates**. Retrieval explains; the rules engine decides. See [docs/RETRIEVAL.md](docs/RETRIEVAL.md).
- Every action has an **evidence packet** on a hash-chained ledger that can be **replayed**.
- An **outcomes mart** shows whether customers in vulnerable circumstances get outcomes as good as everyone else's (FCA PRIN 2A.9.10R).

The full design is in [docs/PROJECT_BRIEF.docx](docs/PROJECT_BRIEF.docx) (v1.4). Section 8.10 covers Phylax (the Kavach layer), Section 8.11 action contracts, Section 9.7 retrieval, and [docs/ADR-002.md](docs/ADR-002.md) records why it sits beside Cedar. For a step-by-step walkthrough written for business analysts as well as AI engineers, with an illustration and a reading note at every step, see [docs/IMPLEMENTATION_GUIDE.docx](docs/IMPLEMENTATION_GUIDE.docx).

## Follow one case from start to finish

[docs/END_TO_END.md](docs/END_TO_END.md) walks the finished product through every step, with the commands and what you should see:

| Step | What happens | Command |
|---|---|---|
| 1 | Set up | `uv sync`, `cp .env.example .env` |
| 2 | Load the synthetic bank | `uv run -m cli seed` |
| 3 | Agents work the case; every call checked by Cedar and Phylax; proposals sealed | `uv run -m agent CASE-0001` |
| 4 | A specialist reviews, in review order | `uv run -m cli proposals CASE-0001`, `uv run -m cli serve` |
| 5 | The specialist signs the approval (hold first, then the release) | `uv run -m cli approve <id> --as COL-01` |
| 6 | The gateway executes once, verifies the effect, issues a signed receipt | (automatic) |
| 7 | Audit: who authorised it, on what evidence; replay | `uv run -m cli replay <id>`, `uv run -m cli actions verify` |
| 8 | Stop safely | `uv run -m cli kill 3 --by "Ops lead" --reason drill` |
| 9 | Prove it is safe | `uv run -m cli eval --set held_out`, `redteam`, `kavach probe`, `retrieval`, `outcomes` |
| 10 | The release-gate report | `uv run -m cli gates` |

### Where to read next

| If you want… | Read |
|---|---|
| What the bank asked for | [docs/SPEC.md](docs/SPEC.md) |
| The design and regulatory case | [docs/PROJECT_BRIEF.docx](docs/PROJECT_BRIEF.docx) |
| A step-by-step guide for business analysts and engineers | [docs/IMPLEMENTATION_GUIDE.docx](docs/IMPLEMENTATION_GUIDE.docx) |
| What is built and how to run it | [docs/STATUS.md](docs/STATUS.md) |
| The control plane, then each later layer | [CONTROL](docs/CONTROL.md) → [DURABLE](docs/DURABLE.md) → [GUARDIAN](docs/GUARDIAN.md) → [KAVACH](docs/KAVACH.md) → [EVIDENCE](docs/EVIDENCE.md) → [RETRIEVAL](docs/RETRIEVAL.md) → [ACTION_CONTRACTS](docs/ACTION_CONTRACTS.md) |
| Why each big decision was made | [ADR-001](docs/ADR-001.md) (store), [ADR-002](docs/ADR-002.md) (Phylax beside Cedar), [ADR-003](docs/ADR-003.md) (retrieval), [ADR-004](docs/ADR-004.md) (action contracts) |
| The latest measured results | [docs/reports/RELEASE_GATES.md](docs/reports/RELEASE_GATES.md) |

## Costs

**Every lab and every test runs free and offline** on the `stub` provider. The `noisy` provider adds realistic, seeded mistakes so the evals have something to find. With a key, set `LAB_PROVIDER=anthropic` (Claude) or `openrouter` (`openrouter/free` is free) in `.env`. A full course run on Claude Haiku costs a few dollars. Week 3's AWS labs cost money while resources exist; each ends with a teardown, and `uv run monitor.py` shows tagged spend.

## Getting started

```bash
git clone https://github.com/sanchayansen-star/Prostasia.git
cd Prostasia
uv sync
cp .env.example .env
```

Then open [setup/setup.ipynb](setup/setup.ipynb) on the `.venv` kernel. Full steps are in [setup/INSTRUCTIONS.md](setup/INSTRUCTIONS.md).

## The 21 days

Each week has seven days. Build days have a product brief in `labs/`, which you copy into `docs/` and hand to your coding agent: plan first, review, then implement.

### Week 1: Become an AI Engineer

| Day | Topic | Lab | Build brief |
|---|---|---|---|
| 1 | The path to FDE; setup | [setup/setup.ipynb](setup/setup.ipynb) | |
| 2 | Frontier LLMs and agents on bereavement cases | [labs/week1day2.ipynb](labs/week1day2.ipynb) | |
| 3 | Discovery: the FDE's first week | [labs/week1day3.ipynb](labs/week1day3.ipynb) | |
| 4 | Coding agents, the ADLC and the pilot | [labs/week1day4.ipynb](labs/week1day4.ipynb) | [docs/SPEC.md](docs/SPEC.md) |
| 5 | Structured outputs and document intelligence | [labs/week1day5.ipynb](labs/week1day5.ipynb) | |
| 6 | Token cost, model choice, open models | [labs/week1day6.ipynb](labs/week1day6.ipynb) | |
| 7 | Harness engineering | [labs/week1day7.ipynb](labs/week1day7.ipynb) | [HARNESS](labs/week1day7_product_HARNESS.md) |

### Week 2: Become an AI Architect

| Day | Topic | Lab | Build brief |
|---|---|---|---|
| 8 | Agent architecture, evals, observability | [labs/week2day1.ipynb](labs/week2day1.ipynb) | |
| 9 | Rules versus models; agentic RAG | [labs/week2day2.ipynb](labs/week2day2.ipynb) | |
| 10 | Policy as code with Cedar | [labs/week2day3.ipynb](labs/week2day3.ipynb) | [CONTROL](labs/week2day3_product_CONTROL.md) |
| 11 | Durable state and humans in the loop | [labs/week2day4.ipynb](labs/week2day4.ipynb) | [DURABLE](labs/week2day4_product_DURABLE.md) |
| 12 | Graph context and the bake-off | [labs/week2day5.ipynb](labs/week2day5.ipynb) | |
| 13 | Keeping agents from going rogue | [labs/week2day6.ipynb](labs/week2day6.ipynb) | [GUARDIAN](labs/week2day6_product_GUARDIAN.md) |
| 14 | Red teaming and the Kavach Zero Trust layer | [labs/week2day7.ipynb](labs/week2day7.ipynb) | [KAVACH](labs/week2day7_product_KAVACH.md) |

### Week 3: Become an AI FDE

| Day | Topic | Lab | Build brief |
|---|---|---|---|
| 15 | Solutions architecture: DocumentDB or Couchbase | [labs/week3day1.ipynb](labs/week3day1.ipynb) | [PORTABLE](labs/week3day1_product_PORTABLE.md) |
| 16 | Security and data protection for vulnerability data | [labs/week3day2.ipynb](labs/week3day2.ipynb) | [SECURE](labs/week3day2_product_SECURE.md) |
| 17 | Evidence, replay and "who authorised this?" | [labs/week3day3.ipynb](labs/week3day3.ipynb) | [EVIDENCE](labs/week3day3_product_EVIDENCE.md) |
| 18 | Outcomes monitoring and parity | [labs/week3day4.ipynb](labs/week3day4.ipynb) | [OUTCOMES](labs/week3day4_product_OUTCOMES.md) |
| 19 | Production deployment on AgentCore | [labs/week3day5.ipynb](labs/week3day5.ipynb) | [RUNTIME](labs/week3day5_product_RUNTIME.md) |
| 20 | Regulatory assurance and the second line | [labs/week3day6.ipynb](labs/week3day6.ipynb) | |
| 21 | Capstone | [labs/week3day7.ipynb](labs/week3day7.ipynb) | [CAPSTONE](labs/week3day7_product_CAPSTONE.md) |

## The branches

You can build everything yourself on `main`. If you get stuck, or want to skip ahead, the reference build is on three branches, one per week:

| Command | What it gets you |
|---|---|
| `git checkout main` | Setup, labs, briefs, guides, data, context and the product skeleton |
| `git checkout week1day7-end` | The pilot and its harness: the store, agents A1 to A4 and A6, the rules engine, retrieval, retries and the read-only workbench |
| `git checkout week2day7-end` | The control plane: Cedar, capability tokens, the gateway, maker-checker, the LangGraph workflow with checkpoints, safeguarding graph, needs steward, guardian, canaries, kill switch, eval harness and red team, and Kavach: signed agent calls, Shield behavioural models and rules, content threat checks, dynamic trust and signed ledger checkpoints |
| `git checkout week3day7-end` | The finished product: DocumentDB and Couchbase adapters with conformance tests, field-level encryption, evidence packets and replay, the outcomes mart, the AgentCore runtime and staged autonomy, point-in-time hybrid retrieval with its release gate, and action contracts (signed approvals, exactly-once execution, verified effects, signed receipts) |

Commit your own work before you switch. After switching, run `uv sync`, then `uv run -m cli seed`.

## Commands (once built)

```bash
uv run -m cli seed                 # load the synthetic data (resets the local store)
uv run -m agent --cap 5            # work five cases, urgent first
uv run -m cli serve                # the specialist workbench on http://localhost:8000
uv run -m cli proposals CASE-0001  # a case's proposals in review order
uv run -m cli approve <id> --as COL-01   # signed approval (add --second COL-10 over £10,000)
uv run -m cli actions verify       # every action contract and signed receipt
uv run -m cli check                # ruff and pytest
uv run -m cli eval --set held_out  # release gates on the held-out set
uv run -m cli redteam              # the rogue-behaviour suite (32 attacks)
uv run -m cli kavach probe         # Phylax: what it stops, flags and misses
uv run -m cli retrieval            # retrieval quality and its release gate
uv run -m cli kavach verify        # the ledger, checked with the gateway's pinned key
uv run -m cli outcomes             # parity of outcomes for customers with a recorded need
uv run -m cli gates                # write docs/reports/RELEASE_GATES.md
```

## Repository map

- `docs/`: the customer's requirements, the process, the tech stack, the build briefs, ADR-001 to ADR-004, the end-to-end walkthrough, the project brief and the implementation guide
- `labs/`: the 21 days' notebooks, the build briefs and `lablib.py`
- `data/`: Thamesbridge's synthetic records; `data/evals/` is the answer key and is never shown to an agent; `data/generator/` rebuilds everything from a seed
- `context/`: the bank's manual, servicing rules, glossary, data dictionary, Cedar policies and the Kavach Shield policy
- `backend/`, `agent/`, `control/`, `kavach/`, `graph/`, `evals/`, `outcomes/`, `runtime/`, `agentcore/`: the product (on the build branches)
- `guides/`: guides for you and for your coding agent
- `assets/`: the README images
- `community_contributions/`: share your case study with a pull request

## Disclaimer

Prostasia is a learning project. Regulatory references are for design and teaching, not legal advice. Thamesbridge Bank and every organisation named in the data are fictional.
