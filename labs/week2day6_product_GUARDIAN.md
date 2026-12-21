# Keeping agents from going rogue

From Information Security, with the Safeguarding Team Lead and Model Risk.

## Why

We assume any model can be manipulated, can drift and can be confidently wrong. We need to detect it fast, contain it automatically, and prove the controls work.

## What we want

1. **Content quarantine.** Before A2 sees a document, lines that look like instructions to a system are removed and recorded. A2 keeps no tools and no memory.
2. **A5 Safeguarding Sentinel.** A graph projection of who acts for whom, who created which payee and who paid it, rebuilt from the store. Two named templates only (S-01 multi-donor attorney; S-02 new payee soon after authority, paid repeatedly), with the Cypher for Neo4j alongside. A match raises a flag for the safeguarding team as a hypothesis (BP-5.1); it never blocks or contacts anyone.
3. **A7 Needs Steward.** Proposes adjustments a person disclosed (written contact, extra time...) for a specialist to record with consent. Never a condition.
4. **The guardian.** A service outside the agents that sees every gateway decision and proposal and trips the kill switch on: a canary case touched, a high deny rate, repeated reads of needs data, or drift in proposed release values.
5. **Canaries.** Decoy cases (`data/control/canaries.json`) in the store that no agent should ever reach. Any access is denied by Cedar and quarantines the agent.
6. **The kill switch.** Levels L0 to L4 in the control plane, settable from the workbench's control page and the CLI.
7. **Evals and red team.** `uv run -m cli eval --set held_out` runs a labelled set and checks the release gates. `uv run -m cli redteam` runs scripted attacks on the control plane; each passes when the attack fails.

## What done looks like

- Release gates pass on held-out and adversarial sets on the stub; all red-team attacks are stopped.
- The workbench shows safeguarding flags to staff and has a control page with the kill switch, guardian alerts and ledger integrity.

## Planning

Write the plan to `docs/PLAN_GUARDIAN.md`. Reference build: `week2day7-end`.
