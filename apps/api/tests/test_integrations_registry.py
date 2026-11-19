from app.integrations import registry


def test_provider_configuration_is_not_reported_as_live_verification(monkeypatch):
    monkeypatch.setattr(registry, "PROVIDERS", {
        "mpesa": {"enabled": True, "configured": True},
        "etims": {"enabled": True, "configured": False},
        "bank": {"enabled": False, "configured": True},
    })
    status = registry.public_provider_status()
    assert status["mpesa"]["status"] == "configured_unverified"
    assert status["mpesa"]["verification"] == "not_performed"
    assert status["etims"]["status"] == "missing_environment"
    assert status["bank"]["status"] == "disabled"
    assert all(item["verification"] == "not_performed" for item in status.values())
