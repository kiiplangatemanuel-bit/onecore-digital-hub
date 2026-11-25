"""Resolve tenant-owned provider configuration without ever exposing secrets.

All provider execution code must resolve credentials through this module using the
authenticated membership's organization_id. Never read another tenant's row or
fall back to platform-wide credentials for an organization-owned provider.
"""
from dataclasses import dataclass
from typing import Any

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.integration_registry_models import (
    IntegrationProvider, OrganizationIntegration, OrganizationIntegrationAssignment,
)
from app.services.integration_credentials import decrypt_integration_credentials
from app.services.bank_adapters import BankAdapterError, get_bank_adapter


_REQUIRED_CREDENTIALS = {
    "mpesa_daraja": ("consumer_key", "consumer_secret", "shortcode", "passkey"),
    "kra_etims": ("taxpayer_pin", "device_serial"),
    "sha": ("facility_code", "client_id", "client_secret"),
    "card_terminal": ("merchant_id", "api_key", "signing_key"),
    "s3_storage": ("access_key_id", "secret_access_key"),
    "external_api": ("client_id", "client_secret"),
}


@dataclass(frozen=True)
class OrganizationProviderRuntime:
    organization_id: int
    provider_key: str
    status: str
    config: dict[str, Any]
    credentials: dict[str, str]
    missing_credentials: tuple[str, ...]

    @property
    def ready(self) -> bool:
        return self.status == "ready"


def required_credentials(provider_key: str, config: dict[str, Any] | None = None) -> tuple[str, ...]:
    if provider_key == "bank_statement_api":
        config = config or {}
        mode = str(config.get("connection_mode", "statement_file")).lower()
        auth_type = str(config.get("auth_type", "oauth2_client_credentials")).lower()
        if mode != "api":
            return ()
        return {
            "oauth2_client_credentials": ("client_id", "client_secret"),
            "api_key": ("api_key",),
            "mutual_tls": ("client_certificate", "client_private_key"),
            "signed_request": ("client_id", "signing_key"),
            "bank_defined": ("client_id", "client_secret"),
        }.get(auth_type, ("client_id", "client_secret"))
    return _REQUIRED_CREDENTIALS.get(provider_key, ())


def required_configuration(provider_key: str, config: dict[str, Any] | None = None) -> tuple[str, ...]:
    config = config or {}
    if provider_key == "bank_statement_api" and str(config.get("connection_mode", "statement_file")).lower() == "api" and config.get("adapter_key") == "stanbic_ke_mini_statement_v1":
        keys = ("bank_name", "country", "statement_format", "auth_type", "adapter_key", "statement_request", "response_mapping")
        return tuple(key for key in keys if not config.get(key))
    required = {
        "mpesa_daraja": ("base_url", "callback_url"),
        "card_terminal": ("base_url", "allowed_hosts"),
        "s3_storage": ("endpoint_url", "bucket_name", "region"),
        "external_api": ("base_url",),
        "bank_statement_api": (
            ("bank_name", "country", "statement_format", "base_url", "auth_type", "adapter_key", "accounts_url", "transactions_url", "statement_url")
            + (("token_url",) if str(config.get("auth_type", "oauth2_client_credentials")).lower() == "oauth2_client_credentials" else ())
        ) if str(config.get("connection_mode", "statement_file")).lower() == "api" else (),
    }.get(provider_key, ())
    if provider_key == "bank_statement_api" and str(config.get("connection_mode", "statement_file")).lower() == "api" and config.get("adapter_key") == "stanbic_ke_mini_statement_v1":
        return tuple(key for key in ("statement_request", "response_mapping") if not config.get(key))
    if provider_key == "bank_statement_api" and str(config.get("connection_mode", "statement_file")).lower() == "api" and config.get("adapter_key") == "kcb_buni_ke_statement_v1":
        keys = ("bank_name", "country", "statement_format", "auth_type", "adapter_key", "statement_url", "statement_request", "response_mapping")
        return tuple(key for key in keys if not config.get(key))
    if provider_key == "sha":
        return ()  # Official AfyaLink UAT endpoint is the safe default.
    if provider_key == "kra_etims":
        return ()  # Environment-specific official KRA endpoint is the safe default.
    return tuple(key for key in required if not str(config.get(key) or "").strip())


