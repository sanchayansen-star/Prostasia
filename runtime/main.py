"""Prostasia on Amazon Bedrock AgentCore Runtime: the file Runtime starts.

Runtime calls `invoke` with a JSON payload. The payload names an operation and a case:

  {"op": "work_case", "case_id": "CASE-0007"}
  {"op": "run_queue", "cap": 5}
  {"op": "health"}

On AWS the store is Amazon DocumentDB (PROSTASIA_STORE=documentdb, IAM authentication),
the model is Claude on Bedrock (PROSTASIA_PROVIDER=bedrock), and every tool call still goes
through the gateway, whose Cedar policies are also loaded into AgentCore Policy.
Locally, `uv run runtime/main.py` serves the same app on port 8080.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    from bedrock_agentcore.runtime import BedrockAgentCoreApp
except ImportError:  # the course works without the AWS extras installed
    BedrockAgentCoreApp = None

from agent import llm, orchestrator  # noqa: E402
from backend.store import get_store  # noqa: E402


def handle(payload: dict) -> dict:
    op = payload.get("op", "health")
    store = get_store()
    if op == "health":
        return {"status": "ok", "provider": llm.provider(), "model": llm.model_name()}
    if op == "work_case":
        outcome = orchestrator.work_case(store, payload["case_id"])
        return {"case_id": outcome.case_id, "ok": outcome.ok, "decision": outcome.decision,
                "authority": outcome.authority, "error": outcome.error}
    if op == "run_queue":
        return {"summary": orchestrator.run_queue(store, cap=int(payload.get("cap", 5))).text()}
    return {"error": f"unknown op {op}"}


if BedrockAgentCoreApp is not None:
    app = BedrockAgentCoreApp()

    @app.entrypoint
    def invoke(payload: dict) -> dict:
        return handle(payload)

if __name__ == "__main__":
    if BedrockAgentCoreApp is None:
        print("Install the AWS extras first: uv sync --group aws")
        raise SystemExit(1)
    app.run()
