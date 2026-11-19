from app.integrations import registry


def test_provider_registry_never_calls_environment_configuration_a_verified_connection(monkeypatch):
    monkeypatch.setattr(registry, "PROVIDERS", {
        "mpesa": {"enabled": True, "configured": True},
        "etims": {"enabled": True, "configured": False},
        "bank": {"enabled": False, "configured": True},
    })
    status = registry.public_provider_status()
    assert status["mpesa"] == {
        "enabled": True, "configured": True,
        "status": "configured_unverified", "verification": "not_verified",
        "connectivity_status": "not_verified", "connectivity_verified": False,
    }
    assert status["etims"]["status"] == "missing_environment"
    assert status["bank"]["status"] == "disabled"
    assert all(item["verification"] == "not_verified" for item in status.values())
