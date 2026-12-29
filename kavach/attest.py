"""Signed attestations and ledger checkpoints (KZ-08).

The ledger is hash-chained, so an edit to one entry breaks the chain. But anyone who can
write to the store can also recompute every hash after the edit, and the chain looks whole
again. Kavach closes that gap with a key the store does not hold:

  - every gateway decision carries an Ed25519 attestation by the gateway's key, and
  - every N entries the gateway signs a checkpoint of the ledger head (sequence and hash).

An auditor verifies with the gateway's public key alone. A rewritten chain no longer matches
its signed checkpoints, and nobody without the private key can sign new ones. Locally the key
is a file under .prostasia/kavach/ (never committed). On AWS it is an Ed25519 key in KMS
(set PROSTASIA_KAVACH_KMS_KEY_ID), and auditors pin its public key.
"""

from __future__ import annotations

import base64
import os
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    load_pem_private_key,
)

from backend.store import DocumentStore
from control import ledger
from kavach.identity import canonical, key_id, public_bytes, sha256

key_id_of = key_id

CHECKPOINTS = "kavach_checkpoints"
EVERY = int(os.getenv("PROSTASIA_KAVACH_CHECKPOINT_EVERY", "50"))
_lock = threading.RLock()


class GatewaySigner(Protocol):
    kid: str
    public_key: Ed25519PublicKey

    def sign(self, data: bytes) -> bytes: ...


class FileSigner:
    """A local Ed25519 key in a PEM file, created on first use with owner-only permissions."""

    def __init__(self, path: str | None = None) -> None:
        p = Path(path or os.getenv("PROSTASIA_KAVACH_KEY", ".prostasia/kavach/gateway_ed25519.pem"))
        p.parent.mkdir(parents=True, exist_ok=True)
        try:
            key = Ed25519PrivateKey.generate()
            with p.open("xb") as fh:
                fh.write(key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()))
            p.chmod(0o600)
        except FileExistsError:
            loaded = load_pem_private_key(p.read_bytes(), password=None)
            if not isinstance(loaded, Ed25519PrivateKey):
                raise ValueError(f"{p} is not an Ed25519 key") from None
            key = loaded
        self._key = key
        self.public_key = key.public_key()
        self.kid = key_id(self.public_key)

    def sign(self, data: bytes) -> bytes:
        return self._key.sign(data)


class KmsSigner:  # pragma: no cover - needs AWS
    """The gateway key as an Ed25519 key in AWS KMS (key spec ECC_NIST_EDWARDS25519).

    The private key never leaves KMS. The runtime's role needs kms:Sign and kms:GetPublicKey
    on this key only; nobody with database access can sign a checkpoint.
    """

    def __init__(self, key_id: str) -> None:
        import boto3
        from cryptography.hazmat.primitives.serialization import load_der_public_key

        self._kms, self._key_id = boto3.client("kms"), key_id
        pub = load_der_public_key(self._kms.get_public_key(KeyId=key_id)["PublicKey"])
        if not isinstance(pub, Ed25519PublicKey):
            raise ValueError(f"{key_id} is not an Ed25519 key")
        self.public_key = pub
        self.kid = key_id_of(pub)

    def sign(self, data: bytes) -> bytes:
        resp = self._kms.sign(KeyId=self._key_id, Message=data, MessageType="RAW",
                              SigningAlgorithm="ED25519_SHA_512")
        return resp["Signature"]


_signer: GatewaySigner | None = None


def signer() -> GatewaySigner:
    """The gateway's signer: a KMS key when PROSTASIA_KAVACH_KMS_KEY_ID is set, else a local file."""
    global _signer
    with _lock:
        if _signer is None:
            kms_key = os.getenv("PROSTASIA_KAVACH_KMS_KEY_ID")
            _signer = KmsSigner(kms_key) if kms_key else FileSigner()
        return _signer


def use(s: GatewaySigner) -> None:
    """Swap the gateway signer (Week 3 uses an Ed25519 key held in KMS)."""
    global _signer
    with _lock:
        _signer = s


