"""Root-Superadmin controls for organisation white-label and custom domains.

These controls grant feature entitlements; they never create a second tenant,
database, identity store, or permission system.
"""
import socket
import ssl
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import AuditEvent, CustomDomain, Organization, Record, User
from app.core.platform_catalog_models import TenantEntitlement
from app.core.platform_commerce_models import OrganizationSubscription, SubscriptionPlan
from app.core.security import require_platform_roles, require_root_superadmin
from app.api.platform_admin import tenant_entitlement_state

router = APIRouter(prefix="/api/v1/admin/white-label", tags=["Superadmin white-label"])


class WhiteLabelControlsIn(BaseModel):
    branding_enabled: bool
    custom_domain_enabled: bool
    reason: str = Field(min_length=3, max_length=500)
    starts_at: datetime | None = None
    expires_at: datetime | None = None

    @model_validator(mode="after")
    def validate_window(self):
        if self.starts_at and self.starts_at.tzinfo is None:
            raise ValueError("starts_at must include a timezone offset")
        if self.expires_at and self.expires_at.tzinfo is None:
            raise ValueError("expires_at must include a timezone offset")
        if self.starts_at and self.expires_at and self.expires_at <= self.starts_at:
            raise ValueError("expires_at must be later than starts_at")
        return self


def _entitlement(db: Session, organization_id: int, key: str):
    state = tenant_entitlement_state(db, organization_id, key)
    override = db.query(TenantEntitlement).filter_by(
        organization_id=organization_id, entitlement_key=key
    ).first()
    return {
        "enabled": bool(state.get("enabled")),
        "source": state.get("source"),
        "override_enabled": bool(override.enabled) if override else None,
        "starts_at": override.starts_at.isoformat() if override and override.starts_at else None,
        "expires_at": override.expires_at.isoformat() if override and override.expires_at else None,
    }


@router.get("/organizations")
def list_white_label_organizations(
    user: User = Depends(require_root_superadmin),
    db: Session = Depends(get_db),
):
    organizations = db.query(Organization).order_by(Organization.name.asc()).limit(2000).all()
    result = []
    for org in organizations:
        subscription = db.query(OrganizationSubscription).filter(
            OrganizationSubscription.organization_id == org.id,
        ).order_by(OrganizationSubscription.created_at.desc()).first()
        plan = db.get(SubscriptionPlan, subscription.plan_id) if subscription else None
        domains = db.query(CustomDomain).filter_by(organization_id=org.id).order_by(CustomDomain.created_at.desc()).all()
        result.append({
            "organization_id": org.id,
            "organization_name": org.name,
            "slug": org.slug,
            "active": bool(org.is_active),
            "subscription_status": subscription.status if subscription else "none",
            "plan_code": plan.code if plan else None,
            "branding": _entitlement(db, org.id, "white-label-branding"),
            "custom_domain": _entitlement(db, org.id, "custom-domain"),
            "domains": [{
                "id": row.id, "hostname": row.hostname, "status": row.status,
                "tls_status": row.tls_status, "is_primary": bool(row.is_primary),
                "verified_at": row.verified_at.isoformat() if row.verified_at else None,
            } for row in domains],
        })
    return {"organizations": result, "count": len(result)}


