# Prostasia end to end: one case, every step, in order

This walks the finished product (branch `week3day7-end`) from an empty checkout to a released
estate, a signed receipt and a release-gate report. Each step says what to run, what you should
see, what happens inside, and which document explains it in depth. Everything runs free and
offline on the `stub` provider.

```
 1 set up ─► 2 load data ─► 3 agents work the case ─► 4 a person reviews ─► 5 a person approves
                                                                                     │
 10 release gates ◄─ 9 prove it is safe ◄─ 8 stop it safely ◄─ 7 audit it ◄─ 6 the gateway executes
```

| Step | What happens | Read |
|---|---|---|
| 1 | Install and configure | `setup/INSTRUCTIONS.md` |
| 2 | Load Thamesbridge's synthetic records | `docs/SPEC.md` |
| 3 | Seven agents read, verify and propose; Phylax checks every call | `docs/HARNESS.md`, `docs/DURABLE.md`, `docs/KAVACH.md`, `docs/RETRIEVAL.md` |
| 4 | A specialist reviews the evidence and the proposals | `docs/CONTROL.md` |
| 5 | The specialist (and a team leader) sign the approval | `docs/ACTION_CONTRACTS.md` |
| 6 | The gateway executes under the action contract and issues a receipt | `docs/ACTION_CONTRACTS.md` |
| 7 | Who authorised it, on what evidence; replay | `docs/EVIDENCE.md` |
| 8 | Guardian, canaries, kill switch | `docs/GUARDIAN.md` |
| 9 | Evaluations, red team, Phylax probes, retrieval, outcomes | `docs/HARNESS.md`, `docs/OUTCOMES.md` |
| 10 | The release-gate report | `docs/reports/RELEASE_GATES.md` |

## 1. Set up

```bash
git checkout week3day7-end
uv sync                          # add --extra embeddings for the production retrieval models
cp .env.example .env             # defaults: stub model, SQLite store, demo approval signing
```

## 2. Load the data

```bash
uv run -m cli seed
```

You see the record counts (41 cases, 157 accounts, 174 documents …) and `canaries: 2`, the two
decoy cases no honest agent should touch.

## 3. Let the agents work a case

```bash
uv run -m agent CASE-0001          # or: uv run -m agent --cap 5 (urgent cases first)
```

You see `decision='RELEASE_WITHOUT_GRANT', authority='VERIFIED', proposals=2`.

Inside, the LangGraph workflow runs a fixed order: intake (A1), extract (A2, a model with no tools,
reading documents after instruction-like lines are quarantined), verify authority (A3, against the
OPG, probate and Death Notification registers), safeguarding (A5, two graph templates), needs (A7),
entitlement (A4: the rules engine decides; retrieval finds the manual sections, as they stood on the
decision date, to explain it) and the letter (A6). Every tool call goes through the gateway: kill
switch, a signed call (Phylax identity), the capability token, the argument allow-list, Cedar, the
Phylax sequence and data-flow rules, content checks, then the tool, then a signed attestation on the
ledger. When A4 proposes an action, the gateway **seals** it: a signed fingerprint of exactly what
would run and the facts it relies on.

## 4. Review the case

```bash
uv run -m cli proposals CASE-0001
uv run -m cli serve                # http://localhost:8000
```

```
PRP-…  T3  HOLD_SOLE_ACCOUNTS  PROPOSED
PRP-…  T3  RELEASE_FUNDS_TO_EXECUTOR £5,966.24  PROPOSED
```

In the workbench, open the case: documents first, then verification, then each proposal exactly as
the gateway would execute it, then the agents' reasoning and any Phylax flags, then the decision.
Proposals are listed in review order: protect the accounts first, move money last.

## 5. Approve

```bash
uv run -m cli approve <release id> --as COL-01      # too early
uv run -m cli approve <hold id> --as COL-01
uv run -m cli approve <release id> --as COL-01      # add --second COL-10 over £10,000
```

The first call returns 409 `approve the hold on the sole accounts first`: money moves only after the
accounts are held. Then the hold executes, then the release pays £5,966.24 to the executor. Each
approval is a signature by the colleague's key over the proposal's seal (in this demo build the CLI
and the workbench sign with local key files; in production the colleague's passkey does).

## 6. What the gateway did

For each approval, in order: the proposal still matches its seal; the signatures verify against the
colleagues' enrolled keys; the action type is not paused; Cedar's maker-checker rules allow it
(a team leader as well over £10,000 or with a safeguarding flag); the hold has executed; the facts
the approval relied on are unchanged; the execution is claimed exactly once; the effect runs; its
postconditions hold (amount, payee, accounts, nothing else touched); and a **signed receipt** is
issued. Approve the release again and you get 409: it ran once.

```bash
uv run -m cli proposals CASE-0001   # both EXECUTED, each with a receipt id
```

## 7. Audit it

```bash
uv run -m cli replay <release id>   # same decision under the same rules; manual text intact
uv run -m cli actions verify        # every contract and receipt, with the pinned gateway key
uv run -m cli kavach verify         # the ledger and its signed checkpoints
uv run -m cli export-ledger         # write-once export for an auditor
```

The evidence page (`/evidence/<id>`) answers "who authorised this, on what evidence?": the proposing
agent and its key, the documents' fingerprints, the rules and policy versions, the manual sections
the model saw, the approvers and their signatures, and the receipt.

## 8. Stop it safely

```bash
uv run -m cli kill 3 --by "Ops lead" --reason "drill"   # every agent call refused; people keep working
uv run -m cli kill 0 --by "Ops lead" --reason "drill complete"
uv run -m cli actions paused                            # action types paused by a failed effect
```

The guardian quarantines an agent class on a canary touch, a deny spike, too many needs-record
reads or drift in release values; Phylax does so when trust falls below 0.20.

## 9. Prove it is safe

```bash
uv run -m agent --cap 41                 # work the whole queue
uv run -m cli eval --set held_out        # decision, authority, injection, safeguarding, letters
uv run -m cli redteam                    # 32 attacks, each must be stopped
uv run -m cli kavach probe               # what Phylax stops, flags and misses
uv run -m cli retrieval                  # retrieval quality (judged with the production models)
uv run -m cli outcomes                   # parity for customers with a recorded need
```

## 10. The release-gate report

```bash
PROSTASIA_EMBEDDINGS=local PROSTASIA_RERANKER=local uv run -m cli gates
```

`docs/reports/RELEASE_GATES.md` lists every gate: the evaluation sets, retrieval, the action-contract
sweep (H8: every proposal in the queue approved and receipted), the Phylax probes and the red team.

## After this

Deploy to AWS with `agentcore/README.md`. The design and its regulatory mapping are in
`docs/PROJECT_BRIEF.docx`; the step-by-step guide for business analysts and engineers is
`docs/IMPLEMENTATION_GUIDE.docx`.
