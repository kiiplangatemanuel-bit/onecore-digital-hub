"""Restricted OneCore platform administration APIs."""
from datetime import datetime, timezone, timedelta
import hashlib
import secrets
from decimal import Decimal
from uuid import uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator
from sqlalchemy import and_, func, or_, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.config import settings
from app.core.models import (AuditEvent, Membership, Organization, User, OrganizationInvitation, Branch, SystemNotice, Record, SupportTicket, SupportMessage, DeveloperApiKey, DeveloperApiKeyUsage)
from app.core.identity_models import PlatformPermissionOverride, PlatformStaffInvitation
from app.core.platform_control_models import PlatformFeatureFlag
from app.core.platform_operations_models import PlatformMaintenanceWindow, PlatformIncident
from app.core.platform_catalog_models import PlatformProduct, PlatformModule, PlatformGlobalConfig, TenantEntitlement
from app.core.platform_solution_models import (PlatformSolutionCapability, PlatformSolutionCategoryPrice, PlatformSolutionCategory, PlatformPackageCategory)
from app.core.platform_commerce_models import OrganizationSubscription, SubscriptionPayment, SubscriptionPlan, SubscriptionChangeRequest, OrganizationRegistrationOrder
from app.core.models import EmailVerification
from app.core.security import (current_user, require_root_superadmin, require_platform_permission, require_any_platform_permission, platform_permissions_for_role, platform_permissions_for_user, PLATFORM_PERMISSION_CATALOG)

router = APIRouter(prefix="/api/v1/admin/platform", tags=["platform administration"])

# Platform roles are application-level privileges, separate from tenant membership roles.
# Only Root Superadmin can assign enabled roles. MFA is enforced by the existing security.py policy;
# permission overrides are persisted in the identity schema and are separately audited.
PLATFORM_ROLE_CATALOG = [
    {"code": "root_superadmin", "name": "Root Superadmin", "scope": "Platform-wide governance and emergency authority; assigned only through secure bootstrap.", "assignable": False},
    {"code": "platform_admin", "name": "Platform Admin", "scope": "Platform governance, identity and technical platform administration.", "assignable": True},
    {"code": "ceo", "name": "Chief Executive Officer", "scope": "Executive operations, recruitment, company content, client engagements and authorized official documents; no platform security or role governance.", "assignable": True},
    {"code": "security_admin", "name": "Security Admin", "scope": "Trust and security portal review workflows and security governance.", "assignable": True},
    {"code": "cms_admin", "name": "CMS Admin", "scope": "Platform notices, announcements and two-person publishing workflows.", "assignable": True},
    {"code": "support_admin", "name": "Support Admin", "scope": "Support queue administration within support-specific authorization boundaries.", "assignable": True},
    {"code": "developer_api_admin", "name": "Developer/API Admin", "scope": "Developer verification, API governance and integration administration.", "assignable": True},
    {"code": "maintenance_admin", "name": "Maintenance Admin", "scope": "Maintenance windows and service operations.", "assignable": True},
    {"code": "incident_commander", "name": "Incident Commander", "scope": "Incident coordination, escalation and response.", "assignable": True},
    {"code": "release_manager", "name": "Release Manager", "scope": "Release coordination, approvals and rollout governance.", "assignable": True},
    {"code": "analytics_admin", "name": "Analytics Admin", "scope": "Privacy-preserving platform analytics and reporting.", "assignable": True},
    {"code": "recruitment_admin", "name": "Recruitment Admin", "scope": "Careers and recruitment portal workflow administration.", "assignable": True},
    {"code": "product_developer", "name": "Product Delivery Developer", "scope": "Only assigned client delivery tasks; no client register, quotation, role, or platform administration.", "assignable": True},
    {"code": "client_delivery_manager", "name": "Client Delivery Manager", "scope": "Manage OneCore internal clients, quotations, product catalogue and developer assignments; no platform security or role governance.", "assignable": True},
]
PLATFORM_ROLE_CODES = tuple(role["code"] for role in PLATFORM_ROLE_CATALOG)


class PlatformRoleIn(BaseModel):
    platform_role: Literal[
        "platform_admin", "ceo", "security_admin", "cms_admin", "support_admin",
        "developer_api_admin", "maintenance_admin", "incident_commander",
        "release_manager", "analytics_admin", "recruitment_admin", "product_developer", "client_delivery_manager",
    ]
    reason: str = Field(min_length=3, max_length=500)


class PlatformPermissionOverrideIn(BaseModel):
    permission: str = Field(min_length=3, max_length=120)
    effect: Literal["grant", "revoke", "inherit"]
    reason: str = Field(min_length=3, max_length=500)


def _audit(db, actor, org_id, action, kind, resource_id, detail=""):
    db.add(AuditEvent(actor_user_id=actor.id, organization_id=org_id, action=action,
                      resource_type=kind, resource_id=str(resource_id), detail=detail))


def _org(row, members=0):
    return {"id": row.id, "name": row.name, "slug": row.slug, "owner_user_id": row.owner_user_id,
            "industry": row.industry, "country": row.country, "currency": row.currency,
            "timezone": row.timezone, "is_active": row.is_active,
            "is_test_tenant": row.is_test_tenant,
            "created_at": row.created_at.isoformat(), "member_count": members}



@router.get("/api-management/overview")
def platform_api_management_overview(
    request: Request,
    user: User = Depends(require_platform_permission("developers.read")),
    db: Session = Depends(get_db),
):
    """Platform API inventory and aggregate developer-key usage; never expose credentials."""
    now = datetime.now(timezone.utc)
    since = now - timedelta(hours=24)
    keys = db.query(DeveloperApiKey).order_by(DeveloperApiKey.created_at.desc()).limit(1000).all()
    key_ids = [row.id for row in keys]
    usage_query = db.query(DeveloperApiKeyUsage).filter(
        DeveloperApiKeyUsage.occurred_at >= since
    )
    total_requests = usage_query.count()
    error_requests = usage_query.filter(DeveloperApiKeyUsage.status_code >= 400).count()
    usage_by_key = dict(
        db.query(DeveloperApiKeyUsage.api_key_id, func.count(DeveloperApiKeyUsage.id))
        .filter(DeveloperApiKeyUsage.api_key_id.in_(key_ids),
                DeveloperApiKeyUsage.occurred_at >= since)
        .group_by(DeveloperApiKeyUsage.api_key_id).all()
    ) if key_ids else {}
    organizations = {
        row.id: row.name
        for row in db.query(Organization).filter(
            Organization.id.in_({key.organization_id for key in keys})
        ).all()
    } if keys else {}
    api_routes = []
    for route in request.app.routes:
        path = getattr(route, "path", "")
        methods = sorted(set(getattr(route, "methods", []) or []) - {"HEAD", "OPTIONS"})
        if not path.startswith("/api/") or not methods:
            continue
        api_routes.append({
            "path": path,
            "methods": methods,
            "tags": list(getattr(route, "tags", []) or []),
            "name": str(getattr(route, "name", ""))[:160],
        })
    api_routes.sort(key=lambda item: (item["path"], item["methods"]))
    return {
        "generated_at": now.isoformat(),
        "inventory": {"route_count": len(api_routes), "routes": api_routes},
        "usage_last_24h": {
            "requests": total_requests,
            "errors": error_requests,
            "error_rate_percent": round(error_requests / total_requests * 100, 2) if total_requests else 0.0,
        },
        "keys": {
            "total": len(keys),
            "active": sum(1 for key in keys if key.revoked_at is None and
                          (key.expires_at is None or
                           (key.expires_at.replace(tzinfo=timezone.utc) if key.expires_at.tzinfo is None else key.expires_at) > now)),
            "items": [{
                "id": key.id,
                "organization_id": key.organization_id,
                "organization_name": organizations.get(key.organization_id, "Unknown organization"),
                "name": key.name,
                "key_prefix": key.key_prefix,
                "environment": key.environment,
                "scopes": key.scopes or [],
                "created_at": key.created_at.isoformat(),
                "expires_at": key.expires_at.isoformat() if key.expires_at else None,
                "last_used_at": key.last_used_at.isoformat() if key.last_used_at else None,
                "revoked_at": key.revoked_at.isoformat() if key.revoked_at else None,
                "requests_last_24h": usage_by_key.get(key.id, 0),
            } for key in keys],
        },
        "access_policy": {
            "source": "developer API key scopes plus approved organization access and active entitlements",
            "supported_scopes": [
                "organization:read", "inventory:read", "procurement:read", "invoices:read",
                "payments:read", "procurement:suppliers:read", "finance:accounts:read",
                "inventory:products:read", "hr:employees:read", "pos:sales:read",
            ],
            "write_scopes_enabled": False,
            "rate_limit_policy": "not_configured",
        },
    }


@router.post("/api-management/keys/{key_id}/revoke")
def platform_revoke_developer_api_key(
    key_id: int,
    payload: dict,
    user: User = Depends(require_platform_permission("developers.manage")),
    db: Session = Depends(get_db),
):
    """Emergency platform revocation with a mandatory reason and immutable audit event."""
    reason = str(payload.get("reason", "") if isinstance(payload, dict) else "").strip()
    if len(reason) < 5 or len(reason) > 500:
        raise HTTPException(422, "A revocation reason of 5-500 characters is required")
    key = db.query(DeveloperApiKey).filter_by(id=key_id).with_for_update().first()
    if not key:
        raise HTTPException(404, "Developer API key not found")
    if key.revoked_at is None:
        key.revoked_at = datetime.now(timezone.utc)
        db.add(AuditEvent(
            actor_user_id=user.id, organization_id=key.organization_id,
            action="platform.developer_api_key.revoked",
            resource_type="developer_api_key", resource_id=str(key.id),
            detail=f"prefix={key.key_prefix};reason={reason}",
        ))
        db.commit()
    return {"id": key.id, "revoked": True, "revoked_at": key.revoked_at.isoformat()}

def _user(row, membership_count=0):
    return {"id": row.id, "email": row.email, "full_name": row.full_name, "phone": row.phone,
            "platform_role": row.platform_role, "is_active": row.is_active,
            "created_at": row.created_at.isoformat(), "organization_count": membership_count}



@router.get("/roles")
def list_platform_roles(user: User = Depends(require_platform_permission("identity.roles.read"))):
    """Return the supported privileged roles without exposing tenant membership roles."""
    return [{**role, "permissions": sorted(platform_permissions_for_role(role["code"]))} for role in PLATFORM_ROLE_CATALOG]


@router.get("/permissions/me")
def get_my_platform_permissions(
    user: User = Depends(require_platform_permission("dashboard.read")),
    db: Session = Depends(get_db),
):
    """Return the authenticated administrator role and its effective allow-list."""
    permissions = sorted(platform_permissions_for_user(user, db))
    return {"platform_role": user.platform_role, "permissions": permissions, "root": "*" in permissions}


@router.get("/security/overview")
def platform_security_overview(
    user: User = Depends(require_platform_permission("security.read")),
):
    """Expose safe security posture metadata; never return secrets or raw credentials."""
    trusted_hosts = [item.strip() for item in settings.trusted_hosts.split(",") if item.strip()]
    cors_origins = [item.strip() for item in settings.cors_origins.split(",") if item.strip()]
    return {
        "environment": settings.app_env,
        "mfa_enforced_for_platform_admins": True,
        "mfa_encryption_key_configured": bool(settings.mfa_encryption_key.strip()),
        "force_https": bool(settings.force_https),
        "trusted_hosts_configured": bool(trusted_hosts) and "*" not in trusted_hosts,
        "trusted_host_count": len(trusted_hosts),
        "cors_origins_configured": bool(cors_origins) and "*" not in cors_origins,
        "cors_origin_count": len(cors_origins),
        "shared_login_rate_limiter": bool(settings.redis_url.strip()),
        "login_rate_limit_attempts": settings.login_rate_limit_attempts,
        "login_rate_limit_window_seconds": settings.login_rate_limit_window_seconds,
        "session_management_enabled": True,
        "audit_log_enabled": True,
    }


@router.get("/integrations/overview")
def platform_integrations_overview(
    user: User = Depends(require_platform_permission("integrations.read")),
):
    """Return credential-presence metadata only; never expose secret values or claim connectivity."""
    providers = [
        ("mpesa", settings.integration_mpesa_enabled, {
            "MPESA_CONSUMER_KEY": settings.mpesa_consumer_key,
            "MPESA_CONSUMER_SECRET": settings.mpesa_consumer_secret,
            "MPESA_SHORTCODE": settings.mpesa_shortcode,
            "MPESA_PASSKEY": settings.mpesa_passkey,
            "MPESA_CALLBACK_URL": settings.mpesa_callback_url,
        }, {"live_transactions_allowed": bool(settings.mpesa_allow_live_transactions)}),
        ("etims", settings.integration_etims_enabled, {
            "ETIMS_BASE_URL": settings.etims_base_url,
            "ETIMS_CLIENT_ID": settings.etims_client_id,
            "ETIMS_CLIENT_SECRET": settings.etims_client_secret,
            "ETIMS_DEVICE_SERIAL": settings.etims_device_serial,
        }, {}),
        ("sha", settings.integration_sha_enabled, {
            "SHA_CLIENT_ID": settings.sha_client_id,
        }, {}),
        ("bank", settings.integration_bank_enabled, {
            "BANK_BASE_URL": settings.bank_base_url,
            "BANK_CLIENT_ID": settings.bank_client_id,
            "BANK_CLIENT_SECRET": settings.bank_client_secret,
        }, {}),
        ("email", settings.integration_email_enabled, {
            "RESEND_API_KEY_or_SMTP": settings.resend_api_key or (
                settings.email_host if settings.email_username and settings.email_password else ""
            ),
            "EMAIL_FROM": settings.email_from,
        }, {}),
        ("sms", settings.integration_sms_enabled, {
            "SMS_BASE_URL": settings.sms_base_url,
            "SMS_API_KEY": settings.sms_api_key,
            "SMS_SENDER_ID": settings.sms_sender_id,
        }, {"provider": settings.sms_provider}),
        ("whatsapp", settings.integration_whatsapp_enabled, {
            "WHATSAPP_BASE_URL": settings.whatsapp_base_url,
            "WHATSAPP_TOKEN": settings.whatsapp_token,
            "WHATSAPP_PHONE_NUMBER_ID": settings.whatsapp_phone_number_id,
            "WHATSAPP_WEBHOOK_VERIFY_TOKEN": settings.whatsapp_webhook_verify_token,
            "WHATSAPP_APP_SECRET": settings.whatsapp_app_secret,
        }, {}),
        ("ai", settings.integration_ai_enabled, {
            "AI_API_KEY": settings.ai_api_key,
        }, {}),
    ]
    items = []
    for code, enabled, required, metadata in providers:
        missing = [name for name, value in required.items() if not str(value or "").strip()]
        configured = not missing
        items.append({
            "provider": code,
            "enabled": bool(enabled),
            "configured": configured,
            "status": "enabled_but_incomplete" if enabled and not configured else (
                "configured_enabled" if enabled else "configured_disabled" if configured else "not_configured"
            ),
            "missing_configuration": missing,
            "connection_verified": False,
            "metadata": metadata,
        })
    return {
        "providers": items,
        "note": "Configuration presence is not a connection test. No provider is reported connected until an authenticated sandbox or production probe is implemented and passes.",
    }


@router.get("/users/{user_id}/permissions")
def get_user_platform_permissions(
    user_id: int,
    user: User = Depends(require_root_superadmin),
    db: Session = Depends(get_db),
):
    """Root-only inspection of role defaults and individual permission overrides."""
    target = db.query(User).filter_by(id=user_id).first()
    if not target:
        raise HTTPException(404, "User not found")
    overrides = db.query(PlatformPermissionOverride).filter_by(user_id=user_id).order_by(
        PlatformPermissionOverride.permission
    ).all()
    return {
        "user_id": target.id,
        "platform_role": target.platform_role,
        "role_permissions": sorted(platform_permissions_for_role(target.platform_role)),
        "effective_permissions": sorted(platform_permissions_for_user(target, db)),
        "overrides": [
            {"permission": item.permission, "effect": item.effect, "reason": item.reason,
             "granted_by_user_id": item.granted_by_user_id,
             "updated_at": item.updated_at.isoformat()}
            for item in overrides
        ],
    }


@router.put("/users/{user_id}/permissions")
def set_user_platform_permission_override(
    user_id: int,
    payload: PlatformPermissionOverrideIn,
    user: User = Depends(require_root_superadmin),
    db: Session = Depends(get_db),
):
    """Root-only grant, revoke or inherit a permission, with reason and audit evidence."""
    permission = payload.permission.strip().lower()
    if permission not in PLATFORM_PERMISSION_CATALOG:
        raise HTTPException(422, "Unknown platform permission")
    target = db.query(User).filter_by(id=user_id).with_for_update().first()
    if not target:
        raise HTTPException(404, "User not found")
    if target.id == user.id:
        raise HTTPException(409, "You cannot override your own Root Superadmin permissions")
    if target.platform_role == "root_superadmin":
        raise HTTPException(409, "Root Superadmin permissions are immutable")
    if target.platform_role not in PLATFORM_ROLE_CODES:
        raise HTTPException(409, "Assign an approved platform administrator role before setting individual overrides")
    override = db.query(PlatformPermissionOverride).filter_by(
        user_id=target.id, permission=permission
    ).with_for_update().first()
    previous = override.effect if override else "inherit"
    if payload.effect == "inherit":
        if override:
            db.delete(override)
    elif override:
        override.effect = payload.effect
        override.reason = payload.reason.strip()
        override.granted_by_user_id = user.id
    else:
        db.add(PlatformPermissionOverride(
            user_id=target.id, permission=permission, effect=payload.effect,
            reason=payload.reason.strip(), granted_by_user_id=user.id,
        ))
    target.auth_version = (target.auth_version or 0) + 1
    _audit(
        db, user, None, "platform.user_permission_override_changed", "user", target.id,
        f"permission={permission};from={previous};to={payload.effect};reason={payload.reason.strip()}",
    )
    db.commit()
    db.refresh(target)
    return {
        "user_id": target.id,
        "permission": permission,
        "effect": payload.effect,
        "effective_permissions": sorted(platform_permissions_for_user(target, db)),
        "auth_version": target.auth_version,
    }



@router.patch("/users/{user_id}/role")
def set_platform_user_role(
    user_id: int,
    payload: PlatformRoleIn,
    user: User = Depends(require_root_superadmin),
    db: Session = Depends(get_db),
):
    """Root-only role assignment. auth_version invalidates every previously issued token."""
    row = db.query(User).filter_by(id=user_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "User not found")
    if row.id == user.id:
        raise HTTPException(409, "You cannot change your own platform role")
    if row.platform_role == "root_superadmin":
        raise HTTPException(409, "Root Superadmin accounts are managed through secure bootstrap")
    if row.platform_role == payload.platform_role:
        return _user(row)
    previous_role = row.platform_role or "none"
    # Permission exceptions are role-contextual. Carrying them across a role
    # change can silently preserve grants that the new role is not meant to have.
    # Clear every override atomically with the role change and record the count.
    cleared_overrides = db.query(PlatformPermissionOverride).filter_by(
        user_id=row.id
    ).delete(synchronize_session=False)
    row.platform_role = payload.platform_role
    row.auth_version = (row.auth_version or 0) + 1
    _audit(
        db, user, None, "platform.user_role_changed", "user", row.id,
        f"from={previous_role};to={payload.platform_role};cleared_permission_overrides={cleared_overrides};reason={payload.reason.strip()}",
    )
    db.commit()
    db.refresh(row)
    return _user(row)


