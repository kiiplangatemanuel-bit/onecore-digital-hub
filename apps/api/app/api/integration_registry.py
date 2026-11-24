"""Governed integration catalogue and organization-scoped configuration APIs.

This increment deliberately stores secret-manager references only. It does not
probe providers or activate production connections.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.integration_registry_models import (
    IntegrationProvider, OrganizationIntegrationAssignment,
    OrganizationIntegration, IntegrationVerificationEvent,
)
from app.core.models import AuditEvent, User
from app.core.security import current_user, require_platform_permission
from app.core.tenancy import active_membership

router = APIRouter(tags=["integration registry"])
_SECRET_KEYS = {"secret", "password", "token", "api_key", "apikey", "private_key", "client_secret", "passkey"}


def _reject_secrets(value, path="config"):
    if isinstance(value, dict):
        for key, child in value.items():
            normalized = str(key).strip().lower().replace("-", "_")
            if any(part in normalized for part in _SECRET_KEYS):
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
    return [{
        "id": config.id if config else None,
        "provider_key": provider.provider_key, "name": provider.name,
        "category": provider.category, "capabilities": provider.capabilities or [],
        "environment": config.environment if config else None,
        "status": config.status if config else "not_configured",
        "config": config.config if config else {},
        "secret_manager_ref_configured": bool(config and config.secret_manager_ref),
    } for _, provider, config in rows]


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
        if statement_format not in {"camt053", "mt940", "csv"}:
            raise HTTPException(422, "statement_format must be camt053, mt940 or csv")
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
    if row is None:
        row = OrganizationIntegration(
            organization_id=membership.organization_id, provider_id=provider.id,
            environment="sandbox", status="configured", config=payload.config,
            secret_manager_ref=payload.secret_manager_ref, configured_by_user_id=user.id,
        )
        db.add(row)
    else:
        row.environment = "sandbox"
        row.status = "configured"
        row.config = payload.config
        row.secret_manager_ref = payload.secret_manager_ref
        row.configured_by_user_id = user.id
    db.add(AuditEvent(
        actor_user_id=user.id, organization_id=membership.organization_id,
        action="workspace.integration_configured", resource_type="integration_provider",
        resource_id=provider.provider_key,
        detail="Sandbox configuration metadata saved; no provider connectivity is implied.",
    ))
    db.commit()
    return {
        "provider_key": provider.provider_key, "environment": "sandbox",
        "status": "configured", "connection_verified": False,
        "secret_manager_ref_configured": bool(payload.secret_manager_ref),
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
