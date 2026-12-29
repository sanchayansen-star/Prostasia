# Prostasia on AgentCore

From the Platform Team.

## What we want

1. **`runtime/main.py`**: an AgentCore app with one entry point taking `{"op": "health" | "work_case" | "run_queue", ...}`, calling the same orchestrator. It must still import and work without the AWS extras installed.
2. **`agentcore/agentcore.json` and `agentcore/policy.json`**: one runtime, Python 3.12, tagged `project=prostasia`, with IAM permissions only for Bedrock, the needs-record KMS key, `kms:Sign` and `kms:GetPublicKey` on the Kavach gateway key (an Ed25519 key in KMS) and write-once ledger export.
3. **The same Cedar policies** loaded into AgentCore Policy at the Gateway, so local tests and production enforce identical rules. The Kavach Shield policy ships with the runtime and runs in the gateway after Cedar.
4. **`monitor.py`**: tagged spend over the last 14 days.

## What done looks like

- A test calls the runtime's handler for `health` and `work_case` on the stub.
- The lab (`labs/week3day5.ipynb`) deploys and tears down cleanly.

## Planning

Write the plan to `docs/PLAN_RUNTIME.md`. Reference build: `week3day7-end`.
