# Status

## Built so far

**Week 1:** the pilot and its harness. **Week 2:** the control plane, the durable workflow, safeguarding, the guardian, evals, the red team and the Kavach Zero Trust layer.

- `control/`: Cedar policies (`policy.py`), capability tokens, the gateway (allow-listed arguments, rate limit, per-case budget, Cedar), the hash-chained ledger, the kill switch (L0 to L4), the guardian, and the effects applied after approval.
- `agent/flow.py`: the LangGraph workflow (intake, extract, verify, safeguard, needs, entitle, comms) with checkpoints and guards. `run_queue` supports parallel workers.
- `agent/quarantine.py`, A5 safeguarding (`graph/projection.py`, S-01 and S-02) and A7 needs steward.
- Maker-checker in the workbench; T2 proposals run automatically; T3 proposals wait for a person.
- `kavach/`: the Zero Trust layer from KavachAI. Ed25519-signed, sender-constrained calls; Shield policies (`context/kavach/prostasia.shield`: a behavioural model per agent and rules over what has already happened, including cross-agent data flow); content checks (injection, covert channels, letter PII, register poisoning); attack chains; dynamic trust with graduated enforcement; signed attestations and ledger checkpoints verified with a pinned key; an MCP face; UK identifier masking before a real model.
- `evals/`: the harness (with `kavach_false_blocks` and `ledger_signed` gates), the red team and the Kavach probe set.
- Workbench pages: queue, case (approve or reject, with Kavach flags), instructions, control (with agent trust, Kavach verdicts and signed checkpoints).

On the stub: queue 41 of 41, held out 26 of 26, adversarial 14 of 14, with no Kavach false blocks; all 26 attacks stopped (12 Week 2, 14 Kavach); Kavach probes: no false positives on 33 benign probes, 19 of 21 attacks caught, the two paraphrased injections named as misses.

## How to run

```bash
uv run -m cli seed
uv run -m agent --cap 10
uv run -m cli serve                      # approve proposals as COL-01, COL-02 or team leader COL-10
uv run -m cli eval --set adversarial
uv run -m cli redteam
uv run -m cli kavach probe               # content, register and sequence probes
uv run -m cli kavach status              # trust, recent verdicts, signed ledger
uv run -m cli kavach verify              # check the ledger with the pinned key only
uv run -m cli kill 3 --by you --reason drill
uv run -m cli check
```

## Next

Week 3 Day 1: a portable system of record (`labs/week3day1_product_PORTABLE.md`).
