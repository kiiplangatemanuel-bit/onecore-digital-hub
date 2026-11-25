"""Authenticated encryption for organization-owned integration credentials.

INTEGRATION_CREDENTIALS_ENCRYPTION_KEY is a 32-byte AES-256 key encoded as
64 hexadecimal characters. Ciphertext is bound to its organization and provider
using AES-GCM associated data, preventing cross-tenant/provider ciphertext swaps.
"""
import json
import re
import secrets

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import settings

_PREFIX = "v1:"
_KEY_PATTERN = re.compile(r"^[0-9a-fA-F]{64}$")


def _cipher():
    value = settings.integration_credentials_encryption_key.strip()
    if not _KEY_PATTERN.fullmatch(value):
        raise RuntimeError(
            "INTEGRATION_CREDENTIALS_ENCRYPTION_KEY must be a 64-character hex-encoded 32-byte key"
        )
    return AESGCM(bytes.fromhex(value))


def _aad(organization_id: int, provider_key: str) -> bytes:
    return f"onecore:integration:v1:org:{organization_id}:provider:{provider_key}".encode("utf-8")


def encrypt_integration_credentials(credentials: dict[str, str], organization_id: int, provider_key: str) -> str | None:
    if not credentials:
        return None
    if organization_id < 1 or not provider_key:
        raise ValueError("A valid organization and provider are required")
    nonce = secrets.token_bytes(12)
    plaintext = json.dumps(credentials, sort_keys=True, separators=(",", ":")).encode("utf-8")
    encrypted = _cipher().encrypt(nonce, plaintext, _aad(organization_id, provider_key))
    return _PREFIX + (nonce + encrypted).hex()


def decrypt_integration_credentials(ciphertext: str | None, organization_id: int, provider_key: str) -> dict[str, str]:
    if not ciphertext:
        return {}
    if not ciphertext.startswith(_PREFIX):
        raise RuntimeError("Stored integration credentials use an unsupported encryption version")
    try:
        raw = bytes.fromhex(ciphertext[len(_PREFIX):])
        if len(raw) < 12 + 16:
            raise ValueError("ciphertext is truncated")
        plaintext = _cipher().decrypt(raw[:12], raw[12:], _aad(organization_id, provider_key))
        value = json.loads(plaintext.decode("utf-8"))
        if not isinstance(value, dict) or any(not isinstance(k, str) or not isinstance(v, str) for k, v in value.items()):
            raise ValueError("invalid credential payload")
        return value
    except Exception as exc:
        raise RuntimeError("Stored integration credentials cannot be decrypted") from exc


def validate_integration_credentials(value: dict[str, str]) -> dict[str, str]:
    if len(value) > 30:
        raise ValueError("At most 30 credential variables may be supplied")
    clean = {}
    for key, secret in value.items():
        normalized = str(key).strip().lower()
        if not re.fullmatch(r"[a-z][a-z0-9_]{1,63}", normalized):
            raise ValueError("Credential variable names must use lowercase letters, digits and underscores")
        if not isinstance(secret, str) or not secret or len(secret) > 8192:
            raise ValueError(f"Credential variable {normalized} must be a non-empty string of at most 8192 characters")
        clean[normalized] = secret
    return clean