@router.get("/overview")
def platform_overview(
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    user: User = Depends(require_platform_permission("dashboard.read")),
    db: Session = Depends(get_db),
):
    """Return live, permission-aware platform metrics for a validated reporting window."""
    permissions = platform_permissions_for_user(user, db)
    now = datetime.now(timezone.utc)
    window_end = date_to or now
    window_start = date_from or (window_end - timedelta(days=6))
    if window_start.tzinfo is None:
        window_start = window_start.replace(tzinfo=timezone.utc)
    if window_end.tzinfo is None:
        window_end = window_end.replace(tzinfo=timezone.utc)
    if window_start > window_end:
        raise HTTPException(422, "date_from must be earlier than or equal to date_to")
    if (window_end - window_start) > timedelta(days=366):
        raise HTTPException(422, "Dashboard date range cannot exceed 366 days")
    day_start = window_start
    trend_start = window_start
    trend_days = min(367, max(1, (window_end.date() - window_start.date()).days + 1))

    result = {
        "users": db.query(func.count(User.id)).scalar() or 0,
        "active_users": db.query(func.count(User.id)).filter_by(is_active=True).scalar() or 0,
        "inactive_users": db.query(func.count(User.id)).filter_by(is_active=False).scalar() or 0,
        "organizations": db.query(func.count(Organization.id)).scalar() or 0,
        "active_organizations": db.query(func.count(Organization.id)).filter_by(is_active=True).scalar() or 0,
        "memberships": db.query(func.count(Membership.id)).filter_by(is_active=True).scalar() or 0,
        "enabled_modules": db.query(func.count(PlatformModule.id)).filter(PlatformModule.status.in_(("active", "beta"))).scalar() or 0,
        "total_modules": db.query(func.count(PlatformModule.id)).scalar() or 0,
        "total_products": db.query(func.count(PlatformProduct.id)).scalar() or 0,
        "organizations_by_industry": [
            {"industry": str(industry or "general"), "count": int(count)}
            for industry, count in db.query(Organization.industry, func.count(Organization.id))
                .group_by(Organization.industry).order_by(func.count(Organization.id).desc()).limit(8).all()
        ],
    }

    organizations = db.query(Organization.created_at).filter(
        Organization.created_at >= window_start, Organization.created_at <= window_end
    ).all()
    users = db.query(User.created_at).filter(
        User.created_at >= window_start, User.created_at <= window_end
    ).all()
    org_counts = {}
    user_counts = {}
    for (created_at,) in organizations:
        if created_at:
            key = created_at.date().isoformat()
            org_counts[key] = org_counts.get(key, 0) + 1
    for (created_at,) in users:
        if created_at:
            key = created_at.date().isoformat()
            user_counts[key] = user_counts.get(key, 0) + 1
    result["registration_trend"] = [
        {"date": (trend_start + timedelta(days=offset)).date().isoformat(),
         "organizations": org_counts.get((trend_start + timedelta(days=offset)).date().isoformat(), 0),
         "users": user_counts.get((trend_start + timedelta(days=offset)).date().isoformat(), 0)}
        for offset in range(trend_days)
    ]

    if "*" in permissions or "audit.read" in permissions:
        result["recent_audit_events"] = db.query(func.count(AuditEvent.id)).filter(
            AuditEvent.created_at >= window_start, AuditEvent.created_at <= window_end
        ).scalar() or 0
        result["recent_activity"] = [
            {"id": event.id, "action": event.action, "resource_type": event.resource_type,
             "resource_id": event.resource_id,
             "actor": actor_name or "System", "created_at": event.created_at.isoformat() if event.created_at else None}
            for event, actor_name in db.query(AuditEvent, User.full_name)
                .outerjoin(User, User.id == AuditEvent.actor_user_id)
                .filter(AuditEvent.created_at >= window_start, AuditEvent.created_at <= window_end)
                .order_by(AuditEvent.created_at.desc()).limit(8).all()
        ]

    # The API is serving this authenticated request and the successful database
    # queries above confirm both services. No worker or external integration is
    # marked healthy without a real heartbeat/connectivity probe.
    result["system_services"] = [
        {"service": "OneCore API", "status": "healthy", "detail": "Authenticated overview request completed"},
        {"service": "Connected database", "status": "healthy", "detail": "Live aggregate queries completed"},
        {"service": "AI worker", "status": "unknown", "detail": "No verified platform-wide heartbeat is exposed"},
    ]

    # Operational queue metrics are permission-scoped independently. A dashboard
    # grant alone must not reveal incident or maintenance details to delegated roles.
    if "*" in permissions or "incidents.read" in permissions:
        open_incident_statuses = ("open", "investigating", "mitigated")
        result["open_incidents"] = db.query(func.count(PlatformIncident.id)).filter(
            PlatformIncident.status.in_(open_incident_statuses)
        ).scalar() or 0
        result["critical_open_incidents"] = db.query(func.count(PlatformIncident.id)).filter(
            PlatformIncident.status.in_(open_incident_statuses),
            PlatformIncident.severity.in_(("SEV-1", "SEV-2")),
        ).scalar() or 0

    if "*" in permissions or "maintenance.read" in permissions:
        result["pending_maintenance_approvals"] = db.query(func.count(PlatformMaintenanceWindow.id)).filter_by(
            status="pending_approval"
        ).scalar() or 0
        result["scheduled_maintenance_windows"] = db.query(func.count(PlatformMaintenanceWindow.id)).filter(
            PlatformMaintenanceWindow.status.in_(("scheduled", "active"))
        ).scalar() or 0

    # Financial metrics are returned only to roles explicitly granted access.
    if "*" in permissions or "subscriptions.read" in permissions or "payments.read" in permissions:
        result["pending_subscription_payments"] = db.query(func.count(SubscriptionPayment.id)).filter_by(status="pending_verification").scalar() or 0
        result["active_subscriptions"] = db.query(func.count(OrganizationSubscription.id)).filter_by(status="active").scalar() or 0
        result["expired_subscriptions"] = db.query(func.count(OrganizationSubscription.id)).filter(
            OrganizationSubscription.status == "active", OrganizationSubscription.ends_at.is_not(None),
            OrganizationSubscription.ends_at <= now,
        ).scalar() or 0
        result["payment_status_counts"] = {str(status): int(count) for status, count in db.query(
            SubscriptionPayment.status, func.count(SubscriptionPayment.id)
        ).group_by(SubscriptionPayment.status).all()}
        # Revenue uses only explicitly verified payment records; currencies remain separate.
        result["verified_subscription_revenue_by_currency"] = [
            {"currency": str(currency), "amount": str(amount or 0), "payments": int(count)}
            for currency, amount, count in db.query(
                SubscriptionPayment.currency, func.sum(SubscriptionPayment.amount),
                func.count(SubscriptionPayment.id),
            ).filter(SubscriptionPayment.status == "verified").group_by(
                SubscriptionPayment.currency
            ).order_by(SubscriptionPayment.currency.asc()).all()
        ]

    if "*" in permissions or "organizations.read" in permissions:
        result["suspended_organizations"] = db.query(func.count(Organization.id)).filter_by(is_active=False).scalar() or 0
        result["pending_owner_invitations"] = db.query(func.count(OrganizationInvitation.id)).filter(
            OrganizationInvitation.accepted_at.is_(None), OrganizationInvitation.revoked_at.is_(None),
            OrganizationInvitation.expires_at > now,
        ).scalar() or 0
        result["branches"] = db.query(func.count(Branch.id)).scalar() or 0
        result["active_branches"] = db.query(func.count(Branch.id)).filter_by(is_active=True).scalar() or 0

    if "*" in permissions or "products.read" in permissions:
        result["products_by_status"] = {str(status): int(count) for status, count in db.query(
            PlatformProduct.status, func.count(PlatformProduct.id)
        ).group_by(PlatformProduct.status).all()}
    if "*" in permissions or "modules.read" in permissions:
        result["modules_by_status"] = {str(status): int(count) for status, count in db.query(
            PlatformModule.status, func.count(PlatformModule.id)
        ).group_by(PlatformModule.status).all()}

    # Module adoption is calculated from effective tenant entitlements, not UI
    # estimates. Explicit tenant overrides take precedence over active plan
    # entitlements, matching tenant_entitlement_state() authorization semantics.
    if "*" in permissions or "modules.read" in permissions:
        active_org_ids = [row[0] for row in db.query(Organization.id).filter(
            Organization.is_active.is_(True)
        ).all()]
        adoption_modules = db.query(PlatformModule).filter(
            PlatformModule.status.in_(("active", "beta", "deprecated"))
        ).order_by(PlatformModule.name.asc()).all()
        adoption_keys = [module.module_key for module in adoption_modules]
        module_products = {
            product.id: product for product in db.query(PlatformProduct).filter(
                PlatformProduct.id.in_({module.product_id for module in adoption_modules})
            ).all()
        } if adoption_modules else {}
        adoption_overrides = {
            (row.organization_id, row.entitlement_key): row
            for row in db.query(TenantEntitlement).filter(
                TenantEntitlement.organization_id.in_(active_org_ids),
                TenantEntitlement.entitlement_key.in_(adoption_keys),
            ).all()
        } if active_org_ids and adoption_keys else {}
        active_subscriptions = db.query(OrganizationSubscription).filter(
            OrganizationSubscription.organization_id.in_(active_org_ids),
            OrganizationSubscription.status.in_(("active", "trialing")),
        ).order_by(OrganizationSubscription.created_at.desc(), OrganizationSubscription.id.desc()).all() if active_org_ids else []
        latest_subscription_by_org = {}
        for subscription in active_subscriptions:
            latest_subscription_by_org.setdefault(subscription.organization_id, subscription)
        plan_ids = {subscription.plan_id for subscription in latest_subscription_by_org.values()}
        adoption_plans = {
            plan.id: plan for plan in db.query(SubscriptionPlan).filter(
                SubscriptionPlan.id.in_(plan_ids)
            ).all()
        } if plan_ids else {}

        adoption_rows = []
        for module in adoption_modules:
            enabled_count = 0
            parent_product = module_products.get(module.product_id)
            for organization_id in active_org_ids:
                override = adoption_overrides.get((organization_id, module.module_key))
                if override is not None:
                    starts = override.starts_at
                    ends = override.expires_at
                    if starts is not None and starts.tzinfo is None:
                        starts = starts.replace(tzinfo=timezone.utc)
                    if ends is not None and ends.tzinfo is None:
                        ends = ends.replace(tzinfo=timezone.utc)
                    if (starts is None or starts <= now) and (ends is None or ends > now) and override.enabled:
                        enabled_count += 1
                    continue

                subscription = latest_subscription_by_org.get(organization_id)
                if subscription is None:
                    continue
                starts = subscription.starts_at
                ends = subscription.ends_at
                if starts is not None and starts.tzinfo is None:
                    starts = starts.replace(tzinfo=timezone.utc)
                if ends is not None and ends.tzinfo is None:
                    ends = ends.replace(tzinfo=timezone.utc)
                if (starts and starts > now) or (ends and ends <= now):
                    continue
                plan = adoption_plans.get(subscription.plan_id)
                if not plan or not plan.is_active:
                    continue
                entitlements = plan.entitlements or {}
                raw = entitlements.get(module.module_key, False)
                module_values = entitlements.get("modules", entitlements.get("module_keys", []))
                if isinstance(module_values, list) and module.module_key in module_values:
                    raw = True
                elif isinstance(module_values, dict):
                    raw = module_values.get(module.module_key, raw)
                elif module_values == "*":
                    from app.core.authorization import ALL_TENANT_MODULES
                    raw = module.module_key in ALL_TENANT_MODULES
                product_values = entitlements.get("products", entitlements.get("product_keys", []))
                if parent_product:
                    if product_values == "*" or (
                        isinstance(product_values, list) and parent_product.product_key in product_values
                    ):
                        raw = True
                    elif isinstance(product_values, dict):
                        product_value = product_values.get(parent_product.product_key, False)
                        if product_value is True or (
                            isinstance(product_value, dict) and bool(product_value.get("enabled", True))
                        ):
                            raw = True
                enabled = bool(raw) if isinstance(raw, bool) else (
                    bool(raw.get("enabled", True)) if isinstance(raw, dict) else False
                )
                if enabled:
                    enabled_count += 1
            adoption_rows.append({
                "module_key": module.module_key,
                "name": module.name,
                "enabled_organizations": enabled_count,
                "eligible_organizations": len(active_org_ids),
                "percentage": round((enabled_count / len(active_org_ids)) * 100) if active_org_ids else 0,
            })
        result["module_adoption"] = adoption_rows

    if "*" in permissions or "support.read" in permissions:
        open_support_statuses = ("open", "in_progress", "waiting_on_customer")
        result["open_support_tickets"] = db.query(func.count(SupportTicket.id)).filter(
            SupportTicket.status.in_(open_support_statuses)
        ).scalar() or 0
        result["unassigned_support_tickets"] = db.query(func.count(SupportTicket.id)).filter(
            SupportTicket.status.in_(open_support_statuses),
            SupportTicket.assigned_to_user_id.is_(None),
        ).scalar() or 0
        last_message_at = db.query(
            SupportMessage.ticket_id.label("ticket_id"),
            func.max(SupportMessage.created_at).label("last_at"),
        ).group_by(SupportMessage.ticket_id).subquery()
        last_message = db.query(
            SupportMessage.ticket_id.label("ticket_id"),
            SupportMessage.is_staff.label("is_staff"),
        ).join(
            last_message_at,
            (SupportMessage.ticket_id == last_message_at.c.ticket_id)
            & (SupportMessage.created_at == last_message_at.c.last_at),
        ).subquery()
        result["unanswered_support_tickets"] = db.query(func.count(SupportTicket.id)).join(
            last_message, last_message.c.ticket_id == SupportTicket.id
        ).filter(
            SupportTicket.status.in_(open_support_statuses),
            last_message.c.is_staff.is_(False),
        ).scalar() or 0

    if "*" in permissions or "security.read" in permissions or "audit.read" in permissions:
        security_filters = or_(
            AuditEvent.action.ilike("%security%"), AuditEvent.action.ilike("%auth%"),
            AuditEvent.action.ilike("%permission%"), AuditEvent.action.ilike("%denied%"),
            AuditEvent.action.ilike("%failed%"),
        )
        result["security_events_last_7_days"] = db.query(func.count(AuditEvent.id)).filter(
            AuditEvent.created_at >= now - timedelta(days=7), security_filters,
        ).scalar() or 0
        result["recent_security_events"] = [
            {"id": event.id, "action": event.action, "resource_type": event.resource_type,
             "resource_id": event.resource_id, "actor_user_id": event.actor_user_id,
             "created_at": event.created_at.isoformat() if event.created_at else None}
            for event in db.query(AuditEvent).filter(
                AuditEvent.created_at >= now - timedelta(days=7), security_filters,
            ).order_by(AuditEvent.created_at.desc()).limit(10).all()
        ]

    return result


@router.get("/security/events")
def list_platform_security_events(
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    action: str = Query(default="", max_length=120),
    actor_user_id: int | None = Query(default=None, gt=0),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0, le=1000000),
    export: bool = Query(default=False),
    user: User = Depends(require_platform_permission("security.read")),
    db: Session = Depends(get_db),
):
    """Investigate security-relevant audit records with bounded pagination and CSV export."""
    now = datetime.now(timezone.utc)
    start = date_from or (now - timedelta(days=30))
    end = date_to or now
    if start.tzinfo is None:
        start = start.replace(tzinfo=timezone.utc)
    if end.tzinfo is None:
        end = end.replace(tzinfo=timezone.utc)
    if start > end or (end - start) > timedelta(days=366):
        raise HTTPException(422, "Provide a valid security investigation window of at most 366 days")
    security_filter = or_(
        AuditEvent.action.ilike("%security%"), AuditEvent.action.ilike("%auth%"),
        AuditEvent.action.ilike("%permission%"), AuditEvent.action.ilike("%denied%"),
        AuditEvent.action.ilike("%failed%"), AuditEvent.action.ilike("%session%"),
        AuditEvent.action.ilike("%mfa%"),
    )
    query = db.query(AuditEvent).filter(
        AuditEvent.created_at >= start, AuditEvent.created_at <= end, security_filter
    )
    if action.strip():
        query = query.filter(AuditEvent.action.ilike(f"%{action.strip()}%"))
    if actor_user_id is not None:
        query = query.filter(AuditEvent.actor_user_id == actor_user_id)
    total = query.count()
    rows = query.order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc()).offset(
        offset if not export else 0
    ).limit(10000 if export else limit).all()
    data = [{
        "id": row.id, "organization_id": row.organization_id,
        "actor_user_id": row.actor_user_id, "action": row.action,
        "resource_type": row.resource_type, "resource_id": row.resource_id,
        "detail": row.detail, "created_at": row.created_at.isoformat() if row.created_at else None,
    } for row in rows]
    if export:
        import csv
        import io
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=list(data[0].keys()) if data else [
            "id", "organization_id", "actor_user_id", "action", "resource_type",
            "resource_id", "detail", "created_at",
        ])
        writer.writeheader()
        writer.writerows(data)
        _audit(db, user, None, "platform.security_events_exported", "security_event_export",
               "csv", f"from={start.isoformat()};to={end.isoformat()};rows={len(data)}")
        db.commit()
        return Response(
            content=output.getvalue(), media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="onecore-security-events.csv"',
                     "X-Total-Count": str(total)},
        )
    return {"items": data, "total": total, "limit": limit, "offset": offset,
            "has_more": offset + len(data) < total, "date_from": start.isoformat(),
            "date_to": end.isoformat()}


class SubscriptionChangeReviewIn(BaseModel):
    decision: Literal["approve", "reject"]
    note: str = Field(min_length=3, max_length=500)
    payment_method: Literal["mpesa", "bank_transfer", "card", "cash"] | None = None
    payment_reference: str | None = Field(default=None, min_length=4, max_length=120)


@router.get("/subscription-change-requests")
def list_platform_subscription_change_requests(
    status: Literal["pending_review", "approved", "rejected", "canceled"] | None = "pending_review",
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=1000000),
    user: User = Depends(require_platform_permission("subscriptions.read")),
    db: Session = Depends(get_db),
):
    query = db.query(SubscriptionChangeRequest)
    if status:
        query = query.filter(SubscriptionChangeRequest.status == status)
    total = query.count()
    rows = query.order_by(
        SubscriptionChangeRequest.created_at.asc(), SubscriptionChangeRequest.id.asc()
    ).offset(offset).limit(limit).all()
    organization_ids = {row.organization_id for row in rows}
    plan_ids = {value for row in rows for value in (row.current_plan_id, row.requested_plan_id)}
    organizations = {org.id: org for org in db.query(Organization).filter(Organization.id.in_(organization_ids)).all()} if organization_ids else {}
    plans = {plan.id: plan for plan in db.query(SubscriptionPlan).filter(SubscriptionPlan.id.in_(plan_ids)).all()} if plan_ids else {}
    return {
        "items": [{
            "id": row.id, "organization_id": row.organization_id,
            "organization_name": organizations[row.organization_id].name if row.organization_id in organizations else None,
            "subscription_id": row.subscription_id, "change_type": row.change_type,
            "status": row.status, "current_plan_id": row.current_plan_id,
            "current_plan_name": plans[row.current_plan_id].name if row.current_plan_id in plans else None,
            "requested_plan_id": row.requested_plan_id,
            "requested_plan_name": plans[row.requested_plan_id].name if row.requested_plan_id in plans else None,
            "request_reason": row.request_reason, "decision_note": row.decision_note,
            "created_at": row.created_at.isoformat(),
        } for row in rows],
        "total": total, "limit": limit, "offset": offset,
        "has_more": offset + len(rows) < total,
    }


@router.post("/subscription-change-requests/{request_id}/review")
def review_platform_subscription_change_request(
    request_id: int,
    payload: SubscriptionChangeReviewIn,
    user: User = Depends(require_platform_permission("subscriptions.manage")),
    db: Session = Depends(get_db),
):
    """Approve or reject a tenant plan change; upgrades require a verified settlement reference."""
    row = db.query(SubscriptionChangeRequest).filter_by(
        id=request_id, status="pending_review"
    ).with_for_update().first()
    if not row:
        raise HTTPException(404, "Pending subscription change request not found")
    subscription = db.query(OrganizationSubscription).filter_by(
        id=row.subscription_id, organization_id=row.organization_id
    ).with_for_update().first()
    requested_plan = db.query(SubscriptionPlan).filter_by(
        id=row.requested_plan_id, is_active=True
    ).first()
    current_plan = db.get(SubscriptionPlan, row.current_plan_id)
    if not subscription or subscription.status not in ("active", "trialing", "past_due"):
        raise HTTPException(409, "The source subscription is no longer eligible for a plan change")
    if not requested_plan or not current_plan or subscription.plan_id != row.current_plan_id:
        raise HTTPException(409, "The source or requested plan changed; refresh the request before review")
    if payload.decision == "approve":
        if row.change_type == "upgrade":
            if not payload.payment_method or not payload.payment_reference or not payload.payment_reference.strip():
                raise HTTPException(422, "An upgrade requires a payment method and external settlement reference")
            duplicate = db.query(SubscriptionPayment).filter_by(
                organization_id=row.organization_id, method=payload.payment_method,
                external_reference=payload.payment_reference.strip(),
            ).first()
            if duplicate:
                raise HTTPException(409, "That settlement reference is already recorded")
            payment_hash = hashlib.sha256(
                f"plan-change:{row.id}:{requested_plan.id}:{payload.payment_reference.strip()}".encode()
            ).hexdigest()
            db.add(SubscriptionPayment(
                organization_id=row.organization_id, subscription_id=subscription.id,
                amount=requested_plan.amount, currency=requested_plan.currency,
                method=payload.payment_method, external_reference=payload.payment_reference.strip(),
                idempotency_key=f"plan-change-{row.id}", request_hash=payment_hash,
                status="pending_verification", review_note="Awaiting independent settlement verification",
                created_by=row.created_by,
            ))
            # Keep the current plan and entitlements until the payment-review
            # workflow independently verifies the provider/bank settlement.
        else:
            subscription.plan_id = requested_plan.id
            subscription.amount = requested_plan.amount
            subscription.currency = requested_plan.currency
            subscription.billing_interval = requested_plan.interval
        row.status = "approved"
    else:
        row.status = "rejected"
    row.decision_note = payload.note.strip()
    row.decided_by = user.id
    row.decided_at = datetime.now(timezone.utc)
    _audit(
        db, user, row.organization_id, f"platform.subscription_change_{row.status}",
        "subscription_change_request", row.id,
        f"subscription_id={subscription.id};from_plan={row.current_plan_id};to_plan={row.requested_plan_id};"
        f"payment_reference={payload.payment_reference or 'not_required'};note={payload.note.strip()}",
    )
    db.commit()
    db.refresh(row)
    return {
        "id": row.id, "status": row.status, "decision_note": row.decision_note,
        "decided_by": row.decided_by, "decided_at": row.decided_at.isoformat(),
        "subscription": {
            "id": subscription.id, "plan_id": subscription.plan_id,
            "amount": str(subscription.amount), "currency": subscription.currency,
            "billing_interval": subscription.billing_interval, "status": subscription.status,
        },
    }


@router.get("/organizations")
def list_platform_organizations(
    q: str = Query(default="", max_length=120),
    active: bool | None = None,
    industry: str | None = Query(default=None, max_length=100),
    created_from: datetime | None = Query(default=None),
    created_to: datetime | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=1000000),
    user: User = Depends(require_platform_permission("organizations.read")),
    db: Session = Depends(get_db),
):
    """Search and page the tenant directory in the database, not in a truncated client-side list."""
    query = db.query(Organization)
    if q.strip():
        term = f"%{q.strip()}%"
        query = query.filter(or_(Organization.name.ilike(term), Organization.slug.ilike(term)))
    if active is not None:
        query = query.filter_by(is_active=active)
    if industry and industry.strip():
        query = query.filter(Organization.industry == industry.strip())
    if created_from is not None:
        query = query.filter(Organization.created_at >= created_from)
    if created_to is not None:
        query = query.filter(Organization.created_at <= created_to)
    rows = query.order_by(Organization.created_at.desc(), Organization.id.desc()).offset(offset).limit(limit).all()
    counts = dict(db.query(Membership.organization_id, func.count(Membership.id)).filter(
        Membership.is_active.is_(True), Membership.organization_id.in_([x.id for x in rows])
    ).group_by(Membership.organization_id).all()) if rows else {}
    return [_org(x, counts.get(x.id, 0)) for x in rows]


class PlatformOrganizationProfileUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    industry: str | None = Field(default=None, min_length=2, max_length=100)
    country: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    timezone: str | None = Field(default=None, min_length=1, max_length=80)
    reason: str = Field(min_length=3, max_length=500)

    @field_validator("name", "industry", "country", "currency", "timezone", "reason", mode="before")
    @classmethod
    def normalize_profile_values(cls, value):
        if value is None:
            return value
        if not isinstance(value, str):
            raise ValueError("Organization profile values must be strings")
        return value.strip()

    @model_validator(mode="after")
    def validate_profile(self):
        changes = self.model_dump(exclude={"reason"}, exclude_unset=True)
        if not changes or any(
            value is None or (isinstance(value, str) and not value)
            for value in changes.values()
        ):
            raise ValueError("Provide at least one non-blank organization profile field")
        if not self.reason:
            raise ValueError("A non-blank administrative reason is required")
        if self.timezone is not None:
            try:
                ZoneInfo(self.timezone)
            except (ZoneInfoNotFoundError, ValueError) as exc:
                raise ValueError("Timezone must be a valid IANA timezone") from exc
        return self


