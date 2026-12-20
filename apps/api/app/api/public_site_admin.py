"""Superadmin-managed global public website content and publishing lifecycle.

Uses the existing PostgreSQL portal_workflow_records table so deployments keep the
current database architecture. Public reads expose only approved, published records.
"""
from datetime import datetime, timezone
import hashlib
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import AnyHttpUrl, BaseModel, EmailStr, Field, ValidationError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import AuditEvent, PortalWorkflowRecord, User
from app.core.platform_catalog_models import PlatformGlobalConfig
from app.core.config import settings
from app.api.platform_commerce import _s3, _scan
from fastapi.responses import Response
from app.core.security import require_platform_permission

router = APIRouter(tags=["public website governance"])
SECTIONS = {"pages", "homepage", "products", "solutions", "testimonials", "awards", "news", "faqs", "community", "events", "careers", "docs",
            "partners", "trust", "maintenance"}
PUBLIC_CONTACT_CONFIG_KEY = "onecore_public_contact"
PUBLIC_NAVIGATION_CONFIG_KEY = "onecore_public_navigation"
DEFAULT_PUBLIC_NAVIGATION = [
 {"label":"Home","path":"/","sort_order":10,"is_visible":True},
 {"label":"Solutions","path":"/solutions","sort_order":20,"is_visible":True},
 {"label":"Services","path":"/services","sort_order":30,"is_visible":True},
 {"label":"Products","path":"/products","sort_order":40,"is_visible":True},
 {"label":"About","path":"/about","sort_order":50,"is_visible":True},
 {"label":"Trust & Security","path":"/trust","sort_order":60,"is_visible":True},
]


class ContactOfficeIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    address: str = Field(min_length=5, max_length=500)
    city: str = Field(default="", max_length=100)
    country: str = Field(default="Kenya", min_length=2, max_length=100)


class PublicContactProfileIn(BaseModel):
    phone: str = Field(default="", max_length=40)
    alternate_phone: str = Field(default="", max_length=40)
    whatsapp: str = Field(default="", max_length=40)
    email: EmailStr | None = None
    whatsapp_url: AnyHttpUrl | None = None
    facebook_url: AnyHttpUrl | None = None
    x_url: AnyHttpUrl | None = None
    tiktok_url: AnyHttpUrl | None = None
    website_url: AnyHttpUrl | None = None
    map_url: AnyHttpUrl | None = None
    postal_address: str = Field(default="", max_length=500)
    copyright_text: str = Field(default="All rights reserved.", max_length=240)
    copyright_year_mode: Literal["automatic", "fixed"] = "automatic"
    copyright_year: int | None = Field(default=None, ge=2000, le=2100)
    offices: list[ContactOfficeIn] = Field(default_factory=list, max_length=10)
    reason: str = Field(default="Updated OneCore public contact profile", min_length=5, max_length=500)


def _public_contact_profile(db: Session) -> dict:
    row = db.query(PlatformGlobalConfig).filter_by(
        config_key=PUBLIC_CONTACT_CONFIG_KEY, is_current=True
    ).first()
    if not row:
        return {"phone": "", "alternate_phone": "", "whatsapp": "", "email": None, "whatsapp_url": None, "facebook_url": None, "x_url": None, "tiktok_url": None, "website_url": None, "map_url": None, "postal_address": "", "copyright_text": "All rights reserved.", "copyright_year_mode": "automatic", "copyright_year": None, "offices": []}
    try:
        return PublicContactProfileIn.model_validate(row.value or {}).model_dump(
            mode="json", exclude={"reason"}
        )
    except ValidationError as exc:
        raise HTTPException(500, "OneCore public contact profile is invalid; correct it in administration") from exc

class NavigationItemIn(BaseModel):
    label: str = Field(min_length=1, max_length=60)
    path: str = Field(min_length=1, max_length=240)
    sort_order: int = Field(default=100, ge=0, le=10000)
    is_visible: bool = True


class PublicNavigationIn(BaseModel):
    items: list[NavigationItemIn] = Field(default_factory=list, max_length=30)
    reason: str = Field(default="Updated public website navigation", min_length=5, max_length=500)


def _validate_public_navigation(items):
    clean, paths = [], set()
    for item in items:
        value = item.model_dump() if isinstance(item, NavigationItemIn) else dict(item)
        path = value["path"].strip()
        if not path.startswith("/") or path.startswith("//") or "\\" in path:
            raise HTTPException(422, "Navigation destinations must be safe local public paths")
        if path.startswith(("/admin", "/superadmin", "/app", "/account", "/staff", "/client", "/ceo")):
            raise HTTPException(422, "Private workspace routes cannot be added to public navigation")
        if path in paths:
            raise HTTPException(409, "Navigation destinations must be unique")
        paths.add(path)
        value["path"] = path
        value["label"] = value["label"].strip()
        if not value["label"]:
            raise HTTPException(422, "Navigation labels cannot be blank")
        clean.append(value)
    return sorted(clean, key=lambda item: (item["sort_order"], item["label"].lower()))


def _public_navigation_value(db: Session, include_hidden=False):
    row = db.query(PlatformGlobalConfig).filter_by(
        config_key=PUBLIC_NAVIGATION_CONFIG_KEY, is_current=True
    ).first()
    items = (row.value or {}).get("items", DEFAULT_PUBLIC_NAVIGATION) if row else DEFAULT_PUBLIC_NAVIGATION
    clean = _validate_public_navigation([NavigationItemIn(**item) for item in items])
    return {
        "items": [item for item in clean if include_hidden or item["is_visible"]],
        "version": row.version if row else 0,
        "updated_at": row.created_at.isoformat() if row else None,
    }


