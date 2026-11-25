from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.core.config import settings
from app.core.integration_registry_models import (
    IntegrationProvider, OrganizationIntegration, OrganizationIntegrationAssignment,
)
from app.services.integration_credentials import encrypt_integration_credentials
from app.services.organization_provider_runtime import (
    require_organization_provider, required_credentials, required_configuration, resolve_organization_provider,
)


class FakeQuery:
    def __init__(self, model, rows):
        self.model = model
        self.rows = rows
        self.filters = {}

    def filter_by(self, **kwargs):
        self.filters.update(kwargs)
        return self

    def filter(self, *_args, **_kwargs):
        return self

    def first(self):
        row = self.rows.get(self.model)
        if row is None:
            return None
        return row if all(getattr(row, key, None) == value for key, value in self.filters.items()) else None


class FakeDB:
    def __init__(self, provider, assignment, integration):
        self.rows = {
            IntegrationProvider: provider,
            OrganizationIntegrationAssignment: assignment,
            OrganizationIntegration: integration,
        }

    def query(self, model):
        return FakeQuery(model, self.rows)


def _db_for(organization_id, credentials=None, config=None):
    provider = SimpleNamespace(id=7, provider_key="kra_etims", is_available=True, status="sandbox")
    assignment = SimpleNamespace(organization_id=organization_id, provider_id=7, status="assigned")
    integration = None
    if credentials is not None:
        integration = SimpleNamespace(
            organization_id=organization_id, provider_id=7,
            config=config or {},
            credentials_ciphertext=encrypt_integration_credentials(
                credentials, organization_id, "kra_etims",
            ),
        )
    return FakeDB(provider, assignment, integration)


def test_provider_readiness_requires_all_etims_credentials(monkeypatch):
    monkeypatch.setattr(settings, "integration_credentials_encryption_key", "ab" * 32)
    runtime = resolve_organization_provider(
        _db_for(41, {"taxpayer_pin": "P123", "client_id": "client", "client_secret": "secret"}),
        41, "kra_etims",
    )
    assert runtime.status == "awaiting_configuration"
    assert runtime.missing_credentials == ("device_serial",)
    assert "secret" in runtime.credentials.values()


def test_provider_credentials_are_bound_to_the_requested_organization(monkeypatch):
    monkeypatch.setattr(settings, "integration_credentials_encryption_key", "cd" * 32)
    db = _db_for(41, {
        "taxpayer_pin": "P123", "client_id": "client", "client_secret": "secret",
        "device_serial": "device", "cmc_key": "cmc",
    })
    with pytest.raises(HTTPException) as error:
        resolve_organization_provider(db, 42, "kra_etims")
    assert error.value.status_code == 503


def test_missing_provider_configuration_is_waiting_not_a_global_failure():
    db = _db_for(41)
    runtime = resolve_organization_provider(db, 41, "kra_etims")
    assert runtime.status == "awaiting_configuration"
    assert runtime.credentials == {}
    assert runtime.missing_credentials == ("taxpayer_pin", "device_serial")


def test_ready_provider_is_available_only_to_its_assigned_organization(monkeypatch):
    monkeypatch.setattr(settings, "integration_credentials_encryption_key", "ef" * 32)
    credentials = {
        "taxpayer_pin": "P123", "client_id": "client", "client_secret": "secret",
        "device_serial": "device", "cmc_key": "cmc",
    }
    runtime = resolve_organization_provider(_db_for(41, credentials), 41, "kra_etims")
    assert runtime.ready
    assert runtime.missing_credentials == ()


def test_require_provider_fails_closed_for_missing_credentials_without_disabling_other_workflows():
    with pytest.raises(HTTPException) as error:
        require_organization_provider(_db_for(41), 41, "kra_etims")
    assert error.value.status_code == 503
    assert "awaiting configuration" in error.value.detail.lower()


def test_statement_file_bank_import_does_not_require_api_credentials():
    assert required_credentials("bank_statement_api", {"connection_mode": "statement_file"}) == ()
    assert required_credentials("bank_statement_api", {"connection_mode": "api"}) == ("client_id", "client_secret")


