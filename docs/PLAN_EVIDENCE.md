# Plan: evidence and replay

Source: `docs/EVIDENCE.md`.

## Phase 1: Evidence packets
- `control/evidence.record()` writes one packet per proposal to the ledger: identity, inputs (document hashes, the rule input), model state (provider, model, prompt hashes), policy (rules version, Cedar bundle hash, decision), decision and action, outcome, integrity.
- [x] Test: every proposal has a packet

## Phase 2: Replay and who authorised
- `replay()` re-runs the rules on stored inputs and reports a match and the rules versions; `replay_fidelity()` across all packets. `who_authorised()` gathers proposer, evidence, policy, approvals and denials, and chain integrity. A workbench page at `/evidence/{proposal_id}`.
- [x] Test: replay matches on the stub; who-authorised names the proposer

## Phase 3: Write-once export
- `export_worm()`: to S3 with Object Lock in compliance mode when `PROSTASIA_LEDGER_BUCKET` is set; otherwise a read-only file.
- [x] Test: the export is read-only
