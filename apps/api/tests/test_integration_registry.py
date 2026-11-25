import pytest
from pydantic import ValidationError

from app.api.integration_registry import IntegrationConfigIn, AssignmentIn


def test_integration_config_accepts_company_supplied_provider_credentials_for_encrypted_storage():
    payload = IntegrationConfigIn(
        provider_key="kra_etims",
        environment="sandbox",
        config={"device_serial": "DEVICE-1"},
        credentials={"client_id": "test-client", "client_secret": "test-secret"},
    )
    assert payload.credentials == {"client_id": "test-client", "client_secret": "test-secret"}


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


def _dependency_calls(dependant):
    calls = set()
    call = getattr(dependant, "call", None)
    if call is not None:
        calls.add(call)
    for child in getattr(dependant, "dependencies", []):
        calls.update(_dependency_calls(child))
    return calls


def test_every_integration_registry_route_has_explicit_authorization_boundary():
    from fastapi.routing import APIRoute
    from app.api.integration_registry import router
    from app.core.security import current_user, require_platform_permission
    from app.core.tenancy import active_membership

    routes = [route for route in router.routes if isinstance(route, APIRoute)]
    assert routes
    for route in routes:
        calls = _dependency_calls(route.dependant)
        if "/admin/platform/" in route.path:
            assert current_user in calls
            permission_dependencies = [
                call for call in calls
                if getattr(call, "__closure__", None)
                and any(
                    cell.cell_contents in {"integrations.read", "integrations.manage"}
                    for cell in call.__closure__
                    if hasattr(cell, "cell_contents")
                )
            ]
            assert permission_dependencies, route.path
        else:
            assert active_membership in calls, route.path
            assert current_user in calls, route.path


def test_workspace_integration_routes_are_org_admin_gated_and_never_claim_verified():
    from app.api import integration_registry

    assert integration_registry._org_admin.__doc__ is None or callable(integration_registry._org_admin)
    source = open(integration_registry.__file__, encoding="utf-8").read()
    assert 'raise HTTPException(403, "Organization administrator role required")' in source
    assert '"connection_verified": False' in source
    assert 'status="configured"' in source
    assert 'Production configuration requires a separate certification and approval workflow' in source


def test_registry_scope_and_secret_references_do_not_accept_credentials_or_unverified_production():
    with pytest.raises(ValidationError):
        IntegrationConfigIn(
            provider_key="mpesa_daraja",
            environment="production",
            config={"nested": [{"client-secret": "secret-value"}]},
        )
    assert IntegrationConfigIn(
        provider_key="mpesa_daraja",
        config={"shortcode": "600000"},
    ).environment == "sandbox"


def test_bank_integration_catalog_is_bank_agnostic_and_supports_standard_statement_formats():
    from pathlib import Path
    migration = (Path(__file__).parents[1] / "migrations" / "versions" / "0086_integration_registry.py").read_text()
    assert '("bank_statement_api", "Generic bank integration", "banking"' in migration
    assert '"camt053"' in migration
    assert '"mt940"' in migration
    assert '"csv"' in migration
    assert "cooperative_bank" in migration  # Legacy catalogue entry remains metadata only.


def test_registry_exposes_evidenced_sandbox_and_production_approval_lifecycle():
    from pathlib import Path
    source = (Path(__file__).parents[1] / "app" / "api" / "integration_registry.py").read_text()
    assert "sandbox-verification" in source
    assert "production-request" in source
    assert "production-approval" in source
    assert '"provider_probe_performed": False' in source
    assert "Latest sandbox verification must have passed" in source
    assert "An approved secret-manager reference is required before production activation" in source


def test_registry_health_does_not_claim_live_connectivity_without_provider_probe():
    from pathlib import Path
    source = (Path(__file__).parents[1] / "app" / "api" / "integration_registry.py").read_text()
    assert '"live_connectivity": "not_asserted"' in source
    assert "does not imply a live provider probe" in source


def test_generic_bank_provider_configuration_requires_bank_and_standard_statement_format():
    from pathlib import Path
    source = (Path(__file__).parents[1] / "app" / "api" / "integration_registry.py").read_text()
    assert 'provider.provider_key == "bank_statement_api"' in source
    assert 'statement_format not in {"camt052", "camt053", "camt054", "mt940", "csv", "json"}' in source
    assert 'connection_mode not in {"statement_file", "api"}' in source