@router.put("/organizations/{organization_id}")
def update_white_label_controls(
    organization_id: int,
    payload: WhiteLabelControlsIn,
    user: User = Depends(require_platform_roles("root_superadmin")),
    db: Session = Depends(get_db),
):
    org = db.query(Organization).filter_by(id=organization_id).with_for_update().first()
    if not org:
        raise HTTPException(404, "Organization not found")

    changes = {
        "white-label-branding": payload.branding_enabled,
        "custom-domain": payload.custom_domain_enabled,
    }
    for key, enabled in changes.items():
        row = db.query(TenantEntitlement).filter_by(
            organization_id=organization_id, entitlement_key=key
        ).with_for_update().first()
        values = {
            "enabled": enabled, "limit_value": None, "source": "manual",
            "reason": payload.reason.strip(), "starts_at": payload.starts_at,
            "expires_at": payload.expires_at, "created_by_user_id": user.id,
        }
        if row:
            for field, value in values.items():
                setattr(row, field, value)
        else:
            db.add(TenantEntitlement(organization_id=organization_id, entitlement_key=key, **values))

    # Stop a disabled custom domain from resolving to this tenant. On re-enable,
    # restore only domains that had previously reached a verified/TLS-ready state.
    domains = db.query(CustomDomain).filter_by(organization_id=organization_id).all()
    if not payload.custom_domain_enabled:
        for domain in domains:
            if domain.status in {"active", "verified"}:
                domain.status = "suspended"
    else:
        for domain in domains:
            if domain.status == "suspended":
                domain.status = "active" if domain.tls_status == "active" else "verified"

    # Preserve publication state while the branding entitlement is suspended.
    settings = db.query(Record).filter_by(
        organization_id=organization_id, module_key="website",
        record_type="site_settings", branch_id=None,
    ).first()
    if settings and isinstance(settings.data, dict):
        data = dict(settings.data)
        if not payload.branding_enabled:
            if "published_before_white_label_suspension" not in data:
                data["published_before_white_label_suspension"] = bool(data.get("published"))
            data["published"] = False
        elif "published_before_white_label_suspension" in data:
            data["published"] = bool(data.pop("published_before_white_label_suspension"))
        settings.data = data

    db.add(AuditEvent(
        actor_user_id=user.id, organization_id=organization_id,
        action="platform.white_label_controls_updated",
        resource_type="organization_white_label", resource_id=str(organization_id),
        detail=(f"branding={payload.branding_enabled};custom_domain={payload.custom_domain_enabled};"
                f"starts_at={payload.starts_at};expires_at={payload.expires_at};reason={payload.reason.strip()}"),
    ))
    db.commit()
    return {
        "organization_id": organization_id,
        "branding": _entitlement(db, organization_id, "white-label-branding"),
        "custom_domain": _entitlement(db, organization_id, "custom-domain"),
        "reason": payload.reason.strip(),
    }


@router.get("/domains")
def list_white_label_domains(
    user: User = Depends(require_platform_roles("root_superadmin")),
    db: Session = Depends(get_db),
):
    rows = db.query(CustomDomain).order_by(CustomDomain.created_at.desc()).limit(1000).all()
    return [{
        "id": row.id, "organization_id": row.organization_id,
        "organization_name": (db.get(Organization, row.organization_id).name
                              if db.get(Organization, row.organization_id) else "Unavailable"),
        "hostname": row.hostname, "status": row.status, "tls_status": row.tls_status,
        "is_primary": bool(row.is_primary),
    } for row in rows]


@router.post("/domains/{domain_id}/activate")
def activate_verified_domain(
    domain_id: int,
    user: User = Depends(require_platform_roles("root_superadmin")),
    db: Session = Depends(get_db),
):
    row = db.get(CustomDomain, domain_id)
    if not row:
        raise HTTPException(404, "Domain not found")
    if not tenant_entitlement_state(db, row.organization_id, "custom-domain").get("enabled"):
        raise HTTPException(403, "Custom domains are not enabled for this organisation")
    if row.status == "active" and row.tls_status == "active":
        return {"activated": True, "hostname": row.hostname, "status": row.status, "tls_status": row.tls_status}
    if row.status != "verified":
        raise HTTPException(409, "Domain ownership must be verified before activation")
    try:
        context = ssl.create_default_context()
        with socket.create_connection((row.hostname, 443), timeout=5) as raw:
            with context.wrap_socket(raw, server_hostname=row.hostname) as secured:
                if not secured.getpeercert():
                    raise ssl.SSLError("No peer certificate")
    except Exception:
        raise HTTPException(409, "A valid HTTPS certificate is not available yet. Attach the domain to the OneCore Vercel production project and configure its DNS first.")
    row.status = "active"
    row.tls_status = "active"
    if not db.query(CustomDomain).filter(
        CustomDomain.organization_id == row.organization_id,
        CustomDomain.is_primary.is_(True),
        CustomDomain.id != row.id,
    ).first():
        row.is_primary = True
    db.add(AuditEvent(
        actor_user_id=user.id, organization_id=row.organization_id,
        action="platform.white_label_domain_activated",
        resource_type="custom_domain", resource_id=str(row.id), detail=row.hostname,
    ))
    db.commit()
    return {"activated": True, "hostname": row.hostname, "status": row.status, "tls_status": row.tls_status}
