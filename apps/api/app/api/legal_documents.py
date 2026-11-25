"""Superadmin-managed legal documents with immutable version history.

Uses the existing global portal_workflow_records and audit_events tables.
Only published versions are exposed through the public read endpoint.
"""
from datetime import datetime, timezone
import uuid
from typing import Literal
from io import BytesIO
from xml.sax.saxutils import escape

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import AuditEvent, PortalWorkflowRecord, User
from app.core.security import require_platform_permission

router = APIRouter(tags=["legal documents"])

DOCUMENT_TYPES = {
    "terms": "Terms & Conditions",
    "privacy": "Privacy Policy",
    "cookies": "Cookie Policy",
    "refund": "Refund & Cancellation Policy",
    "dpa": "Data Processing Agreement",
}
MAX_BODY_LENGTH = 200_000


class LegalDocumentIn(BaseModel):
    document_type: Literal["terms", "privacy", "cookies", "refund", "dpa"]
    title: str = Field(min_length=3, max_length=200)
    slug: str = Field(min_length=2, max_length=100, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    summary: str = Field(default="", max_length=1000)
    body: str = Field(min_length=1, max_length=MAX_BODY_LENGTH)
    effective_at: datetime | None = None


class LegalDocumentAction(BaseModel):
    reason: str = Field(default="Approved by authorised OneCore Superadmin", min_length=3, max_length=500)


class LegalDocumentPatch(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=200)
    slug: str | None = Field(default=None, min_length=2, max_length=100, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    summary: str | None = Field(default=None, max_length=1000)
    body: str | None = Field(default=None, min_length=1, max_length=MAX_BODY_LENGTH)
    effective_at: datetime | None = None


def _pdf_escape(value):
    safe = str(value or "").encode("latin-1", "replace").decode("latin-1")
    return escape(safe)


def _query(db: Session):
    return db.query(PortalWorkflowRecord).filter_by(
        portal_key="legal", record_type="document_version", organization_id=None
    )


def _payload(row: PortalWorkflowRecord) -> dict:
    return row.payload if isinstance(row.payload, dict) else {}


def _out(row: PortalWorkflowRecord) -> dict:
    p = _payload(row)
    return {
        "id": row.id,
        "document_key": p.get("document_key"),
        "document_type": p.get("document_type"),
        "title": p.get("title"),
        "slug": p.get("slug"),
        "summary": p.get("summary", ""),
        "body": p.get("body", ""),
        "version": p.get("version", 1),
        "status": row.status,
        "effective_at": p.get("effective_at"),
        "created_at": row.created_at.isoformat(),
        "updated_at": row.updated_at.isoformat(),
        "created_by_user_id": row.owner_user_id,
        "approved_by_user_id": p.get("approved_by_user_id"),
        "approved_at": p.get("approved_at"),
        "published_by_user_id": p.get("published_by_user_id"),
        "published_at": p.get("published_at"),
        "unpublished_at": p.get("unpublished_at"),
    }


def _audit(db: Session, user: User, row: PortalWorkflowRecord, action: str, reason: str = ""):
    p = _payload(row)
    db.add(AuditEvent(
        organization_id=None,
        actor_user_id=user.id,
        action=action,
        resource_type="legal_document",
        resource_id=str(p.get("document_key", row.id)),
        detail=f"type={p.get('document_type')};version={p.get('version')};reason={reason[:400]}",
    ))


@router.get("/api/v1/admin/legal-documents")
def list_legal_documents(
    user: User = Depends(require_platform_permission("legal_documents.manage")),
    db: Session = Depends(get_db),
):
    rows = _query(db).order_by(PortalWorkflowRecord.updated_at.desc()).limit(1000).all()
    latest: dict[str, PortalWorkflowRecord] = {}
    published: dict[str, PortalWorkflowRecord] = {}
    for row in rows:
        key = str(_payload(row).get("document_key", ""))
        if not key:
            continue
        if key not in latest or int(_payload(row).get("version", 0)) > int(_payload(latest[key]).get("version", 0)):
            latest[key] = row
        if row.status == "published":
            published[key] = row
    result = []
    for key, row in sorted(latest.items(), key=lambda item: item[1].updated_at, reverse=True):
        item = _out(row)
        live = published.get(key)
        item["published_version"] = _out(live) if live else None
        result.append(item)
    return result


@router.post("/api/v1/admin/legal-documents", status_code=201)
def create_legal_document(
    data: LegalDocumentIn,
    user: User = Depends(require_platform_permission("legal_documents.manage")),
    db: Session = Depends(get_db),
):
    rows = _query(db).all()
    if any(_payload(row).get("slug") == data.slug and row.status not in {"unpublished", "archived"} for row in rows):
        raise HTTPException(409, "A legal document with this URL slug already exists")
    key = str(uuid.uuid4())
    payload = data.model_dump(mode="json")
    payload.update({"document_key": key, "version": 1, "document_type": data.document_type})
    row = PortalWorkflowRecord(
        portal_key="legal", record_type="document_version", organization_id=None,
        owner_user_id=user.id, visibility="private", status="draft", payload=payload,
    )
    db.add(row)
    db.flush()
    _audit(db, user, row, "legal_document.created")
    db.commit()
    db.refresh(row)
    return _out(row)


@router.patch("/api/v1/admin/legal-documents/{document_key}")
def edit_legal_document(
    document_key: str,
    data: LegalDocumentPatch,
    user: User = Depends(require_platform_permission("legal_documents.manage")),
    db: Session = Depends(get_db),
):
    versions = _query(db).filter(
        PortalWorkflowRecord.payload["document_key"].as_string() == document_key
    ).with_for_update().all()
    if not versions:
        raise HTTPException(404, "Legal document not found")
    current = max(versions, key=lambda item: int(_payload(item).get("version", 0)))
    current_payload = _payload(current)
    if current.status == "draft":
        # Draft edits stay in the draft version; approved/published history is immutable.
        current.payload = {**current_payload, **data.model_dump(exclude_unset=True, mode="json")}
        current.updated_at = datetime.now(timezone.utc)
        _audit(db, user, current, "legal_document.draft_updated")
        db.commit()
        db.refresh(current)
        return _out(current)
    if current.status not in {"approved", "published", "unpublished", "superseded"}:
        raise HTTPException(409, "This legal document cannot be edited in its current state")
    latest_version = max(
        int(_payload(row).get("version", 0))
        for row in _query(db).filter(PortalWorkflowRecord.payload["document_key"].as_string() == document_key).all()
    )
    new_payload = {**current_payload, **data.model_dump(exclude_unset=True, mode="json")}
    new_payload.update({
        "version": latest_version + 1,
        "approved_by_user_id": None, "approved_at": None,
        "published_by_user_id": None, "published_at": None,
        "unpublished_at": None,
    })
    row = PortalWorkflowRecord(
        portal_key="legal", record_type="document_version", organization_id=None,
        owner_user_id=user.id, visibility="private", status="draft", payload=new_payload,
    )
    db.add(row)
    _audit(db, user, row, "legal_document.version_created")
    db.commit()
    db.refresh(row)
    return _out(row)


@router.get("/api/v1/admin/legal-documents/{document_key}/versions")
def legal_document_versions(
    document_key: str,
    user: User = Depends(require_platform_permission("legal_documents.manage")),
    db: Session = Depends(get_db),
):
    rows = _query(db).filter(PortalWorkflowRecord.payload["document_key"].as_string() == document_key).order_by(
        PortalWorkflowRecord.created_at.desc()
    ).all()
    if not rows:
        raise HTTPException(404, "Legal document not found")
    return [_out(row) for row in rows]


@router.post("/api/v1/admin/legal-documents/{document_id}/approve")
def approve_legal_document(
    document_id: int,
    data: LegalDocumentAction,
    user: User = Depends(require_platform_permission("legal_documents.manage")),
    db: Session = Depends(get_db),
):
    row = _query(db).filter_by(id=document_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Legal document version not found")
    if row.status != "draft":
        raise HTTPException(409, "Only draft versions can be approved")
    p = _payload(row)
    row.status = "approved"
    row.payload = {**p, "approved_by_user_id": user.id, "approved_at": datetime.now(timezone.utc).isoformat(),
                   "approval_reason": data.reason}
    _audit(db, user, row, "legal_document.approved", data.reason)
    db.commit()
    db.refresh(row)
    return _out(row)


@router.post("/api/v1/admin/legal-documents/{document_id}/publish")
def publish_legal_document(
    document_id: int,
    data: LegalDocumentAction,
    user: User = Depends(require_platform_permission("legal_documents.manage")),
    db: Session = Depends(get_db),
):
    row = _query(db).filter_by(id=document_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Legal document version not found")
    if row.status != "approved":
        raise HTTPException(409, "Only approved versions can be published")
    p = _payload(row)
    document_key = str(p.get("document_key"))
    # Retire the previous live version in the same transaction.
    previous = _query(db).filter(
        PortalWorkflowRecord.payload["document_key"].as_string() == document_key,
        PortalWorkflowRecord.status == "published",
    ).with_for_update().all()
    for old in previous:
        old.status = "superseded"
        old.visibility = "private"
        old.updated_at = datetime.now(timezone.utc)
        _audit(db, user, old, "legal_document.superseded", data.reason)
    row.status = "published"
    row.visibility = "public"
    row.payload = {**p, "published_by_user_id": user.id, "published_at": datetime.now(timezone.utc).isoformat()}
    _audit(db, user, row, "legal_document.published", data.reason)
    db.commit()
    db.refresh(row)
    return _out(row)


@router.post("/api/v1/admin/legal-documents/{document_id}/unpublish")
def unpublish_legal_document(
    document_id: int,
    data: LegalDocumentAction,
    user: User = Depends(require_platform_permission("legal_documents.manage")),
    db: Session = Depends(get_db),
):
    row = _query(db).filter_by(id=document_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Legal document version not found")
    if row.status != "published":
        raise HTTPException(409, "Only published versions can be unpublished")
    row.status = "unpublished"
    row.visibility = "private"
    row.payload = {**_payload(row), "unpublished_at": datetime.now(timezone.utc).isoformat(),
                   "unpublished_by_user_id": user.id}
    _audit(db, user, row, "legal_document.unpublished", data.reason)
    db.commit()
    db.refresh(row)
    return _out(row)


@router.get("/api/v1/admin/legal-documents/{document_id}/pdf")
def download_legal_document_pdf(
    document_id: int,
    user: User = Depends(require_platform_permission("legal_documents.manage")),
    db: Session = Depends(get_db),
):
    """Download a Superadmin legal document with OneCore-only platform branding."""
    row = _query(db).filter_by(id=document_id).first()
    if not row:
        raise HTTPException(404, "Legal document version not found")
    payload = _payload(row)
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
    from app.core.pdf_branding import draw_platform_pdf_header

    output = BytesIO()
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("OneCoreLegalTitle", parent=styles["Title"], fontSize=16, leading=20)
    meta_style = ParagraphStyle("OneCoreLegalMeta", parent=styles["Normal"], fontSize=8, leading=10)
    story = [
        Paragraph(_pdf_escape(payload.get("title") or "OneCore Legal Document"), title_style),
        Paragraph(
            _pdf_escape(f"{payload.get('document_type', '').upper()} · Version {payload.get('version', 1)} · {row.status.upper()}"),
            meta_style,
        ),
    ]
    if payload.get("effective_at"):
        story.append(Paragraph(_pdf_escape(f"Effective: {payload['effective_at']}"), meta_style))
    if payload.get("summary"):
        story.extend([Spacer(1, 4 * mm), Paragraph(_pdf_escape(payload["summary"]), styles["BodyText"])])
    story.append(Spacer(1, 6 * mm))
    for line in str(payload.get("body") or "").splitlines():
        if not line.strip():
            story.append(Spacer(1, 3 * mm))
        elif line.startswith("# "):
            story.append(Paragraph(_pdf_escape(line[2:].strip()), styles["Heading1"]))
        elif line.startswith("## "):
            story.append(Paragraph(_pdf_escape(line[3:].strip()), styles["Heading2"]))
        else:
            story.append(Paragraph(_pdf_escape(line), styles["BodyText"]))
            story.append(Spacer(1, 1.5 * mm))
    document = SimpleDocTemplate(
        output, pagesize=A4, rightMargin=20 * mm, leftMargin=20 * mm,
        topMargin=28 * mm, bottomMargin=18 * mm,
        title=str(payload.get("title") or "OneCore Legal Document"),
        author="OneCore Technologies Ltd",
    )
    document.build(story, onFirstPage=draw_platform_pdf_header, onLaterPages=draw_platform_pdf_header)
    output.seek(0)
    safe_slug = str(payload.get("slug") or "legal-document")
    _audit(db, user, row, "legal_document.pdf_exported", "Platform-branded PDF export")
    db.commit()
    return StreamingResponse(
        output, media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="onecore-{safe_slug}-v{payload.get("version", 1)}.pdf"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/api/v1/legal-documents/{slug}")
def get_published_legal_document(slug: str, db: Session = Depends(get_db)):
    row = _query(db).filter_by(status="published", visibility="public").filter(
        PortalWorkflowRecord.payload["slug"].as_string() == slug
    ).order_by(PortalWorkflowRecord.updated_at.desc()).first()
    if not row:
        raise HTTPException(404, "Published legal document not found")
    return _out(row)