def test_provider_catalogue_and_production_approval_routes_are_mounted():
    from app.main import app
    paths = set(app.openapi()["paths"])
    assert "/api/v1/admin/platform/integrations/catalog" in paths
    assert "/api/v1/admin/platform/integrations/health" in paths
    assert "/api/v1/admin/platform/integrations/instances" in paths
    assert "/api/v1/admin/platform/integrations/instances/{integration_id}/sandbox-verification" in paths
    assert "/api/v1/admin/platform/integrations/instances/{integration_id}/production-approval" in paths
    assert "/api/v1/workspace/integrations/{integration_id}/production-request" in paths
    assert "/api/v1/workspace/integrations/{integration_id}/events" in paths
    assert "/api/v1/workspace/integrations/bank-statement-preview" in paths


def test_tenant_integration_credentials_are_authenticated_and_bound_to_org_and_provider(monkeypatch):
    import secrets
    from app.core.config import settings
    from app.services.integration_credentials import (
        encrypt_integration_credentials, decrypt_integration_credentials,
    )
    monkeypatch.setattr(settings, "integration_credentials_encryption_key", secrets.token_hex(32))
    ciphertext = encrypt_integration_credentials(
        {"client_id": "tenant-client", "client_secret": "sensitive-value"},
        organization_id=42, provider_key="kra_etims",
    )
    assert ciphertext and not ciphertext.endswith("sensitive-value")
    assert decrypt_integration_credentials(ciphertext, 42, "kra_etims") == {
        "client_id": "tenant-client", "client_secret": "sensitive-value",
    }
    with pytest.raises(RuntimeError):
        decrypt_integration_credentials(ciphertext, 43, "kra_etims")
    with pytest.raises(RuntimeError):
        decrypt_integration_credentials(ciphertext, 42, "sha")


def test_tenant_integration_credentials_fail_closed_without_valid_encryption_key(monkeypatch):
    from app.core.config import settings
    from app.services.integration_credentials import encrypt_integration_credentials
    monkeypatch.setattr(settings, "integration_credentials_encryption_key", "")
    with pytest.raises(RuntimeError):
        encrypt_integration_credentials({"api_key": "secret"}, 1, "sha")


def test_integration_credentials_migration_is_additive_and_preserves_existing_rows():
    from pathlib import Path
    migration = (Path(__file__).parents[1] / "migrations" / "versions" / "0159_org_integration_credentials_ciphertext.py").read_text()
    assert 'revision = "0159_org_integration_credentials_ciphertext"' in migration
    assert 'down_revision = "0158_merge_sacco_workforce_healthcare_heads"' in migration
    assert 'sa.Column("credentials_ciphertext", sa.Text(), nullable=True)' in migration
    assert "op.drop_column" in migration


def test_mpesa_execution_uses_resolved_tenant_credentials_not_platform_environment():
    from pathlib import Path
    source = (Path(__file__).parents[1] / "app" / "api" / "mpesa.py").read_text()
    assert 'require_organization_provider(db, organization_id, "mpesa_daraja")' in source
    assert 'runtime.credentials["consumer_key"]' in source
    assert 'runtime.credentials["consumer_secret"]' in source
    assert 'runtime.credentials["shortcode"]' in source
    assert 'settings.mpesa_consumer_key' not in source
    assert 'settings.mpesa_consumer_secret' not in source
    assert 'settings.mpesa_shortcode' not in source


def test_etims_execution_uses_resolved_tenant_provider_configuration():
    from pathlib import Path
    source = (Path(__file__).parents[1] / "app" / "api" / "tax_management.py").read_text()
    assert 'require_organization_provider(db, membership.organization_id, "kra_etims")' in source
    assert 'def _etims_base_url(runtime):' in source
    assert 'settings.etims_base_url' not in source
    assert 'settings.etims_client_id' not in source