@router.get("/api/v1/public-site/navigation")
def public_site_navigation(db: Session = Depends(get_db), response: Response = None):
    if response is not None:
        response.headers["Cache-Control"] = "no-store, max-age=0"
        response.headers["Pragma"] = "no-cache"
    return _public_navigation_value(db)


@router.get("/api/v1/admin/public-site/navigation")
def admin_public_site_navigation(
    user: User = Depends(require_platform_permission("notices.read")),
    db: Session = Depends(get_db),
):
    return _public_navigation_value(db, include_hidden=True)


@router.put("/api/v1/admin/public-site/navigation")
def save_public_site_navigation(
    payload: PublicNavigationIn,
    user: User = Depends(require_platform_permission("notices.create")),
    db: Session = Depends(get_db),
):
    items = _validate_public_navigation(payload.items)
    latest = db.query(PlatformGlobalConfig).filter_by(
        config_key=PUBLIC_NAVIGATION_CONFIG_KEY
    ).order_by(PlatformGlobalConfig.version.desc()).with_for_update().first()
    version = (latest.version if latest else 0) + 1
    db.query(PlatformGlobalConfig).filter_by(
        config_key=PUBLIC_NAVIGATION_CONFIG_KEY, is_current=True
    ).update({"is_current": False})
    row = PlatformGlobalConfig(
        config_key=PUBLIC_NAVIGATION_CONFIG_KEY, version=version, value={"items": items},
        reason=payload.reason.strip(), is_current=True, created_by_user_id=user.id,
    )
    db.add(row)
    db.add(AuditEvent(
        organization_id=None, actor_user_id=user.id, action="public_site.navigation.updated",
        resource_type="global_config", resource_id=PUBLIC_NAVIGATION_CONFIG_KEY,
        detail=f"version={version};items={len(items)};reason={payload.reason.strip()}",
    ))
    db.commit()
    db.refresh(row)
    return _public_navigation_value(db, include_hidden=True)


