# Plan: Kavach, a Zero Trust layer beside Cedar

Source: `docs/KAVACH.md`. "Cedar decides whether a call is in the envelope; Kavach decides whether it makes sense."

## The pipeline

`control/gateway.py` runs ten stages around every agent call. Kavach owns stages 1 and 6 to 10:

| Stage | Check | Where |
|---|---|---|
| 1 | Signed identity: key, binding, clock, nonce | `kavach/identity.py` |
| 2-5 | Kill switch, token, arguments, Cedar | `control/` (unchanged) |
| 6 | Behavioural model and Shield rules | `kavach/monitor.py`, `context/kavach/prostasia.shield` |
| 7 | Injection, covert channels, letter PII | `kavach/threats.py`, `kavach/pii.py` |
| 8 | Attack chain in the session | `kavach/threats.py` |
| (run) | The tool | `agent/tools.py` |
| 9 | Register response: strip or withhold | `kavach/threats.py` |
| 10 | Signed attestation, ledger, checkpoint | `kavach/attest.py` |

Then trust moves (`kavach/trust.py`). `kavach/pipeline.py` holds the stages together.

## Phase 1: Signed calls
- `kavach/identity.py`: `Keyring` (agent side, private keys in memory), `Registry` (public keys in the `control` collection), `Verifier` (signature, binding to agent, case, tool, argument hash and token hash, 120-second clock window, nonce cache).
- `agent/flow.py` gives each node a signer with its token; `CaseTools` signs every call.
- A quarantined agent's keys are revoked; a new key is issued once it is released.
- [x] Tests: replay, swapped arguments, wrong agent, other token, stale proof, unknown key and revoked key are refused

## Phase 2: Shield
- `kavach/shield.py`: a Lark grammar cut down from KavachAI's DSL. `workflow` blocks (state machines, with `dangerous` states) and `rule` blocks (`once`, `within`, `count`, `data_from ... reaches ...`, comparisons on `case.`, `agent.` and `args.`, with `and`, `or`, `not`). Each rule has a plain-language `because`.
- `kavach/monitor.py`: a session is the life of one token. `inspect` judges without changing state; `commit` records the call and traces values from the tools named in flow rules, per case, across agents.
- `context/kavach/prostasia.shield`: models for A1 and A3 to A7 drawn from the reference run's real call sequences; rules for LPA access codes, vulnerability drivers, payee enumeration, essential payments without a payee check, and letters after a safeguarding flag (flag only).
- [x] Test: sequence, count, within and cross-agent flow behave as written

## Phase 3: Content and chains
- `kavach/threats.py`: injection patterns from KavachAI tuned so none fires on the bank's own letters or the case sets; covert channels; register schemas in `context/kavach/register_schemas.json`; recency-weighted session score and the STAC rule.
- `kavach/pii.py`: NI number, IBAN, sort code, account number, Luhn-checked card numbers, UK phone and email; `mask` runs in `agent/llm.py` before any real model call.
- [x] Tests: bank letters are clean; detectors fire on attacks; extra register fields are stripped and flagged

## Phase 4: Trust and graduated enforcement
- `kavach/trust.py`: start 0.70, cap 0.90, +0.005 per clean call; −0.05/0.10/0.20/0.30 by severity. Level changes go on the ledger. QUARANTINED goes through the kill switch.
- `Gateway.auto_execute` refuses T2 for RESTRICTED agents; `flow.py` leaves the proposal for a person instead of failing the case.
- [x] Test: levels fall by severity and the bottom quarantines

## Phase 5: Attestations and checkpoints
- `kavach/attest.py`: the gateway key lives in `.prostasia/kavach/` (git-ignored, owner-only). Every gateway record is signed. A checkpoint of the ledger head every 50 entries and at the end of every run. `verify` uses pinned keys only (`PROSTASIA_KAVACH_TRUSTED_KEYS` adds an auditor's).
- [x] Test: a rewritten chain passes `ledger.verify` and fails `attest.verify`

## Phase 6: MCP, the workbench and the CLI
- `kavach/mcp.py`: `tools/list` filtered by token and by description scanning; `tools/call` through the gateway; denials as JSON-RPC error −32001.
- Control page: agent trust, Kavach verdicts, signed checkpoints. Case page: Kavach flags and verdicts for the checker.
- `uv run -m cli kavach status|verify|checkpoint|policy|probe|trust-reset`.

## Phase 7: Evidence
- `evals/redteam.py`: fourteen Kavach attacks (K1 to K14) alongside the original twelve.
- `evals/kavach_probe.py` over `data/evals/kavach_probes.json` (54 probes, written by the generator).
- `evals/harness.py`: new gates `kavach_false_blocks` (zero) and `ledger_signed`.
- [x] 26 of 26 attacks stopped; probes pass; release gates pass on held-out and adversarial

## Risks
- **Pattern lists miss paraphrases.** The probe report names the misses (a French injection, a polite one). Identity, sequence and flow rules do not depend on wording, and nothing an agent says can move money.
- **Models too tight for a real model.** The state machines come from the stub's sequences. In shadow mode, watch `sequence:` blocks before Kavach enforces for a real model.
- **One process holds both sides locally.** Here the keyring and the gateway share a process. On AWS the runtime's workload identity holds the agent key and the gateway key is in KMS (Week 3).
