# Status

## Built so far

The finished product.

**Week 1:** the pilot and its harness: store, agents, rules engine, retrieval, retries, the workbench.

**Week 2:** the control plane (Cedar, tokens, gateway, maker-checker, ledger), the LangGraph workflow with checkpoints, quarantine, safeguarding (S-01, S-02), the needs steward, guardian, canaries, the kill switch, evals and the red team.

**Week 3:**
- `backend/stores.py`: SQLite, Amazon DocumentDB (PyMongo, IAM, TLS, change streams) and Couchbase (SQL++) behind one interface, with conformance tests. `PROSTASIA_STORE` chooses.
- `control/fle.py`: envelope encryption of needs records (AWS KMS or a local key), least decryption.
- `control/evidence.py`: evidence packets, replay, who authorised, write-once export.
- `outcomes/`: the DuckDB mart, the parity test with bootstrap intervals, A8 commentary.
- `runtime/main.py` and `agentcore/`: the AgentCore deployment. `monitor.py`: tagged spend.
- `control/autonomy.py`: staged autonomy S0 to S2.
- `docs/reports/RELEASE_GATES.md`: all gates passed on the stub.

## How to run

```bash
uv run -m cli seed
uv run -m agent --cap 10
uv run -m cli serve                 # queue, cases, evidence, control, outcomes
uv run -m cli outcomes
uv run -m cli replay <proposal_id>
uv run -m cli export-ledger
uv run -m cli gates
uv run -m cli check
PROSTASIA_STORE=mongomock uv run -m agent --cap 3    # the DocumentDB adapter, in memory
```

AWS deployment: `agentcore/README.md`.

## Next

The capstone write-up: share it in `community_contributions/`.