def resolve_organization_provider(
    db: Session, organization_id: int, provider_key: str,
) -> OrganizationProviderRuntime:
    """Return only the calling tenant's assigned, configured provider context."""
    if not organization_id or organization_id < 1:
        raise HTTPException(403, "A valid organization context is required")
    provider = db.query(IntegrationProvider).filter_by(provider_key=provider_key).first()
    if provider is None:
        return OrganizationProviderRuntime(
            organization_id, provider_key, "provider_unavailable", {}, {}, ("provider_catalogue_entry",),
        )
    if not provider.is_available or provider.status not in {"sandbox", "certified", "active"}:
        return OrganizationProviderRuntime(
            organization_id, provider_key, "provider_unavailable", {}, {}, ("provider_assignment_availability",),
        )
    assignment = db.query(OrganizationIntegrationAssignment).filter_by(
        organization_id=organization_id, provider_id=provider.id, status="assigned",
    ).first()
    if assignment is None:
        raise HTTPException(503, "This provider is not assigned to the organization")
    row = db.query(OrganizationIntegration).filter_by(
        organization_id=organization_id, provider_id=provider.id,
    ).first()
    if row is None:
        return OrganizationProviderRuntime(
            organization_id, provider_key, "awaiting_configuration", {}, {}, required_credentials(provider_key) + required_configuration(provider_key, {}),
        )
    config = row.config if isinstance(row.config, dict) else {}
    required = required_credentials(provider_key, config)
    try:
        credentials = decrypt_integration_credentials(
            row.credentials_ciphertext, organization_id, provider_key,
        )
    except RuntimeError as exc:
        # Do not return ciphertext, exception detail, or any secret value to callers.
        return OrganizationProviderRuntime(
            organization_id, provider_key, "credential_error", config, {}, required,
        )
    missing = tuple(key for key in required if not credentials.get(key, "").strip()) + required_configuration(provider_key, config)
    if missing:
        return OrganizationProviderRuntime(
            organization_id, provider_key, "awaiting_configuration", config, credentials, missing,
        )
    adapter_ready = provider_key in {"mpesa_daraja", "kra_etims", "sha"}
    if provider_key == "bank_statement_api" and str(config.get("connection_mode", "statement_file")).lower() == "api":
        adapter = get_bank_adapter(str(config.get("adapter_key", "")))
        if adapter is not None:
            try:
                adapter.validate_contract(config)
                adapter_ready = True
            except BankAdapterError:
                adapter_ready = False
    bank_file_mode = provider_key == "bank_statement_api" and str(config.get("connection_mode", "statement_file")).lower() == "statement_file"
    if not adapter_ready and not bank_file_mode:
        # Bank API configuration is provider-neutral, but execution requires a verified
        # adapter for the selected bank and its institution-issued contract.
        return OrganizationProviderRuntime(
            organization_id, provider_key, "awaiting_adapter", config, credentials, (),
        )
    return OrganizationProviderRuntime(
        organization_id, provider_key, "ready", config, credentials, (),
    )


def require_organization_provider(
    db: Session, organization_id: int, provider_key: str,
) -> OrganizationProviderRuntime:
    """Fail closed for this provider only; unrelated business workflows remain usable."""
    runtime = resolve_organization_provider(db, organization_id, provider_key)
    if runtime.status == "provider_unavailable":
        raise HTTPException(503, "This provider is not available for organization execution")
    if runtime.status == "awaiting_adapter":
        raise HTTPException(503, "Provider credentials are stored, but the institution-specific adapter contract has not been implemented and verified")
    if runtime.status == "credential_error":
        raise HTTPException(503, "Stored provider credentials are unavailable; re-enter credentials in organization settings")
    if not runtime.ready:
        raise HTTPException(
            503,
            f"{provider_key} is awaiting configuration; missing credentials: {', '.join(runtime.missing_credentials) or 'provider configuration'}",
        )
    return runtime
