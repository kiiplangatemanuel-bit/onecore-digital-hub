"""Dedicated Fernet protection for taxpayer-specific OSCU communication keys."""
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import settings


def _fernet():
    key = settings.etims_encryption_key.strip()
    if not key:
        raise RuntimeError("ETIMS_ENCRYPTION_KEY is not configured")
    try:
        return Fernet(key.encode("ascii"))
    except (ValueError, UnicodeEncodeError) as exc:
        raise RuntimeError("ETIMS_ENCRYPTION_KEY is invalid") from exc


def encrypt_cmc_key(value: str) -> str:
    if not value or len(value) > 255:
        raise ValueError("Invalid KRA communication key")
    return _fernet().encrypt(value.encode("utf-8")).decode("ascii")


def decrypt_cmc_key(ciphertext: str) -> str:
    if not ciphertext:
        raise RuntimeError("OSCU device has not been initialized")
    try:
        return _fernet().decrypt(ciphertext.encode("ascii")).decode("utf-8")
    except (InvalidToken, UnicodeEncodeError) as exc:
        raise RuntimeError("Stored OSCU communication key cannot be decrypted") from exc
