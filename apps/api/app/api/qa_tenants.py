"""Guarded provisioning and self-service cleanup for the isolated QA tenant."""
from collections import defaultdict, deque

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import MetaData, Table, delete, inspect, select, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.models import AuditEvent, Membership, Organization, User
from app.core.platform_catalog_models import PlatformModule, PlatformProduct, TenantEntitlement
from app.core.security import (
    current_user,
    require_root_superadmin,
    set_verified_branch_scope,
    set_verified_organization_context,
    verify_password,
)

router = APIRouter(prefix="/api/v1/admin/platform/qa-tenants", tags=["QA tenant administration"])
QA_TENANT_SLUG = "onecore-production-qa"

# These are the only current tables without organization_id that reference
# tenant-owned records. Fail closed if a future migration adds another one.
TENANT_DEPENDENTS_WITHOUT_ORG_ID = {
    "notice_dismissals": ("notice_id", "system_notices", "id"),
    "status_alert_deliveries": ("incident_record_id", "portal_workflow_records", "id"),
    "support_attachments": ("ticket_id", "support_tickets", "id"),
    "support_messages": ("ticket_id", "support_tickets", "id"),
}


class QATenantCreateIn(BaseModel):
    admin_email: EmailStr
    reason: str = Field(min_length=8, max_length=500)


class QATenantDeleteIn(BaseModel):
    password: str = Field(min_length=8, max_length=256)
    confirmation: str = Field(min_length=8, max_length=160)
    reason: str = Field(min_length=8, max_length=500)


def _active_qa_entitlement_keys(db: Session) -> list[str]:
    """Grant only products/modules that the platform catalogue currently enables."""
    products = db.query(PlatformProduct.product_key).filter(PlatformProduct.status == "active").all()
    modules = (
        db.query(PlatformModule.module_key)
        .join(PlatformProduct, PlatformProduct.id == PlatformModule.product_id)
        .filter(PlatformModule.status == "active", PlatformProduct.status == "active")
        .all()
    )
    return sorted({row[0] for row in products} | {row[0] for row in modules})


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
    """Create the fixed QA tenant; never create or modify user credentials."""
    email = str(payload.admin_email).strip().lower()
    target = (
        db.query(User)
        .filter(User.email == email, User.is_active.is_(True))
        .with_for_update()
        .first()
    )
    if target is None:
        raise HTTPException(
            status_code=409,
            detail="QA administrator account must exist and be active before provisioning. Register/sign in first; credentials are never created or reset here.",
        )
    if target.platform_role == "root_superadmin":
        raise HTTPException(status_code=409, detail="A Root Superadmin account cannot be the QA organization administrator.")

    existing = (
        db.query(Organization)
        .filter(Organization.slug == QA_TENANT_SLUG)
        .with_for_update()
        .first()
    )
    entitlement_keys = _active_qa_entitlement_keys(db)
    if not entitlement_keys:
        raise HTTPException(409, "The active product/module catalogue is empty; complete the catalogue migration before QA provisioning.")
    if existing:
        if not existing.is_test_tenant:
            raise HTTPException(status_code=409, detail="Reserved QA slug is already used by a non-QA organization.")
        raise HTTPException(status_code=409, detail="The QA tenant already exists; inspect it before taking further action.")

    try:
        org = Organization(
            name="OneCore Production QA",
            slug=QA_TENANT_SLUG,
            owner_user_id=target.id,
            industry="general",
            country="KE",
            currency="KES",
            timezone="Africa/Nairobi",
            is_active=True,
            is_test_tenant=True,
        )
        db.add(org)
        db.flush()
        db.add(Membership(
            user_id=target.id,
            organization_id=org.id,
            role="org_admin",
            branch_scope="*",
            is_active=True,
        ))
        db.add_all([
            TenantEntitlement(
                organization_id=org.id,
                entitlement_key=key,
                enabled=True,
                source="manual",
                reason="Root-approved production QA tenant; active catalogue modules only",
                created_by_user_id=actor.id,
            )
            for key in entitlement_keys
        ])
        db.add(AuditEvent(
            organization_id=None,
            actor_user_id=actor.id,
            action="platform.qa_tenant_created",
            resource_type="organization",
            resource_id=str(org.id),
            detail=f"slug={QA_TENANT_SLUG};admin={email};reason={payload.reason.strip()}",
        ))
        db.commit()
        return {
            "id": org.id,
            "name": org.name,
            "slug": org.slug,
            "is_test_tenant": True,
            "admin_email": email,
            "status": "created",
        }
    except Exception:
        db.rollback()
        raise