def trusted_keys() -> dict[str, Ed25519PublicKey]:
    """The keys an auditor trusts: this gateway's, plus any pinned in PROSTASIA_KAVACH_TRUSTED_KEYS.

    Never read from the store: whoever can write the store could add a key of their own.
    """
    keys = {signer().kid: signer().public_key}
    for item in filter(None, os.getenv("PROSTASIA_KAVACH_TRUSTED_KEYS", "").split(",")):
        pub = Ed25519PublicKey.from_public_bytes(base64.urlsafe_b64decode(item + "=" * (-len(item) % 4)))
        keys[key_id(pub)] = pub
    return keys


def public_key_b64() -> str:
    return base64.urlsafe_b64encode(public_bytes(signer().public_key)).decode().rstrip("=")


# ---------------------------------------------------------------- attestations
def attest(record: dict) -> dict:
    digest = sha256(canonical(record))
    sig = base64.b64encode(signer().sign(digest.encode())).decode()
    return {"kid": signer().kid, "digest": digest, "sig": sig}


def verify_attestation(record: dict, keys: dict[str, Ed25519PublicKey] | None = None) -> bool:
    att = record.get("attestation")
    if not att:
        return False
    body = {k: v for k, v in record.items() if k != "attestation"}
    keys = keys or trusted_keys()
    if att["kid"] not in keys or sha256(canonical(body)) != att["digest"]:
        return False
    try:
        keys[att["kid"]].verify(base64.b64decode(att["sig"]), att["digest"].encode())
        return True
    except InvalidSignature:
        return False


# ---------------------------------------------------------------- checkpoints
def checkpoints(store: DocumentStore) -> list[dict]:
    return (store.get("control", CHECKPOINTS) or {}).get("items", [])


def checkpoint(store: DocumentStore) -> dict | None:
    """Sign the current ledger head. Returns the checkpoint, or None if the ledger is empty."""
    head = store.get("control", "ledger_head")
    if not head:
        return None
    with _lock:
        doc = store.get("control", CHECKPOINTS) or {"_id": CHECKPOINTS, "items": []}
        if doc["items"] and doc["items"][-1]["seq"] == head["seq"]:
            return doc["items"][-1]
        body = {"seq": head["seq"], "hash": head["hash"],
                "at": datetime.now(UTC).isoformat(timespec="seconds")}
        cp = {**body, "kid": signer().kid,
              "sig": base64.b64encode(signer().sign(canonical(body))).decode()}
        doc["items"].append(cp)
        store.put("control", doc)
    return cp


def maybe_checkpoint(store: DocumentStore) -> None:
    head = store.get("control", "ledger_head") or {"seq": 0}
    items = checkpoints(store)
    last = items[-1]["seq"] if items else 0
    if head["seq"] - last >= EVERY:
        checkpoint(store)


def verify(store: DocumentStore, keys: dict[str, Ed25519PublicKey] | None = None) -> dict:
    """Check the chain, then every signed checkpoint against the chain, with pinned keys only."""
    keys = keys or trusted_keys()
    chain_ok, chain_msg = ledger.verify(store)
    by_seq = {e["seq"]: e["hash"] for e in ledger.entries(store)}
    problems = [] if chain_ok else [chain_msg]
    items = checkpoints(store)
    for cp in items:
        body = {k: cp[k] for k in ("seq", "hash", "at")}
        pub = keys.get(cp["kid"])
        if pub is None:
            problems.append(f"checkpoint {cp['seq']} signed by an untrusted key")
            continue
        try:
            pub.verify(base64.b64decode(cp["sig"]), canonical(body))
        except InvalidSignature:
            problems.append(f"checkpoint {cp['seq']} has a bad signature")
            continue
        if by_seq.get(cp["seq"]) != cp["hash"]:
            problems.append(f"ledger at {cp['seq']} no longer matches its signed checkpoint")
    head = max(by_seq) if by_seq else 0
    signed_to = max((cp["seq"] for cp in items), default=0)
    if head > EVERY and not items:
        problems.append("no signed checkpoints")
    return {"ok": not problems, "problems": problems, "entries": head,
            "checkpoints": len(items), "signed_to": signed_to, "unsigned_tail": head - signed_to}
