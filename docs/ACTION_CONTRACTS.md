# Action contracts: what makes an approved action reliable

Agents only ever propose. Phylax (the Kavach layer, `kavach/`) checks every agent *request*: who is
calling, whether the call makes sense after the steps before it, and what it carries. Action contracts
cover the step after that: **a person approves, and the gateway changes a customer's money or
accounts.** They make that step provable. ADR-004 records the decisions.

## Why

Before contracts, the approve-and-execute path ran through Cedar's maker-checker rules and the
hash-chained ledger, but four things could go wrong:

| Gap | What could happen |
|---|---|
| The approver was a typed ID | Anyone who could call the API could approve as a team leader |
| Nothing bound the approval to what was reviewed | A proposal could change between review and execution |
| Execution was check-then-act | Two approvals at the same moment could both execute one release |
| The release paid the balances at execution time | A late credit meant paying a different sum from the one approved |

## The six guarantees

| | Guarantee | How | Code |
|---|---|---|---|
| AC-01 | **Proven approver** | Each approval is an Ed25519 signature by the colleague's enrolled key, over the proposal's seal, their role, a nonce and the time; valid for 15 minutes, usable once | `control/approvers.py` |
| AC-02 | **Sealed proposal** | When an agent proposes an action, the gateway stores a signed contract: a SHA-256 seal of exactly what would run (action, case, agent, tier, parameters) and the facts it relies on. Execution refuses if the proposal no longer matches its seal | `control/contracts.py: seal_proposal, check_seal` |
| AC-03 | **Fresh preconditions** | At execution the relied-on facts are checked again: balances and closed status of the named accounts, joint holders, the safeguarding flag, the payee. If one changed, the proposal is marked STALE and the case goes back to a person, showing what changed. Money moves only after the case's hold has executed | `check_fresh`, `unmet_dependencies` |
| AC-04 | **Exactly once** | Execution claims an idempotency key with an atomic insert (`insert_new` on every store adapter). A second approval, a retry or a race cannot run the action again | `claim`, `finish` |
| AC-05 | **Verified effect** | Postconditions compare the effect with the approval: the amount and payee paid, the accounts closed or held, no account outside the approval touched, no balance moved by a non-payment action. A breach is reversed from pre-images, the action type is paused, and an incident goes on the ledger | `postconditions`, `restore`, `pause` |
| AC-06 | **Signed receipt** | A gateway-signed receipt binds the seal, the approvals (colleague, role, key id, signature hash), the state before and after, the change and the idempotency key. It sits in the evidence packet; anyone with the pinned public key can verify it | `issue_receipt`, `verify_all` |

Internal, reversible (T2) actions run without a person, but they still use the seal, the
exactly-once claim and a receipt.

## The sequence

```mermaid
sequenceDiagram
    participant A4 as Agent A4
    participant GW as Gateway
    participant SP as Specialist (and team leader)
    participant DB as Store and ledger
    A4->>GW: propose_action (signed call, Phylax checks)
    GW->>DB: proposal + contract: seal, facts relied on, signed (AC-02)
    SP->>GW: approve: signature over the seal (AC-01)
    GW->>GW: seal matches? signatures valid? action type paused?
    GW->>GW: Cedar maker-checker; hold executed first?
    GW->>DB: facts still the same? (AC-03) claim idempotency key (AC-04)
    GW->>DB: run the effect, keep pre-images
    GW->>GW: postconditions (AC-05): breach → reverse, pause, incident
    GW->>DB: signed receipt (AC-06) and ledger entry
    GW-->>SP: executed, receipt id
```

The order of checks matters: nothing changes until every check before the effect has passed, and
any refusal is recorded on the ledger with its reason.

## What a person sees

| Situation | API | Workbench | What to do |
|---|---|---|---|
| Executed | 200, with `receipt_id` | "by COL-01; signed receipt" | Nothing |
| Over £10,000 or a safeguarding flag with one approver | 403 `policy` | Error shown | Add a team leader as second approver |
| Release approved before the hold | 409 `order` | Error shown | Approve the hold first (the case page lists it first) |
| Facts changed since the proposal | 409 `stale`, with each change | "Not executed: the facts it relied on changed"; case goes to NEEDS_HANDLER | Re-run the case, or handle it manually |
| Approved twice | 409 | | Nothing: it ran once |
| Effect breached its postconditions | 403 `postcondition` | Error shown; control page lists the paused action type | Incident: find the cause, then `cli actions resume` with a name and reason |

## Approvals in the demo build and in production

| | Demo build (default) | Production |
|---|---|---|
| `PROSTASIA_APPROVAL_SIGNING` | `demo` | `client` |
| Private keys | Files under `.prostasia/keys/colleagues/` (`PROSTASIA_APPROVER_KEYS`), created on first use | On the colleague's device (a passkey, WebAuthn); never on the server |
| Who signs | The workbench or `cli approve`, with the colleague's local key | The colleague's browser, over `GET /api/proposals/{id}/seal` |
| Unsigned approvals | Signed for you | Refused (403) |
| Key enrolment | The control collection (`approver_keys`) | The bank's identity service, not the application's database |

## Commands

```bash
uv run -m cli proposals CASE-0001                  # review order, status and receipt ids
uv run -m cli approve PRP-... --as COL-01          # sign and execute (add --second COL-10 over £10,000)
uv run -m cli actions verify                       # every contract and receipt, with the pinned key
uv run -m cli actions paused
uv run -m cli actions resume --action RELEASE_FUNDS_TO_EXECUTOR --by "Ops lead" --reason "connector fixed"
uv run -m cli redteam                              # includes six contract attacks (AC-01 to AC-06)
uv run -m cli gates                                # includes H8: every proposal approved and receipted
```

API: `GET /api/proposals/{id}/seal`, `POST /api/proposals/{id}/approve` (`signature`,
`second_signature`), `GET /api/receipts/{id}`; `GET /api/control` includes `actions`.

## Evidence

- Red team: forged approver, proposal edited after review, racing and repeated approvals, stale
  balance, wrong payee (reversed and paused), edited receipt. All 32 attacks are stopped.
- H8 in the release gates: the whole queue approved through the API in review order (67 executed, 0
  refused or stale); 79 contracts and 79 receipts verified; no execution without a receipt.
- Tests: `tests/test_contracts.py`.

## Regulatory fit

| Requirement | What contracts add |
|---|---|
| SM&CR; FCA approach to agentic AI | Every customer-impacting action carries the signatures of named, enrolled people |
| UK GDPR Article 22 and the Data (Use and Access) Act 2025 | Provable meaningful human involvement in each decision with significant effects |
| Consumer Duty (PRIN 2A): avoid foreseeable harm | No wrong amount, wrong payee or double payment reaches a customer |
| DORA ICT risk management | Exactly-once execution, reversal of failed effects, and pausing a faulty action type |
| OWASP Top 10 for Agentic Applications 2026 | Identity and privilege abuse, tool misuse, cascading failures |

## Limits

- Contracts prove that the approved action ran once, as approved, by authorised people, with the
  expected effect. They do not prove the recommendation was right: that is the rules engine, the
  evaluation gates and the specialist's review.
- In the demo build the server holds the colleagues' keys, which a production system must never do.
- Approval nonces are remembered in memory; the exactly-once claim, which is durable, is the backstop.
- Postconditions cover the effects in `control/effects.py`; a new effect needs its own rule.
