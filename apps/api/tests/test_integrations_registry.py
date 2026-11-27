from app.integrations import registry


def test_provider_configuration_is_not_reported_as_live_verification(monkeypatch):
    monkeypatch.setattr(registry, "PROVIDERS", {
        "mpesa": {"enabled": True, "configured": True},
        "etims": {"enabled": True, "configured": False},
        "bank": {"enabled": False, "configured": True},
    })
    status = registry.public_provider_status()
    assert status["mpesa"]["status"] == "configured_unverified"
    assert status["mpesa"]["verification"] == "not_verified"
    assert status["mpesa"]["connectivity_status"] == "not_verified"
    assert status["mpesa"]["connectivity_verified"] is False
    assert status["etims"]["status"] == "missing_environment"
    assert status["bank"]["status"] == "disabled"
    assert all(item["verification"] == "not_verified" for item in status.values())
    assert all(item["connectivity_verified"] is False for item in status.values())



def test_platform_shared_credentials_use_dedicated_fernet_key(monkeypatch):
    from cryptography.fernet import Fernet
    from fastapi import HTTPException
    from app.api import integration_registry
    from app.core.config import settings

    tenant_key = "ab" * 32
    platform_key = Fernet.generate_key().decode("ascii")
    monkeypatch.setattr(settings, "integration_credentials_encryption_key", tenant_key)
    monkeypatch.setattr(settings, "platform_integration_credentials_encryption_key", platform_key)

    cipher = integration_registry._credential_cipher()
    encrypted = cipher.encrypt(b'{"api_key":"test-secret"}')
    assert cipher.decrypt(encrypted) == b'{"api_key":"test-secret"}'

    monkeypatch.setattr(settings, "platform_integration_credentials_encryption_key", "")
    try:
        integration_registry._credential_cipher()
    except HTTPException as exc:
        assert exc.status_code == 503
    else:
        raise AssertionError("Missing platform encryption key must fail closed")


def test_platform_runtime_decrypts_shared_credentials_with_platform_key(monkeypatch):
    import json
    from cryptography.fernet import Fernet
    from app.core import database
    from app.core.config import settings
    from app.services import platform_provider_runtime

    platform_key = Fernet.generate_key()
    legacy_tenant_key = "ab" * 32
    payload = {"api_key": "runtime-test-secret"}
    encrypted = Fernet(platform_key).encrypt(json.dumps(payload).encode()).decode("ascii")

    class Query:
        def filter_by(self, **kwargs):
            assert kwargs == {"provider_key": "email_provider", "enabled": True}
            return self

        def first(self):
            return type("Credential", (), {"encrypted_payload": encrypted})()

    class FakeSession:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, statement):
            assert "app.integration_worker" in str(statement)

        def query(self, model):
            return Query()

    monkeypatch.setattr(settings, "platform_integration_credentials_encryption_key", platform_key.decode("ascii"))
    monkeypatch.setattr(settings, "integration_credentials_encryption_key", legacy_tenant_key)
    monkeypatch.setattr(database, "SessionLocal", FakeSession)

    assert platform_provider_runtime.get_platform_shared_credentials("email_provider") == payload