def _tenant_delete_order(db: Session):
    """Return tenant tables in child-before-parent FK order; fail closed on cycles."""
    bind = db.get_bind()
    inspector = inspect(bind)
    schema = "public" if bind.dialect.name == "postgresql" else None
    tables = inspector.get_table_names(schema=schema)
    tenant_tables = {
        name for name in tables
        if name != "audit_events"
        and any(column["name"] == "organization_id" for column in inspector.get_columns(name, schema=schema))
    }

    dependents = {}
    for child, (child_column, parent, parent_column) in TENANT_DEPENDENTS_WITHOUT_ORG_ID.items():
        if child not in tables or parent not in tenant_tables:
            continue
        foreign_keys = inspector.get_foreign_keys(child, schema=schema)
        if not any(
            fk.get("referred_table") == parent
            and fk.get("constrained_columns") == [child_column]
            and fk.get("referred_columns") == [parent_column]
            for fk in foreign_keys
        ):
            raise HTTPException(409, f"QA cleanup dependency changed; refusing to delete {child}.")
        dependents[child] = (child_column, parent, parent_column)

    # Any newly added table without organization_id that points at tenant data
    # must be reviewed and added to the explicit dependency allowlist above.
    for child in tables:
        if child in tenant_tables or child in {"users", "organizations", "audit_events"}:
            continue
        has_org_id = any(c["name"] == "organization_id" for c in inspector.get_columns(child, schema=schema))
        if has_org_id:
            continue
        for fk in inspector.get_foreign_keys(child, schema=schema):
            referred_table = fk.get("referred_table")
            if (
                referred_table == "organizations" or referred_table in tenant_tables
            ) and child not in dependents:
                raise HTTPException(409, f"QA cleanup has an unreviewed dependent table: {child}.")

    # Edge child -> parent means child rows must be deleted first.
    incoming = {name: 0 for name in tenant_tables}
    children = defaultdict(set)
    for child in tenant_tables:
        for fk in inspector.get_foreign_keys(child, schema=schema):
            parent = fk.get("referred_table")
            if parent in tenant_tables and parent != child:
                if parent not in children[child]:
                    children[child].add(parent)
                    incoming[parent] += 1

    queue = deque(sorted(name for name, degree in incoming.items() if degree == 0))
    ordered = []
    while queue:
        child = queue.popleft()
        ordered.append(child)
        for parent in sorted(children[child]):
            incoming[parent] -= 1
            if incoming[parent] == 0:
                queue.append(parent)
    if len(ordered) != len(tenant_tables):
        raise HTTPException(409, "QA cleanup dependency cycle detected; no data was deleted.")

    return schema, ordered, dependents


def _delete_private_objects(db: Session, organization_id: int):
    """Delete only object keys recorded against this QA tenant, including versions."""
    keys = db.execute(text("""
        SELECT object_key FROM managed_files WHERE organization_id = :org_id
        UNION
        SELECT object_key FROM managed_file_versions WHERE organization_id = :org_id
        UNION
        SELECT a.object_key FROM support_attachments a
        JOIN support_tickets t ON t.id = a.ticket_id
        WHERE t.organization_id = :org_id
    """), {"org_id": organization_id}).scalars().all()
    keys = sorted({key for key in keys if key})
    if not keys:
        return 0

    # Lazy import avoids coupling file-management routes to QA administration.
    from app.api.platform_commerce import _s3

    client = _s3()
    bucket = settings.s3_bucket
    try:
        # Preflight list permission before the tenant is disabled.
        client.list_object_versions(Bucket=bucket, Prefix=keys[0])
        for key in keys:
            key_marker = None
            version_marker = None
            while True:
                args = {"Bucket": bucket, "Prefix": key}
                if key_marker:
                    args["KeyMarker"] = key_marker
                if version_marker:
                    args["VersionIdMarker"] = version_marker
                response = client.list_object_versions(**args)
                objects = [
                    {"Key": item["Key"], "VersionId": item["VersionId"]}
                    for item in (response.get("Versions") or []) + (response.get("DeleteMarkers") or [])
                    if item.get("Key") == key
                ]
                if objects:
                    for offset in range(0, len(objects), 1000):
                        result = client.delete_objects(
                            Bucket=bucket,
                            Delete={"Objects": objects[offset:offset + 1000], "Quiet": True},
                        )
                        if result.get("Errors"):
                            raise RuntimeError(f"Object-store deletion failed for {len(result['Errors'])} version(s)")
                if not response.get("IsTruncated"):
                    break
                key_marker = response.get("NextKeyMarker")
                version_marker = response.get("NextVersionIdMarker")
                if not key_marker:
                    raise RuntimeError("Object-store version pagination did not advance")
            # Also remove the current key in non-versioned and suspended-version buckets.
            client.delete_object(Bucket=bucket, Key=key)
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail="Private QA file cleanup failed. The QA organization remains disabled; retry deletion after object storage is available.",
        ) from exc
    return len(keys)