@router.patch("/organizations/{organization_id}")
def update_platform_organization(
    organization_id: int,
    payload: PlatformOrganizationProfileUpdateIn,
    user: User = Depends(require_platform_permission("organizations.manage")),
    db: Session = Depends(get_db),
):
    """Update tenant profile metadata without changing its immutable slug or subscription."""
    org = db.query(Organization).filter_by(id=organization_id).with_for_update().first()
    if org is None:
        raise HTTPException(404, "Organization not found")
    changes = payload.model_dump(exclude_unset=True, exclude_none=True, exclude={"reason"})
    before = {key: getattr(org, key) for key in changes}
    for key, value in changes.items():
        setattr(org, key, value)
    changed = {key: {"from": before[key], "to": getattr(org, key)}
               for key in changes if before[key] != getattr(org, key)}
    if changed:
        _audit(db, user, org.id, "platform.organization_profile_updated", "organization", org.id,
               f"changes={changed};reason={payload.reason}")
    db.commit()
    db.refresh(org)
    return _org(org)


class PlatformOrganizationModulesIn(BaseModel):
    modules: list[str] = Field(default_factory=list, max_length=100)
    reason: str = Field(min_length=3, max_length=500)


@router.put("/organizations/{organization_id}/modules")
def update_platform_organization_modules(
    organization_id: int,
    payload: PlatformOrganizationModulesIn,
    user: User = Depends(require_platform_permission("organizations.manage")),
    db: Session = Depends(get_db),
):
    """Set the runtime module allow-list for one tenant without changing its subscription."""
    org = db.query(Organization).filter_by(id=organization_id, is_active=True).with_for_update().first()
    if org is None:
        raise HTTPException(404, "Active organization not found")
    normalized = [value.strip().lower() for value in payload.modules]
    if any(not value for value in normalized) or len(normalized) != len(set(normalized)):
        raise HTTPException(422, "Module keys must be non-empty and unique")
    from app.core.authorization import ALL_TENANT_MODULES
    catalog = {item.module_key: item for item in db.query(PlatformModule).all()}
    from app.core.tenancy import _has_active_module_entitlement
    entitled = {
        key for key in ALL_TENANT_MODULES
        if key in catalog
        and catalog[key].status in ("active", "beta")
        and _has_active_module_entitlement(db, organization_id, key)
    }
    requested = set(normalized)
    unsupported = requested - entitled
    if unsupported:
        raise HTTPException(403, f"Modules are not entitled or not published: {', '.join(sorted(unsupported))}")
    row = db.query(Record).filter_by(
        organization_id=organization_id, module_key="customer-admin",
        record_type="module_activation", branch_id=None,
    ).with_for_update().first()
    previous = sorted((row.data or {}).get("enabled_modules", [])) if row else sorted(entitled)
    now = datetime.now(timezone.utc).isoformat()
    if row is None:
        row = Record(
            organization_id=organization_id, module_key="customer-admin",
            record_type="module_activation", branch_id=None, created_by=user.id,
            data={"enabled_modules": sorted(requested), "updated_by_user_id": user.id, "updated_at": now},
        )
        db.add(row)
    else:
        row.data = {"enabled_modules": sorted(requested), "updated_by_user_id": user.id, "updated_at": now}
    _audit(
        db, user, organization_id, "platform.organization_modules_updated", "module_activation",
        organization_id,
        f"previous={previous};enabled={sorted(requested)};reason={payload.reason.strip()}",
    )
    db.commit()
    return {"organization_id": organization_id, "enabled_modules": sorted(requested),
            "entitled_modules": sorted(entitled), "updated": True}


@router.get("/organizations/{organization_id}")
def get_platform_organization(
    organization_id: int,
    user: User = Depends(require_platform_permission("organizations.read")),
    db: Session = Depends(get_db),
):
    """Return a read-only organization profile and its tenant-scoped administrative summary."""
    org = db.get(Organization, organization_id)
    if not org:
        raise HTTPException(404, "Organization not found")
    owner = db.get(User, org.owner_user_id) if org.owner_user_id else None
    memberships = db.query(Membership, User).join(
        User, User.id == Membership.user_id
    ).filter(Membership.organization_id == org.id).order_by(
        Membership.is_active.desc(), User.full_name.asc()
    ).limit(100).all()
    total_active_members = db.query(func.count(Membership.id)).filter_by(
        organization_id=org.id, is_active=True
    ).scalar() or 0
    branches = db.query(Branch).filter_by(
        organization_id=org.id
    ).order_by(Branch.created_at.desc()).all()
    admin_memberships = db.query(Membership, User).join(
        User, User.id == Membership.user_id
    ).filter(Membership.organization_id == org.id, Membership.is_active.is_(True),
             Membership.role.in_(("org_admin", "owner", "organization_admin"))).order_by(User.full_name.asc()).all()
    subscriptions = db.query(OrganizationSubscription).filter_by(
        organization_id=org.id
    ).order_by(OrganizationSubscription.created_at.desc()).limit(20).all()
    plan_ids = list({item.plan_id for item in subscriptions})
    plans = {item.id: item for item in db.query(SubscriptionPlan).filter(SubscriptionPlan.id.in_(plan_ids)).all()} if plan_ids else {}
    payments = db.query(SubscriptionPayment).filter_by(
        organization_id=org.id
    ).order_by(SubscriptionPayment.created_at.desc()).limit(50).all()
    entitlements = db.query(TenantEntitlement).filter_by(
        organization_id=org.id
    ).order_by(TenantEntitlement.entitlement_key.asc()).all()
    audit_events = db.query(AuditEvent).filter(
        AuditEvent.organization_id == org.id
    ).order_by(AuditEvent.created_at.desc()).limit(100).all()
    products = db.query(PlatformProduct).order_by(PlatformProduct.name.asc()).all()
    modules = db.query(PlatformModule).order_by(PlatformModule.name.asc()).all()
    product_catalog = {item.id: item for item in products}
    latest_subscription = subscriptions[0] if subscriptions else None
    plan = plans.get(latest_subscription.plan_id) if latest_subscription else None
    plan_entitlements = dict(plan.entitlements or {}) if plan else {}
    entitlement_keys = set(plan_entitlements)
    entitlement_keys.update(item.entitlement_key for item in entitlements)
    entitlement_keys.update(item.module_key for item in modules)
    effective_map = {key: tenant_entitlement_state(db, org.id, key) for key in sorted(entitlement_keys)}
    effective_entitlements = [
        {"key": key, "enabled": state["enabled"], "limit": state.get("limit"),
         "source": state["source"]}
        for key, state in effective_map.items()
    ]
    activation_record = db.query(Record).filter_by(
        organization_id=org.id, module_key="customer-admin",
        record_type="module_activation", branch_id=None,
    ).first()
    configured_modules = (activation_record.data or {}).get("enabled_modules") if activation_record else None
    module_rows = []
    for item in modules:
        product = product_catalog.get(item.product_id)
        state = effective_map.get(item.module_key) or tenant_entitlement_state(db, org.id, item.module_key)
        from app.core.tenancy import _has_active_module_entitlement
        entitled = _has_active_module_entitlement(db, org.id, item.module_key) and item.status in ("active", "beta")
        enabled = entitled and (item.module_key in configured_modules if isinstance(configured_modules, list) else True)
        publication = (item.metadata_json or {}).get("publication_approval", {})
        module_rows.append({
            "module_id": item.id, "module_key": item.module_key, "name": item.name,
            "product_key": product.product_key if product else None,
            "product_name": product.name if product else None,
            "catalog_status": item.status,
            "publication_status": publication.get("status", "not_requested"),
            "entitled": entitled,
            "enabled": enabled,
            "source": state["source"],
        })
    return {
        **_org(org, total_active_members),
        "owner": (
            {"id": owner.id, "full_name": owner.full_name, "email": owner.email,
             "is_active": owner.is_active} if owner else None
        ),
        "branches": [
            {"id": branch.id, "code": branch.code, "name": branch.name,
             "address": branch.address, "is_active": branch.is_active,
             "created_at": branch.created_at.isoformat()}
            for branch in branches
        ],
        "members": [
            {"id": membership.id, "user_id": member.id, "full_name": member.full_name,
             "email": member.email, "role": membership.role,
             "branch_scope": membership.branch_scope, "is_active": membership.is_active}
            for membership, member in memberships
        ],
        "member_count_truncated": len(memberships) == 100,
        "administrators": [
            {"user_id": member.id, "full_name": member.full_name, "email": member.email,
             "role": membership.role, "is_active": membership.is_active}
            for membership, member in admin_memberships
        ],
        "subscription": ({
            "id": latest_subscription.id, "status": latest_subscription.status,
            "plan_id": latest_subscription.plan_id, "plan_name": plan.name if plan else None,
            "amount": str(latest_subscription.amount), "currency": latest_subscription.currency,
            "billing_interval": latest_subscription.billing_interval,
            "starts_at": latest_subscription.starts_at.isoformat() if latest_subscription.starts_at else None,
            "ends_at": latest_subscription.ends_at.isoformat() if latest_subscription.ends_at else None,
            "auto_renew": latest_subscription.auto_renew,
            "created_at": latest_subscription.created_at.isoformat(),
            "plan_entitlements": plan_entitlements,
        } if latest_subscription else None),
        "payments": [
            {"id": payment.id, "subscription_id": payment.subscription_id,
             "amount": str(payment.amount), "currency": payment.currency,
             "method": payment.method, "reference": payment.external_reference,
             "status": payment.status, "verified_at": payment.verified_at.isoformat() if payment.verified_at else None,
             "created_at": payment.created_at.isoformat()}
            for payment in payments
        ],
        "modules": module_rows,
        "entitlements": [
            {"key": item.entitlement_key, "enabled": item.enabled,
             "limit": item.limit_value, "source": item.source, "reason": item.reason,
             "starts_at": item.starts_at.isoformat() if item.starts_at else None,
             "expires_at": item.expires_at.isoformat() if item.expires_at else None}
            for item in entitlements
        ],
        "effective_entitlements": effective_entitlements,
        "activity": [
            {"id": event.id, "actor_user_id": event.actor_user_id, "action": event.action,
             "resource_type": event.resource_type, "resource_id": event.resource_id,
             "detail": event.detail, "created_at": event.created_at.isoformat()}
            for event in audit_events
        ],
    }


class OrganizationProvisionIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    slug: str = Field(min_length=2, max_length=120, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    owner_email: EmailStr
    industry: str = Field(default="general", min_length=2, max_length=100)
    country: str = Field(default="KE", pattern=r"^[A-Z]{2}$")
    currency: str = Field(default="KES", pattern=r"^[A-Z]{3}$")
    timezone: str = Field(default="Africa/Nairobi", min_length=1, max_length=80)
    initial_branch_code: str = Field(default="", max_length=40, pattern=r"^[A-Za-z0-9_-]*$")
    initial_branch_name: str = Field(default="", max_length=180)
    initial_branch_address: str = Field(default="", max_length=500)
    reason: str = Field(min_length=3, max_length=500)

    @model_validator(mode="after")
    def validate_initial_branch(self):
        if bool(self.initial_branch_code.strip()) != bool(self.initial_branch_name.strip()):
            raise ValueError("Initial branch code and name must be supplied together")
        return self


@router.post("/organizations", status_code=201)
def provision_platform_organization(
    payload: OrganizationProvisionIn,
    user: User = Depends(require_root_superadmin),
    db: Session = Depends(get_db),
):
    """Root-only tenant onboarding; existing owners are assigned, new owners receive a single-use invite."""
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
    try:
        ZoneInfo(payload.timezone)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise HTTPException(422, "Unknown organization timezone") from exc
    if db.query(Organization).filter_by(slug=payload.slug).first():
        raise HTTPException(409, "Organization slug already exists")
    owner_email = str(payload.owner_email).strip().lower()
    owner_account = db.query(User).filter(func.lower(User.email) == owner_email).first()
    if owner_account and not owner_account.is_active:
        raise HTTPException(409, "The proposed owner account is inactive; reactivate or verify it before onboarding")
    if owner_account and owner_account.platform_role == "root_superadmin":
        raise HTTPException(409, "The Root Superadmin account cannot be assigned as a tenant owner")
    owner = owner_account
    now = datetime.now(timezone.utc)
    org = Organization(
        name=payload.name.strip(), slug=payload.slug, owner_user_id=owner.id if owner else None,
        industry=payload.industry.strip(), country=payload.country, currency=payload.currency,
        timezone=payload.timezone, is_active=True,
    )
    db.add(org)
    db.flush()
    if owner:
        db.add(Membership(
            user_id=owner.id, organization_id=org.id, role="org_admin",
            branch_scope="*", is_active=True,
        ))
    invitation_token = None
    if not owner:
        invitation_token = secrets.token_urlsafe(32)
        db.add(OrganizationInvitation(
            organization_id=org.id, email=owner_email, role="org_admin", branch_scope="*",
            token_hash=hashlib.sha256(invitation_token.encode("utf-8")).hexdigest(),
            expires_at=now + timedelta(days=7), created_by=user.id,
        ))
    branch = None
    if payload.initial_branch_code.strip():
        branch = Branch(
            id=str(uuid4()), organization_id=org.id,
            code=payload.initial_branch_code.strip(), name=payload.initial_branch_name.strip(),
            address=payload.initial_branch_address.strip(), is_active=True,
        )
        db.add(branch)
    _audit(
        db, user, org.id, "platform.organization_provisioned", "organization", org.id,
        f"owner_email={owner_email};owner_status={'assigned' if owner else 'invitation_pending'};"
        f"initial_branch={branch.code if branch else 'none'};reason={payload.reason.strip()}",
    )
    db.commit()
    db.refresh(org)
    return {
        **_org(org, 1 if owner else 0),
        "owner_email": owner_email,
        "owner_status": "assigned" if owner else "invitation_pending",
        "invitation_token": invitation_token,
        "initial_branch": (
            {"id": branch.id, "code": branch.code, "name": branch.name} if branch else None
        ),
    }


class CompanyVerificationReviewIn(BaseModel):
    decision: Literal["verified", "rejected"]
    reason: str = Field(min_length=5, max_length=500)


@router.get("/company-verifications")
def list_company_verifications(
    status: str = Query(default="pending_review", pattern=r"^(pending_review|verified|rejected|all)$"),
    user: User = Depends(require_platform_permission("organizations.manage")),
    db: Session = Depends(get_db),
):
    query = db.query(Record).filter_by(
        module_key="customer-admin", record_type="company_verification", branch_id=None
    )
    rows = query.order_by(Record.id.desc()).limit(500).all()
    result = []
    seen = set()
    for row in rows:
        if row.organization_id in seen:
            continue
        seen.add(row.organization_id)
        data = row.data or {}
        if status != "all" and data.get("status") != status:
            continue
        organization = db.get(Organization, row.organization_id)
        if not organization:
            continue
        result.append({
            "organization_id": organization.id, "organization_name": organization.name,
            "organization_slug": organization.slug, "registration_number": data.get("registration_number", ""),
            "country": data.get("country", organization.country), "status": data.get("status", "pending_review"),
            "submitted_at": data.get("submitted_at"), "reviewed_at": data.get("reviewed_at"),
            "review_reason": data.get("review_reason", ""),
        })
    return result


@router.post("/organizations/{organization_id}/company-verification")
def review_company_verification(
    organization_id: int,
    payload: CompanyVerificationReviewIn,
    user: User = Depends(require_platform_permission("organizations.manage")),
    db: Session = Depends(get_db),
):
    organization = db.query(Organization).filter_by(id=organization_id).with_for_update().first()
    if not organization:
        raise HTTPException(404, "Organization not found")
    row = db.query(Record).filter_by(
        organization_id=organization_id, module_key="customer-admin",
        record_type="company_verification", branch_id=None,
    ).order_by(Record.id.desc()).with_for_update().first()
    if not row:
        raise HTTPException(404, "Company verification application not found")
    data = dict(row.data or {})
    if data.get("status") in {"verified", "rejected"}:
        raise HTTPException(409, "This company verification application has already been reviewed")
    now = datetime.now(timezone.utc)
    data.update({
        "status": payload.decision, "reviewed_at": now.isoformat(),
        "reviewed_by_user_id": user.id, "review_reason": payload.reason.strip(),
    })
    row.data = data
    activated = False
    owner = db.get(User, organization.owner_user_id) if organization.owner_user_id else None
    if payload.decision == "verified" and owner:
        order = db.query(OrganizationRegistrationOrder).filter_by(
            organization_id=organization.id, user_id=owner.id
        ).first()
        verification = db.query(EmailVerification).filter_by(user_id=owner.id).order_by(EmailVerification.id.desc()).first()
        email_verified = bool(verification and verification.consumed_at is not None)
        payment_complete = bool(order and order.payment_status == "paid")
        if email_verified and payment_complete:
            owner.is_active = True
            organization.is_active = True
            activated = True
    db.add(AuditEvent(
        actor_user_id=user.id, organization_id=organization_id,
        action="platform.company_verification_" + payload.decision,
        resource_type="company_verification", resource_id=str(row.id),
        detail=f"reason={payload.reason.strip()};organization_activated={activated}",
    ))
    db.commit()
    return {"organization_id": organization_id, "status": payload.decision,
            "organization_activated": activated, "message": (
                "Company verified and organization activated." if activated else
                "Company review saved. Email verification and provider-confirmed payment must also be complete before activation."
            )}


class UserSessionRevokeIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


@router.post("/users/{user_id}/sessions/revoke-all")
def revoke_all_user_sessions(
    user_id: int,
    payload: UserSessionRevokeIn,
    user: User = Depends(require_platform_permission("security.manage")),
    db: Session = Depends(get_db),
):
    """Invalidate every outstanding token by advancing auth_version; never bypass session-table owner RLS."""
    target = db.query(User).filter_by(id=user_id).with_for_update().first()
    if not target:
        raise HTTPException(404, "User not found")
    if target.id == user.id:
        raise HTTPException(409, "Use Account Security to manage your own devices")
    if target.platform_role == "root_superadmin":
        raise HTTPException(403, "Root Superadmin sessions must be managed by the account owner")
    target.auth_version = (target.auth_version or 0) + 1
    _audit(
        db, user, None, "platform.user_sessions_invalidated", "user", target.id,
        f"method=auth_version_invalidation;reason={payload.reason.strip()}",
    )
    db.commit()
    return {"user_id": target.id, "sessions_invalidated": True, "auth_version": target.auth_version}



class PlatformBranchIn(BaseModel):
    code: str = Field(min_length=2, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=2, max_length=180)
    address: str = Field(default="", max_length=500)
    reason: str = Field(min_length=3, max_length=500)


class PlatformBranchStatusIn(BaseModel):
    is_active: bool
    reason: str = Field(min_length=3, max_length=500)


class PlatformInvitationIn(BaseModel):
    email: EmailStr
    role: Literal[
        "org_admin", "branch_admin", "manager", "accountant", "staff", "viewer",
        "hr_admin", "hr_manager", "payroll_manager", "payroll_approver",
        "payroll_payment", "payroll_accounting", "sacco_officer", "sacco_manager",
        "sacco_kyc_approver", "sacco_treasurer", "sacco_auditor",
        "sacco_credit_officer", "sacco_credit_approver", "sacco_guarantor_verifier",
        "hospital_clinician", "hospital_nurse", "hospital_receptionist", "pharmacist",
        "laboratory_technician", "hotel_receptionist", "hotel_manager", "property_officer",
        "property_manager", "finance_controller", "finance_approver",
    ] = "staff"
    branch_scope: str = Field(default="*", max_length=500)
    reason: str = Field(min_length=3, max_length=500)

    @model_validator(mode="after")
    def organization_admin_requires_all_branches(self):
        if self.role == "org_admin" and self.branch_scope.strip() != "*":
            raise ValueError("Organization administrators must have organization-wide branch scope")
        return self


def _platform_branch_scope(db: Session, organization_id: int, scope: str) -> str:
    normalized = scope.strip()
    if normalized == "*":
        return "*"
    ids = [part.strip() for part in normalized.split(",")]
    if not ids or any(not part or len(part) > 100 for part in ids) or len(ids) != len(set(ids)):
        raise HTTPException(422, "Branch scope must contain unique branch IDs")
    found = {
        row.id for row in db.query(Branch).filter(
            Branch.organization_id == organization_id,
            Branch.is_active.is_(True),
            Branch.id.in_(ids),
        ).all()
    }
    if found != set(ids):
        raise HTTPException(422, "Branch scope must reference active branches in this organization")
    return ",".join(ids)


class PlatformOrganizationMemberUpdateIn(BaseModel):
    role: str = Field(min_length=2, max_length=40)
    branch_scope: str = Field(min_length=1, max_length=500)
    is_active: bool
    reason: str = Field(min_length=3, max_length=500)

    @model_validator(mode="after")
    def organization_admin_requires_all_branches(self):
        if self.role == "org_admin" and self.branch_scope.strip() != "*":
            raise ValueError("Organization administrators must have organization-wide branch scope")
        return self

    @field_validator("role", "branch_scope", "reason", mode="before")
    @classmethod
    def normalize_member_fields(cls, value):
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Member role, branch scope and reason must be non-blank strings")
        return value.strip()


@router.get("/organizations/{organization_id}/members")
def list_platform_organization_members(
    organization_id: int,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=100000),
    search: str | None = Query(default=None, max_length=100),
    role: str | None = Query(default=None, max_length=40),
    is_active: bool | None = None,
    user: User = Depends(require_platform_permission("organizations.read")),
    db: Session = Depends(get_db),
):
    if not db.query(Organization.id).filter_by(id=organization_id).first():
        raise HTTPException(404, "Organization not found")
    query = db.query(Membership, User).join(
        User, User.id == Membership.user_id
    ).filter(Membership.organization_id == organization_id)
    if search and search.strip():
        pattern = "%" + search.strip().replace("%", "\\%").replace("_", "\\_") + "%"
        query = query.filter(or_(
            User.full_name.ilike(pattern, escape="\\"),
            User.email.ilike(pattern, escape="\\"),
        ))
    if role:
        query = query.filter(Membership.role == role.strip())
    if is_active is not None:
        query = query.filter(Membership.is_active.is_(is_active))
    total = query.count()
    rows = query.order_by(User.full_name.asc(), Membership.id.asc()).offset(offset).limit(limit).all()
    items = [
        {"id": membership.id, "user_id": member.id, "full_name": member.full_name,
         "email": member.email, "role": membership.role,
         "branch_scope": membership.branch_scope, "is_active": membership.is_active}
        for membership, member in rows
    ]
    return {"items": items, "total": total, "limit": limit, "offset": offset,
            "has_more": offset + len(items) < total}


