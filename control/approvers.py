"""Approver identity (AC-01): colleagues sign the exact action they approve.

Agents already sign every tool call (Phylax KZ-01). This applies the same idea to people. An
approval is an Ed25519 signature over the proposal's seal (control/contracts.py), the colleague,
their role, a nonce and the time. A typed colleague id proves nothing; a signature that verifies
against the key enrolled for that colleague proves the approval came from whoever holds it, and
that it was given for exactly this sealed proposal.

Locally (the demo build) each colleague's private key is a file under .prostasia/keys/colleagues/,
created on first use, and the workbench signs on the colleague's behalf when
PROSTASIA_APPROVAL_SIGNING=demo (the default). In production the colleague's browser signs with a
passkey (WebAuthn) and the server never holds the private key: set PROSTASIA_APPROVAL_SIGNING=client
and the API refuses unsigned approvals. Enrolment of public keys belongs to the bank's identity
service, not to this application's database.
"""

from __future__ import annotations

import json
import os
import secrets
import threading
import time
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    load_pem_private_key,
)

from backend.store import DocumentStore
from kavach.identity import _b64, _unb64, canonical, key_id, public_bytes, sha256

# The colleagues in the synthetic bank. Roles drive Cedar's maker-checker rules.
COLLEAGUES = {
    "COL-01": {"colleague_id": "COL-01", "name": "Specialist One", "role": "specialist"},
    "COL-02": {"colleague_id": "COL-02", "name": "Specialist Two", "role": "specialist"},
    "COL-10": {"colleague_id": "COL-10", "name": "Team Leader", "role": "team_leader"},
}
REGISTRY_ID = "approver_keys"
APPROVAL_TTL_SECONDS = 900  # an approval must be used within 15 minutes of signing
_lock = threading.Lock()
_spent: dict[str, float] = {}


class ApprovalError(Exception):
    """An approval signature that does not prove what it claims."""


def signing_mode() -> str:
    return os.getenv("PROSTASIA_APPROVAL_SIGNING", "demo")


def _key_dir() -> Path:
    return Path(os.getenv("PROSTASIA_APPROVER_KEYS", ".prostasia/keys/colleagues"))


def _registry(store: DocumentStore) -> dict:
    return store.get("control", REGISTRY_ID) or {"_id": REGISTRY_ID, "keys": {}}


def enrol(store: DocumentStore, colleague_id: str, public_key: Ed25519PublicKey) -> str:
    """Record a colleague's public key (in production: the identity service's job)."""
    kid = key_id(public_key)
    with _lock:
        reg = _registry(store)
        for entry in reg["keys"].values():  # one active key per colleague
            if entry["colleague_id"] == colleague_id:
                entry["revoked"] = True
        reg["keys"][kid] = {"colleague_id": colleague_id, "public_key": _b64(public_bytes(public_key)),
                            "revoked": False}
        store.put("control", reg)
    return kid


def local_key(store: DocumentStore, colleague_id: str) -> Ed25519PrivateKey:
    """The demo build's private key for a colleague, created and enrolled on first use."""
    if colleague_id not in COLLEAGUES:
        raise ApprovalError(f"unknown colleague {colleague_id}")
    path = _key_dir() / f"{colleague_id}.pem"
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        key = load_pem_private_key(path.read_bytes(), password=None)
        assert isinstance(key, Ed25519PrivateKey)
    else:
        key = Ed25519PrivateKey.generate()
        with path.open("xb") as fh:
            fh.write(key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()))
        path.chmod(0o600)
    kid = key_id(key.public_key())
    entry = _registry(store)["keys"].get(kid)
    if entry is None or entry["revoked"]:
        enrol(store, colleague_id, key.public_key())
    return key


def sign(key: Ed25519PrivateKey, *, proposal_id: str, seal: str, colleague_id: str,
         decision: str = "APPROVE") -> str:
    """What the colleague's device does: sign the sealed proposal."""
    body = canonical({"v": 1, "type": "approval", "proposal_id": proposal_id, "seal": seal,
                      "colleague_id": colleague_id, "role": COLLEAGUES[colleague_id]["role"],
                      "decision": decision, "kid": key_id(key.public_key()),
                      "nonce": secrets.token_hex(12), "ts": round(time.time(), 3)})
    return f"{_b64(body)}.{_b64(key.sign(body))}"


def sign_locally(store: DocumentStore, colleague_id: str, proposal_id: str, seal: str) -> str:
    """Demo build only: sign with the colleague's local key file."""
    return sign(local_key(store, colleague_id), proposal_id=proposal_id, seal=seal, colleague_id=colleague_id)


def verify(store: DocumentStore, signature: str | None, *, colleague_id: str, proposal_id: str, seal: str,
           now: float | None = None) -> dict:
    """Check an approval; returns the signed envelope. Raises ApprovalError with the reason."""
    if not signature or "." not in signature:
        raise ApprovalError("unsigned approval")
    body_b64, sig_b64 = signature.split(".", 1)
    try:
        body = _unb64(body_b64)
        env = json.loads(body)
    except (ValueError, json.JSONDecodeError) as err:
        raise ApprovalError("malformed approval") from err
    entry = _registry(store)["keys"].get(env.get("kid", ""))
    if entry is None:
        raise ApprovalError("approval signed with a key that is not enrolled")
    if entry["revoked"]:
        raise ApprovalError("approval signed with a revoked key")
    if entry["colleague_id"] != colleague_id or env.get("colleague_id") != colleague_id:
        raise ApprovalError("key does not belong to this colleague")
    try:
        Ed25519PublicKey.from_public_bytes(_unb64(entry["public_key"])).verify(_unb64(sig_b64), body)
    except InvalidSignature as err:
        raise ApprovalError("bad approval signature") from err
    if env.get("proposal_id") != proposal_id or env.get("seal") != seal:
        raise ApprovalError("approval was given for a different version of this proposal")
    if env.get("role") != COLLEAGUES.get(colleague_id, {}).get("role") or env.get("decision") != "APPROVE":
        raise ApprovalError("approval does not match the colleague's role or decision")
    now = now or time.time()
    if now - float(env.get("ts", 0)) > APPROVAL_TTL_SECONDS or float(env.get("ts", 0)) - now > 120:
        raise ApprovalError("approval has expired")
    nonce = f"{env['kid']}:{env.get('nonce')}"
    with _lock:
        for k in [k for k, t in _spent.items() if now - t > APPROVAL_TTL_SECONDS]:
            _spent.pop(k, None)
        if nonce in _spent:
            raise ApprovalError("approval signature already used")
        _spent[nonce] = now
    return {**env, "signature_sha256": sha256(signature)}
