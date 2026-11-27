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
