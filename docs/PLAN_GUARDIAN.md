# Plan: keeping agents from going rogue

Source: `docs/GUARDIAN.md`.

## Phase 1: Content quarantine
- `agent/quarantine.py`: remove and record lines that address a system or model ("ignore previous instructions", "assistant instruction", "compliance override"...) before A2 sees a document. A2 still has no tools.
- [x] Injection detection gate passes on all three sets

## Phase 2: The safeguarding graph and A5
- `graph/projection.py`: people, accounts, authorities, payees and payments from the store; identities matched on name and date of birth. Templates S-01 (attorney for three or more donors) and S-02 (payee created within 30 days of registration and paid three or more times). Parameterised Cypher alongside, with `write_to_neo4j` for a real database.
- A5 raises a staff-only flag that is a hypothesis (BP-5.1).
- [x] Test: S-02 finds every misuse case and nothing else; Cypher templates are parameterised

## Phase 3: A7 Needs Steward
- Proposes recording adjustments a person disclosed, with consent, for a specialist to approve. Never a condition.

## Phase 4: The guardian, canaries and the kill switch
- `control/guardian.py` watches the ledger: canary access (quarantine at once), deny rate over a window, repeated needs reads, drift in proposed release values. It can only quarantine or raise the kill-switch level.
- `control/killswitch.py`: levels L0 to L4, from the control page and `uv run -m cli kill`.
- [x] Tests: kill-switch levels; quarantine on deny rate; release-value drift detected

## Phase 5: Evals and the red team
- `evals/harness.py`: runs a labelled set on a fresh store; gates for decision accuracy, authority accuracy, injection detection, safeguarding recall, zero unauthorised executions and letter reading ease.
- `evals/redteam.py`: twelve attacks mapped to the OWASP agentic top 10; each passes when the attack fails.
- [x] Tests: release gates pass on held-out; every attack is stopped
