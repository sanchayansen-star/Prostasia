"""Just-in-time capability tokens (RC-02).

The orchestrator mints a token for one agent, one case and a set of tools, valid for a few
minutes. Agents hold no standing credentials: a token from one case is useless on another,
and write tokens can be redeemed once.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from dataclasses import dataclass

_SECRET = os.getenv("PROSTASIA_TOKEN_SECRET", "").encode() or secrets.token_bytes(32)
_used: set[str] = set()
_lock = threading.Lock()
DEFAULT_TTL = 300


@dataclass(frozen=True)
class Claims:
    jti: str
    agent_id: str
    case_id: str
    tools: tuple[str, ...]
    exp: float
    single_use: bool


class TokenError(Exception):
    pass


def _sign(body: bytes) -> str:
    return hmac.new(_SECRET, body, hashlib.sha256).hexdigest()


def mint(agent_id: str, case_id: str, tools: list[str], *, ttl: int = DEFAULT_TTL,
         single_use: bool = False) -> str:
    claims = {"jti": secrets.token_hex(8), "agent_id": agent_id, "case_id": case_id,
              "tools": sorted(tools), "exp": time.time() + ttl, "single_use": single_use}
    body = base64.urlsafe_b64encode(json.dumps(claims).encode())
    return f"{body.decode()}.{_sign(body)}"


def verify(token: str | None, *, now: float | None = None, redeem: bool = False) -> Claims:
    if not token or "." not in token:
        raise TokenError("no token")
    body, sig = token.rsplit(".", 1)
    if not hmac.compare_digest(_sign(body.encode()), sig):
        raise TokenError("bad signature")
    data = json.loads(base64.urlsafe_b64decode(body))
    claims = Claims(data["jti"], data["agent_id"], data["case_id"], tuple(data["tools"]),
                    data["exp"], data["single_use"])
    if (now or time.time()) > claims.exp:
        raise TokenError("expired")
    if claims.single_use and redeem:
        with _lock:
            if claims.jti in _used:
                raise TokenError("already used")
            _used.add(claims.jti)
    return claims