@router.patch("/organizations/{organization_id}/members/{membership_id}")
def update_platform_organization_member(
    organization_id: int,
    membership_id: int,
    payload: PlatformOrganizationMemberUpdateIn,
    user: User = Depends(require_platform_permission("organizations.manage")),
    db: Session = Depends(get_db),
):
    """Manage one tenant membership with tenant-bound branch validation and last-admin protection."""
    from app.core.authorization import ROLE_PERMISSIONS

    if payload.role not in ROLE_PERMISSIONS and payload.role != "developer":
        raise HTTPException(422, "Unsupported organization role")
    organization = db.query(Organization).filter_by(id=organization_id).with_for_update().first()
    if organization is None:
        raise HTTPException(404, "Organization not found")
    target = db.query(Membership).filter_by(
        id=membership_id, organization_id=organization_id
    ).with_for_update().first()
    if target is None:
        raise HTTPException(404, "Organization member not found")
    scope = _platform_branch_scope(db, organization_id, payload.branch_scope)
    if target.role == "org_admin" and target.is_active and (payload.role != "org_admin" or not payload.is_active):
        other_admin = db.query(Membership).filter(
            Membership.organization_id == organization_id,
            Membership.role == "org_admin", Membership.is_active.is_(True),
            Membership.id != target.id,
        ).first()
        if other_admin is None:
            raise HTTPException(409, "The organization must retain at least one active administrator")
    previous = {"role": target.role, "branch_scope": target.branch_scope, "is_active": target.is_active}
    target.role = payload.role
    target.branch_scope = scope
    target.is_active = payload.is_active
    _audit(db, user, organization_id, "platform.organization_member_access_updated",
           "membership", target.id,
           f"before={previous};after={{'role': '{target.role}', 'branch_scope': '{scope}', 'is_active': {target.is_active}}};reason={payload.reason}")
    db.commit()
    db.refresh(target)
    return {"id": target.id, "user_id": target.user_id, "role": target.role,
            "branch_scope": target.branch_scope, "is_active": target.is_active}


@router.get("/organizations/{organization_id}/branches")
def list_platform_organization_branches(
    organization_id: int,
    user: User = Depends(require_platform_permission("organizations.read")),
    db: Session = Depends(get_db),
):
    if not db.get(Organization, organization_id):
        raise HTTPException(404, "Organization not found")
    rows = db.query(Branch).filter_by(organization_id=organization_id).order_by(
        Branch.created_at.desc()
    ).all()
    return [
        {"id": row.id, "code": row.code, "name": row.name, "address": row.address,
         "is_active": row.is_active, "created_at": row.created_at.isoformat()}
        for row in rows
    ]


@router.post("/organizations/{organization_id}/branches", status_code=201)
def create_platform_organization_branch(
    organization_id: int,
    payload: PlatformBranchIn,
    user: User = Depends(require_platform_permission("organizations.manage")),
    db: Session = Depends(get_db),
):
    org = db.query(Organization).filter_by(id=organization_id, is_active=True).first()
    if not org:
        raise HTTPException(404, "Active organization not found")
    if db.query(Branch).filter_by(organization_id=organization_id, code=payload.code).first():
        raise HTTPException(409, "Branch code already exists in this organization")
    row = Branch(
        id=str(uuid4()), organization_id=organization_id, code=payload.code,
        name=payload.name.strip(), address=payload.address.strip(), is_active=True,
    )
    db.add(row)
    _audit(db, user, organization_id, "platform.branch_created", "branch", row.id,
           f"code={row.code};reason={payload.reason.strip()}")
    db.commit()
    db.refresh(row)
    return {"id": row.id, "code": row.code, "name": row.name, "address": row.address, "is_active": row.is_active}


@router.patch("/organizations/{organization_id}/branches/{branch_id}/status")
def set_platform_branch_status(
    organization_id: int,
    branch_id: str,
    payload: PlatformBranchStatusIn,
    user: User = Depends(require_platform_permission("organizations.manage")),
    db: Session = Depends(get_db),
):
    row = db.query(Branch).filter_by(id=branch_id, organization_id=organization_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Branch not found")
    if row.is_active != payload.is_active:
        row.is_active = payload.is_active
        _audit(db, user, organization_id, "platform.branch_status_changed", "branch", row.id,
               f"is_active={payload.is_active};reason={payload.reason.strip()}")
        db.commit()
        db.refresh(row)
    return {"id": row.id, "code": row.code, "name": row.name, "is_active": row.is_active}


@router.get("/organizations/{organization_id}/invitations")
def list_platform_organization_invitations(
    organization_id: int,
    user: User = Depends(require_platform_permission("organizations.read")),
    db: Session = Depends(get_db),
):
    if not db.get(Organization, organization_id):
        raise HTTPException(404, "Organization not found")
    rows = db.query(OrganizationInvitation).filter_by(organization_id=organization_id).order_by(
        OrganizationInvitation.id.desc()
    ).all()
    return [
        {"id": row.id, "email": row.email, "role": row.role, "branch_scope": row.branch_scope,
         "expires_at": row.expires_at.isoformat(),
         "accepted_at": row.accepted_at.isoformat() if row.accepted_at else None,
         "revoked_at": row.revoked_at.isoformat() if row.revoked_at else None}
        for row in rows
    ]


@router.post("/organizations/{organization_id}/invitations", status_code=201)
def create_platform_organization_invitation(
    organization_id: int,
    payload: PlatformInvitationIn,
    user: User = Depends(require_platform_permission("organizations.manage")),
    db: Session = Depends(get_db),
):
    org = db.query(Organization).filter_by(id=organization_id, is_active=True).first()
    if not org:
        raise HTTPException(404, "Active organization not found")
    email = str(payload.email).strip().lower()
    invited_account = db.query(User).filter(func.lower(User.email) == email).first()
    if invited_account and invited_account.platform_role == "root_superadmin":
        raise HTTPException(409, "The Root Superadmin account cannot be invited into a tenant role")
    if invited_account and not invited_account.is_active:
        raise HTTPException(409, "The invited account is inactive; reactivate or verify it before inviting")
    if invited_account and db.query(Membership).filter_by(
        organization_id=organization_id, user_id=invited_account.id, is_active=True
    ).first():
        raise HTTPException(409, "This account is already an active member of the organization")
    scope = _platform_branch_scope(db, organization_id, payload.branch_scope)
    pending = db.query(OrganizationInvitation).filter_by(
        organization_id=organization_id, email=email, accepted_at=None, revoked_at=None
    ).first()
    if pending:
        expiry = pending.expires_at.replace(tzinfo=timezone.utc) if pending.expires_at.tzinfo is None else pending.expires_at
        if expiry > datetime.now(timezone.utc):
            raise HTTPException(409, "An active invitation already exists for this email")
        pending.revoked_at = datetime.now(timezone.utc)
    token = secrets.token_urlsafe(32)
    row = OrganizationInvitation(
        organization_id=organization_id, email=email, role=payload.role, branch_scope=scope,
        token_hash=hashlib.sha256(token.encode("utf-8")).hexdigest(),
        expires_at=datetime.now(timezone.utc) + timedelta(days=7), created_by=user.id,
    )
    db.add(row)
    _audit(db, user, organization_id, "platform.organization_invitation_created",
           "organization_invitation", email, f"role={payload.role};reason={payload.reason.strip()}")
    db.commit()
    db.refresh(row)
    return {"id": row.id, "email": email, "role": row.role, "expires_at": row.expires_at.isoformat(),
            "invitation_token": token, "delivery": "Token shown once; send through the configured secure email service."}


@router.delete("/organizations/{organization_id}/invitations/{invitation_id}", status_code=204)
def revoke_platform_organization_invitation(
    organization_id: int,
    invitation_id: int,
    payload: UserSessionRevokeIn,
    user: User = Depends(require_platform_permission("organizations.manage")),
    db: Session = Depends(get_db),
):
    row = db.query(OrganizationInvitation).filter_by(
        id=invitation_id, organization_id=organization_id
    ).with_for_update().first()
    if not row:
        raise HTTPException(404, "Invitation not found")
    if row.accepted_at:
        raise HTTPException(409, "Accepted invitations cannot be revoked")
    if row.revoked_at is None:
        row.revoked_at = datetime.now(timezone.utc)
        _audit(db, user, organization_id, "platform.organization_invitation_revoked",
               "organization_invitation", row.id, payload.reason.strip())
        db.commit()
    return None


class OrganizationStatusIn(BaseModel):
    is_active: bool
    reason: str = Field(min_length=3, max_length=500)


@router.patch("/organizations/{organization_id}/status")
def set_organization_status(organization_id: int, payload: OrganizationStatusIn,
                             user: User = Depends(require_platform_permission("organizations.manage")), db: Session = Depends(get_db)):
    row = db.query(Organization).filter_by(id=organization_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Organization not found")
    if row.is_active == payload.is_active:
        return _org(row)
    row.is_active = payload.is_active
    _audit(db, user, row.id, "platform.organization_status_changed", "organization", row.id,
           f"is_active={payload.is_active};reason={payload.reason.strip()}")
    db.commit(); db.refresh(row)
    return _org(row)


@router.get("/users")
def list_platform_users(q: str = Query(default="", max_length=120),
                        active: bool | None = None, limit: int = Query(default=100, ge=1, le=500),
                        user: User = Depends(require_platform_permission("identity.users.read")), db: Session = Depends(get_db)):
    query = db.query(User)
    if q.strip():
        term = f"%{q.strip()}%"
        query = query.filter(or_(User.email.ilike(term), User.full_name.ilike(term)))
    if active is not None:
        query = query.filter_by(is_active=active)
    rows = query.order_by(User.created_at.desc()).limit(limit).all()
    counts = dict(db.query(Membership.user_id, func.count(Membership.id)).filter(
        Membership.is_active.is_(True), Membership.user_id.in_([x.id for x in rows])
    ).group_by(Membership.user_id).all()) if rows else {}
    return [_user(x, counts.get(x.id, 0)) for x in rows]


class UserStatusIn(BaseModel):
    is_active: bool
    reason: str = Field(min_length=3, max_length=500)

class UserProfileIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=180)
    phone: str = Field(default="", max_length=32)
    reason: str = Field(min_length=3, max_length=500)


@router.patch("/users/{user_id}/profile")
def update_platform_user_profile(
    user_id: int,
    payload: UserProfileIn,
    user: User = Depends(require_platform_permission("identity.users.manage")),
    db: Session = Depends(get_db),
):
    """Edit basic profile details without changing credentials, email, or privileges."""
    row = db.query(User).filter_by(id=user_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "User not found")
    row.full_name = payload.full_name.strip()
    row.phone = payload.phone.strip()
    _audit(
        db, user, None, "platform.user_profile_updated", "user", row.id,
        f"profile fields=full_name,phone;reason={payload.reason.strip()}",
    )
    db.commit()
    db.refresh(row)
    return _user(row)




@router.patch("/users/{user_id}/status")
def set_user_status(user_id: int, payload: UserStatusIn,
                    user: User = Depends(require_platform_permission("identity.users.manage")), db: Session = Depends(get_db)):
    row = db.query(User).filter_by(id=user_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "User not found")
    if row.id == user.id and not payload.is_active:
        raise HTTPException(409, "You cannot deactivate your own active administrator account")
    if row.platform_role == "root_superadmin":
        raise HTTPException(403, "Root Superadmin accounts cannot be suspended through this endpoint")
    if row.platform_role == "platform_admin" and user.platform_role != "root_superadmin":
        raise HTTPException(403, "Only a Root Superadmin can suspend another platform administrator")
    if row.is_active != payload.is_active:
        row.is_active = payload.is_active
        row.auth_version = (row.auth_version or 0) + 1
        if not payload.is_active:
            now = datetime.now(timezone.utc)
            pending_invites = db.query(PlatformStaffInvitation).filter_by(
                user_id=row.id, status="pending"
            ).with_for_update().all()
            for invitation in pending_invites:
                invitation.status = "revoked"
                invitation.revoked_at = now
        _audit(db, user, None, "platform.user_status_changed", "user", row.id,
               f"is_active={payload.is_active};reason={payload.reason.strip()}")
        db.commit(); db.refresh(row)
    return _user(row)


@router.get("/audit")
def platform_audit(q: str = Query(default="", max_length=120),
                   organization_id: int | None = Query(default=None, ge=1),
                   limit: int = Query(default=200, ge=1, le=500),
                   user: User = Depends(require_platform_permission("audit.read")), db: Session = Depends(get_db)):
    query = db.query(AuditEvent)
    if organization_id is not None:
        query = query.filter(AuditEvent.organization_id == organization_id)
    if q.strip():
        term = f"%{q.strip()}%"
        query = query.filter(or_(AuditEvent.action.ilike(term), AuditEvent.resource_type.ilike(term),
                                 AuditEvent.resource_id.ilike(term), AuditEvent.detail.ilike(term)))
    rows = query.order_by(AuditEvent.created_at.desc()).limit(limit).all()
    return [{"id": x.id, "organization_id": x.organization_id, "actor_user_id": x.actor_user_id,
             "action": x.action, "resource_type": x.resource_type, "resource_id": x.resource_id,
             "detail": x.detail, "created_at": x.created_at.isoformat()} for x in rows]


class AuditEventDeleteIn(BaseModel):
    reason: str = Field(min_length=10, max_length=500)


@router.delete("/audit/{event_id}")
def delete_audit_event(event_id: int, payload: AuditEventDeleteIn,
                       user: User = Depends(require_root_superadmin), db: Session = Depends(get_db)):
    """Exceptional Root-only deletion; the deletion itself is retained as a new audit event."""
    event = db.query(AuditEvent).filter(AuditEvent.id == event_id).with_for_update().first()
    if event is None:
        raise HTTPException(404, "Audit event not found")
    original = {
        "organization_id": event.organization_id,
        "actor_user_id": event.actor_user_id,
        "action": event.action,
        "resource_type": event.resource_type,
        "resource_id": event.resource_id,
        "created_at": event.created_at.isoformat(),
    }
    db.execute(text("SELECT set_config('app.audit_admin_delete', 'on', true)"))
    db.delete(event)
    db.flush()
    _audit(
        db, user, original["organization_id"], "platform.audit_event.deleted",
        "audit_event", event_id,
        f"Root Superadmin exceptional deletion. Reason: {payload.reason.strip()}. "
        f"Original event: {original}",
    )
    db.commit()
    return {"deleted": True, "event_id": event_id, "audit_recorded": True}


@router.get("/subscriptions")
def list_platform_subscriptions(status: str = Query(default="all"),
                                user: User = Depends(require_platform_permission("subscriptions.read")), db: Session = Depends(get_db)):
    query = db.query(OrganizationSubscription)
    if status != "all":
        query = query.filter_by(status=status)
    rows = query.order_by(OrganizationSubscription.created_at.desc()).limit(500).all()
    plans = {x.id: x for x in db.query(SubscriptionPlan).filter(
        SubscriptionPlan.id.in_([r.plan_id for r in rows])).all()} if rows else {}
    orgs = {x.id: x for x in db.query(Organization).filter(
        Organization.id.in_([r.organization_id for r in rows])).all()} if rows else {}
    return [{"id": x.id, "organization_id": x.organization_id,
             "organization": orgs[x.organization_id].name if x.organization_id in orgs else "Unknown",
             "plan": plans[x.plan_id].name if x.plan_id in plans else "Unknown",
             "status": x.status, "starts_at": x.starts_at.isoformat() if x.starts_at else None,
             "ends_at": x.ends_at.isoformat() if x.ends_at else None,
             "created_at": x.created_at.isoformat()} for x in rows]


class PlatformSubscriptionLifecycleIn(BaseModel):
    action: Literal["suspend", "reactivate", "cancel"]
    reason: str = Field(min_length=3, max_length=500)

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str) -> str:
        normalized = value.strip()
        if len(normalized) < 3:
            raise ValueError("A meaningful subscription lifecycle reason is required")
        return normalized


@router.post("/subscriptions/{subscription_id}/lifecycle")
def change_platform_subscription_lifecycle(
    subscription_id: int,
    payload: PlatformSubscriptionLifecycleIn,
    user: User = Depends(require_platform_permission("subscriptions.manage")),
    db: Session = Depends(get_db),
):
    """Apply an audited platform-level subscription lifecycle transition."""
    row = db.query(OrganizationSubscription).filter_by(
        id=subscription_id
    ).with_for_update().first()
    if not row:
        raise HTTPException(404, "Subscription not found")
    previous = row.status
    now = datetime.now(timezone.utc)

    if payload.action == "suspend":
        if previous not in {"pending_payment", "active", "trialing", "past_due"}:
            raise HTTPException(409, "Subscription cannot be suspended from its current state")
        row.status = "suspended"
    elif payload.action == "reactivate":
        if previous != "suspended":
            raise HTTPException(409, "Only suspended subscriptions can be reactivated")
        organization = db.query(Organization).filter_by(
            id=row.organization_id, is_active=True
        ).first()
        plan = db.get(SubscriptionPlan, row.plan_id)
        starts, ends = row.starts_at, row.ends_at
        if starts and starts.tzinfo is None:
            starts = starts.replace(tzinfo=timezone.utc)
        if ends and ends.tzinfo is None:
            ends = ends.replace(tzinfo=timezone.utc)
        if not organization:
            raise HTTPException(409, "An inactive or missing organization cannot be reactivated")
        if not plan or not plan.is_active:
            raise HTTPException(409, "An inactive or missing plan cannot be reactivated")
        if (starts and starts > now) or (ends and ends <= now):
            raise HTTPException(409, "The subscription term has expired or has not started; record a verified renewal first")
        suspension = db.query(AuditEvent).filter_by(
            organization_id=row.organization_id,
            action="platform.subscription_suspend",
            resource_type="subscription",
            resource_id=str(row.id),
        ).order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc()).first()
        if suspension is None:
            raise HTTPException(409, "The prior subscription state cannot be verified; review the audit history before reactivation")
        marker = "previous_status="
        prior_status = (suspension.detail or "").split(marker, 1)[1].split(";", 1)[0] if marker in (suspension.detail or "") else ""
        if prior_status not in {"active", "trialing", "past_due", "pending_payment"}:
            raise HTTPException(409, "The prior subscription state is invalid; reconcile payment and audit history before reactivation")
        # Preserve trial and unpaid states; only a previously active subscription returns to active.
        row.status = prior_status
    else:
        if previous not in {"pending_payment", "active", "trialing", "past_due", "suspended", "payment_rejected"}:
            raise HTTPException(409, "Subscription cannot be cancelled from its current state")
        row.status = "canceled"
        row.auto_renew = False

    _audit(
        db, user, row.organization_id, f"platform.subscription_{payload.action}",
        "subscription", row.id,
        f"previous_status={previous};new_status={row.status};reason={payload.reason.strip()}",
    )
    db.commit()
    db.refresh(row)
    return {
        "id": row.id, "organization_id": row.organization_id,
        "status": row.status, "previous_status": previous,
        "auto_renew": row.auto_renew,
    }


class PlanIn(BaseModel):
    code: str = Field(min_length=2, max_length=80, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    name: str = Field(min_length=2, max_length=160)
    description: str = Field(default="", max_length=4000)
    amount: Decimal = Field(ge=0, le=100000000)
    currency: str = Field(default="KES", pattern=r"^[A-Z]{3}$")
    interval: Literal["monthly", "yearly"] = "monthly"
    entitlements: dict = Field(default_factory=dict)
    is_active: bool = True

    @model_validator(mode="after")
    def validate_entitlements(self):
        for key, value in self.entitlements.items():
            if not isinstance(key, str) or not key.strip() or len(key) > 140:
                raise ValueError("Invalid entitlement key")
            if isinstance(value, dict):
                if set(value) - {"enabled", "limit"}:
                    raise ValueError("Unsupported entitlement property")
                if "enabled" in value and not isinstance(value["enabled"], bool):
                    raise ValueError("Entitlement enabled must be boolean")
                if "limit" in value and (not isinstance(value["limit"], int) or isinstance(value["limit"], bool) or value["limit"] < 0):
                    raise ValueError("Entitlement limit must be a non-negative integer")
            elif not isinstance(value, bool):
                raise ValueError("Entitlements must be booleans or enabled/limit objects")
        return self


def _plan(row):
    return {"id": row.id, "code": row.code, "name": row.name, "description": row.description,
            "amount": str(row.amount), "currency": row.currency, "interval": row.interval,
            "entitlements": row.entitlements or {}, "is_active": row.is_active}


class PlatformSubscriptionCancelIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)

    @field_validator("reason", mode="before")
    @classmethod
    def normalize_reason(cls, value):
        if not isinstance(value, str) or not value.strip():
            raise ValueError("A non-blank cancellation reason is required")
        return value.strip()


@router.post("/subscriptions/{subscription_id}/cancel")
def cancel_platform_subscription(
    subscription_id: int,
    payload: PlatformSubscriptionCancelIn,
    user: User = Depends(require_platform_permission("subscriptions.manage")),
    db: Session = Depends(get_db),
):
    """Cancel a tenant subscription without deleting its billing or payment history."""
    row = db.query(OrganizationSubscription).filter_by(
        id=subscription_id
    ).with_for_update().first()
    if row is None:
        raise HTTPException(404, "Subscription not found")
    if row.status not in {"pending_payment", "active", "trialing", "past_due"}:
        raise HTTPException(409, "Only pending, active, trialing or past-due subscriptions can be canceled")
    previous_status = row.status
    row.status = "canceled"
    row.auto_renew = False
    _audit(
        db, user, row.organization_id, "platform.subscription_canceled",
        "subscription", row.id,
        f"previous_status={previous_status};auto_renew=false;reason={payload.reason}",
    )
    db.commit()
    db.refresh(row)
    return {
        "id": row.id, "organization_id": row.organization_id,
        "status": row.status, "auto_renew": row.auto_renew,
    }


