"""Governed integration catalogue and organization-scoped configuration APIs.

This increment deliberately stores secret-manager references only. It does not
probe providers or activate production connections.
"""
from fastapi import APIRouter, Depends, HTTPException, Query, Header
from cryptography.fernet import Fernet
import json
from datetime import datetime, timezone
import re
import httpx
from urllib.parse import urlsplit
from sqlalchemy import text
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.config import settings
from app.core.integration_registry_models import (
    IntegrationProvider, OrganizationIntegrationAssignment,
    OrganizationIntegration, IntegrationVerificationEvent, PlatformIntegrationCredential,
    OrganizationIntegrationSecret, OrganizationBrandProfile, OrganizationMessageTemplate,
)
from app.core.models import AuditEvent, User, AccountingAccount
from app.core.platform_commerce_models import ManagedFile
from app.core.security import current_user, require_platform_permission
from app.core.tenancy import active_membership
from app.core.authorization import require_permission, can_access_branch, branch_scope_ids
from app.services.integration_credentials import encrypt_integration_credentials, validate_integration_credentials
from app.services.organization_provider_runtime import resolve_organization_provider, require_organization_provider
from app.services.bank_adapters import BankAdapterError, get_bank_adapter
from app.services.provider_http import safe_provider_get, check_provider_response, ProviderDeliveryError

router = APIRouter(tags=["integration registry"])
_SECRET_KEYS = {"secret", "password", "token", "api_key", "apikey", "private_key", "client_secret", "passkey"}