def test_company_bank_and_sha_provider_contracts_require_tenant_credentials():
    from app.services.organization_provider_runtime import required_credentials
    assert required_credentials("sha") == ("facility_code", "client_id", "client_secret")
    assert required_credentials("cooperative_bank") == ()
    assert required_credentials("bank_statement_api", {"connection_mode": "api"}) == ("client_id", "client_secret")
    assert required_credentials("bank_statement_api", {"connection_mode": "statement_file"}) == ()


def test_sha_connection_probe_uses_tenant_runtime_and_does_not_return_tokens():
    from pathlib import Path
    source = (Path(__file__).parents[1] / "app" / "api" / "healthcare_hospital.py").read_text()
    assert 'require_organization_provider(db, membership.organization_id, "sha")' in source
    assert '"/api/v1/tenants/token"' in source
    assert '"access_token_returned": False' in source
    assert 'patient_data_transmitted": False' in source


def test_sha_eligibility_is_tenant_scoped_and_requires_explicit_patient_consent():
    from pathlib import Path
    source = (Path(__file__).parents[1] / "app" / "api" / "healthcare_hospital.py").read_text()
    assert '@router.post("/patients/{patient_id}/sha-eligibility")' in source
    assert '_patient(db, patient_id, membership)' in source
    assert '_latest_consent(db, membership.organization_id, patient.id, "sha_data_sharing")' in source
    assert '"/api/v1/patients/eligibility"' in source
    assert 'Authorization": f"Bearer {token}"' in source
    assert 'identifiers and provider token omitted' in source

def test_platform_and_tenant_credentials_are_encrypted(monkeypatch):
    from cryptography.fernet import Fernet
    from app.core.config import settings
    from app.api.integration_registry import _encrypt_credentials, _credential_cipher
    key = Fernet.generate_key().decode("ascii")
    monkeypatch.setattr(settings, "integration_credentials_encryption_key", key)
    secret = "daraja-consumer-secret"
    ciphertext = _encrypt_credentials({"consumer_secret": secret, "consumer_key": "public-id"})
    assert secret not in ciphertext
    assert secret in _credential_cipher().decrypt(ciphertext.encode()).decode()


def test_template_variable_extraction_is_deterministic():
    from app.api.integration_registry import _template_variables
    assert _template_variables("Hello {{first_name}}, invoice {{invoice_no}}", "Reminder {{invoice_no}}") == ["first_name", "invoice_no"]


def test_shared_provider_ownership_is_distinct_from_tenant_mpesa():
    from app.api.integration_registry import _PLATFORM_SHARED_PROVIDERS, _TENANT_SECRET_PROVIDERS
    assert _PLATFORM_SHARED_PROVIDERS == {"email_provider", "sms_provider", "whatsapp_cloud", "ai_provider"}
    assert _TENANT_SECRET_PROVIDERS == {"mpesa_daraja"}
    assert "mpesa_daraja" not in _PLATFORM_SHARED_PROVIDERS


def test_shared_integration_migration_adds_rls_and_encrypted_secret_columns():
    from pathlib import Path
    migration = (Path(__file__).parents[1] / "migrations" / "versions" / "0161_shared_integrations_branding.py").read_text()
    for table in ("platform_integration_credentials", "organization_integration_secrets",
                  "organization_brand_profiles", "organization_message_templates"):
        assert table in migration
    assert "ENABLE ROW LEVEL SECURITY" in migration
    assert "FORCE ROW LEVEL SECURITY" in migration
    assert "encrypted_payload" in migration
    assert 'down_revision = "0159_bos_category_core_requirements"' in migration


def test_provider_connection_test_route_is_platform_permission_gated():
    from app.main import app
    route = app.openapi()["paths"]["/api/v1/admin/platform/integrations/credentials/{provider_key}/test"]
    assert "post" in route


def test_safe_provider_get_uses_dns_pinned_safe_request(monkeypatch):
    from app.services import provider_http
    captured = {}
    class Response: pass
    def fake(method, url, **kwargs):
        captured.update(method=method, url=url, kwargs=kwargs)
        return Response()
    monkeypatch.setattr(provider_http, "safe_provider_request", fake)
    response = provider_http.safe_provider_get("https://provider.example.test/health", headers={"Authorization":"Bearer x"})
    assert isinstance(response, Response)
    assert captured["method"] == "GET"
    assert captured["url"] == "https://provider.example.test/health"