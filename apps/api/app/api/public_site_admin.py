"""Superadmin-managed global public website content and publishing lifecycle.

Uses the existing PostgreSQL portal_workflow_records table so deployments keep the
current database architecture. Public reads expose only approved, published records.
"""
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import AnyHttpUrl, BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import AuditEvent, PortalWorkflowRecord, User
from app.core.security import require_platform_permission

router = APIRouter(tags=["public website governance"])
SECTIONS = {"pages", "homepage", "news", "community", "events", "careers", "docs",
            "partners", "developers", "trust", "status", "maintenance"}

class ContentIn(BaseModel):
    section: str = Field(min_length=2, max_length=32)
    title: str = Field(min_length=2, max_length=200)
    slug: str = Field(min_length=1, max_length=180, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    summary: str = Field(default="", max_length=1000)
    body: str = Field(min_length=1, max_length=100000)
    image_url: AnyHttpUrl | None = None
    audience: Literal["public", "organization", "superadmin"] = "public"
    seo_title: str = Field(default="", max_length=200)
    seo_description: str = Field(default="", max_length=320)
    expires_at: datetime | None = None

class ContentPatch(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    summary: str | None = Field(default=None, max_length=1000)
    body: str | None = Field(default=None, min_length=1, max_length=100000)
    image_url: AnyHttpUrl | None = None
    audience: Literal["public", "organization", "superadmin"] | None = None
    seo_title: str | None = Field(default=None, max_length=200)
    seo_description: str | None = Field(default=None, max_length=320)
    expires_at: datetime | None = None

def _out(row):
    payload = row.payload or {}
    return {"id": row.id, "section": payload.get("section"), "title": payload.get("title"),
            "slug": payload.get("slug"), "summary": payload.get("summary", ""),
            "body": payload.get("body", ""), "image_url": payload.get("image_url"),
            "audience": payload.get("audience", "public"), "seo_title": payload.get("seo_title", ""),
            "seo_description": payload.get("seo_description", ""), "status": row.status,
            "scheduled_at": payload.get("scheduled_at"), "expires_at": payload.get("expires_at"),
            "created_at": row.created_at.isoformat(), "updated_at": row.updated_at.isoformat(),
            "owner_user_id": row.owner_user_id, "reviewer_user_id": payload.get("reviewer_user_id")}

def _audit(db, user, row, action, reason=""):
    db.add(AuditEvent(organization_id=None, actor_user_id=user.id, action=action,
        resource_type="public_site_content", resource_id=str(row.id),
        detail=f"section={(row.payload or {}).get('section')};reason={reason[:400]}"))

@router.get("/api/v1/admin/public-site/content")
def list_content(status: str | None = Query(default=None, max_length=24),
    user: User = Depends(require_platform_permission("notices.read")), db: Session = Depends(get_db)):
    q = db.query(PortalWorkflowRecord).filter_by(portal_key="website", record_type="content", organization_id=None)
    rows = q.order_by(PortalWorkflowRecord.updated_at.desc()).limit(500).all()
    rows = [r for r in rows if (not status or r.status == status)]
    return [_out(r) for r in rows]

@router.post("/api/v1/admin/public-site/content", status_code=201)
def create_content(data: ContentIn, user: User = Depends(require_platform_permission("notices.create")),
    db: Session = Depends(get_db)):
    if data.section not in SECTIONS:
        raise HTTPException(422, "Unsupported public website section")
    duplicate = db.query(PortalWorkflowRecord).filter_by(portal_key="website", record_type="content",
        organization_id=None).all()
    if any((r.payload or {}).get("section") == data.section and (r.payload or {}).get("slug") == data.slug
           and r.status != "archived" for r in duplicate):
        raise HTTPException(409, "A content item with this section and slug already exists")
    payload = data.model_dump(mode="json")
    row = PortalWorkflowRecord(portal_key="website", record_type="content", organization_id=None,
        owner_user_id=user.id, visibility="private", status="draft", payload=payload)
    db.add(row); db.flush(); _audit(db, user, row, "public_site.content.created")
    db.commit(); db.refresh(row)
    return _out(row)

@router.patch("/api/v1/admin/public-site/content/{content_id}")
def update_content(content_id: int, data: ContentPatch,
    user: User = Depends(require_platform_permission("notices.create")), db: Session = Depends(get_db)):
    row = db.query(PortalWorkflowRecord).filter_by(id=content_id, portal_key="website",
        record_type="content", organization_id=None).with_for_update().first()
    if not row: raise HTTPException(404, "Content not found")
    if row.status in {"pending_review", "approved", "scheduled"}:
        raise HTTPException(409, "Withdraw this item to draft before editing")
    row.payload = {**(row.payload or {}), **data.model_dump(exclude_unset=True, mode="json")}
    row.status = "draft"; row.visibility = "private"; row.updated_at = datetime.now(timezone.utc)
    _audit(db, user, row, "public_site.content.updated")
    db.commit(); db.refresh(row)
    return _out(row)

@router.post("/api/v1/admin/public-site/content/{content_id}/submit")
def submit_content(content_id: int, user: User = Depends(require_platform_permission("notices.create")),
    db: Session = Depends(get_db)):
    row = db.query(PortalWorkflowRecord).filter_by(id=content_id, portal_key="website",
        record_type="content", organization_id=None).with_for_update().first()
    if not row: raise HTTPException(404, "Content not found")
    if row.status != "draft": raise HTTPException(409, "Only drafts can be submitted for review")
    row.status = "pending_review"; _audit(db, user, row, "public_site.content.submitted")
    db.commit(); return _out(row)

@router.post("/api/v1/admin/public-site/content/{content_id}/review")
def review_content(content_id: int, decision: Literal["approve", "reject"],
    reason: str = Query(min_length=3, max_length=500),
    user: User = Depends(require_platform_permission("notices.publish")), db: Session = Depends(get_db)):
    row = db.query(PortalWorkflowRecord).filter_by(id=content_id, portal_key="website",
        record_type="content", organization_id=None).with_for_update().first()
    if not row: raise HTTPException(404, "Content not found")
    if row.status != "pending_review": raise HTTPException(409, "Content is not awaiting review")
    if row.owner_user_id == user.id: raise HTTPException(403, "Authors cannot approve their own content")
    row.status = "approved" if decision == "approve" else "draft"
    row.payload = {**(row.payload or {}), "reviewer_user_id": user.id,
                   "reviewed_at": datetime.now(timezone.utc).isoformat(), "review_reason": reason}
    _audit(db, user, row, f"public_site.content.{decision}d", reason)
    db.commit(); db.refresh(row); return _out(row)

@router.post("/api/v1/admin/public-site/content/{content_id}/schedule")
def schedule_content(content_id: int, scheduled_at: datetime,
    reason: str = Query(min_length=3, max_length=500),
    user: User = Depends(require_platform_permission("notices.publish")), db: Session = Depends(get_db)):
    if scheduled_at.tzinfo is None: raise HTTPException(422, "scheduled_at must include a timezone")
    row = db.query(PortalWorkflowRecord).filter_by(id=content_id, portal_key="website",
        record_type="content", organization_id=None).with_for_update().first()
    if not row: raise HTTPException(404, "Content not found")
    if row.status != "approved": raise HTTPException(409, "Only approved content can be scheduled")
    row.payload = {**(row.payload or {}), "scheduled_at": scheduled_at.astimezone(timezone.utc).isoformat()}
    row.status = "scheduled"; _audit(db, user, row, "public_site.content.scheduled", reason)
    db.commit(); db.refresh(row); return _out(row)

@router.post("/api/v1/admin/public-site/content/{content_id}/publish")
def publish_content(content_id: int, reason: str = Query(min_length=3, max_length=500),
    user: User = Depends(require_platform_permission("notices.publish")), db: Session = Depends(get_db)):
    row = db.query(PortalWorkflowRecord).filter_by(id=content_id, portal_key="website",
        record_type="content", organization_id=None).with_for_update().first()
    if not row: raise HTTPException(404, "Content not found")
    if row.status != "approved": raise HTTPException(409, "Only approved content can be published")
    row.status = "published"; row.visibility = "public"
    row.payload = {**(row.payload or {}), "published_at": datetime.now(timezone.utc).isoformat(),
                   "published_by": user.id}
    _audit(db, user, row, "public_site.content.published", reason)
    db.commit(); db.refresh(row); return _out(row)

@router.post("/api/v1/admin/public-site/content/{content_id}/withdraw")
def withdraw_content(content_id: int, reason: str = Query(min_length=3, max_length=500),
    user: User = Depends(require_platform_permission("notices.publish")), db: Session = Depends(get_db)):
    row = db.query(PortalWorkflowRecord).filter_by(id=content_id, portal_key="website",
        record_type="content", organization_id=None).with_for_update().first()
    if not row: raise HTTPException(404, "Content not found")
    if row.status not in {"published", "scheduled", "approved", "pending_review"}:
        raise HTTPException(409, "Content cannot be withdrawn from its current state")
    row.status = "draft"; row.visibility = "private"
    row.payload = {**(row.payload or {}), "withdrawn_at": datetime.now(timezone.utc).isoformat()}
    _audit(db, user, row, "public_site.content.withdrawn", reason)
    db.commit(); db.refresh(row); return _out(row)

def publish_due_scheduled_content() -> int:
    """Promote approved scheduled website items; safe to call from multiple API replicas."""
    from app.core.database import SessionLocal
    db = SessionLocal()
    published = 0
    now = datetime.now(timezone.utc)
    try:
        rows = db.query(PortalWorkflowRecord).filter(
            PortalWorkflowRecord.portal_key == "website",
            PortalWorkflowRecord.record_type == "content",
            PortalWorkflowRecord.organization_id.is_(None),
            PortalWorkflowRecord.status == "scheduled",
        ).with_for_update(skip_locked=True).limit(100).all()
        for row in rows:
            payload = row.payload or {}
            scheduled = payload.get("scheduled_at")
            try:
                due = datetime.fromisoformat(scheduled.replace("Z", "+00:00")) if scheduled else None
                if due is not None and due.tzinfo is None:
                    due = due.replace(tzinfo=timezone.utc)
            except (ValueError, TypeError):
                continue
            if due is None or due > now:
                continue
            row.status = "published"
            row.visibility = "public" if payload.get("audience", "public") == "public" else "private"
            row.payload = {**payload, "published_at": now.isoformat(), "published_by": "scheduler"}
            db.add(AuditEvent(organization_id=None, actor_user_id=None,
                action="public_site.content.scheduled_published", resource_type="public_site_content",
                resource_id=str(row.id), detail=f"section={payload.get('section')}"))
            published += 1
        if published:
            db.commit()
        else:
            db.rollback()
        return published
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@router.get("/api/v1/public-site/{section}")
def public_content(section: str, db: Session = Depends(get_db)):
    if section not in SECTIONS:
        raise HTTPException(404, "Public section not found")
    now = datetime.now(timezone.utc)
    rows = db.query(PortalWorkflowRecord).filter_by(
        portal_key="website", record_type="content", organization_id=None,
        visibility="public", status="published",
    ).order_by(PortalWorkflowRecord.updated_at.desc()).limit(500).all()
    output = []
    for row in rows:
        payload = row.payload or {}
        if payload.get("section") != section or payload.get("audience", "public") != "public":
            continue
        expires = payload.get("expires_at")
        if expires:
            try:
                expiry = datetime.fromisoformat(expires.replace("Z", "+00:00"))
                if expiry.tzinfo is None:
                    expiry = expiry.replace(tzinfo=timezone.utc)
                if expiry <= now:
                    continue
            except (ValueError, TypeError):
                continue
        output.append({
            "id": row.id, "section": payload.get("section"), "title": payload.get("title"),
            "slug": payload.get("slug"), "summary": payload.get("summary", ""),
            "body": payload.get("body", ""), "image_url": payload.get("image_url"),
            "seo_title": payload.get("seo_title", ""),
            "seo_description": payload.get("seo_description", ""),
            "published_at": payload.get("published_at"), "updated_at": row.updated_at.isoformat(),
        })
    return output
