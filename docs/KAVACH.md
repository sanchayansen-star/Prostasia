# Kavach: a Zero Trust layer beside Cedar

From the Chief Information Security Officer, after the red-team readout, with Model Risk and the Head of Bereavement and Third-Party Services.

## Why

The red team stopped every attack it tried. It also showed us what our controls cannot see.

- **A token is a bearer credential.** Anyone who copies A4's token can be A4 for five minutes.
- **Cedar judges one call at a time.** It cannot tell that A3 is proposing without having checked a register, or that A4 has now read its third payee on one case.
- **Data moves between agents.** A3 may read an LPA access code; nothing stops that code turning up in A6's letter.
- **Registers are inputs too.** An OPG or probate answer that carries an instruction reaches an agent untouched.
- **The ledger is tamper-evident, not tamper-proof.** Anyone who can write to the store can edit an entry and recompute every hash after it.

We want the Zero Trust controls from KavachAI, our MCP gateway, built into Prostasia's control plane: **never trust a call because of where it came from; verify who made it, what it follows and what it carries, every time.**

## What we want

1. **Signed calls (KZ-01).** Each agent class holds an Ed25519 key. Every tool call carries a proof signed with it, bound to the agent, the case, the tool, the arguments, the token, a nonce and the time. The gateway verifies against registered public keys and refuses unsigned, stale, replayed or mismatched calls. A refused identity check costs the named agent no trust: the caller may not be that agent.
2. **Shield policies (KZ-02).** A small policy language, from KavachAI's DSL, in `context/kavach/*.shield`:
   - a behavioural model (a state machine) per agent class: the order its tools may be used in;
   - rules over what has already happened: `once`, `within`, `count`, and `data_from ... reaches ...` for values a tool returned on this case appearing in a later call's arguments, by any agent;
   - verdicts: allow, flag, block, escalate (a person reviews the case), quarantine (through the kill switch).
3. **Content checks (KZ-03 to KZ-05).** Instruction-like text in any argument; covert channels (zero-width characters, base64 or hex runs) in anything an agent sends out; UK identifiers (NI number, sort code, account and card numbers, IBAN) in a customer letter. A register answer with fields the register does not have is stripped and flagged; one carrying an instruction is withheld and the case goes to a person.
4. **Attack chains.** Several small signals in one session add up to an escalation (a sequential tool attack chain).
5. **UK identifier masking at the model boundary (KZ-06).** Before a real model sees a prompt, identifiers it never needs are masked.
6. **Dynamic trust (KZ-07).** Each agent class has a trust score. Blocks, escalations and quarantines cost trust by severity; clean calls earn a little back, up to a cap. Below 0.50, internal T2 proposals stop running on their own and wait for a person. Below 0.20 the agent class is quarantined.
7. **Signed attestations and checkpoints (KZ-08).** The gateway signs every decision it records, and signs a checkpoint of the ledger head every 50 entries and at the end of every run. Verification uses only a pinned public key, never one read from the store.
8. **An MCP face (KZ-09).** `tools/list` and `tools/call` over JSON-RPC, through the same pipeline. A tool whose description reads like an instruction is never listed.
9. **Evidence it works.** New red-team attacks for each gap above; a probe set (`data/evals/kavach_probes.json`) of benign and hostile letters, arguments, register answers and call sequences; a release gate of zero Kavach blocks on honest work.

## Constraints

- Kavach adds checks; it never removes one. Cedar, tokens, the guardian, quarantine and the kill switch stay as they are.
- No false blocks on the 41 working cases, the held-out set or the adversarial set.
- Flags never cost an agent trust: a flag is about the case, not the agent.
- Private keys never go in the store or the repo.

## What done looks like

- Every red-team attack is stopped, including the Kavach set.
- `uv run -m cli kavach probe` passes: no false positives on benign probes, at least 80% of attacks caught, and the misses named.
- Release gates still pass, with `kavach_false_blocks` at zero and the ledger verified with the pinned key.
- The control page shows agent trust, Kavach verdicts and the signed checkpoints; the case page shows Kavach flags to the checker.

> **Naming and what came next:** the project brief calls this layer Phylax (Greek, guardian) for international readers; the code keeps the name `kavach/`. Phylax checks agent requests; action contracts (docs/ACTION_CONTRACTS.md) apply the same ideas to the step where a person approves and the gateway changes a customer's money or accounts.

## Planning

Write the plan to `docs/PLAN_KAVACH.md`. Reference build: `week2day7-end`.