class ContentIn(BaseModel):
    section: str = Field(min_length=2, max_length=32)
    title: str = Field(min_length=2, max_length=200)
    slug: str = Field(min_length=1, max_length=180, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    summary: str = Field(default="", max_length=1000)
    body: str = Field(min_length=1, max_length=100000)
    image_url: AnyHttpUrl | None = None
    audience: Literal["public"] = "public"
    seo_title: str = Field(default="", max_length=200)
    seo_description: str = Field(default="", max_length=320)
    expires_at: datetime | None = None
    media_id: str | None = Field(default=None, max_length=64)
    sort_order: int = Field(default=100, ge=0, le=10000)
    content_type: Literal["section", "hero_slide", "product"] = "section"
    eyebrow: str = Field(default="", max_length=120)
    accent_text: str = Field(default="", max_length=120)
    primary_cta_label: str = Field(default="", max_length=80)
    primary_cta_url: str = Field(default="", max_length=500)
    secondary_cta_label: str = Field(default="", max_length=80)
    secondary_cta_url: str = Field(default="", max_length=500)

class ContentPatch(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    summary: str | None = Field(default=None, max_length=1000)
    body: str | None = Field(default=None, min_length=1, max_length=100000)
    image_url: AnyHttpUrl | None = None
    audience: Literal["public"] | None = None
    seo_title: str | None = Field(default=None, max_length=200)
    seo_description: str | None = Field(default=None, max_length=320)
    expires_at: datetime | None = None
    section: str | None = Field(default=None, min_length=2, max_length=32)
    slug: str | None = Field(default=None, min_length=1, max_length=180, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    media_id: str | None = Field(default=None, max_length=64)
    sort_order: int | None = Field(default=None, ge=0, le=10000)
    content_type: Literal["section", "hero_slide", "product"] | None = None
    eyebrow: str | None = Field(default=None, max_length=120)
    accent_text: str | None = Field(default=None, max_length=120)
    primary_cta_label: str | None = Field(default=None, max_length=80)
    primary_cta_url: str | None = Field(default=None, max_length=500)
    secondary_cta_label: str | None = Field(default=None, max_length=80)
    secondary_cta_url: str | None = Field(default=None, max_length=500)

def _validate_cta_url(value):
    if not value:
        return
    if not (value.startswith("/") and not value.startswith("//")) and not value.startswith(("https://", "http://", "mailto:", "tel:")):
        raise HTTPException(422, "CTA destinations must be local paths or valid web/contact links")


def _out(row):
    payload = row.payload or {}
    return {"id": row.id, "section": payload.get("section"), "title": payload.get("title"),
            "slug": payload.get("slug"), "summary": payload.get("summary", ""), "sort_order": (payload.get("sort_order") if payload.get("sort_order") is not None else 100),
            "body": payload.get("body", ""), "image_url": ("/api/v1/public-site/media/" + payload["media_id"] if payload.get("media_id") else payload.get("image_url")), "media_id": payload.get("media_id"),
            "audience": payload.get("audience", "public"), "seo_title": payload.get("seo_title", ""),
            "seo_description": payload.get("seo_description", ""), "content_type": payload.get("content_type", "section"),
            "eyebrow": payload.get("eyebrow", ""), "accent_text": payload.get("accent_text", ""),
            "primary_cta_label": payload.get("primary_cta_label", ""), "primary_cta_url": payload.get("primary_cta_url", ""),
            "secondary_cta_label": payload.get("secondary_cta_label", ""), "secondary_cta_url": payload.get("secondary_cta_url", ""),
            "status": row.status,
            "scheduled_at": payload.get("scheduled_at"), "expires_at": payload.get("expires_at"),
            "created_at": row.created_at.isoformat(), "updated_at": row.updated_at.isoformat(),
            "owner_user_id": row.owner_user_id, "reviewer_user_id": payload.get("reviewer_user_id")}

def _ensure_media_exists(db: Session, media_id: str | None) -> None:
    if not media_id:
        return
    media = db.query(PlatformGlobalConfig).filter_by(
        config_key="public_site_media:" + media_id, is_current=True
    ).first()
    if not media or not isinstance(media.value, dict) or not media.value.get("object_key"):
        raise HTTPException(422, "Selected website media does not exist")


def _requires_second_approver(row: PortalWorkflowRecord) -> bool:
    return (row.payload or {}).get("section") in {"homepage", "maintenance"}


def _audit(db, user, row, action, reason=""):
    db.add(AuditEvent(organization_id=None, actor_user_id=user.id, action=action,
        resource_type="public_site_content", resource_id=str(row.id),
        detail=f"section={(row.payload or {}).get('section')};reason={reason[:400]}"))


@router.get("/api/v1/public-site/profile")
def public_contact_profile(db: Session = Depends(get_db), response: Response = None):
    if response is not None:
        response.headers["Cache-Control"] = "no-store, max-age=0"
        response.headers["Pragma"] = "no-cache"
    return _public_contact_profile(db)


@router.get("/api/v1/admin/public-site/profile")
def admin_contact_profile(
    user: User = Depends(require_platform_permission("global_config.read")),
    db: Session = Depends(get_db),
):
    row = db.query(PlatformGlobalConfig).filter_by(
        config_key=PUBLIC_CONTACT_CONFIG_KEY, is_current=True
    ).first()
    return {
        "profile": _public_contact_profile(db),
        "version": row.version if row else 0,
        "updated_at": row.created_at.isoformat() if row else None,
    }


@router.put("/api/v1/admin/public-site/profile")
def save_admin_contact_profile(
    payload: PublicContactProfileIn,
    user: User = Depends(require_platform_permission("global_config.manage")),
    db: Session = Depends(get_db),
):
    latest = db.query(PlatformGlobalConfig).filter_by(
        config_key=PUBLIC_CONTACT_CONFIG_KEY
    ).order_by(PlatformGlobalConfig.version.desc()).with_for_update().first()
    version = (latest.version if latest else 0) + 1
    db.query(PlatformGlobalConfig).filter_by(
        config_key=PUBLIC_CONTACT_CONFIG_KEY, is_current=True
    ).update({"is_current": False})
    row = PlatformGlobalConfig(
        config_key=PUBLIC_CONTACT_CONFIG_KEY,
        version=version,
        value=payload.model_dump(mode="json", exclude={"reason"}),
        reason=payload.reason.strip(),
        is_current=True,
        created_by_user_id=user.id,
    )
    db.add(row)
    db.add(AuditEvent(
        organization_id=None,
        actor_user_id=user.id,
        action="public_site.contact_profile.updated",
        resource_type="global_config",
        resource_id=PUBLIC_CONTACT_CONFIG_KEY,
        detail=f"version={version};reason={payload.reason.strip()}",
    ))
    db.commit()
    db.refresh(row)
    return {"profile": _public_contact_profile(db), "version": row.version}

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
    _ensure_media_exists(db, data.media_id)
    _validate_cta_url(data.primary_cta_url)
    _validate_cta_url(data.secondary_cta_url)
    if data.content_type == "hero_slide" and data.section != "homepage":
        raise HTTPException(422, "Hero slides must belong to the homepage section")
    payload = data.model_dump(mode="json")
    payload["_revisions"] = [{
        "version": 1, "changed_at": datetime.now(timezone.utc).isoformat(),
        "changed_by": user.id,
        "snapshot": {key: value for key, value in payload.items() if key != "_revisions"},
    }]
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
    changes = data.model_dump(exclude_unset=True, mode="json")
    next_section = changes.get("section", (row.payload or {}).get("section"))
    next_slug = changes.get("slug", (row.payload or {}).get("slug"))
    if next_section not in SECTIONS:
        raise HTTPException(422, "Unsupported public website section")
    if next_slug:
        duplicates = db.query(PortalWorkflowRecord).filter_by(portal_key="website", record_type="content", organization_id=None).all()
        if any(other.id != row.id and (other.payload or {}).get("section") == next_section and (other.payload or {}).get("slug") == next_slug and other.status != "archived" for other in duplicates):
            raise HTTPException(409, "A content item with this section and slug already exists")
    _ensure_media_exists(db, changes.get("media_id", (row.payload or {}).get("media_id")))
    _validate_cta_url(changes.get("primary_cta_url", (row.payload or {}).get("primary_cta_url", "")))
    _validate_cta_url(changes.get("secondary_cta_url", (row.payload or {}).get("secondary_cta_url", "")))
    if changes.get("content_type", (row.payload or {}).get("content_type", "section")) == "hero_slide" and next_section != "homepage":
        raise HTTPException(422, "Hero slides must belong to the homepage section")
    existing_payload = row.payload or {}
    revision_snapshot = {key: existing_payload.get(key) for key in (
        "section", "title", "slug", "summary", "body", "image_url", "audience",
        "seo_title", "seo_description", "expires_at", "media_id", "sort_order",
        "content_type", "eyebrow", "accent_text", "primary_cta_label", "primary_cta_url",
        "secondary_cta_label", "secondary_cta_url",
    )}
    revision_snapshot.update(changes)
    revisions = list(existing_payload.get("_revisions") or [])
    revisions.append({
        "version": len(revisions) + 1, "changed_at": datetime.now(timezone.utc).isoformat(),
        "changed_by": user.id, "snapshot": revision_snapshot,
    })
    row.payload = {**existing_payload, **changes, "_revisions": revisions}
    row.status = "draft"; row.visibility = "private"; row.updated_at = datetime.now(timezone.utc)
    _audit(db, user, row, "public_site.content.updated")
    db.commit(); db.refresh(row)
    return _out(row)

@router.get("/api/v1/admin/public-site/content/{content_id}/revisions")
def list_content_revisions(content_id: int,
    user: User = Depends(require_platform_permission("notices.read")), db: Session = Depends(get_db)):
    row = db.query(PortalWorkflowRecord).filter_by(id=content_id, portal_key="website",
        record_type="content", organization_id=None).first()
    if not row: raise HTTPException(404, "Content not found")
    return (row.payload or {}).get("_revisions", [])


@router.post("/api/v1/admin/public-site/content/{content_id}/restore/{version}")
def restore_content_revision(content_id: int, version: int,
    reason: str = Query(min_length=3, max_length=500),
    user: User = Depends(require_platform_permission("notices.create")), db: Session = Depends(get_db)):
    row = db.query(PortalWorkflowRecord).filter_by(id=content_id, portal_key="website",
        record_type="content", organization_id=None).with_for_update().first()
    if not row: raise HTTPException(404, "Content not found")
    if row.status not in {"draft", "archived"}:
        raise HTTPException(409, "Withdraw published or in-review content to draft before restoring a revision")
    payload = row.payload or {}
    revisions = list(payload.get("_revisions") or [])
    selected = next((item for item in revisions if item.get("version") == version), None)
    if selected is None or not isinstance(selected.get("snapshot"), dict):
        raise HTTPException(404, "Content revision not found")
    snapshot = selected["snapshot"]
    _ensure_media_exists(db, snapshot.get("media_id"))
    current_snapshot = {key: payload.get(key) for key in (
        "section", "title", "slug", "summary", "body", "image_url", "audience",
        "seo_title", "seo_description", "expires_at", "media_id", "sort_order",
        "content_type", "eyebrow", "accent_text", "primary_cta_label", "primary_cta_url",
        "secondary_cta_label", "secondary_cta_url",
    )}
    revisions.append({
        "version": len(revisions) + 1, "changed_at": datetime.now(timezone.utc).isoformat(),
        "changed_by": user.id, "restored_from": version, "snapshot": current_snapshot,
    })
    row.payload = {**payload, **snapshot, "_revisions": revisions,
        "restored_from_version": version, "restore_reason": reason}
    row.status = "draft"; row.visibility = "private"; row.updated_at = datetime.now(timezone.utc)
    _audit(db, user, row, "public_site.content.revision_restored", reason)
    db.commit(); db.refresh(row); return _out(row)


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
    if _requires_second_approver(row) and row.payload.get("reviewer_user_id") == user.id:
        raise HTTPException(403, "Homepage and maintenance changes require a second approver to schedule")
    row.payload = {**(row.payload or {}), "scheduled_at": scheduled_at.astimezone(timezone.utc).isoformat(),
                   "scheduled_by": user.id}
    row.status = "scheduled"; _audit(db, user, row, "public_site.content.scheduled", reason)
    db.commit(); db.refresh(row); return _out(row)

@router.post("/api/v1/admin/public-site/content/{content_id}/publish")
def publish_content(content_id: int, reason: str = Query(min_length=3, max_length=500),
    user: User = Depends(require_platform_permission("notices.publish")), db: Session = Depends(get_db)):
    row = db.query(PortalWorkflowRecord).filter_by(id=content_id, portal_key="website",
        record_type="content", organization_id=None).with_for_update().first()
    if not row: raise HTTPException(404, "Content not found")
    if row.status != "approved": raise HTTPException(409, "Only approved content can be published")
    if _requires_second_approver(row) and row.payload.get("reviewer_user_id") == user.id:
        raise HTTPException(403, "Homepage and maintenance changes require a second approver to publish")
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


@router.post("/api/v1/admin/public-site/content/{content_id}/archive")
def archive_content(content_id: int, reason: str = Query(min_length=3, max_length=500),
    user: User = Depends(require_platform_permission("notices.publish")), db: Session = Depends(get_db)):
    row = db.query(PortalWorkflowRecord).filter_by(id=content_id, portal_key="website",
        record_type="content", organization_id=None).with_for_update().first()
    if not row: raise HTTPException(404, "Content not found")
    if row.status == "archived": raise HTTPException(409, "Content is already archived")
    row.status = "archived"
    row.visibility = "private"
    row.payload = {**(row.payload or {}), "archived_at": datetime.now(timezone.utc).isoformat(),
                   "archived_by": user.id, "archive_reason": reason}
    _audit(db, user, row, "public_site.content.archived", reason)
    db.commit(); db.refresh(row); return _out(row)

# Superadmin-controlled public brand and section imagery.
PUBLIC_APPEARANCE_KEY = "onecore_public_site_appearance"
APPEARANCE_SLOTS = {"hero", "platform", "products", "solutions", "services", "sectors", "testimonials", "cta", "about", "careers", "trust"}

class PublicAppearanceIn(BaseModel):
    logo_media_id: str | None = Field(default=None, max_length=64)
    stamp_media_id: str | None = Field(default=None, max_length=64)
    auth_background_media_id: str | None = Field(default=None, max_length=64)
    section_backgrounds: dict[str, str] = Field(default_factory=dict)
    auth_background_settings: dict = Field(default_factory=dict)
    section_background_settings: dict[str, dict] = Field(default_factory=dict)
    theme: dict = Field(default_factory=dict)
    reason: str = Field(default="Updated public website appearance", min_length=5, max_length=500)

THEME_DEFAULTS = {"font_family":"IBM Plex Sans","heading_font":"Space Grotesk","body_size":16,"heading_scale":1,"primary":"#ed7628","secondary":"#172b4d","accent":"#f28c28","background":"#fbfaf8","surface":"#ffffff","text":"#0f172a","muted_text":"#475569","header_background":"#ffffff","footer_background":"#1b2d3b","border":"#e2e8f0"}

def _safe_theme(value):
    import re
    value = value if isinstance(value, dict) else {}
    result = dict(THEME_DEFAULTS)
    allowed_fonts = {"IBM Plex Sans", "Space Grotesk", "Arial", "Georgia", "Inter", "system-ui"}
    for key in ("font_family", "heading_font"):
        if value.get(key) in allowed_fonts:
            result[key] = value[key]
    try: result["body_size"] = min(22, max(13, int(value.get("body_size", 16))))
    except (TypeError, ValueError): pass
    try: result["heading_scale"] = min(1.35, max(0.75, float(value.get("heading_scale", 1))))
    except (TypeError, ValueError): pass
    for key in ("primary","secondary","accent","background","surface","text","muted_text","header_background","footer_background","border"):
        candidate = value.get(key)
        if isinstance(candidate, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", candidate):
            result[key] = candidate.lower()
    return result

def _appearance_value(db: Session) -> dict:
    row = db.query(PlatformGlobalConfig).filter_by(config_key=PUBLIC_APPEARANCE_KEY, is_current=True).first()
    value = row.value if row and isinstance(row.value, dict) else {}
    logo_id = value.get("logo_media_id")
    backgrounds = value.get("section_backgrounds") or {}
    def safe_positioning(settings):
        settings = settings if isinstance(settings, dict) else {}
        position = settings.get("position", "center")
        fit = settings.get("fit", "cover")
        overlay = settings.get("overlay", 0)
        scale = settings.get("scale", 100)
        if position not in {"center", "top", "bottom", "left", "right", "top left", "top right", "bottom left", "bottom right"}: position = "center"
        if fit not in {"cover", "contain", "fill"}: fit = "cover"
        try: overlay = min(90, max(0, int(overlay)))
        except (TypeError, ValueError): overlay = 0
        try: scale = min(200, max(50, int(scale)))
        except (TypeError, ValueError): scale = 100
        return {"position": position, "fit": fit, "overlay": overlay, "scale": scale}
    section_settings = value.get("section_background_settings") or {}
    return {
        "logo_url": "/api/v1/public-site/media/" + logo_id if logo_id else None,
        "logo_media_id": logo_id,
        "auth_background_url": ("/api/v1/public-site/media/" + value["auth_background_media_id"]) if value.get("auth_background_media_id") else None,
        "auth_background_media_id": value.get("auth_background_media_id"),
        "auth_background_content_type": (db.query(PlatformGlobalConfig).filter_by(config_key="public_site_media:" + value["auth_background_media_id"], is_current=True).first().value or {}).get("content_type") if value.get("auth_background_media_id") and db.query(PlatformGlobalConfig).filter_by(config_key="public_site_media:" + value["auth_background_media_id"], is_current=True).first() else None,
        "section_backgrounds": {key: "/api/v1/public-site/media/" + media_id for key, media_id in backgrounds.items() if key in APPEARANCE_SLOTS and isinstance(media_id, str)},
        "auth_background_settings": safe_positioning(value.get("auth_background_settings")),
        "section_background_settings": {key: safe_positioning(section_settings.get(key)) for key in APPEARANCE_SLOTS},
        "theme": _safe_theme(value.get("theme")),
        "version": row.version if row else 0,
        "updated_at": row.created_at.isoformat() if row else None,
    }

@router.get("/api/v1/public-site/appearance")
def public_site_appearance(db: Session = Depends(get_db), response: Response = None):
    if response is not None:
        response.headers["Cache-Control"] = "no-store, max-age=0"
        response.headers["Pragma"] = "no-cache"
    return _appearance_value(db)

@router.get("/api/v1/admin/public-site/appearance/versions")
def list_public_site_appearance_versions(
    user: User = Depends(require_platform_permission("global_config.read")),
    db: Session = Depends(get_db),
):
    rows = db.query(PlatformGlobalConfig).filter_by(
        config_key=PUBLIC_APPEARANCE_KEY
    ).order_by(PlatformGlobalConfig.version.desc()).limit(50).all()
    return [{
        "version": row.version,
        "created_at": row.created_at.isoformat(),
        "created_by_user_id": row.created_by_user_id,
        "is_current": bool(row.is_current),
        "logo_media_id": (row.value or {}).get("logo_media_id") if isinstance(row.value, dict) else None,
        "stamp_media_id": (row.value or {}).get("stamp_media_id") if isinstance(row.value, dict) else None,
        "auth_background_media_id": (row.value or {}).get("auth_background_media_id") if isinstance(row.value, dict) else None,
        "background_slots": sorted(list(((row.value or {}).get("section_backgrounds") or {}).keys())) if isinstance(row.value, dict) else [],
        "reason": row.reason,
    } for row in rows]


@router.get("/api/v1/admin/public-site/appearance")
def admin_public_site_appearance(user: User = Depends(require_platform_permission("global_config.read")), db: Session = Depends(get_db)):
    value = _appearance_value(db)
    stored = db.query(PlatformGlobalConfig).filter_by(config_key=PUBLIC_APPEARANCE_KEY, is_current=True).first()
    stamp_id = (stored.value or {}).get("stamp_media_id") if stored and isinstance(stored.value, dict) else None
    value["stamp_media_id"] = stamp_id
    value["stamp_preview_url"] = ("/api/v1/admin/public-site/media/" + stamp_id + "/preview") if stamp_id else None
    return value

@router.put("/api/v1/admin/public-site/appearance")
def save_public_site_appearance(payload: PublicAppearanceIn, user: User = Depends(require_platform_permission("global_config.manage")), db: Session = Depends(get_db)):
    if set(payload.section_backgrounds) - APPEARANCE_SLOTS or set(payload.section_background_settings) - APPEARANCE_SLOTS:
        raise HTTPException(422, "Unsupported public website section image slot")
    media_ids = list(payload.section_backgrounds.values())
    if payload.logo_media_id:
        media_ids.append(payload.logo_media_id)
    if payload.stamp_media_id:
        media_ids.append(payload.stamp_media_id)
    if payload.auth_background_media_id:
        media_ids.append(payload.auth_background_media_id)
    for media_id in media_ids:
        _ensure_media_exists(db, media_id)
    latest = db.query(PlatformGlobalConfig).filter_by(config_key=PUBLIC_APPEARANCE_KEY).order_by(PlatformGlobalConfig.version.desc()).with_for_update().first()
    version = (latest.version if latest else 0) + 1
    db.query(PlatformGlobalConfig).filter_by(config_key=PUBLIC_APPEARANCE_KEY, is_current=True).update({"is_current": False})
    row = PlatformGlobalConfig(config_key=PUBLIC_APPEARANCE_KEY, version=version,
        value={"logo_media_id": payload.logo_media_id, "stamp_media_id": payload.stamp_media_id, "auth_background_media_id": payload.auth_background_media_id, "section_backgrounds": payload.section_backgrounds, "auth_background_settings": payload.auth_background_settings, "section_background_settings": payload.section_background_settings, "theme": _safe_theme(payload.theme)},
        reason=payload.reason.strip(), is_current=True, created_by_user_id=user.id)
    db.add(row)
    db.add(AuditEvent(organization_id=None, actor_user_id=user.id, action="public_site.appearance.updated",
        resource_type="global_config", resource_id=PUBLIC_APPEARANCE_KEY,
        detail=f"version={version};logo_set={bool(payload.logo_media_id)};stamp_set={bool(payload.stamp_media_id)};background_slots={len(payload.section_backgrounds)};reason={payload.reason.strip()}"))
    db.commit()
    db.refresh(row)
    return _appearance_value(db)

MAX_SITE_IMAGE_BYTES = 12 * 1024 * 1024
MAX_SITE_VIDEO_BYTES = 50 * 1024 * 1024
SITE_IMAGES = {
    "image/jpeg": (b"\xff\xd8\xff",),
    "image/png": (b"\x89PNG\r\n\x1a\n",),
    "image/gif": (b"GIF87a", b"GIF89a"),
    "image/webp": (b"RIFF",),
}
SITE_VIDEOS = {"video/mp4": (b"ftyp",), "video/webm": (b"\x1a\x45\xdf\xa3",)}


@router.post("/api/v1/admin/public-site/appearance/restore/{version}")
def restore_public_site_appearance_version(
    version: int,
    reason: str = Query(min_length=5, max_length=500),
    user: User = Depends(require_platform_permission("global_config.manage")),
    db: Session = Depends(get_db),
):
    source = db.query(PlatformGlobalConfig).filter_by(
        config_key=PUBLIC_APPEARANCE_KEY, version=version
    ).first()
    if source is None or not isinstance(source.value, dict):
        raise HTTPException(404, "Branding version not found")
    value = source.value
    media_ids = [value.get("logo_media_id"), value.get("stamp_media_id"),
                 value.get("auth_background_media_id")]
    media_ids.extend((value.get("section_backgrounds") or {}).values())
    for media_id in media_ids:
        if media_id:
            _ensure_media_exists(db, media_id)
    latest = db.query(PlatformGlobalConfig).filter_by(
        config_key=PUBLIC_APPEARANCE_KEY
    ).order_by(PlatformGlobalConfig.version.desc()).with_for_update().first()
    next_version = (latest.version if latest else 0) + 1
    db.query(PlatformGlobalConfig).filter_by(
        config_key=PUBLIC_APPEARANCE_KEY, is_current=True
    ).update({"is_current": False})
    restored = PlatformGlobalConfig(
        config_key=PUBLIC_APPEARANCE_KEY,
        version=next_version,
        value={
            "logo_media_id": value.get("logo_media_id"),
            "stamp_media_id": value.get("stamp_media_id"),
            "auth_background_media_id": value.get("auth_background_media_id"),
            "section_backgrounds": value.get("section_backgrounds") or {},
            "auth_background_settings": value.get("auth_background_settings") or {},
            "section_background_settings": value.get("section_background_settings") or {},
            "theme": _safe_theme(value.get("theme")),
        },
        reason=f"Restored version {version}: {reason.strip()}",
        is_current=True,
        created_by_user_id=user.id,
    )
    db.add(restored)
    db.add(AuditEvent(
        organization_id=None, actor_user_id=user.id,
        action="public_site.appearance.restored",
        resource_type="global_config", resource_id=PUBLIC_APPEARANCE_KEY,
        detail=f"source_version={version};new_version={next_version};reason={reason.strip()}",
    ))
    db.commit()
    db.refresh(restored)
    return _appearance_value(db)


@router.get("/api/v1/admin/public-site/media")
def list_public_site_media(
    user: User = Depends(require_platform_permission("notices.read")),
    db: Session = Depends(get_db),
):
    rows = db.query(PlatformGlobalConfig).filter(
        PlatformGlobalConfig.config_key.like("public_site_media:%"),
        PlatformGlobalConfig.is_current.is_(True),
    ).order_by(PlatformGlobalConfig.created_at.desc()).limit(200).all()
    return [{
        "media_id": (row.value or {}).get("media_id"),
        "filename": (row.value or {}).get("filename"),
        "content_type": (row.value or {}).get("content_type"),
        "sha256": (row.value or {}).get("sha256"),
        "created_at": row.created_at.isoformat(),
        "preview_url": "/api/v1/admin/public-site/media/" + str((row.value or {}).get("media_id")) + "/preview",
    } for row in rows if isinstance(row.value, dict) and row.value.get("media_id")]


@router.post("/api/v1/admin/public-site/media", status_code=201)
async def upload_public_site_media(
    file: UploadFile = File(...),
    user: User = Depends(require_platform_permission("notices.create")),
    db: Session = Depends(get_db),
):
    filename = (file.filename or "website-image").replace("\\", "/").split("/")[-1].strip()
    if not filename or len(filename) > 180 or any(ord(char) < 32 for char in filename):
        raise HTTPException(422, "Invalid media filename")
    content_type = (file.content_type or "").lower().strip()
    allowed_types = {**SITE_IMAGES, **SITE_VIDEOS}
    if content_type not in allowed_types:
        raise HTTPException(415, "Upload a JPEG, PNG, GIF, WebP, MP4 or WebM file")
    limit = MAX_SITE_VIDEO_BYTES if content_type in SITE_VIDEOS else MAX_SITE_IMAGE_BYTES
    data = await file.read(limit + 1)
    if not data or len(data) > limit:
        raise HTTPException(413, "Image files must be at most 12 MB; videos must be at most 50 MB")
    valid_signature = any(data.startswith(signature) for signature in allowed_types[content_type])
    if content_type == "video/mp4":
        valid_signature = len(data) >= 12 and data[4:8] == b"ftyp"
    if not valid_signature:
        raise HTTPException(415, "Media content does not match its declared file type")
    if content_type == "image/webp" and (len(data) < 12 or data[8:12] != b"WEBP"):
        raise HTTPException(415, "Invalid WebP image")
    _scan(data)
    media_id = uuid.uuid4().hex
    digest = hashlib.sha256(data).hexdigest()
    object_key = "platform/public-site/media/" + media_id
    client = _s3()
    try:
        client.put_object(Bucket=settings.s3_bucket, Key=object_key, Body=data, ContentType=content_type,
            Metadata={"sha256": digest, "purpose": "public-site-media"})
    except Exception as exc:
        raise HTTPException(502, "Object storage rejected the website media") from exc
    config_key = "public_site_media:" + media_id
    row = PlatformGlobalConfig(config_key=config_key, version=1,
        value={"object_key": object_key, "filename": filename, "content_type": content_type,
               "sha256": digest, "media_id": media_id},
        reason="Superadmin uploaded public website media; delivery is gated by published content",
        is_current=True, created_by_user_id=user.id)
    db.add(row)
    db.add(AuditEvent(actor_user_id=user.id, organization_id=None,
        action="public_site.media.uploaded", resource_type="public_site_media",
        resource_id=media_id, detail=f"filename={filename};content_type={content_type};sha256={digest}"))
    try:
        db.commit()
    except Exception:
        db.rollback()
        try:
            client.delete_object(Bucket=settings.s3_bucket, Key=object_key)
        except Exception:
            pass
        raise
    return {"media_id": media_id, "filename": filename, "content_type": content_type,
            "sha256": digest, "preview_url": "/api/v1/admin/public-site/media/" + media_id + "/preview"}


@router.get("/api/v1/admin/public-site/media/{media_id}/preview")
def preview_public_site_media(
    media_id: str,
    user: User = Depends(require_platform_permission("notices.read")),
    db: Session = Depends(get_db),
):
    row = db.query(PlatformGlobalConfig).filter_by(config_key="public_site_media:" + media_id, is_current=True).first()
    if not row or not isinstance(row.value, dict):
        raise HTTPException(404, "Website media not found")
    content_type = row.value.get("content_type", "")
    if content_type not in {**SITE_IMAGES, **SITE_VIDEOS}:
        raise HTTPException(415, "Website media has an unsupported type")
    limit = MAX_SITE_VIDEO_BYTES if content_type in SITE_VIDEOS else MAX_SITE_IMAGE_BYTES
    try:
        remote = _s3().get_object(Bucket=settings.s3_bucket, Key=row.value["object_key"])
        data = remote["Body"].read(limit + 1)
    except Exception as exc:
        raise HTTPException(503, "Website media is temporarily unavailable") from exc
    if not data or len(data) > limit:
        raise HTTPException(502, "Website media could not be read safely")
    return Response(data, media_type=row.value["content_type"], headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@router.get("/api/v1/public-site/media/{media_id}")
def public_site_media(media_id: str, db: Session = Depends(get_db)):
    row = db.query(PlatformGlobalConfig).filter_by(config_key="public_site_media:" + media_id, is_current=True).first()
    if not row or not isinstance(row.value, dict):
        raise HTTPException(404, "Website media not found")
    appearance = db.query(PlatformGlobalConfig).filter_by(config_key=PUBLIC_APPEARANCE_KEY, is_current=True).first()
    appearance_value = appearance.value if appearance and isinstance(appearance.value, dict) else {}
    referenced_ids = {appearance_value.get("logo_media_id"), appearance_value.get("auth_background_media_id")}
    referenced_ids.update((appearance_value.get("section_backgrounds") or {}).values())
    is_public = media_id in referenced_ids
    linked = db.query(PortalWorkflowRecord).filter(
        PortalWorkflowRecord.portal_key == "website",
        PortalWorkflowRecord.record_type == "content",
        PortalWorkflowRecord.organization_id.is_(None),
        PortalWorkflowRecord.status == "published",
        PortalWorkflowRecord.visibility == "public",
    ).limit(500).all()
    now = datetime.now(timezone.utc)
    for item in linked:
        payload = item.payload or {}
        if payload.get("media_id") != media_id or payload.get("audience", "public") != "public":
            continue
        expiry = payload.get("expires_at")
        if expiry:
            try:
                expires = datetime.fromisoformat(expiry.replace("Z", "+00:00"))
                if expires.tzinfo is None:
                    expires = expires.replace(tzinfo=timezone.utc)
                if expires <= now:
                    continue
            except (ValueError, TypeError):
                continue
        is_public = True
        break
    if not is_public:
        raise HTTPException(404, "Website media is not published")
    try:
        remote = _s3().get_object(Bucket=settings.s3_bucket, Key=row.value["object_key"])
        limit = MAX_SITE_VIDEO_BYTES if row.value.get("content_type") in SITE_VIDEOS else MAX_SITE_IMAGE_BYTES
        data = remote["Body"].read(limit + 1)
    except Exception as exc:
        raise HTTPException(503, "Published website media is temporarily unavailable") from exc
    if not data or len(data) > limit:
        raise HTTPException(502, "Published website media could not be read safely")
    content_type = row.value.get("content_type", "")
    if content_type not in {**SITE_IMAGES, **SITE_VIDEOS}:
        raise HTTPException(502, "Published website media has an unsupported type")
    return Response(data, media_type=content_type, headers={
        "Cache-Control": "no-store, max-age=0",
        "ETag": '"' + str(row.value.get("sha256", media_id)) + '"',
        "X-Content-Type-Options": "nosniff",
    })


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
def public_content(section: str, db: Session = Depends(get_db), slug: str | None = None, response: Response = None):
    if response is not None:
        response.headers["Cache-Control"] = "no-store, max-age=0"
        response.headers["Pragma"] = "no-cache"
    if section not in SECTIONS:
        raise HTTPException(404, "Public section not found")
    if slug is not None and len(slug) > 180:
        raise HTTPException(422, "Public content slug is too long")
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
        if payload.get("is_visible", True) is False:
            continue
        if slug and payload.get("slug") != slug:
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
            "sort_order": (payload.get("sort_order") if payload.get("sort_order") is not None else 100),
            "body": payload.get("body", ""), "image_url": ("/api/v1/public-site/media/" + payload["media_id"] if payload.get("media_id") else payload.get("image_url")),
            "seo_title": payload.get("seo_title", ""),
            "seo_description": payload.get("seo_description", ""),
            "content_type": payload.get("content_type", "section"),
            "eyebrow": payload.get("eyebrow", ""), "accent_text": payload.get("accent_text", ""),
            "primary_cta_label": payload.get("primary_cta_label", ""), "primary_cta_url": payload.get("primary_cta_url", ""),
            "secondary_cta_label": payload.get("secondary_cta_label", ""), "secondary_cta_url": payload.get("secondary_cta_url", ""),
            "published_at": payload.get("published_at"), "updated_at": row.updated_at.isoformat(),
        })
    output.sort(key=lambda item: (item.get("sort_order", 100), item.get("published_at") or ""))
    return output
