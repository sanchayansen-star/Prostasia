"""Agent identity (KZ-01): Ed25519 keys and sender-constrained tool calls.

A capability token says what an agent may do. On its own it is a bearer credential: anyone
holding it can use it. Kavach binds every call to a key the agent holds. The agent signs an
envelope naming itself, the case, the tool, a hash of the arguments, a hash of the token, a
nonce and the time. The gateway checks the signature against the registered public key, the
binding to this exact call and token, the clock, and that the nonce is new. A stolen token,
a replayed request or a call with swapped arguments all fail.

Locally each agent class gets a key pair when its runtime first needs one. The gateway only
ever sees public keys. On AWS the agent runtime's workload identity holds the key.
"""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
import threading
import time
from collections import deque
from dataclasses import dataclass
from datetime import UTC, datetime

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from backend.store import DocumentStore

REGISTRY_ID = "kavach_identities"
MAX_SKEW_SECONDS = 120
NONCE_TTL_SECONDS = 600


class IdentityError(Exception):
    pass


def canonical(obj: object) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str).encode()


def sha256(data: bytes | str) -> str:
    return hashlib.sha256(data.encode() if isinstance(data, str) else data).hexdigest()


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def public_bytes(key: Ed25519PublicKey) -> bytes:
    return key.public_bytes(Encoding.Raw, PublicFormat.Raw)


def key_id(key: Ed25519PublicKey) -> str:
    return "kid-" + sha256(public_bytes(key))[:16]


@dataclass
class Signer:
    """What an agent runtime holds: its private key. Never leaves the runtime."""

    agent_id: str
    private_key: Ed25519PrivateKey

    @property
    def kid(self) -> str:
        return key_id(self.private_key.public_key())

    def prove(self, case_id: str, tool: str, args: dict, token: str | None) -> str:
        envelope = {"v": 1, "kid": self.kid, "agent_id": self.agent_id, "case_id": case_id,
                    "tool": tool, "args_sha256": sha256(canonical(args)),
                    "token_sha256": sha256(token or ""), "nonce": secrets.token_hex(12),
                    "ts": round(time.time(), 3)}
        body = canonical(envelope)
        return f"{_b64(body)}.{_b64(self.private_key.sign(body))}"


class Registry:
    """The gateway's view: public keys by key id, kept in the control collection."""

    def __init__(self, store: DocumentStore) -> None:
        self.store = store
        self._lock = threading.Lock()

    def _doc(self) -> dict:
        return self.store.get("control", REGISTRY_ID) or {"_id": REGISTRY_ID, "keys": {}}

    def register(self, agent_id: str, public_key: Ed25519PublicKey) -> str:
        kid = key_id(public_key)
        with self._lock:
            doc = self._doc()
            doc["keys"][kid] = {"agent_id": agent_id, "public_key": _b64(public_bytes(public_key)),
                                "registered_at": datetime.now(UTC).isoformat(timespec="seconds"),
                                "revoked": False}
            self.store.put("control", doc)
        return kid

    def revoke_agent(self, agent_id: str) -> int:
        with self._lock:
            doc = self._doc()
            n = 0
            for entry in doc["keys"].values():
                if entry["agent_id"] == agent_id and not entry["revoked"]:
                    entry["revoked"], n = True, n + 1
            self.store.put("control", doc)
        return n

    def lookup(self, kid: str) -> dict | None:
        return self._doc()["keys"].get(kid)

    def keys(self) -> dict[str, dict]:
        return self._doc()["keys"]


class Keyring:
    """The agent side: one signing key per agent class in this process."""

    def __init__(self, registry: Registry) -> None:
        self.registry = registry
        self._signers: dict[str, Signer] = {}
        self._lock = threading.Lock()

    def signer(self, agent_id: str) -> Signer:
        with self._lock:
            if agent_id not in self._signers:
                key = Ed25519PrivateKey.generate()
                self.registry.register(agent_id, key.public_key())
                self._signers[agent_id] = Signer(agent_id, key)
            return self._signers[agent_id]

    def rotate(self, agent_id: str) -> Signer:
        with self._lock:
            key = Ed25519PrivateKey.generate()
            self.registry.register(agent_id, key.public_key())
            self._signers[agent_id] = Signer(agent_id, key)
            return self._signers[agent_id]


class Verifier:
    """Checks a proof against the registry, the call and the clock; remembers nonces."""

    def __init__(self, registry: Registry) -> None:
        self.registry = registry
        self._nonces: dict[str, float] = {}
        self._order: deque[tuple[float, str]] = deque()   # expiry in arrival order: O(1) per call
        self._lock = threading.Lock()

    def verify(self, proof: str | None, *, agent_id: str, case_id: str, tool: str, args: dict,
               token: str | None, now: float | None = None) -> dict:
        if not proof or "." not in proof:
            raise IdentityError("unsigned call")
        body_b64, sig_b64 = proof.split(".", 1)
        try:
            body = _unb64(body_b64)
            envelope = json.loads(body)
        except (ValueError, json.JSONDecodeError) as err:
            raise IdentityError("malformed proof") from err
        entry = self.registry.lookup(envelope.get("kid", ""))
        if entry is None:
            raise IdentityError("unknown key")
        if entry["revoked"]:
            raise IdentityError("key revoked")
        if entry["agent_id"] != agent_id or envelope.get("agent_id") != agent_id:
            raise IdentityError("key does not belong to this agent")
        try:
            Ed25519PublicKey.from_public_bytes(_unb64(entry["public_key"])).verify(_unb64(sig_b64), body)
        except InvalidSignature as err:
            raise IdentityError("bad signature") from err
        expected = {"case_id": case_id, "tool": tool, "args_sha256": sha256(canonical(args)),
                    "token_sha256": sha256(token or "")}
        for field, value in expected.items():
            if envelope.get(field) != value:
                raise IdentityError(f"proof not bound to this call ({field})")
        now = now or time.time()
        if abs(now - float(envelope.get("ts", 0))) > MAX_SKEW_SECONDS:
            raise IdentityError("stale proof")
        self._spend(envelope["kid"] + ":" + str(envelope.get("nonce")), now)
        return envelope

    def _spend(self, key: str, now: float) -> None:
        with self._lock:
            while self._order and now - self._order[0][0] > NONCE_TTL_SECONDS:
                self._nonces.pop(self._order.popleft()[1], None)
            if key in self._nonces:
                raise IdentityError("replayed request")
            self._nonces[key] = now
            self._order.append((now, key))
