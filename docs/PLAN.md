# Plan: the pilot

Source: `docs/SPEC.md`. Agents propose; nothing executes. All work on the stub provider first.

## Phase 1: Store and seed
- A `DocumentStore` protocol and a SQLite implementation holding JSON documents (`backend/store.py`), with an allow-list of collections.
- `backend/seed.py` loads every file in `data/` except `evals/` and `control/`.
- [x] `uv run -m cli seed` prints a count per collection (41 cases, 174 documents...)
- [x] Tests: put, get, find and delete; seeding never loads the answer key

## Phase 2: Schemas, model access and the rules engine
- Pydantic models for every agent output (`agent/schemas.py`). No cause-of-death field anywhere.
- `agent/llm.py`: one `structured(prompt, Model)` call for every provider; the answer is forced through a tool whose schema is the model. Usage and cost recorded.
- `agent/rules.py` decides from `context/servicing_rules.yaml`: small-estate limit, joint survivorship, grant required, authority types, essential payments.
- [x] Tests: small estate released; large estate needs a grant; a mismatch always refers to fraud; the wrong LPA type is rejected; a joint account is never frozen; an essential payment over the cap is invalid

## Phase 3: The agents
- A1 intake (journey, urgency, signs of struggle), A2 extractor (documents as data, no tools), A3 verifier (checks in code against customers and registers), A4 entitlement (the rules engine decides; the model explains, citing the manual), A6 communications (a plain-language letter honouring adjustments).
- Tools are read-only functions scoped to one case.
- [x] Tests: death-certificate fields; invoice amounts in pence; an injected instruction is flagged whatever the model says

## Phase 4: The orchestrator
- Works a case through A1 to A6 in a fixed order and stores the decision, proposals and letter. Status moves waiting, in progress, waiting for approval; a failure leaves it for a person.
- [x] `uv run -m agent` works all 41 cases on the stub
- [x] Test: nothing executes, proposals only
- [x] 38 of 41 match the specialists' decisions (the three misses are safeguarding cases, out of scope until Week 2)

## Phase 5: The workbench
- FastAPI and Jinja2: the queue, each case in full (untrusted text labelled and escaped), the instructions page. Read only.
- [x] `/`, `/cases/CASE-0001`, `/instructions` and `/api/health` return 200

## Risks and how they're held
- **Money and accounts:** no tool can change anything; proposals are records only.
- **Untrusted documents:** wrapped and labelled in prompts; A2 has no tools.
- **Sensitive data:** no cause of death is extracted or stored.
