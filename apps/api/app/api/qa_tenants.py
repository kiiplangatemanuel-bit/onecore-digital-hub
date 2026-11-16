"""Root-only provisioning and inventory for isolated QA tenants.

Destructive tenant cleanup is intentionally not exposed here until every
tenant-owned and dependent table has a verified deletion order and tests.
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import User
from app.core.security import require_root_superadmin

router = APIRouter(prefix="/api/v1/admin/platform/qa-tenants", tags=["QA tenant administration"])


class QATenantCreateIn(BaseModel):
    admin_email: EmailStr
    reason: str = Field(min_length=8, max_length=500)


@router.get("")
def list_qa_tenants(
    _actor: User = Depends(require_root_superadmin),
    db: Session = Depends(get_db),
):
    rows = db.execute(text("""
        SELECT o.id, o.name, o.slug, o.is_active, o.created_at,
               u.email AS admin_email
        FROM organizations o
        LEFT JOIN memberships m ON m.organization_id = o.id
             AND m.is_active = true AND m.role = 'org_admin'
        LEFT JOIN users u ON u.id = m.user_id
        WHERE o.is_test_tenant = true
        ORDER BY o.created_at DESC
    """)).mappings().all()
    return [dict(row) for row in rows]


@router.post("", status_code=201)
def create_qa_tenant(
    payload: QATenantCreateIn,
    actor: User = Depends(require_root_superadmin),
    db: Session = Depends(get_db),
):
    """Create the fixed production QA tenant; never create or modify user credentials."""
    email = str(payload.admin_email).strip().lower()
    target = db.query(User).filter(User.email == email, User.is_active.is_(True)).with_for_update().first()
    if target is None:
        raise HTTPException(
            status_code=409,
            detail="QA administrator account must exist and be active before provisioning. Register/sign in first; this endpoint never creates or resets credentials.",
        )
    if target.platform_role == "root_superadmin":
        raise HTTPException(status_code=409, detail="A Root Superadmin account cannot be used as the QA tenant administrator.")

    slug = "onecore-production-qa"
    existing = db.execute(
        text("SELECT id, is_test_tenant FROM organizations WHERE slug = :slug FOR UPDATE"),
        {"slug": slug},
    ).mappings().first()
    if existing:
        if not existing["is_test_tenant"]:
            raise HTTPException(status_code=409, detail="Reserved QA slug is already used by a non-QA organization.")
        raise HTTPException(status_code=409, detail="The production QA tenant already exists; inspect it before taking further action.")

    try:
        org_id = db.execute(text("""
            INSERT INTO organizations
                (name, slug, owner_user_id, industry, country, currency, timezone, is_active, is_test_tenant, created_at)
            VALUES
                ('OneCore Production QA', :slug, :owner_id, 'general', 'KE', 'KES', 'Africa/Nairobi', true, true, now())
            RETURNING id
        """), {"slug": slug, "owner_id": target.id}).scalar_one()

        db.execute(text("""
            INSERT INTO memberships (user_id, organization_id, role, branch_scope, is_active)
            VALUES (:user_id, :org_id, 'org_admin', '*', true)
        """), {"user_id": target.id, "org_id": org_id})

        # Keep the provisioning evidence outside the tenant so it survives a later QA purge.
        db.execute(text("""
            INSERT INTO audit_events
                (organization_id, actor_user_id, action, resource_type, resource_id, detail, created_at)
            VALUES
                (NULL, :actor_id, 'platform.qa_tenant_created', 'organization', :org_id, :detail, now())
        """), {
            "actor_id": actor.id,
            "org_id": str(org_id),
            "detail": f"slug={slug};admin={email};reason={payload.reason.strip()}",
        })
        db.commit()
    except Exception:
        db.rollback()
        raise

    return {
        "id": org_id,
        "name": "OneCore Production QA",
        "slug": slug,
        "is_test_tenant": True,
        "admin_email": email,
        "status": "created",
        "deletion": "disabled_pending_verified_tenant_cleanup",
    }
