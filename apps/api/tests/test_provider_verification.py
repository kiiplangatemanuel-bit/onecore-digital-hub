from types import SimpleNamespace

from app.integrations.registry import public_provider_status
from app.api.mpesa import verify_daraja_connection


def test_provider_configuration_is_not_misreported_as_connectivity_verification(monkeypatch):
    import app.integrations.registry as registry

    monkeypatch.setattr(registry, "PROVIDERS", {
        "mpesa": {"enabled": True, "configured": True},
        "bank": {"enabled": True, "configured": True},
        "etims": {"enabled": True, "configured": True},
        "email": {"enabled": False, "configured": False},
    })
    status = public_provider_status()
    assert status["mpesa"]["status"] == "configured_unverified"
    assert status["mpesa"]["connectivity_status"] == "not_verified"
    assert status["mpesa"]["connectivity_verified"] is False
    assert status["bank"]["status"] == "configured_unverified"
    assert status["bank"]["connectivity_verified"] is False
    assert status["etims"]["status"] == "configured_unverified"
    assert status["etims"]["connectivity_verified"] is False
    assert status["email"]["status"] == "disabled"


def test_daraja_connection_verification_uses_oauth_without_initiating_payment(monkeypatch):
    import app.api.mpesa as mpesa

    class FakeClient:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    audited = []
    committed = []
    monkeypatch.setattr(mpesa, "_enabled", lambda: None)
    monkeypatch.setattr(mpesa, "_token", lambda client: "secret-token-not-returned")
    monkeypatch.setattr(mpesa.httpx, "Client", lambda **kwargs: FakeClient())
    monkeypatch.setattr(mpesa, "_audit", lambda *args: audited.append(args))
    monkeypatch.setattr(mpesa.settings, "mpesa_base_url", "https://sandbox.safaricom.co.ke")
    membership = SimpleNamespace(organization_id=7, _effective_permissions={"manage"})
    user = SimpleNamespace(id=11)
    db = SimpleNamespace(commit=lambda: committed.append(True))

    result = verify_daraja_connection(membership, user, db)

    assert result["provider"] == "mpesa"
    assert result["environment"] == "sandbox"
    assert result["connectivity_status"] == "verified"
    assert result["verification_method"] == "Daraja client-credentials OAuth"
    assert result["payment_initiated"] is False
    assert "secret-token-not-returned" not in str(result)
    assert len(audited) == 1
    assert committed == [True]