@pytest.mark.parametrize("provider,required", [
    ("mpesa_daraja", ("consumer_key", "consumer_secret", "shortcode", "passkey")),
    ("kra_etims", ("taxpayer_pin", "device_serial")),
    ("sha", ("facility_code", "client_id", "client_secret")),
])
def test_company_provider_contracts_are_tenant_credential_based(provider, required):
    assert required_credentials(provider) == required


def test_awaiting_configuration_status_has_a_forward_migration_and_safe_downgrade():
    from pathlib import Path
    migration = (Path(__file__).parents[1] / "migrations" / "versions" / "0160_integration_awaiting_configuration.py").read_text()
    assert 'revision = "0160_integration_awaiting_configuration"' in migration
    assert 'down_revision = "0159_org_integration_credentials_ciphertext"' in migration
    assert "'awaiting_configuration'" in migration
    assert "UPDATE organization_integrations SET status = 'configured'" in migration


def test_mandatory_provider_endpoint_configuration_is_reported_as_pending():
    assert required_configuration("mpesa_daraja", {}) == ("base_url", "callback_url")
    assert set(required_configuration("bank_statement_api", {"connection_mode": "api"})) == {"bank_name", "country", "statement_format", "base_url", "auth_type", "adapter_key", "accounts_url", "transactions_url", "statement_url", "token_url"}
    assert required_configuration("bank_statement_api", {"connection_mode": "statement_file"}) == ()
    assert required_credentials("card_terminal") == ("merchant_id", "api_key", "signing_key")
    assert required_credentials("s3_storage") == ("access_key_id", "secret_access_key")
    assert required_configuration("card_terminal", {}) == ("base_url", "allowed_hosts")


def test_stanbic_registered_adapter_is_ready_only_with_official_contract(monkeypatch):
    monkeypatch.setattr(settings, "integration_credentials_encryption_key", "56" * 32)
    config = {
        "connection_mode": "api", "bank_name": "Stanbic Bank Kenya", "country": "KE",
        "statement_format": "json", "auth_type": "oauth2_client_credentials",
        "adapter_key": "stanbic_ke_mini_statement_v1",
        "statement_request": {"accountNumber": "SANDBOX-001"},
        "response_mapping": {
            "transaction_date": "bookingDate", "description": "narrative",
            "reference": "transactionReference", "amount": "signedAmount",
        },
        "transactions_path": "data.transactions",
    }
    provider = SimpleNamespace(id=7, provider_key="bank_statement_api", is_available=True, status="sandbox")
    assignment = SimpleNamespace(organization_id=41, provider_id=7, status="assigned")
    integration = SimpleNamespace(
        organization_id=41, provider_id=7, config=config,
        credentials_ciphertext=encrypt_integration_credentials(
            {"client_id": "client", "client_secret": "secret"}, 41, "bank_statement_api",
        ),
    )
    runtime = resolve_organization_provider(FakeDB(provider, assignment, integration), 41, "bank_statement_api")
    assert runtime.status == "ready"
    assert runtime.ready


def test_kcb_buni_registered_adapter_is_ready_only_with_bank_contract(monkeypatch):
    monkeypatch.setattr(settings, "integration_credentials_encryption_key", "78" * 32)
    config = {
        "connection_mode": "api", "bank_name": "KCB Bank Kenya", "country": "KE",
        "statement_format": "json", "auth_type": "oauth2_client_credentials",
        "adapter_key": "kcb_buni_ke_statement_v1",
        "statement_url": "https://uat.buni.kcbgroup.com/api/statement",
        "statement_request": {"account": "TEST-ACCOUNT"},
        "response_mapping": {
            "transaction_date": "date", "description": "memo",
            "reference": "ref", "amount": "amount",
        },
    }
    provider = SimpleNamespace(id=7, provider_key="bank_statement_api", is_available=True, status="sandbox")
    assignment = SimpleNamespace(organization_id=41, provider_id=7, status="assigned")
    integration = SimpleNamespace(
        organization_id=41, provider_id=7, config=config,
        credentials_ciphertext=encrypt_integration_credentials(
            {"client_id": "client", "client_secret": "secret"}, 41, "bank_statement_api",
        ),
    )
    runtime = resolve_organization_provider(FakeDB(provider, assignment, integration), 41, "bank_statement_api")
    assert runtime.status == "ready"


