# Plan: Prostasia on AgentCore

Source: `docs/RUNTIME.md`.

## Phase 1: The entry point
- `runtime/main.py`: `handle(payload)` with ops `health`, `work_case` and `run_queue`, calling the orchestrator. Wrapped by `BedrockAgentCoreApp` when the `aws` extra is installed; imports cleanly without it.
- [x] Test: the handler answers `health` and works a case on the stub

## Phase 2: Deployment files
- `agentcore/agentcore.json`: one runtime, Python 3.12, code zip, tagged `project=prostasia`. `agentcore/policy.json`: Bedrock model invocation, the needs-record KMS key, and S3 object-lock writes to the ledger bucket only. `agentcore/README.md`: deploy, invoke, load the Cedar policies into AgentCore Policy, and tear down.

## Phase 3: Cost
- `monitor.py`: Cost Explorer, last 14 days, filtered on `project=prostasia`.