@router.get("/subscription-plans")
def admin_list_plans(user: User = Depends(require_platform_permission("subscriptions.manage")), db: Session = Depends(get_db)):
    return [_plan(x) for x in db.query(SubscriptionPlan).order_by(SubscriptionPlan.created_at.desc()).all()]


@router.post("/subscription-plans", status_code=201)
def create_plan(payload: PlanIn, user: User = Depends(require_platform_permission("subscriptions.manage")), db: Session = Depends(get_db)):
    if db.query(SubscriptionPlan).filter_by(code=payload.code).first():
        raise HTTPException(409, "A plan with this code already exists")
    row = SubscriptionPlan(**payload.model_dump())
    db.add(row)
    _audit(db, user, None, "platform.subscription_plan_created", "subscription_plan", payload.code)
    db.commit(); db.refresh(row)
    return _plan(row)


@router.patch("/subscription-plans/{plan_id}")
def update_plan(plan_id: int, payload: PlanIn, user: User = Depends(require_platform_permission("subscriptions.manage")), db: Session = Depends(get_db)):
    row = db.query(SubscriptionPlan).filter_by(id=plan_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Subscription plan not found")
    if row.code != payload.code and db.query(SubscriptionPlan).filter_by(code=payload.code).first():
        raise HTTPException(409, "A plan with this code already exists")
    for key, value in payload.model_dump().items():
        setattr(row, key, value)
    _audit(db, user, None, "platform.subscription_plan_updated", "subscription_plan", row.id, row.code)
    db.commit(); db.refresh(row)
    return _plan(row)


class PlatformFeatureFlagIn(BaseModel):
    flag_key: str = Field(min_length=3, max_length=120, pattern=r"^[a-z0-9][a-z0-9._-]*$")
    name: str = Field(min_length=2, max_length=180)
    description: str = Field(default="", max_length=1000)
    scope_type: Literal["global", "product", "module", "tenant", "user", "developer"] = "global"
    scope_id: str = Field(default="", max_length=120)
    is_enabled: bool = False
    rollout_percentage: int = Field(default=100, ge=0, le=100)
    conditions: dict = Field(default_factory=dict)
    starts_at: datetime | None = None
    expires_at: datetime | None = None
    reason: str = Field(min_length=3, max_length=500)

    @model_validator(mode="after")
    def validate_scope_and_conditions(self):
        if self.scope_type == "global" and self.scope_id:
            raise ValueError("Global flags must have an empty scope_id")
        if self.scope_type != "global" and not self.scope_id.strip():
            raise ValueError("Scoped flags require a scope_id")
        if self.starts_at and self.starts_at.tzinfo is None:
            raise ValueError("starts_at must include a timezone offset")
        if self.expires_at and self.expires_at.tzinfo is None:
            raise ValueError("expires_at must include a timezone offset")
        if self.starts_at and self.expires_at and self.expires_at <= self.starts_at:
            raise ValueError("expires_at must be later than starts_at")
        unknown = set(self.conditions) - {"countries", "plans"}
        if unknown:
            raise ValueError("Only country and subscription-plan conditions are supported")
        for key in ("countries", "plans"):
            values = self.conditions.get(key, [])
            if not isinstance(values, list) or any(not isinstance(value, str) or not value.strip() for value in values):
                raise ValueError(f"{key} must be a list of non-empty strings")
        return self


def _feature_flag(row):
    return {
        "id": row.id, "flag_key": row.flag_key, "name": row.name,
        "description": row.description, "scope_type": row.scope_type,
        "scope_id": row.scope_id, "is_enabled": row.is_enabled,
        "rollout_percentage": row.rollout_percentage, "conditions": row.conditions or {},
        "starts_at": row.starts_at.isoformat() if row.starts_at else None,
        "expires_at": row.expires_at.isoformat() if row.expires_at else None,
        "reason": row.reason, "updated_by_user_id": row.updated_by_user_id,
        "created_at": row.created_at.isoformat(), "updated_at": row.updated_at.isoformat(),
    }


@router.get("/feature-flags")
def list_platform_feature_flags(
    user: User = Depends(require_platform_permission("feature_flags.read")),
    db: Session = Depends(get_db),
):
    rows = db.query(PlatformFeatureFlag).order_by(
        PlatformFeatureFlag.flag_key, PlatformFeatureFlag.scope_type, PlatformFeatureFlag.scope_id
    ).limit(1000).all()
    return [_feature_flag(row) for row in rows]


@router.post("/feature-flags", status_code=201)
def create_platform_feature_flag(
    payload: PlatformFeatureFlagIn,
    user: User = Depends(require_platform_permission("feature_flags.manage")),
    db: Session = Depends(get_db),
):
    values = payload.model_dump()
    values["flag_key"] = values["flag_key"].strip().lower()
    values["scope_id"] = values["scope_id"].strip()
    if db.query(PlatformFeatureFlag).filter_by(
        flag_key=values["flag_key"], scope_type=values["scope_type"], scope_id=values["scope_id"]
    ).first():
        raise HTTPException(409, "A feature flag already exists for this key and scope")
    row = PlatformFeatureFlag(**values, updated_by_user_id=user.id)
    db.add(row)
    _audit(db, user, None, "platform.feature_flag_created", "feature_flag", values["flag_key"],
           f"scope={values['scope_type']}:{values['scope_id']};enabled={values['is_enabled']};rollout={values['rollout_percentage']};reason={values['reason']}")
    db.commit()
    db.refresh(row)
    return _feature_flag(row)


@router.patch("/feature-flags/{flag_id}")
def update_platform_feature_flag(
    flag_id: int,
    payload: PlatformFeatureFlagIn,
    user: User = Depends(require_platform_permission("feature_flags.manage")),
    db: Session = Depends(get_db),
):
    row = db.query(PlatformFeatureFlag).filter_by(id=flag_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Feature flag not found")
    values = payload.model_dump()
    values["flag_key"] = values["flag_key"].strip().lower()
    values["scope_id"] = values["scope_id"].strip()
    duplicate = db.query(PlatformFeatureFlag).filter(
        PlatformFeatureFlag.id != flag_id,
        PlatformFeatureFlag.flag_key == values["flag_key"],
        PlatformFeatureFlag.scope_type == values["scope_type"],
        PlatformFeatureFlag.scope_id == values["scope_id"],
    ).first()
    if duplicate:
        raise HTTPException(409, "A feature flag already exists for this key and scope")
    previous = f"{row.flag_key}:{row.scope_type}:{row.scope_id}:enabled={row.is_enabled}:rollout={row.rollout_percentage}"
    for key, value in values.items():
        setattr(row, key, value)
    row.updated_by_user_id = user.id
    _audit(db, user, None, "platform.feature_flag_updated", "feature_flag", row.id,
           f"from={previous};to={row.flag_key}:{row.scope_type}:{row.scope_id}:enabled={row.is_enabled}:rollout={row.rollout_percentage};reason={row.reason}")
    db.commit()
    db.refresh(row)
    return _feature_flag(row)


class MaintenanceWindowIn(BaseModel):
    title: str = Field(min_length=3, max_length=180)
    description: str = Field(default="", max_length=10000)
    mode: Literal["announcement_only", "partial_restriction", "read_only", "api_maintenance", "worker_maintenance", "database_maintenance", "full_restriction"] = "announcement_only"
    scope: dict = Field(default_factory=dict)
    timezone: str = Field(default="Africa/Nairobi", min_length=3, max_length=80)
    starts_at: datetime
    ends_at: datetime
    reason: str = Field(min_length=3, max_length=500)

    @model_validator(mode="after")
    def validate_window(self):
        if self.starts_at.tzinfo is None or self.ends_at.tzinfo is None:
            raise ValueError("Maintenance timestamps must include timezone offsets")
        if self.ends_at <= self.starts_at:
            raise ValueError("Maintenance end must be later than its start")
        try:
            ZoneInfo(self.timezone)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("timezone must be a valid IANA timezone") from exc
        allowed_scope = {"services", "modules", "tenants", "branches", "environments", "user_groups"}
        if set(self.scope) - allowed_scope:
            raise ValueError("Unsupported maintenance scope field")
        for key, values in self.scope.items():
            if not isinstance(values, list) or any(not isinstance(value, int) and (not isinstance(value, str) or not value.strip()) for value in values):
                raise ValueError(f"{key} must be a list of non-empty identifiers")
        if self.mode != "announcement_only" and not any(self.scope.values()):
            raise ValueError("Restrictive maintenance requires an explicit non-empty scope")
        return self


class MaintenanceNoticeAcknowledgementIn(BaseModel):
    version: str = Field(min_length=1, max_length=80)


class IncidentCreateIn(BaseModel):
    title: str = Field(min_length=3, max_length=180)
    summary: str = Field(min_length=3, max_length=10000)
    severity: Literal["SEV-1", "SEV-2", "SEV-3", "SEV-4"] = "SEV-3"
    impact: str = Field(default="", max_length=10000)
    affected_services: list[str] = Field(default_factory=list, max_length=50)
    event_note: str = Field(min_length=3, max_length=2000)


class IncidentUpdateIn(BaseModel):
    status: Literal["open", "investigating", "mitigated", "resolved", "closed"] | None = None
    severity: Literal["SEV-1", "SEV-2", "SEV-3", "SEV-4"] | None = None
    impact: str | None = Field(default=None, max_length=10000)
    incident_commander_id: int | None = None
    technical_owner_id: int | None = None
    communications_owner_id: int | None = None
    root_cause: str | None = Field(default=None, max_length=10000)
    resolution: str | None = Field(default=None, max_length=10000)
    corrective_actions: list[str] | None = Field(default=None, max_length=100)
    event_note: str = Field(min_length=3, max_length=2000)


def _maintenance(row):
    return {
        "id": row.id, "title": row.title, "description": row.description,
        "mode": row.mode, "status": row.status, "scope": row.scope or {},
        "timezone": row.timezone, "starts_at": row.starts_at.isoformat(),
        "ends_at": row.ends_at.isoformat(), "requires_approval": row.requires_approval,
        "approved_by_user_id": row.approved_by_user_id,
        "created_by_user_id": row.created_by_user_id, "reason": row.reason,
        "created_at": row.created_at.isoformat(), "updated_at": row.updated_at.isoformat(),
    }


def _incident(row):
    return {
        "id": row.id, "incident_key": row.incident_key, "title": row.title,
        "summary": row.summary, "severity": row.severity, "status": row.status,
        "impact": row.impact, "affected_services": row.affected_services or [],
        "incident_commander_id": row.incident_commander_id,
        "technical_owner_id": row.technical_owner_id,
        "communications_owner_id": row.communications_owner_id,
        "timeline": row.timeline or [], "root_cause": row.root_cause,
        "resolution": row.resolution, "corrective_actions": row.corrective_actions or [],
        "created_by_user_id": row.created_by_user_id,
        "opened_at": row.opened_at.isoformat(),
        "resolved_at": row.resolved_at.isoformat() if row.resolved_at else None,
        "updated_at": row.updated_at.isoformat(),
    }


@router.get("/public-maintenance-notices")
def list_public_maintenance_notices(db: Session = Depends(get_db)):
    """Public-safe notices for scheduled or active maintenance windows."""
    now = datetime.now(timezone.utc)
    rows = (
        db.query(PlatformMaintenanceWindow)
        .filter(
            # Publication is the visibility trigger, not the scheduled start.
            # Both active and scheduled records are published notices; pending,
            # draft, cancelled and completed records remain private/withdrawn.
            PlatformMaintenanceWindow.status.in_(["scheduled", "active"]),
            PlatformMaintenanceWindow.ends_at > now,
        )
        .order_by(PlatformMaintenanceWindow.starts_at.asc())
        .limit(50)
        .all()
    )
    notices = []
    for row in rows:
        scope = row.scope if isinstance(row.scope, dict) else {}
        services = scope.get("services", [])
        notices.append({
            "id": row.id,
            "title": row.title,
            "description": row.description,
            "mode": row.mode,
            "status": "active",
            "services": [str(value)[:120] for value in services[:30]] if isinstance(services, list) else [],
            "timezone": row.timezone,
            "starts_at": row.starts_at.isoformat(),
            "ends_at": row.ends_at.isoformat(),
            "version": row.updated_at.isoformat(),
            "updated_at": row.updated_at.isoformat(),
        })
    return notices


@router.get("/maintenance-notice-acknowledgements")
def list_my_maintenance_notice_acknowledgements(
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    notices = list_public_maintenance_notices(db=db)
    notice_ids = [str(notice["id"]) for notice in notices]
    if not notice_ids:
        return []
    events = db.query(AuditEvent).filter(
        AuditEvent.actor_user_id == user.id,
        AuditEvent.action == "platform.maintenance_notice_acknowledged",
        AuditEvent.resource_type == "maintenance_window",
        AuditEvent.resource_id.in_(notice_ids),
    ).order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc()).all()
    acknowledged = {}
    for event in events:
        acknowledged.setdefault(int(event.resource_id), event.detail)
    return [
        {"notice_id": notice["id"], "version": acknowledged[notice["id"]]}
        for notice in notices
        if notice["id"] in acknowledged
    ]


@router.post("/maintenance-windows/{window_id}/acknowledge")
def acknowledge_public_maintenance_notice(
    window_id: int,
    payload: MaintenanceNoticeAcknowledgementIn,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    row = db.query(PlatformMaintenanceWindow).filter_by(id=window_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Maintenance notice not found")
    if window_id not in {notice["id"] for notice in list_public_maintenance_notices(db=db)}:
        raise HTTPException(404, "Maintenance notice not found")
    version = row.updated_at.isoformat()
    if payload.version != version:
        raise HTTPException(409, "The maintenance notice changed; refresh before acknowledging it")
    existing = db.query(AuditEvent.id).filter_by(
        actor_user_id=user.id,
        action="platform.maintenance_notice_acknowledged",
        resource_type="maintenance_window",
        resource_id=str(row.id),
        detail=version,
    ).first()
    if not existing:
        db.add(AuditEvent(
            actor_user_id=user.id,
            action="platform.maintenance_notice_acknowledged",
            resource_type="maintenance_window",
            resource_id=str(row.id),
            detail=version,
        ))
        db.commit()
    return {"notice_id": row.id, "version": version, "acknowledged": True}


@router.get("/maintenance-windows")
def list_platform_maintenance_windows(
    user: User = Depends(require_platform_permission("maintenance.read")),
    db: Session = Depends(get_db),
):
    rows = db.query(PlatformMaintenanceWindow).order_by(PlatformMaintenanceWindow.starts_at.desc()).limit(500).all()
    return [_maintenance(row) for row in rows]


@router.post("/maintenance-windows", status_code=201)
def create_platform_maintenance_window(
    payload: MaintenanceWindowIn,
    user: User = Depends(require_platform_permission("maintenance.manage")),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    # Authorized Superadmins execute platform actions directly. Maintenance
    # records are scheduled/active immediately; no second approver is required.
    status = "active" if payload.starts_at <= now else "scheduled"
    row = PlatformMaintenanceWindow(
        title=payload.title.strip(), description=payload.description,
        mode=payload.mode, status=status,
        scope=payload.scope, timezone=payload.timezone,
        starts_at=payload.starts_at, ends_at=payload.ends_at,
        requires_approval=False, created_by_user_id=user.id,
        approved_by_user_id=None,
        reason=payload.reason.strip(),
    )
    db.add(row)
    db.flush()
    _audit(db, user, None, "platform.maintenance_window_created", "maintenance_window", row.id,
           f"mode={payload.mode};scope={payload.scope};status={status};reason={payload.reason.strip()}")
    db.commit()
    db.refresh(row)
    return _maintenance(row)


# No approval endpoint is exposed: authorized Superadmins execute
# maintenance actions directly, with all changes retained in the audit log.


@router.post("/maintenance-windows/{window_id}/cancel")
def cancel_platform_maintenance_window(
    window_id: int,
    reason: str = Query(min_length=3, max_length=500),
    user: User = Depends(require_platform_permission("maintenance.manage")),
    db: Session = Depends(get_db),
):
    row = db.query(PlatformMaintenanceWindow).filter_by(id=window_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Maintenance window not found")
    if row.status in {"completed", "cancelled"}:
        raise HTTPException(409, "Maintenance window is already closed")
    row.status = "cancelled"
    _audit(db, user, None, "platform.maintenance_window_cancelled", "maintenance_window", row.id, reason.strip())
    db.commit()
    db.refresh(row)
    return _maintenance(row)


@router.patch("/maintenance-windows/{window_id}")
def update_platform_maintenance_window(
    window_id: int,
    payload: MaintenanceWindowIn,
    user: User = Depends(require_platform_permission("maintenance.manage")),
    db: Session = Depends(get_db),
):
    """Root Superadmin can edit a notice directly without a second approval."""
    if user.platform_role != "root_superadmin":
        raise HTTPException(403, "Direct maintenance updates are reserved for Root Superadmin")
    row = db.query(PlatformMaintenanceWindow).filter_by(id=window_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Maintenance window not found")
    if row.status in {"completed", "cancelled"}:
        raise HTTPException(409, "Closed maintenance windows cannot be edited")
    now = datetime.now(timezone.utc)
    if payload.ends_at <= now:
        raise HTTPException(422, "Maintenance end time must be in the future")
    before = f"status={row.status};starts_at={row.starts_at.isoformat()};ends_at={row.ends_at.isoformat()}"
    row.title = payload.title.strip()
    row.description = payload.description
    row.mode = payload.mode
    row.scope = payload.scope
    row.timezone = payload.timezone
    row.starts_at = payload.starts_at
    row.ends_at = payload.ends_at
    row.reason = payload.reason.strip()
    row.requires_approval = False
    row.approved_by_user_id = None
    row.status = "active" if payload.starts_at <= now else "scheduled"
    _audit(db, user, None, "platform.maintenance_window_updated", "maintenance_window", row.id,
           f"{before};new_status={row.status};reason={payload.reason.strip()}")
    db.commit()
    db.refresh(row)
    return _maintenance(row)


@router.post("/maintenance-windows/{window_id}/complete")
def complete_platform_maintenance_window(
    window_id: int,
    reason: str = Query(min_length=3, max_length=500),
    user: User = Depends(require_platform_permission("maintenance.manage")),
    db: Session = Depends(get_db),
):
    row = db.query(PlatformMaintenanceWindow).filter_by(id=window_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Maintenance window not found")
    if row.status in {"completed", "cancelled"}:
        raise HTTPException(409, "Maintenance window is already closed")
    now = datetime.now(timezone.utc)
    if now < row.starts_at:
        raise HTTPException(409, "A maintenance window cannot be completed before it starts")
    row.status = "completed"
    _audit(db, user, None, "platform.maintenance_window_completed", "maintenance_window", row.id,
           reason.strip())
    db.commit()
    db.refresh(row)
    return _maintenance(row)


@router.delete("/maintenance-windows/{window_id}")
def delete_platform_maintenance_window(
    window_id: int,
    reason: str = Query(default="Maintenance notice deleted by authorized administrator", min_length=3, max_length=500),
    user: User = Depends(require_platform_permission("maintenance.manage")),
    db: Session = Depends(get_db),
):
    """Withdraw a notice from all user feeds while retaining its audit history."""
    row = db.query(PlatformMaintenanceWindow).filter_by(id=window_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Maintenance window not found")
    if row.status in {"completed", "cancelled"}:
        raise HTTPException(409, "Maintenance window is already closed")
    row.status = "cancelled"
    _audit(db, user, None, "platform.maintenance_window_deleted", "maintenance_window", row.id,
           reason.strip())
    db.commit()
    db.refresh(row)
    return {"id": row.id, "status": row.status, "deleted": True}


@router.get("/incidents")
def list_platform_incidents(
    status: str = Query(default="all", pattern="^(all|open|investigating|mitigated|resolved|closed)$"),
    user: User = Depends(require_platform_permission("incidents.read")),
    db: Session = Depends(get_db),
):
    query = db.query(PlatformIncident)
    if status != "all":
        query = query.filter_by(status=status)
    rows = query.order_by(PlatformIncident.opened_at.desc()).limit(500).all()
    return [_incident(row) for row in rows]


@router.post("/incidents", status_code=201)
def create_platform_incident(
    payload: IncidentCreateIn,
    user: User = Depends(require_platform_permission("incidents.manage")),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    incident_key = f"INC-{now:%Y%m%d}-{uuid4().hex[:8].upper()}"
    row = PlatformIncident(
        incident_key=incident_key, title=payload.title.strip(), summary=payload.summary.strip(),
        severity=payload.severity, status="open", impact=payload.impact,
        affected_services=payload.affected_services,
        timeline=[{"at": now.isoformat(), "actor_user_id": user.id, "note": payload.event_note.strip()}],
        created_by_user_id=user.id, opened_at=now,
    )
    db.add(row)
    _audit(db, user, None, "platform.incident_created", "incident", incident_key,
           f"severity={payload.severity};services={payload.affected_services}")
    db.commit()
    db.refresh(row)
    return _incident(row)


@router.patch("/incidents/{incident_id}")
def update_platform_incident(
    incident_id: int,
    payload: IncidentUpdateIn,
    user: User = Depends(require_platform_permission("incidents.manage")),
    db: Session = Depends(get_db),
):
    row = db.query(PlatformIncident).filter_by(id=incident_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Incident not found")
    changes = payload.model_dump(exclude={"event_note"}, exclude_unset=True)
    for owner_field in ("incident_commander_id", "technical_owner_id", "communications_owner_id"):
        owner_id = changes.get(owner_field)
        if owner_id is not None:
            owner = db.query(User).filter_by(id=owner_id, is_active=True).first()
            if not owner or owner.platform_role not in PLATFORM_ROLE_CODES:
                raise HTTPException(422, f"{owner_field} must reference an active platform administrator")
            if owner_field == "incident_commander_id" and owner.platform_role not in {"root_superadmin", "platform_admin", "incident_commander"}:
                raise HTTPException(422, "Incident commander must have an incident command role")
    for key, value in changes.items():
        setattr(row, key, value)
    if payload.status in {"resolved", "closed"}:
        if not row.resolution:
            row.resolution = payload.resolution or payload.event_note.strip()
        if row.resolved_at is None:
            row.resolved_at = datetime.now(timezone.utc)
    if payload.status in {"open", "investigating", "mitigated"}:
        row.resolved_at = None
    timeline = list(row.timeline or [])
    timeline.append({"at": datetime.now(timezone.utc).isoformat(), "actor_user_id": user.id,
                     "note": payload.event_note.strip(), "changes": changes})
    row.timeline = timeline
    _audit(db, user, None, "platform.incident_updated", "incident", row.incident_key,
           f"status={row.status};severity={row.severity};event={payload.event_note.strip()}")
    db.commit()
    db.refresh(row)
    return _incident(row)


# Product catalogue, versioned global configuration and tenant entitlements.
CATALOG_STATUSES = {"draft", "active", "beta", "deprecated", "disabled"}


class ProductIn(BaseModel):
    product_key: str = Field(min_length=2, max_length=100, pattern=r"^[a-z0-9][a-z0-9._-]*$")
    name: str = Field(min_length=2, max_length=180)
    description: str = Field(default="", max_length=5000)
    category: str = Field(default="business", min_length=2, max_length=80)
    status: Literal["draft", "active", "beta", "deprecated", "disabled"] = "draft"
    current_version: str = Field(default="1.0.0", min_length=1, max_length=40)
    metadata: dict = Field(default_factory=dict)


class ModuleIn(BaseModel):
    product_id: int = Field(gt=0)
    module_key: str = Field(min_length=2, max_length=120, pattern=r"^[a-z0-9][a-z0-9._-]*$")
    name: str = Field(min_length=2, max_length=180)
    description: str = Field(default="", max_length=5000)
    status: Literal["draft", "development", "active", "beta", "deprecated", "disabled"] = "draft"
    version: str = Field(default="1.0.0", min_length=1, max_length=40)
    dependencies: list[str] = Field(default_factory=list, max_length=50)
    metadata: dict = Field(default_factory=dict)


class PublicationRequestIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)

class PublicationDecisionIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class CataloguePublicationIn(BaseModel):
    dry_run: bool = True
    reason: str = Field(default="Publish catalogue entries that pass automated readiness checks", min_length=3, max_length=500)


class GlobalConfigIn(BaseModel):
    value: dict
    reason: str = Field(min_length=3, max_length=500)


class TenantEntitlementIn(BaseModel):
    entitlement_key: str = Field(min_length=2, max_length=140, pattern=r"^[a-z0-9][a-z0-9._-]*$")
    enabled: bool
    limit_value: int | None = Field(default=None, ge=0)
    source: Literal["manual", "contract"] = "manual"
    reason: str = Field(min_length=3, max_length=500)
    starts_at: datetime | None = None
    expires_at: datetime | None = None

    @model_validator(mode="after")
    def validate_dates(self):
        if self.starts_at and self.starts_at.tzinfo is None:
            raise ValueError("starts_at must include a timezone offset")
        if self.expires_at and self.expires_at.tzinfo is None:
            raise ValueError("expires_at must include a timezone offset")
        if self.starts_at and self.expires_at and self.expires_at <= self.starts_at:
            raise ValueError("expires_at must be later than starts_at")
        return self


def _product(row):
    return {"id": row.id, "product_key": row.product_key, "name": row.name,
            "description": row.description, "category": row.category, "status": row.status,
            "current_version": row.current_version, "metadata": row.metadata_json or {},
            "created_at": row.created_at.isoformat(), "updated_at": row.updated_at.isoformat()}


def _module(row):
    return {"id": row.id, "product_id": row.product_id, "module_key": row.module_key,
            "name": row.name, "description": row.description, "status": row.status,
            "version": row.version, "dependencies": row.dependencies or [],
            "metadata": row.metadata_json or {}, "created_at": row.created_at.isoformat(),
            "updated_at": row.updated_at.isoformat()}


def _entitlement(row):
    return {"id": row.id, "organization_id": row.organization_id,
            "entitlement_key": row.entitlement_key, "enabled": row.enabled,
            "limit_value": row.limit_value, "source": row.source, "reason": row.reason,
            "starts_at": row.starts_at.isoformat() if row.starts_at else None,
            "expires_at": row.expires_at.isoformat() if row.expires_at else None}

def _category_priced_module_keys(db: Session) -> set[str]:
    """Return capabilities covered by a current, valid KES solution-category price."""
    now = datetime.now(timezone.utc)
    prices = db.query(PlatformSolutionCategoryPrice).filter(
        PlatformSolutionCategoryPrice.approval_status == "approved",
        PlatformSolutionCategoryPrice.effective_from <= now,
        or_(PlatformSolutionCategoryPrice.effective_to.is_(None), PlatformSolutionCategoryPrice.effective_to > now),
    ).all()
    valid_category_ids = set()
    for price in prices:
        try:
            monthly = Decimal(str(price.monthly_amount))
            annual = Decimal(str(price.annual_amount))
            if (str(price.currency).upper() == "KES" and monthly.is_finite() and annual.is_finite()
                    and monthly > 0 and annual > 0
                    and monthly == monthly.quantize(Decimal("1"))
                    and annual == annual.quantize(Decimal("1"))):
                valid_category_ids.add(price.category_id)
        except Exception:
            continue
    if not valid_category_ids:
        return set()
    return {
        row.module_key for row in db.query(PlatformSolutionCapability).filter(
            PlatformSolutionCapability.category_id.in_(valid_category_ids)
        ).all()
    }


def _module_publication_blocker(
    module: PlatformModule,
    active_module_keys: set[str],
    category_priced_module_keys: set[str] | None = None,
) -> str | None:
    """Return a customer-publication blocker for a module, if any."""
    if module.module_key not in (category_priced_module_keys or set()):
        metadata = module.metadata_json if isinstance(module.metadata_json, dict) else {}
        pricing = metadata.get("registration_pricing")
        if not isinstance(pricing, dict) or pricing.get("enabled") is not True:
            return "Customer registration pricing is not enabled"
        try:
            monthly = Decimal(str(pricing.get("monthly_amount", "")))
            annual = Decimal(str(pricing.get("annual_amount", "")))
            if (str(pricing.get("currency", "KES")).upper() != "KES"
                    or not monthly.is_finite() or not annual.is_finite()
                    or monthly <= 0 or annual <= 0
                    or monthly != monthly.quantize(Decimal("1"))
                    or annual != annual.quantize(Decimal("1"))):
                return "Positive whole-number monthly and annual KES prices are required"
        except Exception:
            return "Valid monthly and annual KES prices are required"
    dependencies = {str(value) for value in (module.dependencies or [])}
    missing = sorted(dependencies - active_module_keys)
    if missing:
        return "Dependencies must be published first: " + ", ".join(missing)
    return None


def _catalogue_publication_plan(db: Session):
    """Compute a dependency-safe publication plan without mutating catalogue rows."""
    products = db.query(PlatformProduct).order_by(PlatformProduct.id).with_for_update().all()
    modules = db.query(PlatformModule).order_by(PlatformModule.id).with_for_update().all()
    products_by_id = {row.id: row for row in products}
    modules_by_key = {row.module_key: row for row in modules}
    active_keys = {row.module_key for row in modules if row.status == "active"}
    category_priced_module_keys = _category_priced_module_keys(db)
    candidates = {}
    blocked = []
    for row in modules:
        if row.status == "active":
            continue
        if row.status not in {"draft", "development", "beta"}:
            blocked.append({"module_key": row.module_key, "reason": f"Lifecycle status '{row.status}' is not publishable"})
            continue
        product = products_by_id.get(row.product_id)
        if not product or product.status not in {"active", "draft"}:
            blocked.append({"module_key": row.module_key, "reason": "Parent product is missing or not in a publishable lifecycle state"})
            continue
        if row.module_key not in category_priced_module_keys:
            metadata = row.metadata_json if isinstance(row.metadata_json, dict) else {}
            pricing = metadata.get("registration_pricing")
            if not isinstance(pricing, dict) or pricing.get("enabled") is not True:
                blocked.append({"module_key": row.module_key, "reason": "Customer registration pricing is not enabled"})
                continue
            try:
                monthly = Decimal(str(pricing.get("monthly_amount", "")))
                annual = Decimal(str(pricing.get("annual_amount", "")))
                currency = str(pricing.get("currency", "KES")).upper()
                if (currency != "KES" or not monthly.is_finite() or not annual.is_finite()
                        or monthly <= 0 or annual <= 0
                        or monthly != monthly.quantize(Decimal("1"))
                        or annual != annual.quantize(Decimal("1"))):
                    raise ValueError("Prices must be positive whole-number KES amounts")
            except Exception:
                blocked.append({"module_key": row.module_key, "reason": "Valid positive monthly and annual KES prices are required"})
                continue
        dependencies = [str(value) for value in (row.dependencies or [])]
        unknown = sorted(set(dependencies) - set(modules_by_key))
        if unknown:
            blocked.append({"module_key": row.module_key, "reason": "Unknown dependencies: " + ", ".join(unknown)})
            continue
        candidates[row.module_key] = row

    publishable = set()
    remaining = dict(candidates)
    while remaining:
        newly_ready = {
            key for key, row in remaining.items()
            if set(str(value) for value in (row.dependencies or [])).issubset(active_keys | publishable)
        }
        if not newly_ready:
            break
        publishable.update(newly_ready)
        for key in newly_ready:
            remaining.pop(key, None)
    for key, row in remaining.items():
        unresolved = sorted(set(str(value) for value in (row.dependencies or [])) - active_keys - publishable)
        blocked.append({"module_key": key, "reason": "Dependencies are not publishable: " + ", ".join(unresolved)})

    product_ids = {
        candidates[key].product_id for key in publishable
        if candidates[key].product_id in products_by_id
    }
    publishable_products = [
        row for row in products
        if row.id in product_ids and row.status == "draft"
    ]
    # Active products with public_listing=false can be safely exposed once they
    # have at least one publishable priced module.
    expose_products = [
        row for row in products
        if row.id in product_ids and row.status == "active"
        and (row.metadata_json or {}).get("public_listing") is not True
    ]
    return products, modules, publishable, publishable_products, expose_products, blocked


@router.post("/catalogue/publish-ready")
def publish_ready_catalogue(
    payload: CataloguePublicationIn,
    user: User = Depends(require_root_superadmin),
    db: Session = Depends(get_db),
):
    """Preview or atomically publish only priced modules with satisfiable dependencies."""
    products, modules, module_keys, new_products, expose_products, blocked = _catalogue_publication_plan(db)
    plan = {
        "dry_run": payload.dry_run,
        "products_to_publish": [row.product_key for row in new_products],
        "products_to_list": [row.product_key for row in expose_products],
        "modules_to_publish": sorted(module_keys),
        "blocked_modules": blocked,
        "already_active_modules": sorted(row.module_key for row in modules if row.status == "active"),
    }
    if payload.dry_run:
        db.rollback()
        return {**plan, "published": False, "message": "Preview only; no catalogue rows were changed."}

    now = datetime.now(timezone.utc)
    for row in new_products + expose_products:
        metadata = dict(row.metadata_json or {})
        metadata["public_listing"] = True
        metadata["publication_approval"] = {
            "status": "published_by_readiness_batch",
            "published_by": user.id,
            "published_at": now.isoformat(),
            "reason": payload.reason.strip(),
        }
        row.metadata_json = metadata
        row.status = "active"
        _audit(db, user, None, "platform.product_published_by_readiness_batch", "product", row.id,
               f"product_key={row.product_key};reason={payload.reason.strip()}")

    for row in modules:
        if row.module_key not in module_keys:
            continue
        metadata = dict(row.metadata_json or {})
        metadata["publication_approval"] = {
            "status": "published_by_readiness_batch",
            "published_by": user.id,
            "published_at": now.isoformat(),
            "reason": payload.reason.strip(),
        }
        row.metadata_json = metadata
        row.status = "active"
        _audit(db, user, None, "platform.module_published_by_readiness_batch", "module", row.id,
               f"module_key={row.module_key};reason={payload.reason.strip()}")

    db.commit()
    return {**plan, "dry_run": False, "published": True,
            "message": "All eligible products and modules were published in one transaction."}


@router.get("/products")
def list_products(user: User = Depends(require_platform_permission("products.read")), db: Session = Depends(get_db)):
    return [_product(row) for row in db.query(PlatformProduct).order_by(PlatformProduct.name).all()]


@router.post("/products", status_code=201)
def create_product(payload: ProductIn, user: User = Depends(require_platform_permission("products.create")), db: Session = Depends(get_db)):
    if db.query(PlatformProduct).filter_by(product_key=payload.product_key).first():
        raise HTTPException(409, "Product key already exists")
    row = PlatformProduct(product_key=payload.product_key, name=payload.name, description=payload.description,
                          category=payload.category, status="draft", current_version=payload.current_version,
                          metadata_json={**payload.metadata, "public_listing": False})
    db.add(row)
    _audit(db, user, None, "platform.product_created", "product", payload.product_key, "Created as draft; publication requires separate approval.")
    db.commit(); db.refresh(row)
    return _product(row)


@router.patch("/products/{product_id}")
def update_product(product_id: int, payload: ProductIn, user: User = Depends(require_platform_permission("products.edit")), db: Session = Depends(get_db)):
    row = db.query(PlatformProduct).filter_by(id=product_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Product not found")
    if row.product_key != payload.product_key:
        raise HTTPException(409, "Product keys are immutable because subscriptions and tenant entitlements reference them")
    if payload.status != row.status:
        raise HTTPException(409, "Product status is controlled by the separate publish and approval workflow")
    approval = (row.metadata_json or {}).get("publication_approval", {})
    if approval.get("status") == "pending":
        raise HTTPException(409, "This product has a pending publication request; resolve it before editing")
    for key, value in payload.model_dump(exclude={"metadata", "product_key", "status"}).items():
        setattr(row, key, value)
    row.metadata_json = {**payload.metadata, "public_listing": bool((row.metadata_json or {}).get("public_listing", False))}
    _audit(db, user, None, "platform.product_updated", "product", row.id, payload.product_key)
    db.commit(); db.refresh(row)
    return _product(row)


@router.post("/products/{product_id}/publish")
def publish_product_direct(
    product_id: int,
    payload: PublicationRequestIn,
    user: User = Depends(require_platform_permission("products.publish")),
    db: Session = Depends(get_db),
):
    """Publish a product immediately by Root Superadmin without a second approver."""
    if user.platform_role != "root_superadmin":
        raise HTTPException(403, "Direct product publication is reserved for Root Superadmin")
    row = db.query(PlatformProduct).filter_by(id=product_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Product not found")
    metadata = dict(row.metadata_json or {})
    if row.status == "active" and metadata.get("public_listing") is True:
        raise HTTPException(409, "Product is already published")
    active_module_keys = {item.module_key for item in db.query(PlatformModule).filter_by(status="active").all()}
    category_priced_module_keys = _category_priced_module_keys(db)
    child_modules = db.query(PlatformModule).filter_by(product_id=row.id).all()
    ready_children = [
        item for item in child_modules
        if item.status in {"active", "draft", "development", "beta"}
        and _module_publication_blocker(item, active_module_keys, category_priced_module_keys) is None
    ]
    if not ready_children:
        raise HTTPException(409, "This product has no module ready for customer publication. Configure valid KES pricing and publish module dependencies first.")
    now = datetime.now(timezone.utc)
    metadata["public_listing"] = True
    metadata["publication_approval"] = {
        "status": "published_directly",
        "published_by": user.id,
        "published_at": now.isoformat(),
        "reason": payload.reason.strip(),
    }
    row.metadata_json = metadata
    row.status = "active"
    _audit(db, user, None, "platform.product_published_directly", "product", row.id,
           f"product_key={row.product_key};reason={payload.reason.strip()}")
    db.commit()
    db.refresh(row)
    return _product(row)


@router.post("/products/{product_id}/publish-request", status_code=202)
def request_product_publication(product_id: int, payload: PublicationRequestIn,
                                user: User = Depends(require_platform_permission("products.publish")),
                                db: Session = Depends(get_db)):
    row = db.query(PlatformProduct).filter_by(id=product_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Product not found")
    metadata = dict(row.metadata_json or {})
    current = metadata.get("publication_approval", {})
    if current.get("status") == "pending":
        raise HTTPException(409, "A publication request is already pending")
    if row.status == "active" and metadata.get("public_listing") is True:
        raise HTTPException(409, "Product is already published")
    metadata["publication_approval"] = {"status": "pending", "requested_by": user.id,
        "requested_at": datetime.now(timezone.utc).isoformat(), "reason": payload.reason.strip()}
    row.metadata_json = metadata
    _audit(db, user, None, "platform.product_publication_requested", "product", row.id, payload.reason.strip())
    db.commit(); db.refresh(row)
    return _product(row)


@router.post("/products/{product_id}/publish-approval")
def approve_product_publication(product_id: int,
                                user: User = Depends(require_platform_permission("products.approve")),
                                db: Session = Depends(get_db)):
    row = db.query(PlatformProduct).filter_by(id=product_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Product not found")
    metadata = dict(row.metadata_json or {})
    request = metadata.get("publication_approval", {})
    if request.get("status") != "pending":
        raise HTTPException(409, "No pending product publication request")
    if int(request.get("requested_by", 0)) == user.id:
        raise HTTPException(409, "The requester cannot approve their own publication")
    row.status = "active"
    metadata["public_listing"] = True
    metadata["publication_approval"] = {**request, "status": "approved",
        "approved_by": user.id, "approved_at": datetime.now(timezone.utc).isoformat()}
    row.metadata_json = metadata
    _audit(db, user, None, "platform.product_publication_approved", "product", row.id,
           f"requested_by={request.get('requested_by')};reason={request.get('reason','')}")
    db.commit(); db.refresh(row)
    return _product(row)


@router.post("/products/{product_id}/publish-rejection")
def reject_product_publication(product_id: int, payload: PublicationDecisionIn,
                               user: User = Depends(require_platform_permission("products.approve")),
                               db: Session = Depends(get_db)):
    row = db.query(PlatformProduct).filter_by(id=product_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Product not found")
    metadata = dict(row.metadata_json or {})
    request = metadata.get("publication_approval", {})
    if request.get("status") != "pending":
        raise HTTPException(409, "No pending product publication request")
    if int(request.get("requested_by", 0)) == user.id:
        raise HTTPException(409, "The requester cannot reject their own publication")
    metadata["publication_approval"] = {**request, "status": "rejected",
        "rejected_by": user.id, "rejected_at": datetime.now(timezone.utc).isoformat(),
        "rejection_reason": payload.reason.strip()}
    row.metadata_json = metadata
    _audit(db, user, None, "platform.product_publication_rejected", "product", row.id,
           f"requested_by={request.get('requested_by')};reason={payload.reason.strip()}")
    db.commit(); db.refresh(row)
    return _product(row)


@router.post("/products/{product_id}/unpublish")
def unpublish_product(product_id: int,
                      user: User = Depends(require_platform_permission("products.publish")),
                      db: Session = Depends(get_db)):
    row = db.query(PlatformProduct).filter_by(id=product_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Product not found")
    metadata = dict(row.metadata_json or {})
    metadata["public_listing"] = False
    metadata["publication_approval"] = {"status": "not_requested"}
    row.metadata_json = metadata
    row.status = "draft"
    _audit(db, user, None, "platform.product_unpublished", "product", row.id)
    db.commit(); db.refresh(row)
    return _product(row)


@router.get("/modules")
def list_modules(product_id: int | None = None, user: User = Depends(require_platform_permission("modules.read")), db: Session = Depends(get_db)):
    query = db.query(PlatformModule)
    if product_id is not None:
        query = query.filter_by(product_id=product_id)
    return [_module(row) for row in query.order_by(PlatformModule.name).all()]


@router.post("/modules", status_code=201)
def create_module(payload: ModuleIn, user: User = Depends(require_platform_permission("modules.create")), db: Session = Depends(get_db)):
    product = db.query(PlatformProduct).filter_by(id=payload.product_id).first()
    if not product:
        raise HTTPException(404, "Parent product not found")
    if db.query(PlatformModule).filter_by(module_key=payload.module_key).first():
        raise HTTPException(409, "Module key already exists")
    if payload.module_key in payload.dependencies:
        raise HTTPException(422, "A module cannot depend on itself")
    missing = set(payload.dependencies) - {row.module_key for row in db.query(PlatformModule).filter(PlatformModule.module_key.in_(payload.dependencies)).all()}
    if missing:
        raise HTTPException(422, "Unknown module dependencies: " + ", ".join(sorted(missing)))
    row = PlatformModule(product_id=payload.product_id, module_key=payload.module_key, name=payload.name,
                         description=payload.description, status="draft", version=payload.version,
                         dependencies=payload.dependencies, metadata_json={**payload.metadata,
                         "publication_approval": {"status": "not_requested"}})
    db.add(row)
    _audit(db, user, None, "platform.module_created", "module", payload.module_key,
           "Created as draft; publication requires separate approval.")
    db.commit(); db.refresh(row)
    return _module(row)


@router.patch("/modules/{module_id}")
def update_module(module_id: int, payload: ModuleIn, user: User = Depends(require_platform_permission("modules.edit")), db: Session = Depends(get_db)):
    row = db.query(PlatformModule).filter_by(id=module_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Module not found")
    if not db.query(PlatformProduct).filter_by(id=payload.product_id).first():
        raise HTTPException(404, "Parent product not found")
    if row.module_key != payload.module_key:
        raise HTTPException(409, "Module keys are immutable because business API routes and tenant entitlements reference them")
    if payload.status != row.status:
        raise HTTPException(409, "Module status is controlled by the separate publish and approval workflow")
    approval = (row.metadata_json or {}).get("publication_approval", {})
    if approval.get("status") == "pending":
        raise HTTPException(409, "This module has a pending publication request; resolve it before editing")
    duplicate = db.query(PlatformModule).filter(PlatformModule.module_key == payload.module_key, PlatformModule.id != module_id).first()
    if duplicate:
        raise HTTPException(409, "Module key already exists")
    if payload.module_key in payload.dependencies:
        raise HTTPException(422, "A module cannot depend on itself")
    known = {item.module_key for item in db.query(PlatformModule).filter(PlatformModule.module_key.in_(payload.dependencies), PlatformModule.id != module_id).all()}
    if set(payload.dependencies) - known:
        raise HTTPException(422, "Every dependency must reference an existing module")
    for key, value in payload.model_dump(exclude={"metadata", "status"}).items():
        setattr(row, key, value)
    row.metadata_json = {**payload.metadata, "publication_approval": approval or {"status": "not_requested"}}
    _audit(db, user, None, "platform.module_updated", "module", row.id, payload.module_key)
    db.commit(); db.refresh(row)
    return _module(row)


@router.post("/modules/{module_id}/development", status_code=200)
def mark_module_in_development(
    module_id: int,
    user: User = Depends(require_platform_permission("modules.publish")),
    db: Session = Depends(get_db),
):
    """Mark a catalogue module as in development and notify every authenticated user."""
    row = db.query(PlatformModule).filter_by(id=module_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Module not found")
    if row.status == "development":
        raise HTTPException(409, "Module is already marked as in development")
    if row.status != "draft":
        raise HTTPException(409, "Only draft modules can be moved into development")
    product = db.query(PlatformProduct).filter_by(id=row.product_id).first()
    if not product:
        raise HTTPException(404, "Parent product not found")
    now = datetime.now(timezone.utc)
    row.status = "development"
    metadata = dict(row.metadata_json or {})
    metadata["development_announcement"] = {
        "created_by": user.id, "created_at": now.isoformat(),
        "notice": "published_to_all_users",
    }
    row.metadata_json = metadata
    notice = SystemNotice(
        organization_id=None,
        title=f"{row.name} is in development",
        message=(f"OneCore is developing {row.name}. {row.description}".strip()
                 or f"OneCore is developing {row.name}."),
        severity="info",
        audience={},
        status="published",
        starts_at=now,
        created_by=user.id,
    )
    db.add(notice)
    _audit(db, user, None, "platform.module_marked_in_development", "module", row.id,
           f"module_key={row.module_key};global_notice_created")
    db.flush()
    _audit(db, user, None, "platform.module_development_notice_published", "system_notice", notice.id,
           f"module_id={row.id};audience=all_authenticated_users")
    db.commit()
    db.refresh(row)
    return {"module": _module(row), "notice_id": notice.id, "notice_status": notice.status,
            "audience": "all_authenticated_users"}


@router.post("/modules/{module_id}/publish")
def publish_module_direct(
    module_id: int,
    payload: PublicationRequestIn,
    user: User = Depends(require_platform_permission("modules.publish")),
    db: Session = Depends(get_db),
):
    """Publish a module immediately by Root Superadmin; no second request/approval."""
    if user.platform_role != "root_superadmin":
        raise HTTPException(403, "Direct module publication is reserved for Root Superadmin")
    row = db.query(PlatformModule).filter_by(id=module_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Module not found")
    if row.status == "active":
        raise HTTPException(409, "Module is already published")
    product = db.query(PlatformProduct).filter_by(id=row.product_id).first()
    if not product or product.status != "active":
        raise HTTPException(409, "Publish the parent product before publishing this module")
    metadata = dict(row.metadata_json or {})
    active_module_keys = {item.module_key for item in db.query(PlatformModule).filter_by(status="active").all()}
    category_priced_module_keys = _category_priced_module_keys(db)
    blocker = _module_publication_blocker(row, active_module_keys, category_priced_module_keys)
    if blocker:
        raise HTTPException(422, blocker)
    now = datetime.now(timezone.utc)
    row.status = "active"
    metadata["publication_approval"] = {
        "status": "published_directly",
        "published_by": user.id,
        "published_at": now.isoformat(),
        "reason": payload.reason.strip(),
    }
    row.metadata_json = metadata
    _audit(db, user, None, "platform.module_published_directly", "module", row.id,
           f"module_key={row.module_key};reason={payload.reason.strip()}")
    db.commit()
    db.refresh(row)
    return _module(row)


@router.post("/modules/{module_id}/publish-request", status_code=202)
def request_module_publication(module_id: int, payload: PublicationRequestIn,
                               user: User = Depends(require_platform_permission("modules.publish")),
                               db: Session = Depends(get_db)):
    row = db.query(PlatformModule).filter_by(id=module_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Module not found")
    metadata = dict(row.metadata_json or {})
    current = metadata.get("publication_approval", {})
    if current.get("status") == "pending":
        raise HTTPException(409, "A publication request is already pending")
    if row.status == "active":
        raise HTTPException(409, "Module is already published")
    product = db.query(PlatformProduct).filter_by(id=row.product_id).first()
    if not product or product.status != "active":
        raise HTTPException(409, "Publish the parent product before publishing this module")
    active_module_keys = {item.module_key for item in db.query(PlatformModule).filter_by(status="active").all()}
    category_priced_module_keys = _category_priced_module_keys(db)
    blocker = _module_publication_blocker(row, active_module_keys, category_priced_module_keys)
    if blocker:
        raise HTTPException(422, blocker)
    metadata["publication_approval"] = {"status": "pending", "requested_by": user.id,
        "requested_at": datetime.now(timezone.utc).isoformat(), "reason": payload.reason.strip()}
    row.metadata_json = metadata
    _audit(db, user, None, "platform.module_publication_requested", "module", row.id, payload.reason.strip())
    db.commit(); db.refresh(row)
    return _module(row)


@router.post("/modules/{module_id}/publish-approval")
def approve_module_publication(module_id: int,
                               user: User = Depends(require_platform_permission("modules.approve")),
                               db: Session = Depends(get_db)):
    row = db.query(PlatformModule).filter_by(id=module_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Module not found")
    metadata = dict(row.metadata_json or {})
    request = metadata.get("publication_approval", {})
    if request.get("status") != "pending":
        raise HTTPException(409, "No pending module publication request")
    if int(request.get("requested_by", 0)) == user.id:
        raise HTTPException(409, "The requester cannot approve their own publication")
    product = db.query(PlatformProduct).filter_by(id=row.product_id).first()
    if not product or product.status != "active":
        raise HTTPException(409, "The parent product is no longer published")
    row.status = "active"
    metadata["publication_approval"] = {**request, "status": "approved",
        "approved_by": user.id, "approved_at": datetime.now(timezone.utc).isoformat()}
    row.metadata_json = metadata
    _audit(db, user, None, "platform.module_publication_approved", "module", row.id,
           f"requested_by={request.get('requested_by')};reason={request.get('reason','')}")
    db.commit(); db.refresh(row)
    return _module(row)


@router.post("/modules/{module_id}/publish-rejection")
def reject_module_publication(module_id: int, payload: PublicationDecisionIn,
                              user: User = Depends(require_platform_permission("modules.approve")),
                              db: Session = Depends(get_db)):
    row = db.query(PlatformModule).filter_by(id=module_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Module not found")
    metadata = dict(row.metadata_json or {})
    request = metadata.get("publication_approval", {})
    if request.get("status") != "pending":
        raise HTTPException(409, "No pending module publication request")
    if int(request.get("requested_by", 0)) == user.id:
        raise HTTPException(409, "The requester cannot reject their own publication")
    metadata["publication_approval"] = {**request, "status": "rejected",
        "rejected_by": user.id, "rejected_at": datetime.now(timezone.utc).isoformat(),
        "rejection_reason": payload.reason.strip()}
    row.metadata_json = metadata
    _audit(db, user, None, "platform.module_publication_rejected", "module", row.id,
           f"requested_by={request.get('requested_by')};reason={payload.reason.strip()}")
    db.commit(); db.refresh(row)
    return _module(row)


@router.post("/modules/{module_id}/unpublish")
def unpublish_module(module_id: int,
                     payload: PublicationDecisionIn | None = None,
                     user: User = Depends(require_platform_permission("modules.publish")),
                     db: Session = Depends(get_db)):
    row = db.query(PlatformModule).filter_by(id=module_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Module not found")
    metadata = dict(row.metadata_json or {})
    metadata["publication_approval"] = {"status": "not_requested"}
    row.metadata_json = metadata
    row.status = "draft"
    reason = payload.reason.strip() if payload else "Unpublished through the platform catalogue"
    _audit(db, user, None, "platform.module_unpublished", "module", row.id, reason)
    db.commit(); db.refresh(row)
    return _module(row)


@router.get("/catalog-publication-approvals")
def list_catalog_publication_approvals(
    user: User = Depends(require_any_platform_permission("products.approve", "modules.approve")),
    db: Session = Depends(get_db),
):
    grants = platform_permissions_for_user(user, db)
    can_approve_products = "*" in grants or "products.approve" in grants
    can_approve_modules = "*" in grants or "modules.approve" in grants
    pending = []
    if can_approve_products:
        products = db.query(PlatformProduct).order_by(PlatformProduct.updated_at.desc()).all()
        for row in products:
            request = (row.metadata_json or {}).get("publication_approval", {})
            if request.get("status") == "pending":
                pending.append({"kind":"product","id":row.id,"key":row.product_key,"name":row.name,
                    "status":row.status,"requested_by":request.get("requested_by"),
                    "requested_at":request.get("requested_at"),"reason":request.get("reason")})
    if can_approve_modules:
        modules = db.query(PlatformModule).order_by(PlatformModule.updated_at.desc()).all()
        for row in modules:
            request = (row.metadata_json or {}).get("publication_approval", {})
            if request.get("status") == "pending":
                pending.append({"kind":"module","id":row.id,"key":row.module_key,"name":row.name,
                    "status":row.status,"requested_by":request.get("requested_by"),
                    "requested_at":request.get("requested_at"),"reason":request.get("reason")})
    requester_ids = {int(item["requested_by"]) for item in pending if item.get("requested_by")}
    requesters = {row.id: row for row in db.query(User).filter(User.id.in_(requester_ids)).all()} if requester_ids else {}
    for item in pending:
        requester = requesters.get(item.get("requested_by"))
        item["requested_by_name"] = requester.full_name if requester else "Unknown user"
        item["requested_by_email"] = requester.email if requester else ""
    return pending

def _safe_config_value(value: dict):
    forbidden = ("password", "secret", "token", "private_key", "api_key", "credential")
    def walk(item):
        if isinstance(item, dict):
            for key, nested in item.items():
                if any(term in str(key).lower() for term in forbidden):
                    raise HTTPException(422, "Secrets and credentials must be stored in the secrets manager, not global configuration")
                walk(nested)
        elif isinstance(item, list):
            for nested in item:
                walk(nested)
    walk(value)


@router.get("/global-config")
def list_global_config(user: User = Depends(require_platform_permission("global_config.read")), db: Session = Depends(get_db)):
    rows = db.query(PlatformGlobalConfig).filter(PlatformGlobalConfig.is_current.is_(True), PlatformGlobalConfig.config_key != "onecore_document_signing_key").order_by(PlatformGlobalConfig.config_key).all()
    return [{"config_key": row.config_key, "version": row.version, "value": row.value,
             "reason": row.reason, "created_at": row.created_at.isoformat()} for row in rows]


@router.get("/global-config/{config_key}/history")
def global_config_history(config_key: str, user: User = Depends(require_platform_permission("global_config.read")), db: Session = Depends(get_db)):
    if config_key == "onecore_document_signing_key":
        raise HTTPException(404, "Configuration history not found")
    rows = db.query(PlatformGlobalConfig).filter_by(config_key=config_key).order_by(PlatformGlobalConfig.version.desc()).all()
    return [{"id": row.id, "config_key": row.config_key, "version": row.version, "value": row.value,
             "reason": row.reason, "is_current": row.is_current, "created_at": row.created_at.isoformat()} for row in rows]


@router.put("/global-config/{config_key}")
def set_global_config(config_key: str, payload: GlobalConfigIn, user: User = Depends(require_platform_permission("global_config.manage")), db: Session = Depends(get_db)):
    if not config_key or len(config_key) > 120 or not all(ch.isalnum() or ch in "._-" for ch in config_key):
        raise HTTPException(422, "Invalid configuration key")
    if config_key == "onecore_document_signing_key":
        raise HTTPException(403, "The CEO signing key is managed only by the signature activation workflow")
    _safe_config_value(payload.value)
    latest = db.query(func.max(PlatformGlobalConfig.version)).filter_by(config_key=config_key).scalar() or 0
    db.query(PlatformGlobalConfig).filter_by(config_key=config_key, is_current=True).update({"is_current": False})
    row = PlatformGlobalConfig(config_key=config_key, version=latest + 1, value=payload.value,
                               reason=payload.reason.strip(), is_current=True, created_by_user_id=user.id)
    db.add(row)
    _audit(db, user, None, "platform.global_config_version_created", "global_config", config_key,
           f"version={latest + 1};reason={payload.reason.strip()}")
    db.commit(); db.refresh(row)
    return {"config_key": row.config_key, "version": row.version, "value": row.value, "is_current": row.is_current}


@router.post("/global-config/{config_key}/rollback/{version}")
def rollback_global_config(config_key: str, version: int, payload: GlobalConfigIn,
                           user: User = Depends(require_platform_permission("global_config.manage")), db: Session = Depends(get_db)):
    if config_key == "onecore_document_signing_key":
        raise HTTPException(403, "The CEO signing key cannot be rolled back through global configuration")
    source = db.query(PlatformGlobalConfig).filter_by(config_key=config_key, version=version).first()
    if not source:
        raise HTTPException(404, "Configuration version not found")
    _safe_config_value(source.value)
    latest = db.query(func.max(PlatformGlobalConfig.version)).filter_by(config_key=config_key).scalar() or 0
    db.query(PlatformGlobalConfig).filter_by(config_key=config_key, is_current=True).update({"is_current": False})
    row = PlatformGlobalConfig(config_key=config_key, version=latest + 1, value=source.value,
                               reason=f"Rollback to v{version}: {payload.reason.strip()}",
                               is_current=True, created_by_user_id=user.id)
    db.add(row)
    _audit(db, user, None, "platform.global_config_rolled_back", "global_config", config_key,
           f"source_version={version};new_version={latest + 1};reason={payload.reason.strip()}")
    db.commit(); db.refresh(row)
    return {"config_key": row.config_key, "version": row.version, "value": row.value, "source_version": version}


@router.get("/organizations/{organization_id}/entitlements")
def list_tenant_entitlements(organization_id: int, user: User = Depends(require_platform_permission("tenant_entitlements.read")), db: Session = Depends(get_db)):
    org = db.query(Organization).filter_by(id=organization_id).first()
    if not org:
        raise HTTPException(404, "Organization not found")
    overrides = db.query(TenantEntitlement).filter_by(organization_id=organization_id).order_by(TenantEntitlement.entitlement_key).all()
    subscription = db.query(OrganizationSubscription).filter(
        OrganizationSubscription.organization_id == organization_id,
        OrganizationSubscription.status.in_(("active", "trialing")),
    ).order_by(OrganizationSubscription.created_at.desc()).first()
    plan = db.get(SubscriptionPlan, subscription.plan_id) if subscription else None
    raw_plan_values = plan.entitlements if plan and plan.is_active else {}
    plan_values = {key: value for key, value in raw_plan_values.items() if key not in {"modules", "module_keys"}}
    module_values = raw_plan_values.get("modules", raw_plan_values.get("module_keys", []))
    if module_values == "*":
        from app.core.authorization import ALL_TENANT_MODULES
        plan_values.update({key: True for key in ALL_TENANT_MODULES})
    elif isinstance(module_values, list):
        plan_values.update({key: True for key in module_values if isinstance(key, str)})
    elif isinstance(module_values, dict):
        plan_values.update({str(key): value for key, value in module_values.items()})
    product_values = raw_plan_values.get("products", raw_plan_values.get("product_keys", []))
    if product_values == "*":
        for product_row in db.query(PlatformProduct).all():
            plan_values[product_row.product_key] = True
            for module_row in db.query(PlatformModule).filter_by(product_id=product_row.id).all():
                plan_values[module_row.module_key] = True
    elif isinstance(product_values, list):
        for product_key in product_values:
            product_row = db.query(PlatformProduct).filter_by(product_key=product_key).first()
            if product_row:
                plan_values[product_row.product_key] = True
                for module_row in db.query(PlatformModule).filter_by(product_id=product_row.id).all():
                    plan_values[module_row.module_key] = True
    elif isinstance(product_values, dict):
        for product_key, enabled in product_values.items():
            if enabled is True or (isinstance(enabled, dict) and bool(enabled.get("enabled", True))):
                product_row = db.query(PlatformProduct).filter_by(product_key=product_key).first()
                if product_row:
                    plan_values[product_row.product_key] = True
                    for module_row in db.query(PlatformModule).filter_by(product_id=product_row.id).all():
                        plan_values[module_row.module_key] = True
    keys = set(plan_values) | {row.entitlement_key for row in overrides}
    result = []
    for key in sorted(keys):
        override = next((row for row in overrides if row.entitlement_key == key), None)
        state = tenant_entitlement_state(db, organization_id, key)
        catalog_module = db.query(PlatformModule).filter_by(module_key=key).first()
        if catalog_module is not None:
            # Match the exact runtime decision used by business API authorization,
            # including parent-product contract grants and product/module kill switches.
            from app.core.tenancy import _has_active_module_entitlement
            state["enabled"] = _has_active_module_entitlement(db, organization_id, key)
            module_override = next((item for item in overrides if item.entitlement_key == key), None)
            product = db.get(PlatformProduct, catalog_module.product_id)
            product_override = next((item for item in overrides if product and item.entitlement_key == product.product_key), None)
            if module_override:
                state["source"] = module_override.source
            elif product_override:
                state["source"] = f"product:{product_override.source}"
        result.append({"entitlement_key": key, "enabled": state["enabled"],
                       "limit_value": override.limit_value if override else state.get("limit"),
                       "source": state["source"],
                       "override": _entitlement(override) if override else None})
    return {"organization_id": organization_id, "subscription_id": subscription.id if subscription else None,
            "plan_id": plan.id if plan else None, "entitlements": result}


@router.put("/organizations/{organization_id}/entitlements")
def set_tenant_entitlement(organization_id: int, payload: TenantEntitlementIn,
                           user: User = Depends(require_platform_permission("tenant_entitlements.manage")), db: Session = Depends(get_db)):
    org = db.query(Organization).filter_by(id=organization_id).with_for_update().first()
    if not org:
        raise HTTPException(404, "Organization not found")
    module_exists = db.query(PlatformModule).filter_by(module_key=payload.entitlement_key).first()
    product_exists = db.query(PlatformProduct).filter_by(product_key=payload.entitlement_key).first()
    if not module_exists and not product_exists:
        raise HTTPException(422, "Entitlement key must reference an existing OneCore product or module")
    if payload.enabled and module_exists:
        parent_product = db.get(PlatformProduct, module_exists.product_id)
        if module_exists.status not in {"active", "beta", "deprecated"}:
            raise HTTPException(409, "Publish this module before assigning it to an organisation")
        if not parent_product or parent_product.status not in {"active", "beta", "deprecated"}:
            raise HTTPException(409, "Publish the parent product before assigning this module")
    if payload.enabled and product_exists and product_exists.status not in {"active", "beta", "deprecated"}:
        raise HTTPException(409, "Publish this product before assigning it to an organisation")
    row = db.query(TenantEntitlement).filter_by(organization_id=organization_id, entitlement_key=payload.entitlement_key).with_for_update().first()
    previous = {"enabled": row.enabled, "limit": row.limit_value} if row else None
    values = payload.model_dump()
    if row:
        for key, value in values.items():
            setattr(row, key, value)
        row.created_by_user_id = user.id
    else:
        row = TenantEntitlement(organization_id=organization_id, created_by_user_id=user.id, **values)
        db.add(row)
    _audit(db, user, organization_id, "platform.tenant_entitlement_changed", "tenant_entitlement", payload.entitlement_key,
           f"previous={previous};enabled={payload.enabled};limit={payload.limit_value};source={payload.source};reason={payload.reason.strip()}")
    db.commit(); db.refresh(row)
    return _entitlement(row)


def tenant_entitlement_state(db: Session, organization_id: int, entitlement_key: str) -> dict:
    """Resolve the effective entitlement for backend authorization; manual/contract overrides beat plan values."""
    org = db.query(Organization).filter_by(id=organization_id, is_active=True).first()
    if not org:
        return {"enabled": False, "limit": None, "source": "inactive_or_missing_tenant"}
    now = datetime.now(timezone.utc)
    override = db.query(TenantEntitlement).filter_by(organization_id=organization_id, entitlement_key=entitlement_key).first()
    if override:
        starts = override.starts_at.replace(tzinfo=timezone.utc) if override.starts_at and override.starts_at.tzinfo is None else override.starts_at
        ends = override.expires_at.replace(tzinfo=timezone.utc) if override.expires_at and override.expires_at.tzinfo is None else override.expires_at
        if starts and starts.tzinfo is None:
            starts = starts.replace(tzinfo=timezone.utc)
        if ends and ends.tzinfo is None:
            ends = ends.replace(tzinfo=timezone.utc)
        if (starts and starts > now) or (ends and ends <= now):
            return {"enabled": False, "limit": override.limit_value, "source": "expired_override"}
        return {"enabled": bool(override.enabled), "limit": override.limit_value, "source": override.source}
    subscription = db.query(OrganizationSubscription).filter(
        OrganizationSubscription.organization_id == organization_id,
        OrganizationSubscription.status.in_(("active", "trialing")),
    ).order_by(OrganizationSubscription.created_at.desc()).first()
    if not subscription:
        return {"enabled": False, "limit": None, "source": "no_active_subscription"}
    starts = subscription.starts_at
    ends = subscription.ends_at
    if starts and starts.tzinfo is None:
        starts = starts.replace(tzinfo=timezone.utc)
    if ends and ends.tzinfo is None:
        ends = ends.replace(tzinfo=timezone.utc)
    if (starts and starts > now) or (ends and ends <= now):
        return {"enabled": False, "limit": None, "source": "subscription_outside_term"}
    plan = db.get(SubscriptionPlan, subscription.plan_id)
    if not plan or not plan.is_active:
        return {"enabled": False, "limit": None, "source": "inactive_plan"}
    entitlements = plan.entitlements or {}
    raw = entitlements.get(entitlement_key, False)
    module_values = entitlements.get("modules", entitlements.get("module_keys", []))
    if isinstance(module_values, list) and entitlement_key in module_values:
        raw = True
    if isinstance(module_values, dict):
        raw = module_values.get(entitlement_key, raw)
    if module_values == "*":
        from app.core.authorization import ALL_TENANT_MODULES
        raw = entitlement_key in ALL_TENANT_MODULES
    product_values = entitlements.get("products", entitlements.get("product_keys", []))
    catalog_module = db.query(PlatformModule).filter_by(module_key=entitlement_key).first()
    parent_product = db.get(PlatformProduct, catalog_module.product_id) if catalog_module else None
    if parent_product:
        if product_values == "*" or (isinstance(product_values, list) and parent_product.product_key in product_values):
            raw = True
        elif isinstance(product_values, dict):
            product_value = product_values.get(parent_product.product_key, False)
            if product_value is True or (isinstance(product_value, dict) and bool(product_value.get("enabled", True))):
                raw = True
    if isinstance(raw, bool):
        return {"enabled": raw, "limit": None, "source": "plan"}
    if isinstance(raw, dict):
        return {"enabled": bool(raw.get("enabled", True)), "limit": raw.get("limit"), "source": "plan"}
    return {"enabled": False, "limit": None, "source": "plan_invalid_value"}


def require_tenant_entitlement(entitlement_key: str):
    """Reusable FastAPI dependency factory; caller supplies the verified tenant ID."""
    from fastapi import Request
    def dependency(request: Request, db: Session = Depends(get_db)):
        raw_org_id = request.path_params.get("organization_id") or request.path_params.get("org_id")
        try:
            organization_id = int(raw_org_id)
        except (TypeError, ValueError):
            raise HTTPException(400, "Route must provide a verified organization_id or org_id path parameter")
        state = tenant_entitlement_state(db, organization_id, entitlement_key)
        if not state["enabled"]:
            raise HTTPException(403, detail={"code": "ENTITLEMENT_REQUIRED", "entitlement": entitlement_key, "source": state["source"]})
        return state
    return dependency


class OrganizationLegalComplianceIn(BaseModel):
    legal_name: str = Field(min_length=2, max_length=200)
    trading_name: str = Field(default="", max_length=200)
    business_type: str = Field(min_length=2, max_length=100)
    registration_number: str = Field(min_length=2, max_length=100)
    tax_pin: str = Field(default="", max_length=100)
    vat_number: str = Field(default="", max_length=100)
    registered_address: str = Field(min_length=5, max_length=500)
    incorporation_date: str | None = Field(default=None, max_length=10)
    compliance_notes: str = Field(default="", max_length=1000)
    evidence_file_ids: list[int] = Field(default_factory=list, max_length=20)
    reason: str = Field(min_length=3, max_length=500)

    @field_validator("legal_name", "trading_name", "business_type", "registration_number",
                     "tax_pin", "vat_number", "registered_address", "compliance_notes", "reason", mode="before")
    @classmethod
    def trim_legal_fields(cls, value):
        return value.strip() if isinstance(value, str) else value


@router.get("/organizations/{organization_id}/legal-compliance")
def get_organization_legal_compliance(
    organization_id: int,
    user: User = Depends(require_platform_permission("organizations.read")),
    db: Session = Depends(get_db),
):
    org = db.get(Organization, organization_id)
    if not org:
        raise HTTPException(404, "Organization not found")
    record = db.query(Record).filter_by(
        organization_id=organization_id, module_key="customer-admin",
        record_type="legal_compliance", branch_id=None,
    ).first()
    data = dict(record.data or {}) if record else {}
    return {
        "organization_id": organization_id,
        "profile": {key: value for key, value in data.items() if key not in {"verified_by_user_id"}},
        "verification_status": data.get("verification_status", "not_submitted"),
        "verified_at": data.get("verified_at"),
        "verified_by_user_id": data.get("verified_by_user_id"),
        "updated_at": record.updated_at.isoformat() if record else None,
    }


@router.put("/organizations/{organization_id}/legal-compliance")
def update_organization_legal_compliance(
    organization_id: int,
    payload: OrganizationLegalComplianceIn,
    user: User = Depends(require_platform_permission("organizations.manage")),
    db: Session = Depends(get_db),
):
    org = db.get(Organization, organization_id)
    if not org:
        raise HTTPException(404, "Organization not found")
    from datetime import date
    if payload.incorporation_date:
        try:
            date.fromisoformat(payload.incorporation_date)
        except ValueError as exc:
            raise HTTPException(422, "incorporation_date must use YYYY-MM-DD") from exc
    evidence_ids = sorted(set(payload.evidence_file_ids))
    if len(evidence_ids) != len(payload.evidence_file_ids) or any(value <= 0 for value in evidence_ids):
        raise HTTPException(422, "Evidence file IDs must be unique positive integers")
    # Evidence references must resolve to this tenant's managed files. Never accept arbitrary URLs.
    if evidence_ids:
        from app.core.platform_commerce_models import ManagedFile
        found = {row.id for row in db.query(ManagedFile).filter(
            ManagedFile.organization_id == organization_id,
            ManagedFile.id.in_(evidence_ids), ManagedFile.deleted_at.is_(None),
        ).all()}
        if found != set(evidence_ids):
            raise HTTPException(422, "One or more evidence files do not belong to this organization")
    record = db.query(Record).filter_by(
        organization_id=organization_id, module_key="customer-admin",
        record_type="legal_compliance", branch_id=None,
    ).with_for_update().first()
    previous = dict(record.data or {}) if record else {}
    data = payload.model_dump(exclude={"reason"})
    data.update({
        "verification_status": "pending_review",
        "verified_at": None,
        "verified_by_user_id": None,
        "updated_by_user_id": user.id,
    })
    if record is None:
        record = Record(organization_id=organization_id, module_key="customer-admin",
                        record_type="legal_compliance",
                        branch_id=None, created_by=user.id, data=data)
        db.add(record)
    else:
        record.data = data
    _audit(db, user, organization_id, "platform.organization_legal_compliance_submitted",
           "organization_legal_compliance", organization_id,
           f"previous_status={previous.get('verification_status', 'not_submitted')};reason={payload.reason}")
    db.commit()
    return {"organization_id": organization_id, "verification_status": "pending_review",
            "updated": True}


class OrganizationLegalComplianceReviewIn(BaseModel):
    decision: Literal["verified", "rejected", "requires_changes"]
    note: str = Field(min_length=3, max_length=500)


@router.post("/organizations/{organization_id}/legal-compliance/review")
def review_organization_legal_compliance(
    organization_id: int,
    payload: OrganizationLegalComplianceReviewIn,
    user: User = Depends(require_platform_permission("organizations.manage")),
    db: Session = Depends(get_db),
):
    record = db.query(Record).filter_by(
        organization_id=organization_id, module_key="customer-admin",
        record_type="legal_compliance", branch_id=None,
    ).with_for_update().first()
    if record is None:
        raise HTTPException(404, "Legal/compliance submission not found")
    data = dict(record.data or {})
    if data.get("verification_status") != "pending_review":
        raise HTTPException(409, "Only pending legal/compliance submissions can be reviewed")
    data.update({
        "verification_status": payload.decision,
        "verified_at": datetime.now(timezone.utc).isoformat() if payload.decision == "verified" else None,
        "verified_by_user_id": user.id,
        "verification_note": payload.note.strip(),
    })
    record.data = data
    _audit(db, user, organization_id, f"platform.organization_legal_compliance_{payload.decision}",
           "organization_legal_compliance", organization_id, payload.note.strip())
    db.commit()
    return {"organization_id": organization_id, "verification_status": payload.decision,
            "verified_by_user_id": user.id, "updated": True}


@router.get("/organizations/page")
def page_platform_organizations(
    q: str = Query(default="", max_length=120),
    active: bool | None = None,
    industry: str | None = Query(default=None, max_length=100),
    created_from: datetime | None = None,
    created_to: datetime | None = None,
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=1000000),
    user: User = Depends(require_platform_permission("organizations.read")),
    db: Session = Depends(get_db),
):
    query = db.query(Organization)
    if q.strip():
        term = f"%{q.strip()}%"
        query = query.filter(or_(Organization.name.ilike(term), Organization.slug.ilike(term)))
    if active is not None:
        query = query.filter(Organization.is_active.is_(active))
    if industry and industry.strip():
        query = query.filter(Organization.industry == industry.strip())
    if created_from:
        query = query.filter(Organization.created_at >= created_from)
    if created_to:
        query = query.filter(Organization.created_at <= created_to)
    total = query.count()
    rows = query.order_by(Organization.created_at.desc(), Organization.id.desc()).offset(offset).limit(limit).all()
    member_counts = dict(db.query(Membership.organization_id, func.count(Membership.id)).filter(
        Membership.is_active.is_(True), Membership.organization_id.in_([item.id for item in rows])
    ).group_by(Membership.organization_id).all()) if rows else {}
    return {"items": [_org(item, member_counts.get(item.id, 0)) for item in rows],
            "total": total, "limit": limit, "offset": offset,
            "has_more": offset + len(rows) < total}

# Root-only staff invitations. Privileged roles are applied only after proof of mailbox
# ownership via a single-use, expiring invitation token.
class PlatformStaffInviteIn(BaseModel):
    email: EmailStr
    platform_role: Literal[
        "platform_admin", "ceo", "security_admin", "cms_admin", "support_admin",
        "developer_api_admin", "maintenance_admin", "incident_commander",
        "release_manager", "analytics_admin", "recruitment_admin", "product_developer",
        "client_delivery_manager",
    ]
    reason: str = Field(min_length=5, max_length=500)


class PlatformStaffAcceptIn(BaseModel):
    token: str = Field(min_length=30, max_length=200)
    full_name: str = Field(min_length=2, max_length=180)
    password: str = Field(min_length=12, max_length=128)


class PlatformStaffAcceptExistingIn(BaseModel):
    token: str = Field(min_length=30, max_length=200)


def _platform_invitation_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _platform_invitation_state(row: PlatformStaffInvitation) -> dict:
    return {
        "id": row.id, "email": row.email, "user_id": row.user_id,
        "platform_role": row.platform_role, "status": row.status,
        "expires_at": row.expires_at.isoformat(),
        "accepted_at": row.accepted_at.isoformat() if row.accepted_at else None,
        "created_at": row.created_at.isoformat(),
    }


@router.get("/staff-invitations")
def list_platform_staff_invitations(
    status: Literal["pending", "accepted", "revoked", "expired"] | None = "pending",
    user: User = Depends(require_root_superadmin),
    db: Session = Depends(get_db),
):
    query = db.query(PlatformStaffInvitation)
    if status:
        query = query.filter(PlatformStaffInvitation.status == status)
    rows = query.order_by(PlatformStaffInvitation.created_at.desc()).limit(200).all()
    now = datetime.now(timezone.utc)
    result = []
    for row in rows:
        expiry = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=timezone.utc)
        if row.status == "pending" and expiry <= now:
            row.status = "expired"
        result.append(_platform_invitation_state(row))
    db.commit()
    return result


@router.post("/staff-invitations", status_code=201)
def create_platform_staff_invitation(
    payload: PlatformStaffInviteIn,
    user: User = Depends(require_root_superadmin),
    db: Session = Depends(get_db),
):
    email = str(payload.email).strip().lower()
    role = next((item for item in PLATFORM_ROLE_CATALOG if item["code"] == payload.platform_role), None)
    if not role or not role["assignable"] or payload.platform_role == "root_superadmin":
        raise HTTPException(422, "Select an assignable platform role; Root Superadmin cannot be invited.")
    existing = db.query(User).filter(func.lower(User.email) == email).with_for_update().first()
    if existing and existing.platform_role == "root_superadmin":
        raise HTTPException(409, "Root Superadmin identities cannot be modified through invitations.")
    if existing and not existing.is_active:
        latest_invitation = db.query(PlatformStaffInvitation).filter_by(user_id=existing.id).order_by(
            PlatformStaffInvitation.created_at.desc(), PlatformStaffInvitation.id.desc()
        ).first()
        if not latest_invitation or latest_invitation.status == "accepted":
            raise HTTPException(409, "This email belongs to an inactive account. Restore it through account governance before inviting again.")
    if existing and existing.platform_role not in ("customer", "none", ""):
        # Existing platform staff must use the audited role-change workflow instead.
        raise HTTPException(409, "This email already belongs to a platform staff account. Use role management.")
    now = datetime.now(timezone.utc)
    pending = db.query(PlatformStaffInvitation).filter(
        func.lower(PlatformStaffInvitation.email) == email,
        PlatformStaffInvitation.status == "pending",
    ).with_for_update().all()
    for prior in pending:
        prior.status = "revoked"
        prior.revoked_at = now
    from app.core.security import hash_password
    from app.services.identity_email import queue_organization_invitation_email
    token = secrets.token_urlsafe(48)
    expires_at = now + timedelta(days=7)
    if existing is None:
        existing = User(
            email=email,
            full_name=email.split("@", 1)[0][:180],
            phone="",
            password_hash=hash_password(secrets.token_urlsafe(48)),
            is_active=False,
            platform_role="customer",
        )
        db.add(existing)
        db.flush()
    invitation = PlatformStaffInvitation(
        email=email, user_id=existing.id, platform_role=payload.platform_role,
        token_hash=_platform_invitation_digest(token), status="pending",
        expires_at=expires_at, created_by_user_id=user.id,
    )
    db.add(invitation)
    db.flush()
    try:
        queue_organization_invitation_email(
            db, user_id=existing.id, email=email, full_name=existing.full_name,
            organization_name="OneCore platform staff",
            token=token, token_hash=invitation.token_hash, expires_at=expires_at,
            accept_path="/accept-invitation#kind=platform",
        )
    except RuntimeError as exc:
        db.rollback()
        raise HTTPException(503, "Transactional email delivery is not configured. No invitation was created.") from exc
    _audit(db, user, None, "platform.staff_invitation.created", "platform_staff_invitation",
           invitation.id, f"email={email};role={payload.platform_role};reason={payload.reason.strip()}")
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "An account or active invitation already exists for this email.") from exc
    db.refresh(invitation)
    return _platform_invitation_state(invitation)


@router.post("/staff-invitations/{invitation_id}/revoke")
def revoke_platform_staff_invitation(
    invitation_id: int,
    payload: AuditEventDeleteIn,
    user: User = Depends(require_root_superadmin),
    db: Session = Depends(get_db),
):
    row = db.query(PlatformStaffInvitation).filter_by(id=invitation_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Staff invitation not found")
    if row.status != "pending":
        raise HTTPException(409, "Only pending invitations can be revoked")
    row.status = "revoked"
    row.revoked_at = datetime.now(timezone.utc)
    _audit(db, user, None, "platform.staff_invitation.revoked", "platform_staff_invitation",
           row.id, payload.reason.strip())
    db.commit()
    return _platform_invitation_state(row)


@router.post("/staff-invitations/accept")
def accept_new_platform_staff_invitation(
    payload: PlatformStaffAcceptIn,
    db: Session = Depends(get_db),
):
    """Accept an email-bound invite and activate the account only after mailbox proof."""
    digest = _platform_invitation_digest(payload.token)
    row = db.query(PlatformStaffInvitation).filter_by(token_hash=digest).with_for_update().first()
    now = datetime.now(timezone.utc)
    if not row or row.status != "pending":
        raise HTTPException(404, "Invitation is invalid, already used, or revoked.")
    expiry = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=timezone.utc)
    if expiry <= now:
        row.status = "expired"
        db.commit()
        raise HTTPException(410, "Invitation has expired. Ask a Root Superadmin to send another.")
    account = db.query(User).filter_by(id=row.user_id).with_for_update().first()
    if not account or account.is_active:
        raise HTTPException(409, "This invitation is linked to an existing account. Sign in and accept it.")
    from app.core.security import hash_password
    account.full_name = payload.full_name.strip()
    account.password_hash = hash_password(payload.password)
    account.platform_role = row.platform_role
    account.is_active = True
    account.must_change_password = False
    account.auth_version = (account.auth_version or 0) + 1
    row.status = "accepted"
    row.accepted_at = now
    db.add(AuditEvent(actor_user_id=account.id, action="platform.staff_invitation.accepted",
                      resource_type="platform_staff_invitation", resource_id=str(row.id),
                      detail=f"role={row.platform_role};mailbox_verified_by_single_use_token=true"))
    db.commit()
    return {"status": "accepted", "email": account.email, "platform_role": account.platform_role,
            "message": "Invitation accepted. Sign in and complete MFA setup to access OneCore."}


@router.post("/staff-invitations/accept-authenticated")
def accept_existing_platform_staff_invitation(
    payload: PlatformStaffAcceptExistingIn,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    digest = _platform_invitation_digest(payload.token)
    row = db.query(PlatformStaffInvitation).filter_by(token_hash=digest).with_for_update().first()
    now = datetime.now(timezone.utc)
    if not row or row.status != "pending":
        raise HTTPException(404, "Invitation is invalid, already used, or revoked.")
    expiry = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=timezone.utc)
    if expiry <= now:
        row.status = "expired"
        db.commit()
        raise HTTPException(410, "Invitation has expired. Ask a Root Superadmin to send another.")
    if row.user_id != user.id or row.email.lower() != user.email.lower():
        raise HTTPException(403, "Sign in using the exact email address that received this invitation.")
    if user.platform_role == "root_superadmin":
        raise HTTPException(409, "Root Superadmin role cannot be changed by invitation.")
    user.platform_role = row.platform_role
    user.auth_version = (user.auth_version or 0) + 1
    row.status = "accepted"
    row.accepted_at = now
    _audit(db, user, None, "platform.staff_invitation.accepted", "platform_staff_invitation",
           row.id, f"role={row.platform_role};existing_account=true")
    db.commit()
    return {"status": "accepted", "platform_role": user.platform_role,
            "message": "Invitation accepted. Sign in again and complete MFA if prompted."}


class SolutionGroupIn(BaseModel):
    category_key: str = Field(min_length=2, max_length=80, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    name: str = Field(min_length=2, max_length=160)
    description: str = Field(default="", max_length=2000)
    workflow: str = Field(default="", max_length=2000)
    status: Literal["draft", "active", "disabled", "deprecated"] = "draft"
    sort_order: int = Field(default=100, ge=0, le=100000)


class SolutionGroupUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    workflow: str | None = Field(default=None, max_length=2000)
    status: Literal["draft", "active", "disabled", "deprecated"] | None = None
    sort_order: int | None = Field(default=None, ge=0, le=100000)
    reason: str = Field(min_length=3, max_length=500)


@router.get("/solution-groups")
def list_platform_solution_groups(
    user: User = Depends(require_platform_permission("products.read")),
    db: Session = Depends(get_db),
):
    rows = db.query(PlatformSolutionCategory).order_by(
        PlatformSolutionCategory.sort_order, PlatformSolutionCategory.name
    ).all()
    return [{
        "id": row.id, "category_key": row.category_key, "name": row.name,
        "description": row.description, "workflow": row.workflow,
        "status": row.status, "is_custom": row.is_custom, "sort_order": row.sort_order,
    } for row in rows]


@router.post("/solution-groups", status_code=201)
def create_platform_solution_group(
    payload: SolutionGroupIn,
    user: User = Depends(require_root_superadmin),
    db: Session = Depends(get_db),
):
    key = payload.category_key.strip().lower()
    if db.query(PlatformSolutionCategory).filter_by(category_key=key).first():
        raise HTTPException(409, "That Solutions group key already exists.")
    row = PlatformSolutionCategory(
        category_key=key, name=payload.name.strip(), description=payload.description.strip(),
        workflow=payload.workflow.strip(), status=payload.status, is_custom=True,
        shared_engines=[], sort_order=payload.sort_order,
    )
    db.add(row)
    db.flush()
    _audit(db, user, None, "platform.solution_group.created", "solution_group", row.id,
           f"key={key};status={row.status}")
    db.commit()
    db.refresh(row)
    return {"id": row.id, "category_key": row.category_key, "name": row.name,
            "description": row.description, "workflow": row.workflow, "status": row.status,
            "is_custom": row.is_custom, "sort_order": row.sort_order}


@router.patch("/solution-groups/{group_id}")
def update_platform_solution_group(
    group_id: int,
    payload: SolutionGroupUpdateIn,
    user: User = Depends(require_root_superadmin),
    db: Session = Depends(get_db),
):
    row = db.query(PlatformSolutionCategory).filter_by(id=group_id, is_custom=True).with_for_update().first()
    if not row:
        raise HTTPException(404, "Custom Solutions group not found.")
    for field in ("name", "description", "workflow", "status", "sort_order"):
        value = getattr(payload, field)
        if value is not None:
            setattr(row, field, value.strip() if isinstance(value, str) else value)
    _audit(db, user, None, "platform.solution_group.updated", "solution_group", row.id,
           payload.reason.strip())
    db.commit()
    db.refresh(row)
    return {"id": row.id, "category_key": row.category_key, "name": row.name,
            "description": row.description, "workflow": row.workflow, "status": row.status,
            "is_custom": row.is_custom, "sort_order": row.sort_order}


@router.post("/solution-groups/{group_id}/archive")
def archive_platform_solution_group(
    group_id: int,
    payload: AuditEventDeleteIn,
    user: User = Depends(require_root_superadmin),
    db: Session = Depends(get_db),
):
    row = db.query(PlatformSolutionCategory).filter_by(id=group_id, is_custom=True).with_for_update().first()
    if not row:
        raise HTTPException(404, "Custom Solutions group not found.")
    if row.status != "deprecated":
        row.status = "deprecated"
        _audit(db, user, None, "platform.solution_group.archived", "solution_group", row.id,
               payload.reason.strip())
        db.commit()
    return {"id": row.id, "status": row.status, "archived": True}


@router.delete("/solution-groups/{group_id}")
def delete_platform_solution_group(
    group_id: int,
    payload: AuditEventDeleteIn,
    user: User = Depends(require_root_superadmin),
    db: Session = Depends(get_db),
):
    row = db.query(PlatformSolutionCategory).filter_by(id=group_id, is_custom=True).with_for_update().first()
    if not row:
        raise HTTPException(404, "Custom Solutions group not found.")
    product_rows = db.query(PlatformProduct.id).filter(PlatformProduct.category == row.category_key).all()
    product_ids = [item[0] for item in product_rows]
    dependencies = {
        "products": len(product_ids),
        "modules": db.query(PlatformModule).filter(PlatformModule.product_id.in_(product_ids)).count() if product_ids else 0,
        "capabilities": db.query(PlatformSolutionCapability).filter_by(category_id=row.id).count(),
        "prices": db.query(PlatformSolutionCategoryPrice).filter_by(category_id=row.id).count(),
        "packages": db.query(PlatformPackageCategory).filter_by(category_id=row.id).count(),
    }
    if any(dependencies.values()):
        raise HTTPException(409, detail={"message": "This group has dependent records. Archive it instead of deleting it.", "dependencies": dependencies})
    _audit(db, user, None, "platform.solution_group.deleted", "solution_group", row.id,
           payload.reason.strip())
    db.delete(row)
    db.commit()
    return {"id": group_id, "deleted": True}

