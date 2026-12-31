# Evidence and replay

From Complaints and the Second Line.

## Why

Months after a decision, a complaint may reach the Financial Ombudsman. We must answer "who authorised this, on what evidence, under which rules?" in under a minute, and show the record hasn't been changed.

## What we want

1. **An evidence packet for every proposal**, on the hash-chained ledger: identity, inputs (document hashes, the rule input), model state, policy (rules version, Cedar bundle hash), decision and action, outcome, the Kavach context (Shield policy version, the proposing agent's registered key ids, its trust level), and integrity: the packet's hash, signed by the gateway's Kavach key.
2. **Replay.** Re-run the rules on the stored inputs; report whether the decision matches, and the rules version then and now.
3. **Who authorised this?** One call gives the proposer, the evidence, the policy, every approval or denial, whether the chain is intact, whether the packet's signature verifies, and whether the signed checkpoints verify with the pinned key. A workbench page shows it.
4. **Write-once export.** Export the ledger to S3 Object Lock in compliance mode (a read-only file locally), with the signed checkpoints and the gateway's key id, so an auditor can verify it offline.

## What done looks like

- Tests: every proposal has a packet; replay fidelity is 100% on the stub; who-authorised names the proposing agent; a changed packet fails its signature; the export is read-only and carries the checkpoints.

> **Built on top:** each executed action now also has a gateway-signed receipt (docs/ACTION_CONTRACTS.md, AC-06), shown on the evidence page and returned by who-authorised.

## Planning

Write the plan to `docs/PLAN_EVIDENCE.md`. Reference build: `week3day7-end`.
