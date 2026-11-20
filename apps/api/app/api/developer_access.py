"""Developer API access request and privileged approval workflow."""
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import AuditEvent, Membership, Organization, User
from app.core.platform_catalog_models import TenantEntitlement
from app.core.developer_access_models import DeveloperAccessRequest
from app.core.security import current_user, require_platform_permission
from app.core.security import set_verified_user_context, set_verified_organization_context

router = APIRouter(prefix="/api/v1", tags=["developer access"])
ALLOWED_REQUEST_SCOPES = {
    "organization:read", "inventory:read", "procurement:read", "invoices:read",
    "payments:read", "procurement:suppliers:read", "finance:accounts:read",
    "inventory:products:read", "hr:employees:read", "pos:sales:read",
}


class DeveloperAccessRequestIn(BaseModel):
    organization_id: int = Field(gt=0)
    requested_scopes: list[str] = Field(default_factory=lambda: ["organization:read"], min_length=1, max_length=10)
    requested_environment: Literal["sandbox", "production"] = "sandbox"
    business_justification: str = Field(min_length=10, max_length=2000)


class DeveloperAccessReviewIn(BaseModel):
    decision: Literal["approve", "reject", "suspend", "revoke"]
    reason: str = Field(min_length=3, max_length=500)
    expires_in_days: int = Field(default=365, ge=1, le=730)


def _out(row: DeveloperAccessRequest):
    return {
        "id": row.id, "organization_id": row.organization_id, "status": row.status,
        "requested_by_user_id": row.requested_by_user_id,
        "requested_scopes": row.requested_scopes or [],
        "requested_environment": row.requested_environment,
        "business_justification": row.business_justification,
        "review_reason": row.review_reason,
        "reviewed_by_user_id": row.reviewed_by_user_id,
        "reviewed_at": row.reviewed_at.isoformat() if row.reviewed_at else None,
        "expires_at": row.expires_at.isoformat() if row.expires_at else None,
        "created_at": row.created_at.isoformat(),
    }


def _in_window(starts_at, expires_at, now):
    starts = starts_at.replace(tzinfo=timezone.utc) if starts_at is not None and starts_at.tzinfo is None else starts_at
    expires = expires_at.replace(tzinfo=timezone.utc) if expires_at is not None and expires_at.tzinfo is None else expires_at
    return (starts is None or starts <= now) and (expires is None or expires > now)


def _active_org_membership(db: Session, user: User, organization_id: int):
    membership = db.query(Membership).filter_by(
        user_id=user.id, organization_id=organization_id, is_active=True
    ).first()
    if not membership or membership.role not in {"org_admin", "owner", "developer"}:
        raise HTTPException(404, "Developer access request not found")
    return membership


@router.post("/developer/access-requests", status_code=201)
def submit_developer_access_request(
    payload: DeveloperAccessRequestIn,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    x_organization_id: int = Header(alias="X-Organization-ID", gt=0),
):
    if x_organization_id != payload.organization_id:
        raise HTTPException(404, "Developer access request not found")
    set_verified_user_context(db, user.id)
    set_verified_organization_context(db, payload.organization_id)
    membership = _active_org_membership(db, user, payload.organization_id)
    invalid = sorted(set(payload.requested_scopes) - ALLOWED_REQUEST_SCOPES)
    if invalid:
        raise HTTPException(422, {"message": "Unsupported requested scopes", "scopes": invalid})
    org = db.query(Organization).filter_by(id=payload.organization_id, is_active=True).with_for_update().first()
    if not org:
        raise HTTPException(404, "Organization not found")
    pending = db.query(DeveloperAccessRequest).filter_by(
        organization_id=org.id, status="pending"
    ).first()
    if pending:
        raise HTTPException(409, "A developer access request is already awaiting review")
    now = datetime.now(timezone.utc)
    approved = db.query(DeveloperAccessRequest).filter_by(
        organization_id=org.id, status="approved"
    ).all()
    if any(_in_window(item.created_at, item.expires_at, now) for item in approved):
        raise HTTPException(409, "Developer API access is already approved for this organization")
    row = DeveloperAccessRequest(
        organization_id=org.id, requested_by_user_id=user.id,
        requested_scopes=sorted(set(payload.requested_scopes)),
        requested_environment=payload.requested_environment,
        business_justification=payload.business_justification.strip(),
        status="pending",
    )
    db.add(row)
    db.add(AuditEvent(
        actor_user_id=user.id, organization_id=org.id,
        action="developer.access_requested", resource_type="developer_access_request",
        detail=f"environment={payload.requested_environment};scopes={','.join(sorted(set(payload.requested_scopes)))}",
    ))
    db.commit()
    db.refresh(row)
    return _out(row)