@router.delete("/{organization_id}")
def delete_qa_tenant(
    organization_id: int,
    payload: QATenantDeleteIn,
    x_organization_id: int | None = Header(default=None, alias="X-Organization-ID"),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Permanently erase only the marked QA tenant, preserving shared identities and audit."""
    if x_organization_id != organization_id:
        raise HTTPException(404, "QA organization not found")
    if not db.info.get("onecore_mfa_verified", False):
        raise HTTPException(403, "MFA verification is required for QA organization deletion.")
    if not verify_password(payload.password, user.password_hash):
        raise HTTPException(403, "Password confirmation failed.")
    if payload.confirmation != f"DELETE {QA_TENANT_SLUG}":
        raise HTTPException(422, f"Type DELETE {QA_TENANT_SLUG} exactly to confirm.")

    org = (
        db.query(Organization)
        .filter(
            Organization.id == organization_id,
            Organization.slug == QA_TENANT_SLUG,
            Organization.is_test_tenant.is_(True),
        )
        .with_for_update()
        .first()
    )
    if org is None:
        raise HTTPException(404, "Only the designated QA organization can be deleted.")
    membership = (
        db.query(Membership)
        .filter_by(user_id=user.id, organization_id=org.id, is_active=True)
        .first()
    )
    if membership is None or membership.role != "org_admin":
        raise HTTPException(403, "Active organization administrator membership is required.")

    set_verified_organization_context(db, org.id)
    set_verified_branch_scope(db, "*")
    schema, ordered_tables, dependents = _tenant_delete_order(db)

    # Disable access first. If object storage or the database fails, the tenant
    # stays inaccessible and the same administrator can safely retry the purge.
    org.is_active = False
    db.commit()

    deleted_objects = _delete_private_objects(db, org.id)

    metadata = MetaData()
    reflected = {
        name: Table(name, metadata, schema=schema, autoload_with=db.get_bind())
        for name in set(ordered_tables) | set(dependents)
    }
    try:
        for child, (child_column, parent, parent_column) in dependents.items():
            child_table = reflected[child]
            parent_table = reflected[parent]
            parent_ids = select(parent_table.c[parent_column]).where(
                parent_table.c.organization_id == org.id
            )
            db.execute(delete(child_table).where(child_table.c[child_column].in_(parent_ids)))

        deleted_rows = {}
        for table_name in ordered_tables:
            table = reflected[table_name]
            result = db.execute(delete(table).where(table.c.organization_id == org.id))
            if result.rowcount:
                deleted_rows[table_name] = int(result.rowcount)

        # Audit rows are deliberately retained as permanent evidence of QA activity.
        # The user identity and its other memberships, MFA factors and sessions remain.
        db.delete(org)
        db.add(AuditEvent(
            # audit_events is intentionally excluded from the tenant purge;
            # retain the deleted tenant ID as permanent audit provenance.
            organization_id=organization_id,
            actor_user_id=user.id,
            action="platform.qa_tenant_purged",
            resource_type="organization",
            resource_id=str(organization_id),
            detail=f"slug={QA_TENANT_SLUG};reason={payload.reason.strip()};deleted_objects={deleted_objects};deleted_rows={deleted_rows}",
        ))
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="QA tenant is disabled but cleanup could not complete. No partial database purge was committed; retry after resolving the reported dependency.",
        )

    return {
        "status": "deleted",
        "organization_id": organization_id,
        "deleted_objects": deleted_objects,
        "deleted_rows": deleted_rows,
        "preserved": ["shared user account", "other organization memberships", "MFA factors", "sessions", "audit history", "platform configuration"],
    }
