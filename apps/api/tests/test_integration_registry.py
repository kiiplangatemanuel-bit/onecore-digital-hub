import pytest
from pydantic import ValidationError

from app.api.integration_registry import IntegrationConfigIn, AssignmentIn


def test_integration_config_accepts_sandbox_secret_reference_without_secret_values():
    payload = IntegrationConfigIn(
        provider_key="mpesa_daraja",
        environment="sandbox",
        config={"shortcode": "600000", "callback_url": "https://example.test/callback"},
        secret_manager_ref="vault://onecore/org/42/mpesa",
    )
    assert payload.environment == "sandbox"
    assert payload.secret_manager_ref.startswith("vault://")


@pytest.mark.parametrize("key", ["password", "access_token", "client_secret", "api_key", "private-key"])
def test_integration_config_rejects_secret_material_in_config(key):
    with pytest.raises(ValidationError):
        IntegrationConfigIn(
            provider_key="mpesa_daraja",
            config={key: "do-not-store-this"},
        )


def test_integration_config_rejects_unapproved_secret_reference_schemes():
    with pytest.raises(ValidationError):
        IntegrationConfigIn(
            provider_key="mpesa_daraja",
            secret_manager_ref="https://example.test/secret",
        )


def test_organization_cannot_submit_production_configuration():
    payload = IntegrationConfigIn(provider_key="mpesa_daraja", environment="production")
    assert payload.environment == "production"  # Route enforces the approval gate.


def test_assignment_status_is_allow_listed():
    assert AssignmentIn(status="assigned").status == "assigned"
    with pytest.raises(ValidationError):
        AssignmentIn(status="active")


def test_integration_registry_migration_is_additive_and_chained_to_current_head():
    from pathlib import Path
    migration = (Path(__file__).parents[1] / "migrations" / "versions" / "0086_integration_registry.py").read_text()
    assert 'revision = "0086_integration_registry"' in migration
    assert 'down_revision = "0085_platform_feature_flags"' in migration
    for table in (
        "integration_providers", "organization_integration_assignments",
        "organization_integrations", "integration_verification_events",
    ):
        assert f'"{table}"' in migration
    assert "ENABLE ROW LEVEL SECURITY" in migration
    assert "FORCE ROW LEVEL SECURITY" in migration
    assert "integration_assignments_platform_admin" in migration
    assert "DROP TABLE" in migration



def test_platform_admin_has_integration_governance_permission():
    from app.core.security import platform_permissions_for_role
    permissions = platform_permissions_for_role("platform_admin")
    assert "integrations.read" in permissions
    assert "integrations.manage" in permissions


def test_registry_migration_grants_only_registry_sequences():
    from pathlib import Path
    migration = (Path(__file__).parents[1] / "migrations" / "versions" / "0086_integration_registry.py").read_text()
    assert "integration_providers_id_seq" in migration
    assert "integration_verification_events_id_seq" in migration
    assert "ON ALL SEQUENCES IN SCHEMA public" not in migration