def test_bank_api_credentials_do_not_claim_an_unimplemented_adapter(monkeypatch):
    from app.services.integration_credentials import encrypt_integration_credentials
    monkeypatch.setattr(settings, "integration_credentials_encryption_key", "12" * 32)
    provider = SimpleNamespace(id=7, provider_key="cooperative_bank", is_available=True, status="sandbox")
    assignment = SimpleNamespace(organization_id=41, provider_id=7, status="assigned")
    integration = SimpleNamespace(
        organization_id=41, provider_id=7,
        config={"base_url":"https://api.co-opbank.co.ke","token_url":"https://api.co-opbank.co.ke/token","statement_url":"https://api.co-opbank.co.ke/statement"},
        credentials_ciphertext=encrypt_integration_credentials(
            {"client_id":"client","client_secret":"secret"},41,"cooperative_bank",
        ),
    )
    runtime = resolve_organization_provider(FakeDB(provider, assignment, integration),41,"cooperative_bank")
    assert runtime.status == "awaiting_adapter"
    with pytest.raises(HTTPException) as error:
        require_organization_provider(FakeDB(provider, assignment, integration),41,"cooperative_bank")
    assert error.value.status_code == 503
    assert "adapter contract" in error.value.detail.lower()


def test_provider_neutral_bank_api_requires_bank_identity_protocol_and_endpoints():
    config = {
        "connection_mode": "api", "bank_name": "Example Bank", "country": "KE",
        "statement_format": "camt053", "base_url": "https://api.example.test",
        "auth_type": "oauth2_client_credentials", "adapter_key": "example_bank_v1",
        "token_url": "https://api.example.test/oauth/token", "accounts_url": "https://api.example.test/accounts", "transactions_url": "https://api.example.test/transactions", "statement_url": "https://api.example.test/statements",
    }
    assert required_credentials("bank_statement_api", config) == ("client_id", "client_secret")
    assert required_configuration("bank_statement_api", config) == ()


def test_provider_neutral_bank_api_reports_missing_configuration():
    missing = required_configuration("bank_statement_api", {"connection_mode": "api"})
    assert set(missing) == {"bank_name", "country", "statement_format", "base_url", "auth_type", "adapter_key", "token_url", "accounts_url", "transactions_url", "statement_url"}


def test_provider_neutral_bank_api_stays_pending_without_verified_adapter(monkeypatch):
    monkeypatch.setattr(settings, "integration_credentials_encryption_key", "34" * 32)
    config = {
        "connection_mode": "api", "bank_name": "Example Bank", "country": "KE",
        "statement_format": "camt053", "base_url": "https://api.example.test",
        "auth_type": "oauth2_client_credentials", "adapter_key": "example_bank_v1",
        "token_url": "https://api.example.test/oauth/token", "accounts_url": "https://api.example.test/accounts", "transactions_url": "https://api.example.test/transactions", "statement_url": "https://api.example.test/statements",
    }
    provider = SimpleNamespace(id=7, provider_key="bank_statement_api", is_available=True, status="sandbox")
    assignment = SimpleNamespace(organization_id=41, provider_id=7, status="assigned")
    integration = SimpleNamespace(
        organization_id=41, provider_id=7, config=config,
        credentials_ciphertext=encrypt_integration_credentials(
            {"client_id": "client", "client_secret": "secret"}, 41, "bank_statement_api",
        ),
    )
    runtime = resolve_organization_provider(FakeDB(provider, assignment, integration), 41, "bank_statement_api")
    assert runtime.status == "awaiting_adapter"
