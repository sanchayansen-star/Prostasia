# Status

## Built so far

The finished product.

**Week 1:** the pilot and its harness: store, agents, rules engine, retrieval, retries, the workbench.

**Week 2:** the control plane (Cedar, tokens, gateway, maker-checker, ledger), the LangGraph workflow with checkpoints, quarantine, safeguarding (S-01, S-02), the needs steward, guardian, canaries, the kill switch, evals and the red team; and `kavach/`, the Zero Trust layer from KavachAI: Ed25519-signed agent calls, Shield behavioural models and temporal and data-flow rules (`context/kavach/prostasia.shield`), content threats (injection, covert channels, letter PII, register poisoning), attack chains, dynamic trust with graduated enforcement, signed attestations and ledger checkpoints, an MCP face, and UK identifier masking before a real model.

**Week 3:**
- `backend/stores.py`: SQLite, Amazon DocumentDB (PyMongo, IAM, TLS, change streams) and Couchbase (SQL++) behind one interface, with conformance tests. `PROSTASIA_STORE` chooses.
- `control/fle.py`: envelope encryption of needs records (AWS KMS or a local key), least decryption.
- `control/evidence.py`: evidence packets (with the Kavach context and a gateway-signed integrity block), replay, who authorised (with packet and checkpoint verification), write-once export carrying the signed checkpoints.
- `outcomes/`: the DuckDB mart, the parity test with bootstrap intervals, A8 commentary.
- `runtime/main.py` and `agentcore/`: the AgentCore deployment, with the Kavach gateway key in KMS (`ECC_NIST_EDWARDS25519`). `monitor.py`: tagged spend.
- `control/autonomy.py`: staged autonomy S0 to S2, demoted by a Kavach quarantine or a ledger that does not verify.
- Retrieval v2 (docs/RETRIEVAL.md, ADR-003): a point-in-time manual (`agent/manual.py`, `context/manual_history.yaml`), pluggable embeddings (`agent/embeddings.py`: hashed, local BGE, Bedrock Titan V2), in-memory and DocumentDB HNSW indexes (`agent/vector_index.py`), a cross-encoder reranker (`agent/rerank.py`), calibrated abstention, and the evidence packet recording the manual version and SHA-256 of every passage the model saw; replay checks them. `evals/retrieval_eval.py` and `data/evals/retrieval_set.json` (84 labelled questions, dev and held-out) feed a retrieval section in the release gates.
- Action contracts (docs/ACTION_CONTRACTS.md, ADR-004): `control/contracts.py` and `control/approvers.py`. Every proposal is sealed when an agent makes it; approvals are Ed25519 signatures by enrolled colleague keys over the seal; at execution the relied-on facts are re-checked (STALE otherwise) and money moves only after the hold; execution is claimed exactly once (`insert_new` on every store adapter); postconditions verify the effect (a breach is reversed and pauses the action type); a gateway-signed receipt goes in the evidence packet. The release effect pays only the approved amount. `cli proposals`, `cli approve`, `cli actions`; `evals/action_sweep.py` (H8).
- `docs/reports/RELEASE_GATES.md`: all gates passed on the stub: queue 41, held out 26 and adversarial 14 with no Kavach false blocks and a signed ledger; 32 of 32 red-team attacks stopped (six against the action contracts); H8: the whole queue approved through the API in review order, 67 executed, 79 contracts and 79 receipts verified; Kavach probes passed (0 false positives on 33 benign, 19 of 21 attacks caught, misses named). Retrieval on held-out with BGE-small and the MiniLM reranker: recall@3 0.93, MRR 0.78, abstention 0.80, false abstention 0.04, no superseded text (gates passed).

## How to run

Follow one case from start to finish in `docs/END_TO_END.md`. The short version:

```bash
uv run -m cli seed
uv run -m agent --cap 10
uv run -m cli serve                 # queue, cases, evidence, control, outcomes
uv run -m cli proposals CASE-0001   # a case's proposals in review order
uv run -m cli approve <proposal_id> --as COL-01      # signed approval; --second COL-10 over £10,000
uv run -m cli actions verify        # every contract and receipt, with the pinned gateway key
uv run -m cli outcomes
uv run -m cli replay <proposal_id>
uv run -m cli export-ledger
uv run -m cli gates
uv run -m cli redteam
uv run -m cli retrieval             # retrieval quality and gates (add --calibrate, --build-index)
uv run -m cli kavach probe
uv run -m cli kavach verify          # the ledger, with the pinned gateway key only
uv run -m cli check
PROSTASIA_STORE=mongomock uv run -m agent --cap 3    # the DocumentDB adapter, in memory
```

AWS deployment: `agentcore/README.md`.

## Next

The capstone write-up: share it in `community_contributions/`.
