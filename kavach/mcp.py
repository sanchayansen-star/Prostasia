"""An MCP face on the gateway (KZ-09), as KavachAI's proxy presents it.

Agents that speak the Model Context Protocol send JSON-RPC 2.0 messages. This facade answers
two methods, and every tool call still goes through the gateway's full pipeline:

  tools/list   the tools this caller's token allows, minus any whose description reads like
               an instruction to a model (tool-description poisoning)
  tools/call   the call, with the capability token and the signed proof in params._meta

A denial comes back as a JSON-RPC error with code -32001 and the reasons in `data`. On AWS
the AgentCore Gateway is the MCP endpoint; this module shows the same contract locally.
"""

from __future__ import annotations

import inspect
import json
from typing import Any

from control import ledger, tokens
from control.gateway import ALLOWED_ARGS, Gateway, PolicyDenied
from kavach import threats

DENIED = -32001
INVALID = -32602
UNKNOWN_METHOD = -32601


def _error(rid: Any, code: int, message: str, data: dict | None = None) -> dict:
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": message, "data": data or {}}}


def _schema(tool: str) -> dict:
    props = {a: {"type": "object" if a in {"proposal", "letter", "finding", "params"} else "string"}
             for a in sorted(ALLOWED_ARGS.get(tool, set()))}
    return {"type": "object", "properties": props, "additionalProperties": False}


class McpFacade:
    def __init__(self, gateway: Gateway) -> None:
        self.gw = gateway
        self.withheld: dict[str, str] = {}
        for name in gateway.tools:
            signal = threats.injection(self.description(name))
            if signal is not None:
                self.withheld[name] = signal.detail
                ledger.append(gateway.store, "kavach_tool_withheld", {"tool": name, "why": signal.detail})

    def description(self, tool: str) -> str:
        return inspect.getdoc(self.gw.tools[tool]) or tool.replace("_", " ")

    def handle(self, message: dict) -> dict:
        rid, method, params = message.get("id"), message.get("method"), message.get("params") or {}
        if method == "tools/list":
            return self._list(rid, params)
        if method == "tools/call":
            return self._call(rid, params)
        return _error(rid, UNKNOWN_METHOD, f"unknown method {method}")

    def _list(self, rid: Any, params: dict) -> dict:
        try:
            claims = tokens.verify((params.get("_meta") or {}).get("token"))
        except tokens.TokenError as err:
            return _error(rid, DENIED, f"token: {err}")
        tools = [{"name": t, "description": self.description(t).splitlines()[0], "inputSchema": _schema(t)}
                 for t in claims.tools if t in self.gw.tools and t not in self.withheld]
        return {"jsonrpc": "2.0", "id": rid, "result": {"tools": tools}}

    def _call(self, rid: Any, params: dict) -> dict:
        meta = params.get("_meta") or {}
        name, args = params.get("name"), params.get("arguments") or {}
        if not name or not isinstance(args, dict):
            return _error(rid, INVALID, "name and arguments are required")
        if name in self.withheld:
            return _error(rid, DENIED, "tool withheld: its description reads like an instruction",
                          {"why": self.withheld[name]})
        try:
            result = self.gw.call(meta.get("agent_id", ""), meta.get("case_id", ""), name, args,
                                  meta.get("token"), meta.get("proof"))
        except PolicyDenied as denied:
            return _error(rid, DENIED, denied.reason, json.loads(json.dumps(denied.detail, default=str)))
        text = json.dumps(result, default=str)
        return {"jsonrpc": "2.0", "id": rid, "result": {"content": [{"type": "text", "text": text}],
                                                         "isError": False}}
