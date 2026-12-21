"""Field-level encryption for needs records (RC-20).

Sensitive fields are encrypted by the application before they reach the database, so a
database administrator, a backup or a generic database MCP server sees only ciphertext.
Envelope encryption: a data key encrypts the fields (AES-256-GCM); a key-encryption key in
AWS KMS (or a local key file for the course) wraps the data key.

As with Amazon DocumentDB's client-side FLE, encrypted values can only be matched by
equality, and only through a blind index. Needs records are therefore always fetched by
person, never searched by content.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
from functools import lru_cache
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

SENSITIVE = ("adjustments", "fg21_driver", "consent", "review_by")
LOCAL_KEY = Path(os.getenv("PROSTASIA_LOCAL_KEK", ".prostasia/local_kek.bin"))


class LocalKms:
    """Stand-in for AWS KMS on a laptop: a key file that never leaves .prostasia/."""

    key_id = "local-kek"

    def __init__(self) -> None:
        if not LOCAL_KEY.exists():
            LOCAL_KEY.parent.mkdir(parents=True, exist_ok=True)
            LOCAL_KEY.write_bytes(AESGCM.generate_key(bit_length=256))
        self._kek = LOCAL_KEY.read_bytes()

    def wrap(self, data_key: bytes) -> bytes:
        nonce = os.urandom(12)
        return nonce + AESGCM(self._kek).encrypt(nonce, data_key, b"prostasia-dek")

    def unwrap(self, blob: bytes) -> bytes:
        return AESGCM(self._kek).decrypt(blob[:12], blob[12:], b"prostasia-dek")


class AwsKms:  # pragma: no cover - needs AWS
    def __init__(self, key_id: str) -> None:
        import boto3

        self.key_id, self.client = key_id, boto3.client("kms")

    def wrap(self, data_key: bytes) -> bytes:
        return self.client.encrypt(KeyId=self.key_id, Plaintext=data_key)["CiphertextBlob"]

    def unwrap(self, blob: bytes) -> bytes:
        return self.client.decrypt(CiphertextBlob=blob)["Plaintext"]


@lru_cache(maxsize=1)
def kms():
    key_id = os.getenv("PROSTASIA_KMS_KEY_ID")
    return AwsKms(key_id) if key_id else LocalKms()


class Vault:
    def __init__(self, provider=None) -> None:
        self.kms = provider or kms()
        self._dek = AESGCM.generate_key(bit_length=256)
        self.wrapped = base64.b64encode(self.kms.wrap(self._dek)).decode()

    @classmethod
    def from_wrapped(cls, wrapped: str, provider=None) -> Vault:
        v = cls.__new__(cls)
        v.kms = provider or kms()
        v.wrapped = wrapped
        v._dek = v.kms.unwrap(base64.b64decode(wrapped))
        return v

    def encrypt(self, value) -> str:
        nonce = os.urandom(12)
        ct = AESGCM(self._dek).encrypt(nonce, json.dumps(value).encode(), None)
        return base64.b64encode(nonce + ct).decode()

    def decrypt(self, blob: str):
        raw = base64.b64decode(blob)
        return json.loads(AESGCM(self._dek).decrypt(raw[:12], raw[12:], None))

    def blind_index(self, value: str) -> str:
        return hmac.new(self._dek, value.encode(), hashlib.sha256).hexdigest()


def protect(record: dict, vault: Vault) -> dict:
    out = {k: v for k, v in record.items() if k not in SENSITIVE}
    out["enc"] = {k: vault.encrypt(record[k]) for k in SENSITIVE if k in record}
    out["key"] = {"kms_key_id": vault.kms.key_id, "wrapped_dek": vault.wrapped}
    return out


def reveal(record: dict, fields: tuple[str, ...] = SENSITIVE, provider=None) -> dict:
    if "enc" not in record:
        return record
    vault = Vault.from_wrapped(record["key"]["wrapped_dek"], provider)
    plain = {k: v for k, v in record.items() if k not in {"enc", "key"}}
    for k in fields:
        if k in record["enc"]:
            plain[k] = vault.decrypt(record["enc"][k])
    return plain