@router.get("/developer/access-requests")
def list_my_developer_access_requests(
    organization_id: int = Query(gt=0),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    x_organization_id: int = Header(alias="X-Organization-ID", gt=0),
):
    if x_organization_id != organization_id:
        raise HTTPException(404, "Developer access request not found")
    set_verified_user_context(db, user.id)
    set_verified_organization_context(db, organization_id)
    _active_org_membership(db, user, organization_id)
    rows = db.query(DeveloperAccessRequest).filter_by(
        organization_id=organization_id
    ).order_by(DeveloperAccessRequest.created_at.desc()).limit(50).all()
    entitlement = db.query(TenantEntitlement).filter_by(
        organization_id=organization_id, entitlement_key="developer"
    ).first()
    now = datetime.now(timezone.utc)
    approved = db.query(DeveloperAccessRequest).filter_by(
        organization_id=organization_id, status="approved"
    ).all()
    approval_active = any(_in_window(row.created_at, row.expires_at, now) for row in approved)
    return {
        "requests": [_out(row) for row in rows],
        "developer_api_enabled": bool(approval_active and entitlement and entitlement.enabled and
            _in_window(entitlement.starts_at, entitlement.expires_at, now)),
    }


@router.get("/admin/platform/developer-access-requests")
def list_developer_access_requests(
    status: Literal["pending", "approved", "rejected", "suspended", "revoked"] | None = None,
    user: User = Depends(require_platform_permission("developers.read")),
    db: Session = Depends(get_db),
):
    query = db.query(DeveloperAccessRequest).join(
        Organization, Organization.id == DeveloperAccessRequest.organization_id
    )
    if status:
        query = query.filter(DeveloperAccessRequest.status == status)
    rows = query.order_by(DeveloperAccessRequest.created_at.desc()).limit(200).all()
    return [{
        **_out(row),
        "organization_name": db.get(Organization, row.organization_id).name,
        "organization_slug": db.get(Organization, row.organization_id).slug,
        "requestor_email": db.get(User, row.requested_by_user_id).email,
    } for row in rows]


@router.post("/admin/platform/developer-access-requests/{request_id}/review")
def review_developer_access_request(
    request_id: int,
    payload: DeveloperAccessReviewIn,
    user: User = Depends(require_platform_permission("developers.manage")),
    db: Session = Depends(get_db),
):
    row = db.query(DeveloperAccessRequest).filter_by(id=request_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Developer access request not found")
    if payload.decision == "approve" and row.status != "pending":
        raise HTTPException(409, "Only pending requests can be approved")
    if payload.decision == "reject" and row.status != "pending":
        raise HTTPException(409, "Only pending requests can be rejected")
    if payload.decision in {"suspend", "revoke"} and row.status != "approved":
        raise HTTPException(409, "Only approved access can be suspended or revoked")
    now = datetime.now(timezone.utc)
    entitlement = db.query(TenantEntitlement).filter_by(
        organization_id=row.organization_id, entitlement_key="developer"
    ).with_for_update().first()
    if payload.decision == "approve":
        if entitlement:
            if entitlement.source != "contract":
                entitlement.enabled = True
                entitlement.source = "manual"
                entitlement.reason = payload.reason
                entitlement.starts_at = now
                entitlement.expires_at = now + timedelta(days=payload.expires_in_days)
                entitlement.created_by_user_id = user.id
        else:
            entitlement = TenantEntitlement(
                organization_id=row.organization_id, entitlement_key="developer",
                enabled=True, source="manual", reason=payload.reason,
                starts_at=now, expires_at=now + timedelta(days=payload.expires_in_days),
                created_by_user_id=user.id,
            )
            db.add(entitlement)
        row.status = "approved"
        row.expires_at = now + timedelta(days=payload.expires_in_days)
    else:
        if payload.decision in {"suspend", "revoke"} and entitlement and entitlement.source == "manual" and entitlement.created_by_user_id == row.reviewed_by_user_id:
            entitlement.enabled = False
            entitlement.reason = payload.reason
            entitlement.source = "manual"
            entitlement.expires_at = now
        row.status = {"reject": "rejected", "suspend": "suspended", "revoke": "revoked"}[payload.decision]
    row.review_reason = payload.reason.strip()
    row.reviewed_by_user_id = user.id
    row.reviewed_at = now
    row.updated_at = now
    audit_action = {"approve": "developer.access_approved", "reject": "developer.access_rejected", "suspend": "developer.access_suspended", "revoke": "developer.access_revoked"}[payload.decision]
    db.add(AuditEvent(
        actor_user_id=user.id, organization_id=row.organization_id,
        action=audit_action,
        resource_type="developer_access_request", resource_id=str(row.id),
        detail=f"reason={payload.reason.strip()};expires_at={row.expires_at.isoformat() if row.expires_at else ''}",
    ))
    db.commit()
    db.refresh(row)
    return _out(row)
