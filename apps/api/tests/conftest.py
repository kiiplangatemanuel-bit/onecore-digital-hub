"""Shared deterministic test-only configuration for the OneCore API suite."""
import os

import pytest

# Valid Fernet key for disposable test processes only. Never use this value in
# any deployed environment or as a production MFA encryption key.
_TEST_MFA_FERNET_KEY = "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="
os.environ.setdefault("MFA_ENCRYPTION_KEY", _TEST_MFA_FERNET_KEY)


@pytest.fixture(autouse=True)
def configure_test_mfa_encryption_key(monkeypatch):
    from app.core.config import settings

    monkeypatch.setenv("MFA_ENCRYPTION_KEY", _TEST_MFA_FERNET_KEY)
    monkeypatch.setattr(settings, "mfa_encryption_key", _TEST_MFA_FERNET_KEY)