def _reject_secrets(value, path="config"):
    if isinstance(value, dict):
        for key, child in value.items():
            normalized = str(key).strip().lower().replace("-", "_")
            if normalized != "token_url" and any(part in normalized for part in _SECRET_KEYS):
                raise ValueError(f"{path}.{key} must not contain credentials; use secret_manager_ref")
            _reject_secrets(child, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _reject_secrets(child, f"{path}[{index}]")
    elif isinstance(value, str) and len(value) > 2000:
        raise ValueError(f"{path} value is too long")


class AssignmentIn(BaseModel):
    status: str = "assigned"
    @field_validator("status")
    @classmethod
    def valid_status(cls, value):
        if value not in {"assigned", "suspended", "revoked"}:
            raise ValueError("Unsupported assignment status")
        return value


class IntegrationConfigIn(BaseModel):
    provider_key: str = Field(min_length=2, max_length=100)
    environment: str = "sandbox"
    config: dict = Field(default_factory=dict)
    secret_manager_ref: str = Field(default="", max_length=500)
    credentials: dict[str, str] | None = None

    @field_validator("environment")
    @classmethod
    def valid_environment(cls, value):
        if value not in {"sandbox", "production"}:
            raise ValueError("Environment must be sandbox or production")
        return value

    @field_validator("config")
    @classmethod
    def safe_config(cls, value):
        _reject_secrets(value)
        return value

    @field_validator("credentials")
    @classmethod
    def valid_credentials(cls, value):
        if value is None:
            return None
        return validate_integration_credentials(value)

    @field_validator("secret_manager_ref")
    @classmethod
    def valid_secret_ref(cls, value):
        value = value.strip()
        if value and not value.startswith(("vault://", "aws-sm://", "gcp-sm://", "azure-kv://", "render-secret://")):
            raise ValueError("Use an approved secret-manager reference URI")
        return value


def _org_admin(membership):
    if (membership.role or "").lower() != "org_admin":
        raise HTTPException(403, "Organization administrator role required")


@router.get("/api/v1/admin/platform/integrations/catalog")
def integration_catalog(
    user: User = Depends(require_platform_permission("integrations.read")),
    db: Session = Depends(get_db),
):
    rows = db.query(IntegrationProvider).order_by(IntegrationProvider.category, IntegrationProvider.name).all()
    return [{
        "id": row.id, "provider_key": row.provider_key, "name": row.name,
        "category": row.category, "description": row.description,
        "capabilities": row.capabilities or [], "status": row.status,
        "is_available": bool(row.is_available), "certification_reference_present": bool(row.certification_reference),
    } for row in rows]


class ProviderGovernanceIn(BaseModel):
    status: str
    is_available: bool
    certification_reference: str = Field(default="", max_length=500)

    @field_validator("status")
    @classmethod
    def valid_status(cls, value):
        if value not in {"draft", "sandbox", "certified", "active", "deprecated", "disabled"}:
            raise ValueError("Unsupported provider status")
        return value

    @field_validator("certification_reference")
    @classmethod
    def clean_reference(cls, value):
        return value.strip()


@router.patch("/api/v1/admin/platform/integrations/catalog/{provider_key}")
def update_integration_provider(
    provider_key: str,
    payload: ProviderGovernanceIn,
    user: User = Depends(require_platform_permission("integrations.manage")),
    db: Session = Depends(get_db),
):
    provider = db.query(IntegrationProvider).filter_by(provider_key=provider_key).with_for_update().first()
    if provider is None:
        raise HTTPException(404, "Provider not found")
    if payload.status in {"certified", "active"} and not payload.certification_reference:
        raise HTTPException(422, "Certification evidence reference is required")
    if payload.status == "active" and not payload.is_available:
        raise HTTPException(422, "An active provider must be available")
    provider.status = payload.status
    provider.is_available = payload.is_available
    provider.certification_reference = payload.certification_reference
    db.add(AuditEvent(
        actor_user_id=user.id, organization_id=None,
        action="platform.integration_provider_governance_changed",
        resource_type="integration_provider", resource_id=provider_key,
        detail=f"status={payload.status}; available={payload.is_available}; certification_reference_present={bool(payload.certification_reference)}",
    ))
    db.commit()
    return {"provider_key": provider.provider_key, "status": provider.status,
            "is_available": provider.is_available,
            "certification_reference_present": bool(provider.certification_reference)}


@router.get("/api/v1/admin/platform/integrations/assignments")
def integration_assignments(
    organization_id: int = Query(gt=0),
    user: User = Depends(require_platform_permission("integrations.manage")),
    db: Session = Depends(get_db),
):
    rows = db.query(OrganizationIntegrationAssignment, IntegrationProvider).join(
        IntegrationProvider, IntegrationProvider.id == OrganizationIntegrationAssignment.provider_id
    ).filter(OrganizationIntegrationAssignment.organization_id == organization_id).all()
    return [{
        "id": assignment.id, "organization_id": assignment.organization_id,
        "provider_key": provider.provider_key, "provider_name": provider.name,
        "status": assignment.status, "branch_scope": assignment.branch_scope or [],
    } for assignment, provider in rows]


@router.put("/api/v1/admin/platform/integrations/assignments/{organization_id}/{provider_key}")
def set_integration_assignment(
    organization_id: int,
    provider_key: str,
    payload: AssignmentIn,
    user: User = Depends(require_platform_permission("integrations.manage")),
    db: Session = Depends(get_db),
):
    provider = db.query(IntegrationProvider).filter_by(provider_key=provider_key).first()
    if provider is None:
        raise HTTPException(404, "Provider not found")
    if payload.status == "assigned" and (provider.status not in {"sandbox", "certified", "active"} or not provider.is_available):
        raise HTTPException(409, "Provider must be enabled for sandbox or certified production use before assignment")
    row = db.query(OrganizationIntegrationAssignment).filter_by(
        organization_id=organization_id, provider_id=provider.id
    ).with_for_update().first()
    if row is None:
        row = OrganizationIntegrationAssignment(
            organization_id=organization_id, provider_id=provider.id,
            status=payload.status, branch_scope=[], assigned_by_user_id=user.id,
        )
        db.add(row)
    else:
        row.status = payload.status
        row.assigned_by_user_id = user.id
    db.add(AuditEvent(
        actor_user_id=user.id, organization_id=organization_id,
        action="platform.integration_assignment_changed",
        resource_type="integration_provider", resource_id=provider_key,
        detail=f"status={payload.status}",
    ))
    db.commit()
    return {"provider_key": provider_key, "organization_id": organization_id, "status": payload.status}


@router.get("/api/v1/workspace/integrations")
def workspace_integrations(
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    _org_admin(membership)
    rows = db.query(OrganizationIntegrationAssignment, IntegrationProvider, OrganizationIntegration).join(
        IntegrationProvider, IntegrationProvider.id == OrganizationIntegrationAssignment.provider_id
    ).outerjoin(
        OrganizationIntegration,
        (OrganizationIntegration.provider_id == IntegrationProvider.id)
        & (OrganizationIntegration.organization_id == OrganizationIntegrationAssignment.organization_id),
    ).filter(
        OrganizationIntegrationAssignment.organization_id == membership.organization_id,
        OrganizationIntegrationAssignment.status == "assigned",
        IntegrationProvider.is_available.is_(True),
        IntegrationProvider.status.in_(("sandbox", "certified", "active")),
    ).order_by(IntegrationProvider.category, IntegrationProvider.name).all()
    result = []
    for _, provider, config in rows:
        runtime = resolve_organization_provider(db, membership.organization_id, provider.provider_key)
        result.append({
            "id": config.id if config else None,
            "provider_key": provider.provider_key, "name": provider.name,
            "category": provider.category, "capabilities": provider.capabilities or [],
            "environment": config.environment if config else None,
            "status": "configured" if runtime.ready else runtime.status,
            "config": config.config if config else {},
            "missing_credentials": list(runtime.missing_credentials),
            "secret_manager_ref_configured": bool(config and config.secret_manager_ref),
            "credentials_configured": bool(config and config.credentials_ciphertext),
            "credential_entry_available": bool(settings.integration_credentials_encryption_key.strip()),
            "credential_values_returned": False,
        })
    return result


@router.post("/api/v1/workspace/integrations")
def configure_workspace_integration(
    payload: IntegrationConfigIn,
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    _org_admin(membership)
    provider = db.query(IntegrationProvider).filter_by(
        provider_key=payload.provider_key, is_available=True
    ).filter(IntegrationProvider.status.in_(("sandbox", "certified", "active"))).first()
    if provider is None:
        raise HTTPException(404, "Assigned provider is unavailable")
    if provider.provider_key == "bank_statement_api":
        bank_name = str(payload.config.get("bank_name", "")).strip()
        statement_format = str(payload.config.get("statement_format", "")).lower()
        connection_mode = str(payload.config.get("connection_mode", "statement_file")).lower()
        if not bank_name or len(bank_name) > 180:
            raise HTTPException(422, "Generic bank integration requires a bank_name")
        if statement_format not in {"camt052", "camt053", "camt054", "mt940", "csv", "json"}:
            raise HTTPException(422, "statement_format must be camt052, camt053, camt054, mt940, csv or json")
        if connection_mode not in {"statement_file", "api"}:
            raise HTTPException(422, "connection_mode must be statement_file or api")
        if connection_mode == "api":
            base_url = str(payload.config.get("base_url", ""))
            adapter_key = str(payload.config.get("adapter_key", "")).strip()
            if not base_url.startswith("https://") or not adapter_key:
                raise HTTPException(422, "API mode requires an HTTPS base_url and an adapter_key; provider-specific sandbox verification is still required")
    assignment = db.query(OrganizationIntegrationAssignment).filter_by(
        organization_id=membership.organization_id, provider_id=provider.id, status="assigned"
    ).first()
    if assignment is None:
        raise HTTPException(403, "This provider has not been assigned to your organization")
    row = db.query(OrganizationIntegration).filter_by(
        organization_id=membership.organization_id, provider_id=provider.id
    ).with_for_update().first()
    if payload.environment == "production":
        raise HTTPException(409, "Production configuration requires a separate certification and approval workflow")
    encrypted_credentials = None
    if payload.credentials is not None and payload.credentials:
        try:
            encrypted_credentials = encrypt_integration_credentials(
                payload.credentials, membership.organization_id, provider.provider_key
            )
        except RuntimeError as exc:
            raise HTTPException(503, "Integration credential encryption is not configured on the API service") from exc
    if row is None:
        row = OrganizationIntegration(
            organization_id=membership.organization_id, provider_id=provider.id,
            environment="sandbox", status="configured", config=payload.config,
            secret_manager_ref=payload.secret_manager_ref,
            credentials_ciphertext=encrypted_credentials,
            configured_by_user_id=user.id,
        )
        db.add(row)
    else:
        row.environment = "sandbox"
        row.status = "configured"
        row.config = payload.config
        row.secret_manager_ref = payload.secret_manager_ref
        if payload.credentials is not None:
            row.credentials_ciphertext = encrypted_credentials
        row.configured_by_user_id = user.id
    db.add(AuditEvent(
        actor_user_id=user.id, organization_id=membership.organization_id,
        action="workspace.integration_configured", resource_type="integration_provider",
        resource_id=provider.provider_key,
        detail="Sandbox configuration metadata saved; no provider connectivity is implied.",
    ))
    db.commit()
    runtime = resolve_organization_provider(db, membership.organization_id, provider.provider_key)
    row.status = "configured" if runtime.ready else "awaiting_configuration"
    db.commit()
    return {
        "provider_key": provider.provider_key, "environment": "sandbox",
        "status": row.status, "missing_credentials": list(runtime.missing_credentials),
        "connection_verified": False,
        "secret_manager_ref_configured": bool(payload.secret_manager_ref),
        "credentials_configured": bool(row.credentials_ciphertext),
        "credential_entry_available": bool(settings.integration_credentials_encryption_key.strip()),
        "credential_values_returned": False,
    }


@router.get("/api/v1/workspace/integrations/{integration_id}/events")
def workspace_integration_events(
    integration_id: int,
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    _org_admin(membership)
    integration = db.query(OrganizationIntegration).filter_by(
        id=integration_id, organization_id=membership.organization_id
    ).first()
    if integration is None:
        raise HTTPException(404, "Integration not found")
    events = db.query(IntegrationVerificationEvent).filter_by(
        organization_id=membership.organization_id, integration_id=integration.id
    ).order_by(IntegrationVerificationEvent.id.desc()).limit(100).all()
    return [{
        "environment": event.environment, "outcome": event.outcome,
        "summary": event.summary, "created_at": event.created_at.isoformat(),
    } for event in events]

class BankStatementPreviewIn(BaseModel):
    bank_account_id: int = Field(gt=0)
    branch_id: str | None = Field(default=None, max_length=100)


@router.post("/api/v1/workspace/integrations/bank-statement-preview")
def preview_bank_statement_sync(
    payload: BankStatementPreviewIn,
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Fetch a tenant's bank transactions from its registered sandbox adapter.

    This is a read-only provider probe. It does not create accounting evidence or
    post journals; reviewed transactions continue through the existing statement
    import, matching and reconciliation lifecycle.
    """
    require_permission(membership, "manage")
    account = db.query(AccountingAccount).filter_by(
        id=payload.bank_account_id, organization_id=membership.organization_id,
    ).first()
    if account is None or account.account_type != "asset":
        raise HTTPException(404, "Bank account not found")
    account_branch = getattr(account, "branch_id", None)
    if account_branch and not can_access_branch(membership, account_branch):
        raise HTTPException(404, "Bank account not found")
    if account_branch and payload.branch_id not in (None, account_branch):
        raise HTTPException(422, "Requested branch does not match the bank account branch")
    allowed_branches = branch_scope_ids(membership)
    if allowed_branches is not None and (not payload.branch_id or payload.branch_id not in allowed_branches):
        raise HTTPException(403, "A permitted branch must be selected for bank statement preview")
    if payload.branch_id and not can_access_branch(membership, payload.branch_id):
        raise HTTPException(404, "Bank account not found")
    runtime = require_organization_provider(db, membership.organization_id, "bank_statement_api")
    if str(runtime.config.get("connection_mode", "statement_file")).lower() != "api":
        raise HTTPException(409, "This bank connection is configured for statement-file import")
    adapter = get_bank_adapter(str(runtime.config.get("adapter_key", "")))
    if adapter is None:
        raise HTTPException(503, "No verified adapter is registered for this bank contract")
    try:
        transactions = adapter.fetch_transactions(runtime.credentials, runtime.config)
    except BankAdapterError as exc:
        db.add(AuditEvent(
            actor_user_id=user.id, organization_id=membership.organization_id,
            action="accounting.bank_statement.provider_sync_failed",
            resource_type="accounting_account", resource_id=str(account.id),
            detail=f"adapter={runtime.config.get('adapter_key')}; failure={str(exc)[:180]}",
        ))
        db.commit()
        raise HTTPException(502, "The bank sandbox request failed; review the connection configuration and provider status") from exc
    db.add(AuditEvent(
        actor_user_id=user.id, organization_id=membership.organization_id,
        action="accounting.bank_statement.provider_sync_previewed",
        resource_type="accounting_account", resource_id=str(account.id),
        detail=f"adapter={runtime.config.get('adapter_key')}; transactions={len(transactions)}; no ledger import performed",
    ))
    db.commit()
    return {
        "provider_key": "bank_statement_api",
        "adapter_key": runtime.config.get("adapter_key"),
        "bank_name": runtime.config.get("bank_name"),
        "environment": "sandbox",
        "status": "sandbox_fetch_succeeded",
        "ledger_imported": False,
        "transactions": [{
            "transaction_date": row.transaction_date.isoformat(),
            "description": row.description,
            "reference": row.reference,
            "amount": str(row.amount),
        } for row in transactions],
        "next_step": "Review the fetched transactions, then import an approved statement using the existing accounting bank-statement workflow.",
    }


class SandboxVerificationIn(BaseModel):
    outcome: str
    evidence_reference: str = Field(min_length=5, max_length=500)
    summary: str = Field(default="", max_length=400)

    @field_validator("outcome")
    @classmethod
    def valid_outcome(cls, value):
        if value not in {"passed", "failed"}:
            raise ValueError("Sandbox verification outcome must be passed or failed")
        return value


class ProductionApprovalIn(BaseModel):
    evidence_reference: str = Field(min_length=5, max_length=500)
    reason: str = Field(min_length=5, max_length=400)


@router.post("/api/v1/admin/platform/integrations/instances/{integration_id}/sandbox-verification")
def record_sandbox_verification(
    integration_id: int, payload: SandboxVerificationIn,
    user: User = Depends(require_platform_permission("integrations.manage")),
    db: Session = Depends(get_db),
):
    """Record a reviewed sandbox result; this endpoint does not perform a provider probe."""
    row = db.query(OrganizationIntegration).filter_by(id=integration_id).with_for_update().first()
    if row is None:
        raise HTTPException(404, "Integration not found")
    if row.environment != "sandbox":
        raise HTTPException(409, "Only sandbox configurations can receive sandbox verification evidence")
    event = IntegrationVerificationEvent(
        organization_id=row.organization_id, integration_id=row.id, environment="sandbox",
        outcome=payload.outcome,
        summary=f"evidence_reference={payload.evidence_reference}; {payload.summary}"[:500],
        actor_user_id=user.id,
    )
    db.add(event)
    row.status = "verified" if payload.outcome == "passed" else "configured"
    db.add(AuditEvent(actor_user_id=user.id, organization_id=row.organization_id,
        action="platform.integration_sandbox_verification_recorded",
        resource_type="organization_integration", resource_id=str(row.id),
        detail=f"outcome={payload.outcome}; evidence_reference={payload.evidence_reference}"))
    db.commit()
    return {"integration_id": row.id, "status": row.status, "outcome": payload.outcome,
            "verification_recorded": True, "provider_probe_performed": False}


@router.post("/api/v1/workspace/integrations/{integration_id}/production-request", status_code=202)
def request_integration_production(
    integration_id: int, membership=Depends(active_membership),
    user: User = Depends(current_user), db: Session = Depends(get_db),
):
    _org_admin(membership)
    row = db.query(OrganizationIntegration).filter_by(
        id=integration_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if row is None:
        raise HTTPException(404, "Integration not found")
    latest = db.query(IntegrationVerificationEvent).filter_by(
        organization_id=membership.organization_id, integration_id=row.id, environment="sandbox"
    ).order_by(IntegrationVerificationEvent.id.desc()).first()
    if row.environment != "sandbox" or row.status != "verified" or not latest or latest.outcome != "passed":
        raise HTTPException(409, "A passed, evidenced sandbox verification is required before production request")
    row.status = "production_requested"
    db.add(AuditEvent(actor_user_id=user.id, organization_id=membership.organization_id,
        action="workspace.integration_production_requested", resource_type="organization_integration",
        resource_id=str(row.id), detail="Organization requested production activation after sandbox evidence."))
    db.commit()
    return {"integration_id": row.id, "status": row.status, "approval_required": True}


@router.post("/api/v1/admin/platform/integrations/instances/{integration_id}/production-approval")
def approve_integration_production(
    integration_id: int, payload: ProductionApprovalIn,
    user: User = Depends(require_platform_permission("integrations.manage")),
    db: Session = Depends(get_db),
):
    row = db.query(OrganizationIntegration).filter_by(id=integration_id).with_for_update().first()
    if row is None:
        raise HTTPException(404, "Integration not found")
    provider = db.query(IntegrationProvider).filter_by(id=row.provider_id).first()
    latest = db.query(IntegrationVerificationEvent).filter_by(
        organization_id=row.organization_id, integration_id=row.id, environment="sandbox"
    ).order_by(IntegrationVerificationEvent.id.desc()).first()
    if row.status != "production_requested" or row.environment != "sandbox":
        raise HTTPException(409, "Integration is not awaiting production approval")
    if not provider or provider.status not in {"certified", "active"} or not provider.is_available or not provider.certification_reference:
        raise HTTPException(409, "Provider-level production certification is required")
    if not latest or latest.outcome != "passed":
        raise HTTPException(409, "Latest sandbox verification must have passed")
    if not row.secret_manager_ref:
        raise HTTPException(409, "An approved secret-manager reference is required before production activation")
    row.environment = "production"
    row.status = "active"
    db.add(AuditEvent(actor_user_id=user.id, organization_id=row.organization_id,
        action="platform.integration_production_approved", resource_type="organization_integration",
        resource_id=str(row.id), detail=f"evidence_reference={payload.evidence_reference}; reason={payload.reason}"))
    db.commit()
    return {"integration_id": row.id, "environment": row.environment, "status": row.status,
            "approved": True, "secret_exposed": False}

class ProviderCreateIn(BaseModel):
    provider_key: str = Field(min_length=2, max_length=100, pattern=r"^[a-z][a-z0-9_]*$")
    name: str = Field(min_length=2, max_length=180)
    category: str = Field(min_length=2, max_length=60)
    description: str = Field(default="", max_length=2000)
    capabilities: list[str] = Field(default_factory=list, max_length=30)


@router.post("/api/v1/admin/platform/integrations/catalog", status_code=201)
def create_integration_provider(
    payload: ProviderCreateIn,
    user: User = Depends(require_platform_permission("integrations.manage")),
    db: Session = Depends(get_db),
):
    if db.query(IntegrationProvider.id).filter_by(provider_key=payload.provider_key).first():
        raise HTTPException(409, "Provider key already exists")
    if any(not item or len(item) > 80 for item in payload.capabilities):
        raise HTTPException(422, "Capabilities must be non-empty labels of at most 80 characters")
    row = IntegrationProvider(provider_key=payload.provider_key, name=payload.name.strip(),
        category=payload.category.strip().lower(), description=payload.description.strip(),
        capabilities=payload.capabilities, status="draft", is_available=False,
        certification_reference="")
    db.add(row)
    db.add(AuditEvent(actor_user_id=user.id, organization_id=None,
        action="platform.integration_provider_created", resource_type="integration_provider",
        resource_id=payload.provider_key, detail=f"category={payload.category}; status=draft"))
    db.commit()
    return {"provider_key": row.provider_key, "status": row.status, "is_available": row.is_available}


@router.get("/api/v1/admin/platform/integrations/health")
def integration_registry_health(
    user: User = Depends(require_platform_permission("integrations.read")),
    db: Session = Depends(get_db),
):
    providers = db.query(IntegrationProvider).order_by(IntegrationProvider.category, IntegrationProvider.name).all()
    output = []
    for provider in providers:
        assignments = db.query(OrganizationIntegrationAssignment).filter_by(
            provider_id=provider.id, status="assigned").count()
        configs = db.query(OrganizationIntegration).filter_by(provider_id=provider.id).all()
        latest = db.query(IntegrationVerificationEvent).filter(
            IntegrationVerificationEvent.integration_id.in_([item.id for item in configs] or [-1])
        ).order_by(IntegrationVerificationEvent.id.desc()).first()
        output.append({
            "provider_key": provider.provider_key, "catalogue_status": provider.status,
            "available": bool(provider.is_available), "assigned_organizations": int(assignments),
            "configured_organizations": len(configs),
            "sandbox_evidence": latest.outcome if latest else "not_tested",
            "last_evidence_at": latest.created_at.isoformat() if latest else None,
            "live_connectivity": "not_asserted",
        })
    return {"providers": output, "note": "Registry health summarizes recorded evidence and lifecycle state; it does not imply a live provider probe."}

@router.get("/api/v1/admin/platform/integrations/instances")
def list_platform_integration_instances(
    organization_id: int = Query(gt=0),
    user: User = Depends(require_platform_permission("integrations.read")),
    db: Session = Depends(get_db),
):
    rows = db.query(OrganizationIntegration, IntegrationProvider).join(
        IntegrationProvider, IntegrationProvider.id == OrganizationIntegration.provider_id
    ).filter(OrganizationIntegration.organization_id == organization_id).order_by(
        IntegrationProvider.category, IntegrationProvider.name).limit(500).all()
    items = []
    for integration, provider in rows:
        latest = db.query(IntegrationVerificationEvent).filter_by(
            organization_id=organization_id, integration_id=integration.id
        ).order_by(IntegrationVerificationEvent.id.desc()).first()
        items.append({
            "id": integration.id, "organization_id": organization_id,
            "provider_key": provider.provider_key, "provider_name": provider.name,
            "environment": integration.environment, "status": integration.status,
            "secret_manager_ref_configured": bool(integration.secret_manager_ref),
            "last_verification_outcome": latest.outcome if latest else "not_tested",
            "last_verification_at": latest.created_at.isoformat() if latest else None,
        })
    return {"items": items, "count": len(items)}


# Platform-owned shared providers; credentials are encrypted before persistence.
_PLATFORM_SHARED_PROVIDERS = {"email_provider", "sms_provider", "whatsapp_cloud", "ai_provider"}
_TENANT_SECRET_PROVIDERS = {"mpesa_daraja"}


def _credential_cipher():
    from app.core.config import settings
    key = settings.platform_integration_credentials_encryption_key.strip()
    if not key:
        raise HTTPException(503, "Integration credential encryption is not configured")
    try:
        return Fernet(key.encode("ascii"))
    except (ValueError, UnicodeEncodeError) as exc:
        raise HTTPException(503, "Integration credential encryption key is invalid") from exc


def _encrypt_credentials(credentials: dict[str, str]) -> str:
    if not isinstance(credentials, dict) or not credentials or len(json.dumps(credentials)) > 12000:
        raise HTTPException(422, "A bounded credential object is required")
    for key, value in credentials.items():
        if not re.fullmatch(r"[a-z][a-z0-9_]{1,60}", str(key)) or not isinstance(value, str) or not value.strip() or len(value) > 4000:
            raise HTTPException(422, "Credential fields must be named non-empty text values")
    return _credential_cipher().encrypt(json.dumps(credentials, separators=(",", ":")).encode()).decode("ascii")


class CredentialWriteIn(BaseModel):
    environment: str = "production"
    credentials: dict[str, str]
    enabled: bool = False

    @field_validator("environment")
    @classmethod
    def valid_environment(cls, value):
        if value not in {"sandbox", "production"}:
            raise ValueError("Environment must be sandbox or production")
        return value


@router.get("/api/v1/admin/platform/integrations/credentials")
def list_platform_credentials(user: User = Depends(require_platform_permission("integrations.read")), db: Session = Depends(get_db)):
    rows = db.query(PlatformIntegrationCredential).order_by(PlatformIntegrationCredential.provider_key).all()
    return [{"provider_key": r.provider_key, "environment": r.environment, "enabled": bool(r.enabled),
             "configured": bool(r.encrypted_payload), "updated_at": r.updated_at.isoformat() if r.updated_at else None,
             "secret_values_returned": False} for r in rows]


@router.put("/api/v1/admin/platform/integrations/credentials/{provider_key}")
def save_platform_credentials(provider_key: str, payload: CredentialWriteIn,
    user: User = Depends(require_platform_permission("integrations.manage")), db: Session = Depends(get_db)):
    if provider_key not in _PLATFORM_SHARED_PROVIDERS:
        raise HTTPException(422, "Only shared email, SMS, WhatsApp and AI providers are configured here")
    cipher = _encrypt_credentials(payload.credentials)
    row = db.query(PlatformIntegrationCredential).filter_by(provider_key=provider_key).with_for_update().first()
    if row is None:
        row = PlatformIntegrationCredential(provider_key=provider_key, environment=payload.environment,
            encrypted_payload=cipher, enabled=payload.enabled, configured_by_user_id=user.id)
        db.add(row)
    else:
        row.environment, row.encrypted_payload = payload.environment, cipher
        row.enabled, row.configured_by_user_id = payload.enabled, user.id
    db.add(AuditEvent(actor_user_id=user.id, organization_id=None, action="platform.integration_credentials_rotated",
        resource_type="platform_integration", resource_id=provider_key,
        detail=f"environment={payload.environment}; enabled={payload.enabled}; secret_values_redacted=true"))
    db.commit()
    return {"provider_key": provider_key, "environment": row.environment, "enabled": bool(row.enabled),
            "configured": True, "secret_values_returned": False}


@router.put("/api/v1/workspace/integrations/{provider_key}/credentials")
def save_tenant_credentials(provider_key: str, payload: CredentialWriteIn,
    membership=Depends(active_membership), user: User = Depends(current_user), db: Session = Depends(get_db)):
    _org_admin(membership)
    if provider_key not in _TENANT_SECRET_PROVIDERS:
        raise HTTPException(422, "Only company-owned M-Pesa credentials are configured here")
    if payload.enabled and payload.environment == "production":
        raise HTTPException(409, "Company M-Pesa production activation requires sandbox evidence and Superadmin approval")
    provider = db.query(IntegrationProvider).filter_by(provider_key=provider_key).first()
    if provider is None:
        raise HTTPException(404, "M-Pesa provider is not in the catalogue")
    assignment = db.query(OrganizationIntegrationAssignment).filter_by(
        organization_id=membership.organization_id, provider_id=provider.id, status="assigned").first()
    if assignment is None:
        raise HTTPException(403, "M-Pesa integration has not been assigned to this organisation")
    try:
        tenant_credentials = validate_integration_credentials(payload.credentials)
        cipher = encrypt_integration_credentials(
            tenant_credentials, membership.organization_id, provider_key
        )
    except (TypeError, ValueError, RuntimeError) as exc:
        raise HTTPException(422, "Tenant integration credentials are invalid") from exc
    if not cipher:
        raise HTTPException(422, "Tenant integration credentials are required")
    row = db.query(OrganizationIntegrationSecret).filter_by(
        organization_id=membership.organization_id, provider_key=provider_key).with_for_update().first()
    if row is None:
        row = OrganizationIntegrationSecret(organization_id=membership.organization_id, provider_key=provider_key,
            environment=payload.environment, encrypted_payload=cipher, configured_by_user_id=user.id)
        db.add(row)
    else:
        row.environment, row.encrypted_payload, row.configured_by_user_id = payload.environment, cipher, user.id
    db.add(AuditEvent(actor_user_id=user.id, organization_id=membership.organization_id,
        action="workspace.integration_credentials_rotated", resource_type="organization_integration",
        resource_id=provider_key, detail="Company-owned credentials rotated; secret values redacted."))
    db.commit()
    return {"provider_key": provider_key, "environment": row.environment, "configured": True,
            "secret_values_returned": False, "production_enabled": False}


class BrandProfileIn(BaseModel):
    display_name: str = Field(min_length=2, max_length=180)
    logo_url: str = Field(default="", max_length=1000)
    primary_color: str = Field(default="#1F4B99", pattern=r"^#[0-9A-Fa-f]{6}$")
    support_email: str = Field(default="", max_length=320)
    support_phone: str = Field(default="", max_length=32)
    sender_name: str = Field(default="", max_length=120)
    sender_email: str = Field(default="", max_length=320)
    website_url: str = Field(default="", max_length=500)


@router.get("/api/v1/workspace/communication/brand")
def get_brand(membership=Depends(active_membership), user: User = Depends(current_user), db: Session = Depends(get_db)):
    _org_admin(membership)
    row = db.query(OrganizationBrandProfile).filter_by(organization_id=membership.organization_id).first()
    if row is None:
        return {"organization_id": membership.organization_id, "configured": False}
    logo_file_id = None
    logo_url = row.logo_url or ""
    if logo_url.startswith("managed-file:"):
        try:
            logo_file_id = int(logo_url.partition(":")[2])
        except (TypeError, ValueError):
            logo_file_id = None
        logo_url = ""
    return {"organization_id": row.organization_id, "configured": True,
        "logo_file_id": logo_file_id, "logo_url": logo_url, **{
        key: getattr(row, key) for key in ("display_name", "primary_color", "support_email",
            "support_phone", "sender_name", "sender_email", "website_url")}}


@router.put("/api/v1/workspace/communication/brand")
def save_brand(payload: BrandProfileIn, membership=Depends(active_membership),
    user: User = Depends(current_user), db: Session = Depends(get_db)):
    _org_admin(membership)
    for field in ("logo_url", "website_url"):
        value = getattr(payload, field).strip()
        if field == "logo_url" and value.startswith("managed-file:"):
            try:
                file_id = int(value.partition(":")[2])
            except (TypeError, ValueError):
                raise HTTPException(422, "Invalid organisation logo reference")
            logo = db.query(ManagedFile).filter_by(
                id=file_id, organization_id=membership.organization_id, is_folder=False,
                deleted_at=None, scan_status="clean", classification="restricted",
                content_type="image/png",
            ).first()
            if (not logo or logo.size_bytes > 2 * 1024 * 1024
                    or not logo.object_key.startswith(f"organizations/{membership.organization_id}/brand/")):
                raise HTTPException(422, "Logo must be an approved private PNG belonging to this organisation")
        elif value and not value.startswith("https://"):
            raise HTTPException(422, f"{field} must use HTTPS")
    row = db.query(OrganizationBrandProfile).filter_by(organization_id=membership.organization_id).with_for_update().first()
    values = payload.model_dump()
    if row is None:
        row = OrganizationBrandProfile(organization_id=membership.organization_id, updated_by_user_id=user.id, **values)
        db.add(row)
    else:
        for key, value in values.items():
            setattr(row, key, value)
        row.updated_by_user_id = user.id
    db.add(AuditEvent(actor_user_id=user.id, organization_id=membership.organization_id,
        action="workspace.communication_brand_updated", resource_type="organization_brand",
        resource_id=str(membership.organization_id), detail="Company messaging brand profile updated."))
    db.commit()
    return {"organization_id": row.organization_id, "configured": True}


class MessageTemplateIn(BaseModel):
    channel: str
    template_key: str = Field(min_length=2, max_length=100, pattern=r"^[a-z][a-z0-9_.-]*$")
    name: str = Field(min_length=2, max_length=160)
    subject: str = Field(default="", max_length=250)
    body: str = Field(min_length=1, max_length=10000)
    variables: list[str] = Field(default_factory=list, max_length=40)

    @field_validator("channel")
    @classmethod
    def valid_channel(cls, value):
        if value not in {"email", "sms", "whatsapp"}:
            raise ValueError("Channel must be email, sms or whatsapp")
        return value


def _template_variables(body: str, subject: str):
    return sorted(set(re.findall(r"{{\s*([a-z][a-z0-9_]*)\s*}}", body + " " + subject)))


@router.get("/api/v1/workspace/communication/templates")
def list_templates(channel: str | None = Query(default=None), membership=Depends(active_membership),
    user: User = Depends(current_user), db: Session = Depends(get_db)):
    _org_admin(membership)
    query = db.query(OrganizationMessageTemplate).filter_by(organization_id=membership.organization_id)
    if channel:
        if channel not in {"email", "sms", "whatsapp"}:
            raise HTTPException(422, "Unsupported channel")
        query = query.filter_by(channel=channel)
    rows = query.order_by(OrganizationMessageTemplate.template_key, OrganizationMessageTemplate.version.desc()).limit(500).all()
    return [{"id": r.id, "channel": r.channel, "template_key": r.template_key, "version": r.version,
        "name": r.name, "subject": r.subject, "body": r.body, "status": r.status, "variables": r.variables or []} for r in rows]


@router.post("/api/v1/workspace/communication/templates", status_code=201)
def create_template(payload: MessageTemplateIn, membership=Depends(active_membership),
    user: User = Depends(current_user), db: Session = Depends(get_db)):
    _org_admin(membership)
    detected = _template_variables(payload.body, payload.subject)
    if set(detected) != set(payload.variables):
        raise HTTPException(422, "Declared variables must exactly match template placeholders")
    if payload.channel == "sms" and len(payload.body) > 1600:
        raise HTTPException(422, "SMS template exceeds 1,600 characters")
    latest = db.query(OrganizationMessageTemplate).filter_by(organization_id=membership.organization_id,
        channel=payload.channel, template_key=payload.template_key).order_by(OrganizationMessageTemplate.version.desc()).first()
    row = OrganizationMessageTemplate(organization_id=membership.organization_id, channel=payload.channel,
        template_key=payload.template_key, version=(latest.version + 1 if latest else 1),
        name=payload.name.strip(), subject=payload.subject, body=payload.body, status="draft",
        variables=payload.variables, created_by_user_id=user.id)
    db.add(row)
    db.add(AuditEvent(actor_user_id=user.id, organization_id=membership.organization_id,
        action="workspace.communication_template_created", resource_type="message_template",
        resource_id=payload.template_key, detail=f"channel={payload.channel}; version={row.version}; status=draft"))
    db.commit()
    return {"id": row.id, "template_key": row.template_key, "version": row.version, "status": row.status}


@router.post("/api/v1/workspace/communication/templates/{template_id}/publish")
def publish_template(template_id: int, membership=Depends(active_membership),
    user: User = Depends(current_user), db: Session = Depends(get_db)):
    _org_admin(membership)
    row = db.query(OrganizationMessageTemplate).filter_by(
        id=template_id, organization_id=membership.organization_id).with_for_update().first()
    if row is None:
        raise HTTPException(404, "Template not found")
    if row.status != "draft":
        raise HTTPException(409, "Only draft templates can be published")
    if row.channel == "whatsapp":
        raise HTTPException(409, "WhatsApp templates require Meta/BSP approval before publication")
    if row.channel == "email" and not db.query(OrganizationBrandProfile).filter_by(
        organization_id=membership.organization_id).first():
        raise HTTPException(409, "Configure company branding before publishing email templates")
    row.status = "published"
    db.add(AuditEvent(actor_user_id=user.id, organization_id=membership.organization_id,
        action="workspace.communication_template_published", resource_type="message_template",
        resource_id=str(row.id), detail=f"channel={row.channel}; version={row.version}"))
    db.commit()
    return {"id": row.id, "status": row.status, "version": row.version}


def decrypt_platform_credentials(db: Session, provider_key: str) -> dict[str, str] | None:
    """Internal server-side resolver for shared provider adapters; never expose through HTTP."""
    row = db.query(PlatformIntegrationCredential).filter_by(provider_key=provider_key, enabled=True).first()
    if row is None:
        return None
    try:
        decoded = json.loads(_credential_cipher().decrypt(row.encrypted_payload.encode("ascii")).decode("utf-8"))
    except Exception as exc:
        raise RuntimeError("Stored platform integration credentials cannot be decrypted") from exc
    if not isinstance(decoded, dict) or any(not isinstance(k, str) or not isinstance(v, str) for k, v in decoded.items()):
        raise RuntimeError("Stored platform integration credentials have an invalid shape")
    return decoded


def decrypt_organization_credentials(db: Session, organization_id: int, provider_key: str) -> dict[str, str] | None:
    """Internal tenant-bound resolver; caller must supply authenticated tenant context."""
    row = db.query(OrganizationIntegrationSecret).filter_by(
        organization_id=organization_id, provider_key=provider_key).first()
    if row is None:
        return None
    try:
        decoded = json.loads(_credential_cipher().decrypt(row.encrypted_payload.encode("ascii")).decode("utf-8"))
    except Exception as exc:
        raise RuntimeError("Stored organization integration credentials cannot be decrypted") from exc
    if not isinstance(decoded, dict) or any(not isinstance(k, str) or not isinstance(v, str) for k, v in decoded.items()):
        raise RuntimeError("Stored organization integration credentials have an invalid shape")
    return decoded


@router.get("/api/v1/internal/integrations/runtime/{provider_key}")
def internal_provider_runtime(provider_key: str, authorization: str = Header(default=""), db: Session = Depends(get_db)):
    """Worker-only resolver. Credentials are returned only over authenticated HTTPS."""
    from hmac import compare_digest
    from app.core.config import settings
    expected = settings.integration_worker_token.strip()
    supplied = authorization[7:].strip() if authorization.lower().startswith("bearer ") else ""
    if not expected or not supplied or not compare_digest(expected, supplied):
        raise HTTPException(401, "Worker authentication required")
    if provider_key not in _PLATFORM_SHARED_PROVIDERS:
        raise HTTPException(404, "Shared provider not found")
    # This narrowly scoped RLS context is set only after worker-token validation.
    db.execute(text("SELECT set_config('app.integration_worker', 'true', true)"))
    row = db.query(PlatformIntegrationCredential).filter_by(provider_key=provider_key, enabled=True).first()
    if row is None:
        return {"configured": False, "provider_key": provider_key}
    try:
        credentials = json.loads(_credential_cipher().decrypt(row.encrypted_payload.encode("ascii")).decode("utf-8"))
    except Exception as exc:
        raise HTTPException(503, "Provider credentials cannot be decrypted") from exc
    return {"configured": True, "provider_key": provider_key, "environment": row.environment, "credentials": credentials}


@router.post("/api/v1/admin/platform/integrations/credentials/{provider_key}/test")
def test_platform_provider_connection(
    provider_key: str,
    user: User = Depends(require_platform_permission("integrations.manage")),
    db: Session = Depends(get_db),
):
    """Probe the configured provider using bounded HTTPS and return no secret data."""
    if provider_key not in _PLATFORM_SHARED_PROVIDERS:
        raise HTTPException(422, "Unsupported shared provider")
    row = db.query(PlatformIntegrationCredential).filter_by(provider_key=provider_key).first()
    if row is None:
        raise HTTPException(404, "Provider credentials are not configured")
    try:
        credentials = json.loads(_credential_cipher().decrypt(row.encrypted_payload.encode("ascii")).decode("utf-8"))
    except Exception as exc:
        raise HTTPException(503, "Stored provider credentials cannot be decrypted") from exc
    headers = {}
    auth = None
    if provider_key == "email_provider":
        api_key = credentials.get("api_key", "").strip()
        if not api_key or not credentials.get("from_email", "").strip():
            raise HTTPException(422, "Email API key and verified from_email are required")
        url = "https://api.resend.com/domains"
        headers["Authorization"] = "Bearer " + api_key
    elif provider_key == "sms_provider":
        provider = credentials.get("provider", "generic_rest").strip().lower()
        base_url = credentials.get("base_url", "").strip()
        api_key = credentials.get("api_key", "").strip()
        if provider == "twilio":
            if ":" not in api_key:
                raise HTTPException(422, "Twilio account SID and auth token are required")
            account_sid, auth_token = api_key.split(":", 1)
            url = base_url
            auth = (account_sid, auth_token)
        else:
            url = credentials.get("test_url", "").strip()
            if not url or urlsplit(url).hostname != urlsplit(base_url).hostname:
                raise HTTPException(422, "Configure an HTTPS test_url on the same provider host as base_url")
            if not api_key:
                raise HTTPException(422, "SMS API key is missing")
            headers["Authorization"] = "Bearer " + api_key
    elif provider_key == "whatsapp_cloud":
        base_url = credentials.get("base_url", "").rstrip("/")
        phone_id = credentials.get("phone_number_id", "").strip()
        token = credentials.get("access_token", credentials.get("token", "")).strip()
        if not base_url.startswith("https://graph.facebook.com/") or not phone_id or not token:
            raise HTTPException(422, "WhatsApp Graph API URL, phone number ID and access token are required")
        url = base_url + "/" + phone_id + "?fields=id,verified_name,display_phone_number"
        headers["Authorization"] = "Bearer " + token
    else:
        base_url = credentials.get("base_url", "").rstrip("/")
        api_key = credentials.get("api_key", "").strip()
        if not base_url.startswith("https://") or not api_key:
            raise HTTPException(422, "AI base_url and API key are required")
        url = base_url + "/models"
        headers["Authorization"] = "Bearer " + api_key
    try:
        response = safe_provider_get(url, headers=headers, auth=auth, timeout=12.0)
        check_provider_response(response)
    except ProviderDeliveryError as exc:
        raise HTTPException(502, "Provider connection test failed: " + str(exc)) from exc
    except (httpx.RequestError, ValueError) as exc:
        raise HTTPException(502, "Provider connection test could not complete") from exc
    db.add(AuditEvent(actor_user_id=user.id, organization_id=None,
        action="platform.integration_connection_tested", resource_type="platform_integration",
        resource_id=provider_key, detail="Provider connection test succeeded; credentials redacted."))
    db.commit()
    return {"provider_key": provider_key, "connection": "ok", "http_status": response.status_code,
            "environment": row.environment, "tested_at": datetime.now(timezone.utc).isoformat()}