"""Lifecycle APIs for OneCore knowledge articles.

All article lookups are tenant-scoped before child records are accessed.
"""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import uuid
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from pydantic import BaseModel, Field
from typing import Literal
from sqlalchemy.orm import Session
from sqlalchemy import text, or_ as sa_or
from app.api.platform_commerce import _s3, _scan, MAX_FILE_BYTES

from app.core.config import settings
from app.core.database import get_db
from app.core.models import (
    User, KnowledgeBaseArticle, KnowledgeArticleVersion,
    KnowledgeArticleSource, KnowledgeArticleAttachment,
    KnowledgeArticleFeedback, KnowledgeArticleApproval, AuditEvent,
)
from app.core.security import current_user, require_root_superadmin
from app.core.tenancy import active_membership

router = APIRouter(prefix="/api/v1/knowledge-base/lifecycle", tags=["onecore-knowledge-lifecycle"])


def _now():
    return datetime.now(timezone.utc)


def _snapshot(article):
    return {
        "title": article.title, "summary": article.summary, "content": article.content,
        "category": article.category, "tags": article.tags or [],
        "audience": article.audience, "status": article.status,
    }


def _version(db, article, user, note=""):
    number = (db.query(KnowledgeArticleVersion)
        .filter(KnowledgeArticleVersion.article_id == article.id)
        .count()) + 1
    row = KnowledgeArticleVersion(
        article_id=article.id, version_number=number, snapshot=_snapshot(article),
        change_note=note[:500], created_by=user.id,
    )
    db.add(row)
    return row


def _validate_source(payload):
    if payload.source_type == "url" and not payload.source_reference.lower().startswith(("https://", "http://")):
        raise HTTPException(422, "URL citations must use HTTP or HTTPS")
    if payload.source_type not in {"url", "api", "document", "workflow", "repository", "policy"}:
        raise HTTPException(422, "Unsupported citation source type")


def _org_article(db, article_id, membership, include_draft=False):
    query = db.query(KnowledgeBaseArticle).filter(
        KnowledgeBaseArticle.id == article_id,
        KnowledgeBaseArticle.audience == "organization",
        sa_or(
            KnowledgeBaseArticle.organization_id == membership.organization_id,
            (KnowledgeBaseArticle.organization_id.is_(None)) &
            (KnowledgeBaseArticle.status == "published"),
        ),
    )
    if membership.role != "org_admin" or not include_draft:
        query = query.filter(KnowledgeBaseArticle.status == "published")
    row = query.first()
    if not row:
        raise HTTPException(404, "Knowledge article not found")
    required_roles = {
        str(tag).split(":", 1)[1].strip().lower()
        for tag in (row.tags or [])
        if isinstance(tag, str) and tag.lower().startswith("role:") and ":" in tag
    }
    if required_roles and str(membership.role).strip().lower() not in required_roles and "all" not in required_roles:
        raise HTTPException(404, "Knowledge article not found")
    return row


def _platform_article(db, article_id):
    row = db.query(KnowledgeBaseArticle).filter(
        KnowledgeBaseArticle.id == article_id,
        KnowledgeBaseArticle.organization_id.is_(None),
        KnowledgeBaseArticle.audience.in_(["platform_internal", "platform_public", "developer", "organization"]),
    ).first()
    if not row:
        raise HTTPException(404, "Platform knowledge article not found")
    return row


class ReviewIn(BaseModel):
    note: str = Field(default="", max_length=1000)


class BulkReviewIn(BaseModel):
    article_ids: list[int] = Field(min_length=1, max_length=200)
    note: str = Field(default="Bulk approved by Root Superadmin", max_length=1000)


class SourceIn(BaseModel):
    label: str = Field(min_length=2, max_length=180)
    source_type: str = Field(default="url", min_length=2, max_length=32)
    source_reference: str = Field(min_length=4, max_length=1000)
    excerpt: str = Field(default="", max_length=2000)


class AttachmentIn(BaseModel):
    managed_file_id: int = Field(gt=0)


class FeedbackIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str = Field(default="", max_length=2000)
    evidence_reference: str = Field(default="", max_length=1000)


@router.get("/articles/{article_id}/versions")
def organization_versions(article_id: int, membership=Depends(active_membership),
                          user: User = Depends(current_user), db: Session = Depends(get_db)):
    if membership.role != "org_admin":
        raise HTTPException(403, "Organisation administrator permission required to view revision history")
    article = _org_article(db, article_id, membership, include_draft=True)
    rows = db.query(KnowledgeArticleVersion).filter_by(article_id=article.id).order_by(
        KnowledgeArticleVersion.version_number.desc()).all()
    return [{"id": x.id, "version": x.version_number, "snapshot": x.snapshot,
             "change_note": x.change_note, "created_by": x.created_by,
             "created_at": x.created_at.isoformat()} for x in rows]


@router.get("/platform/articles/{article_id}/versions")
def platform_versions(article_id: int, user: User = Depends(require_root_superadmin),
                      db: Session = Depends(get_db)):
    article = _platform_article(db, article_id)
    rows = db.query(KnowledgeArticleVersion).filter_by(article_id=article.id).order_by(
        KnowledgeArticleVersion.version_number.desc()).all()
    return [{"id": x.id, "version": x.version_number, "snapshot": x.snapshot,
             "change_note": x.change_note, "created_by": x.created_by,
             "created_at": x.created_at.isoformat()} for x in rows]


@router.post("/articles/{article_id}/submit")
def submit_organization_article(article_id: int, payload: ReviewIn,
                                membership=Depends(active_membership),
                                user: User = Depends(current_user), db: Session = Depends(get_db)):
    if membership.role != "org_admin":
        raise HTTPException(403, "Organisation administrator permission required")
    article = _org_article(db, article_id, membership, include_draft=True)
    if article.status not in ("draft", "rejected"):
        raise HTTPException(409, "Only drafts or rejected articles can be submitted")
    article.status, article.updated_by, article.updated_at = "pending_review", user.id, _now()
    _version(db, article, user, payload.note or "Submitted for review")
    db.add(KnowledgeArticleApproval(article_id=article.id, organization_id=membership.organization_id,
        submitted_by=user.id, decision="pending"))
    db.add(AuditEvent(organization_id=membership.organization_id, actor_user_id=user.id,
        action="knowledge_base.article.submitted", resource_type="knowledge_base_article",
        resource_id=str(article.id), detail=payload.note[:500]))
    db.commit()
    return {"id": article.id, "status": article.status}


@router.post("/platform/articles/{article_id}/submit")
def submit_platform_article(article_id: int, payload: ReviewIn,
                            user: User = Depends(require_root_superadmin)):
    raise HTTPException(410, "Root Superadmin publishes directly. Use the publish action; no approval submission is required.")

def _decide(db, article, approval, user, approve, note, organization_id):
    if approval.submitted_by == user.id and "system-generated-docs" not in (article.tags or []):
        raise HTTPException(403, "A different administrator must review and approve this article")
    if approval.decision != "pending" or article.status != "pending_review":
        raise HTTPException(409, "This article is no longer awaiting review")
    approval.reviewed_by, approval.reviewed_at = user.id, _now()
    approval.decision, approval.review_note = ("approved" if approve else "rejected"), note[:1000]
    article.status = "published" if approve else "rejected"
    article.published_at = _now() if approve else article.published_at
    article.updated_by, article.updated_at = user.id, _now()
    _version(db, article, user, ("Approved: " if approve else "Rejected: ") + note)
    db.add(AuditEvent(organization_id=organization_id, actor_user_id=user.id,
        action="knowledge_base.article.approved" if approve else "knowledge_base.article.rejected",
        resource_type="knowledge_base_article", resource_id=str(article.id), detail=note[:500]))
    db.commit()
    return {"id": article.id, "status": article.status, "decision": approval.decision}


@router.post("/articles/{article_id}/approve")
def approve_organization_article(article_id: int, payload: ReviewIn,
                                 membership=Depends(active_membership),
                                 user: User = Depends(current_user), db: Session = Depends(get_db)):
    if membership.role != "org_admin":
        raise HTTPException(403, "Organisation administrator permission required")
    article = _org_article(db, article_id, membership, include_draft=True)
    approval = db.query(KnowledgeArticleApproval).filter_by(
        article_id=article.id, organization_id=membership.organization_id, decision="pending"
    ).order_by(KnowledgeArticleApproval.id.desc()).with_for_update().first()
    if not approval:
        raise HTTPException(404, "Pending article review not found")
    return _decide(db, article, approval, user, True, payload.note, membership.organization_id)


@router.post("/articles/{article_id}/reject")
def reject_organization_article(article_id: int, payload: ReviewIn,
                                membership=Depends(active_membership),
                                user: User = Depends(current_user), db: Session = Depends(get_db)):
    if membership.role != "org_admin":
        raise HTTPException(403, "Organisation administrator permission required")
    article = _org_article(db, article_id, membership, include_draft=True)
    approval = db.query(KnowledgeArticleApproval).filter_by(
        article_id=article.id, organization_id=membership.organization_id, decision="pending"
    ).order_by(KnowledgeArticleApproval.id.desc()).with_for_update().first()
    if not approval:
        raise HTTPException(404, "Pending article review not found")
    return _decide(db, article, approval, user, False, payload.note, membership.organization_id)


@router.post("/platform/articles/{article_id}/approve")
def approve_platform_article(article_id: int, payload: ReviewIn,
                             user: User = Depends(require_root_superadmin), db: Session = Depends(get_db)):
    article = _platform_article(db, article_id)
    approval = db.query(KnowledgeArticleApproval).filter_by(
        article_id=article.id, organization_id=article.organization_id, decision="pending"
    ).order_by(KnowledgeArticleApproval.id.desc()).with_for_update().first()
    if not approval:
        raise HTTPException(404, "Pending article review not found")
    return _decide(db, article, approval, user, True, payload.note, article.organization_id)


@router.post("/platform/articles/{article_id}/reject")
def reject_platform_article(article_id: int, payload: ReviewIn,
                            user: User = Depends(require_root_superadmin), db: Session = Depends(get_db)):
    article = _platform_article(db, article_id)
    approval = db.query(KnowledgeArticleApproval).filter_by(
        article_id=article.id, organization_id=article.organization_id, decision="pending"
    ).order_by(KnowledgeArticleApproval.id.desc()).with_for_update().first()
    if not approval:
        raise HTTPException(404, "Pending article review not found")
    return _decide(db, article, approval, user, False, payload.note, article.organization_id)


@router.post("/platform/articles/{article_id}/publish")
def publish_platform_article(article_id: int, payload: ReviewIn,
                             user: User = Depends(require_root_superadmin),
                             db: Session = Depends(get_db)):
    """Root Superadmin directly publishes platform knowledge; no second approver is required."""
    article = _platform_article(db, article_id)
    if article.status == "published":
        return {"id": article.id, "status": "published", "decision": "already_published"}
    if article.status not in ("draft", "pending_review", "rejected"):
        raise HTTPException(409, "This article cannot be published from its current state")
    now = _now()
    pending = (db.query(KnowledgeArticleApproval)
        .filter_by(article_id=article.id, decision="pending")
        .with_for_update().all())
    for approval in pending:
        approval.reviewed_by, approval.reviewed_at = user.id, now
        approval.decision, approval.review_note = "approved", payload.note[:1000]
    db.add(KnowledgeArticleApproval(article_id=article.id, organization_id=article.organization_id,
        submitted_by=user.id, reviewed_by=user.id, reviewed_at=now,
        decision="approved", review_note=payload.note[:1000]))
    article.status, article.published_at = "published", now
    article.updated_by, article.updated_at = user.id, now
    _version(db, article, user, "Published directly by Root Superadmin: " + payload.note)
    db.add(AuditEvent(organization_id=None, actor_user_id=user.id,
        action="knowledge_base.platform_article.approved_and_published", resource_type="knowledge_base_article",
        resource_id=str(article.id), detail=payload.note[:500]))
    db.commit()
    return {"id": article.id, "status": article.status, "decision": "approved"}


@router.post("/platform/articles/bulk-approve")
def bulk_approve_platform_articles(payload: BulkReviewIn,
                                  user: User = Depends(require_root_superadmin),
                                  db: Session = Depends(get_db)):
    """Atomically publish selected drafts/review items directly as Root Superadmin."""
    ids = list(dict.fromkeys(payload.article_ids))
    if not ids:
        raise HTTPException(422, "Select at least one article")
    articles = (db.query(KnowledgeBaseArticle)
        .filter(KnowledgeBaseArticle.id.in_(ids),
                KnowledgeBaseArticle.audience.in_(["platform_public", "platform_internal", "developer", "organization"]),
                KnowledgeBaseArticle.organization_id.is_(None),
                KnowledgeBaseArticle.status.in_(["draft", "pending_review", "rejected"]))
        .with_for_update().all())
    if len(articles) != len(ids):
        raise HTTPException(409, "One or more selected articles are unavailable or already published; nothing was published")
    now = _now()
    pending = (db.query(KnowledgeArticleApproval)
        .filter(KnowledgeArticleApproval.article_id.in_(ids), KnowledgeArticleApproval.decision == "pending")
        .with_for_update().all())
    for approval in pending:
        approval.reviewed_by, approval.reviewed_at = user.id, now
        approval.decision, approval.review_note = "approved", payload.note[:1000]
    for row in articles:
        db.add(KnowledgeArticleApproval(article_id=row.id, organization_id=row.organization_id,
            submitted_by=user.id, reviewed_by=user.id, reviewed_at=now,
            decision="approved", review_note=payload.note[:1000]))
        row.status, row.published_at = "published", now
        row.updated_by, row.updated_at = user.id, now
        _version(db, row, user, "Published directly by Root Superadmin: " + payload.note)
        db.add(AuditEvent(organization_id=None, actor_user_id=user.id,
            action="knowledge_base.platform_article.approved_and_published", resource_type="knowledge_base_article",
            resource_id=str(row.id), detail=payload.note[:500]))
    db.commit()
    return {"published_count": len(articles), "article_ids": ids, "status": "published"}


@router.post("/articles/{article_id}/sources", status_code=201)
def add_organization_source(article_id: int, payload: SourceIn,
                            membership=Depends(active_membership),
                            user: User = Depends(current_user), db: Session = Depends(get_db)):
    if membership.role != "org_admin":
        raise HTTPException(403, "Organisation administrator permission required")
    article = _org_article(db, article_id, membership, include_draft=True)
    _validate_source(payload)
    row = KnowledgeArticleSource(article_id=article.id, label=payload.label,
        source_type=payload.source_type, source_reference=payload.source_reference,
        excerpt=payload.excerpt, created_by=user.id)
    db.add(row)
    db.add(AuditEvent(organization_id=membership.organization_id, actor_user_id=user.id,
        action="knowledge_base.source.added", resource_type="knowledge_base_article",
        resource_id=str(article.id), detail=payload.label))
    db.commit(); db.refresh(row)
    return {"id": row.id, "label": row.label, "source_type": row.source_type,
            "source_reference": row.source_reference, "excerpt": row.excerpt}


@router.get("/articles/{article_id}/sources")
def list_organization_sources(article_id: int, membership=Depends(active_membership),
                              user: User = Depends(current_user), db: Session = Depends(get_db)):
    article = _org_article(db, article_id, membership, include_draft=True)
    rows = db.query(KnowledgeArticleSource).filter_by(article_id=article.id).all()
    return [{"id": x.id, "label": x.label, "source_type": x.source_type,
             "source_reference": x.source_reference, "excerpt": x.excerpt} for x in rows]


@router.post("/articles/{article_id}/attachments", status_code=201)
def link_organization_attachment(article_id: int, payload: AttachmentIn,
                                 membership=Depends(active_membership),
                                 user: User = Depends(current_user), db: Session = Depends(get_db)):
    if membership.role != "org_admin":
        raise HTTPException(403, "Organisation administrator permission required")
    article = _org_article(db, article_id, membership, include_draft=True)
    if article.organization_id is None:
        raise HTTPException(403, "Only Root Superadmin can attach media to a shared organization manual")
    file = db.execute(text("SELECT name, content_type, size_bytes, sha256, scan_status, is_folder, deleted_at FROM managed_files WHERE id=:file_id AND organization_id=:organization_id"),
        {"file_id": payload.managed_file_id, "organization_id": membership.organization_id}).mappings().first()
    if not file or file["deleted_at"] is not None or file["is_folder"]:
        raise HTTPException(404, "Managed document not found in this organisation")
    if file["scan_status"] != "clean":
        raise HTTPException(409, "Only malware-scanned clean documents can be attached")
    row = KnowledgeArticleAttachment(article_id=article.id, managed_file_id=payload.managed_file_id,
        filename=file["name"], content_type=file["content_type"], byte_size=file["size_bytes"],
        checksum_sha256=file["sha256"], scan_status=file["scan_status"], created_by=user.id)
    db.add(row)
    db.add(AuditEvent(organization_id=membership.organization_id, actor_user_id=user.id,
        action="knowledge_base.attachment.linked", resource_type="knowledge_base_article",
        resource_id=str(article.id), detail=f"managed_file_id={payload.managed_file_id}"))
    db.commit(); db.refresh(row)
    return {"id": row.id, "filename": row.filename, "scan_status": row.scan_status,
            "managed_file_id": row.managed_file_id}


@router.get("/articles/{article_id}/attachments")
def list_organization_attachments(article_id: int, membership=Depends(active_membership),
                                  user: User = Depends(current_user), db: Session = Depends(get_db)):
    article = _org_article(db, article_id, membership, include_draft=True)
    rows = db.query(KnowledgeArticleAttachment).filter_by(article_id=article.id).all()
    return [{"id": x.id, "filename": x.filename, "content_type": x.content_type,
             "byte_size": x.byte_size, "scan_status": x.scan_status,
             "managed_file_id": x.managed_file_id} for x in rows]


@router.get("/organization/articles/{article_id}/attachments/{attachment_id}/download")
def download_global_organization_attachment(article_id: int, attachment_id: int,
                                           membership=Depends(active_membership),
                                           user: User = Depends(current_user),
                                           db: Session = Depends(get_db)):
    article = _org_article(db, article_id, membership, include_draft=False)
    row = db.query(KnowledgeArticleAttachment).filter_by(
        id=attachment_id, article_id=article.id, scan_status="clean"
    ).first()
    if not row or not row.object_key:
        raise HTTPException(404, "Organization knowledge attachment not found")
    try:
        safe_name = "".join(ch if (ch.isalnum() or ch in "._ -") else "_" for ch in (row.filename or "attachment")).strip()[:150] or "attachment"
        url = _s3().generate_presigned_url("get_object", Params={
            "Bucket": settings.s3_bucket,
            "Key": row.object_key,
            "ResponseContentDisposition": f'attachment; filename="{safe_name}"',
            "ResponseContentType": "application/octet-stream",
        }, ExpiresIn=300)
    except Exception as exc:
        raise HTTPException(502, "Private object storage could not issue a download link") from exc
    return {"url": url, "filename": row.filename, "content_type": row.content_type,
            "expires_in_seconds": 300}


@router.post("/articles/{article_id}/feedback", status_code=201)
def feedback_organization_article(article_id: int, payload: FeedbackIn,
                                  membership=Depends(active_membership),
                                  user: User = Depends(current_user), db: Session = Depends(get_db)):
    article = _org_article(db, article_id, membership, include_draft=False)
    row = KnowledgeArticleFeedback(article_id=article.id, article_title=article.title,
        organization_id=membership.organization_id, user_id=user.id,
        rating=payload.rating, comment=payload.comment,
        evidence_reference=payload.evidence_reference)
    db.add(row)
    db.add(AuditEvent(organization_id=membership.organization_id, actor_user_id=user.id,
        action="knowledge_base.feedback.submitted", resource_type="knowledge_article_feedback",
        resource_id="pending", detail=f"article_id={article.id}; rating={payload.rating}"))
    db.commit(); db.refresh(row)
    return {"id": row.id, "status": row.status}


@router.get("/platform/articles/{article_id}/sources")
def list_platform_sources(article_id: int, user: User = Depends(require_root_superadmin),
                           db: Session = Depends(get_db)):
    article = _platform_article(db, article_id)
    rows = db.query(KnowledgeArticleSource).filter_by(article_id=article.id).all()
    return [{"id": x.id, "label": x.label, "source_type": x.source_type,
             "source_reference": x.source_reference, "excerpt": x.excerpt} for x in rows]


@router.post("/platform/articles/{article_id}/sources", status_code=201)
def add_platform_source(article_id: int, payload: SourceIn,
                        user: User = Depends(require_root_superadmin), db: Session = Depends(get_db)):
    article = _platform_article(db, article_id)
    _validate_source(payload)
    row = KnowledgeArticleSource(article_id=article.id, label=payload.label,
        source_type=payload.source_type, source_reference=payload.source_reference,
        excerpt=payload.excerpt, created_by=user.id)
    db.add(row)
    db.add(AuditEvent(organization_id=None, actor_user_id=user.id,
        action="knowledge_base.platform_source.added", resource_type="knowledge_base_article",
        resource_id=str(article.id), detail=payload.label))
    db.commit(); db.refresh(row)
    return {"id": row.id, "label": row.label, "source_reference": row.source_reference}


@router.post("/platform/articles/{article_id}/attachments", status_code=201)
async def upload_platform_attachment(article_id: int, file: UploadFile = File(...),
                                     user: User = Depends(require_root_superadmin),
                                     db: Session = Depends(get_db)):
    article = _platform_article(db, article_id)
    data = await file.read(MAX_FILE_BYTES + 1)
    if not data or len(data) > MAX_FILE_BYTES:
        raise HTTPException(413, "Knowledge attachments must be between 1 byte and 20 MB")
    filename = (file.filename or "knowledge-document").replace("\\", "/").split("/")[-1].strip()[:255]
    if not filename or filename in {".", ".."}:
        raise HTTPException(422, "A valid attachment filename is required")
    content_type = (file.content_type or "application/octet-stream").lower()[:120]
    allowed = {
        ".pdf": {"application/pdf"},
        ".txt": {"text/plain"},
        ".md": {"text/markdown", "text/plain", "application/octet-stream"},
        ".csv": {"text/csv", "application/csv", "text/plain"},
        ".docx": {"application/vnd.openxmlformats-officedocument.wordprocessingml.document"},
        ".xlsx": {"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"},
        ".pptx": {"application/vnd.openxmlformats-officedocument.presentationml.presentation"},
        ".png": {"image/png"},
        ".jpg": {"image/jpeg"},
        ".jpeg": {"image/jpeg"},
        ".webp": {"image/webp"},
        ".mp4": {"video/mp4"},
        ".webm": {"video/webm"},
    }
    suffix = Path(filename).suffix.lower()
    if suffix not in allowed or content_type not in allowed[suffix]:
        raise HTTPException(415, "Supported attachments: PDF, TXT, Markdown, CSV, DOCX, XLSX, PPTX, PNG, JPEG, WebP, MP4 and WebM")
    signatures = {
        ".png": data.startswith(b"\x89PNG\r\n\x1a\n"),
        ".jpg": data.startswith(b"\xff\xd8\xff"),
        ".jpeg": data.startswith(b"\xff\xd8\xff"),
        ".webp": len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP",
        ".mp4": len(data) >= 12 and b"ftyp" in data[4:12],
        ".webm": data.startswith(b"\x1a\x45\xdf\xa3"),
    }
    if suffix in signatures and not signatures[suffix]:
        raise HTTPException(415, "The uploaded file signature does not match its media type")
    _scan(data)
    digest = hashlib.sha256(data).hexdigest()
    key = f"platform/knowledge/{article.id}/{uuid.uuid4().hex}"
    client = _s3()
    try:
        client.put_object(Bucket=settings.s3_bucket, Key=key, Body=data, ContentType=content_type,
                          Metadata={"sha256": digest, "article-id": str(article.id)})
    except Exception as exc:
        raise HTTPException(502, "Private object storage rejected the knowledge attachment") from exc
    row = KnowledgeArticleAttachment(article_id=article.id, managed_file_id=None,
        object_key=key, filename=filename, content_type=content_type, byte_size=len(data),
        checksum_sha256=digest, scan_status="clean", created_by=user.id)
    db.add(row)
    db.add(AuditEvent(organization_id=None, actor_user_id=user.id,
        action="knowledge_base.platform_attachment.uploaded", resource_type="knowledge_base_article",
        resource_id=str(article.id), detail=f"filename={filename}; sha256={digest}"))
    try:
        db.commit(); db.refresh(row)
    except Exception:
        db.rollback()
        try:
            client.delete_object(Bucket=settings.s3_bucket, Key=key)
        except Exception:
            pass
        raise
    return {"id": row.id, "filename": row.filename, "content_type": row.content_type,
            "byte_size": row.byte_size, "scan_status": row.scan_status, "sha256": row.checksum_sha256}


@router.get("/platform/articles/{article_id}/attachments")
def list_platform_attachments(article_id: int, user: User = Depends(require_root_superadmin),
                              db: Session = Depends(get_db)):
    article = _platform_article(db, article_id)
    rows = db.query(KnowledgeArticleAttachment).filter_by(article_id=article.id).all()
    return [{"id": x.id, "filename": x.filename, "content_type": x.content_type,
             "byte_size": x.byte_size, "scan_status": x.scan_status} for x in rows]


@router.get("/platform/articles/{article_id}/attachments/{attachment_id}/download")
def download_platform_attachment(article_id: int, attachment_id: int,
                                 user: User = Depends(require_root_superadmin),
                                 db: Session = Depends(get_db)):
    article = _platform_article(db, article_id)
    row = db.query(KnowledgeArticleAttachment).filter_by(id=attachment_id, article_id=article.id).first()
    if not row or not row.object_key or row.scan_status != "clean":
        raise HTTPException(404, "Platform knowledge attachment not found")
    try:
        safe_name = "".join(ch if (ch.isalnum() or ch in "._ -") else "_" for ch in (row.filename or "attachment")).strip()[:150] or "attachment"
        url = _s3().generate_presigned_url("get_object", Params={
            "Bucket": settings.s3_bucket,
            "Key": row.object_key,
            "ResponseContentDisposition": f'attachment; filename="{safe_name}"',
            "ResponseContentType": "application/octet-stream",
        }, ExpiresIn=300)
    except Exception as exc:
        raise HTTPException(502, "Private object storage could not issue a download link") from exc
    return {"url": url, "filename": row.filename, "expires_in_seconds": 300}


class FeedbackReviewIn(BaseModel):
    status: Literal["open", "triaged", "resolved", "dismissed"]
    note: str = Field(default="", max_length=1000)


@router.get("/platform/feedback")
def list_platform_feedback(user: User = Depends(require_root_superadmin),
                           db: Session = Depends(get_db)):
    rows = (db.query(KnowledgeArticleFeedback)
        .order_by(KnowledgeArticleFeedback.created_at.desc())
        .limit(500).all())
    return [{
        "id": feedback.id, "article_id": feedback.article_id, "article_title": feedback.article_title,
        "organization_id": feedback.organization_id, "user_id": feedback.user_id,
        "rating": feedback.rating, "comment": feedback.comment,
        "evidence_reference": feedback.evidence_reference, "status": feedback.status,
        "created_at": feedback.created_at.isoformat(),
    } for feedback in rows]


@router.patch("/platform/feedback/{feedback_id}")
def review_platform_feedback(feedback_id: int, payload: FeedbackReviewIn,
                             user: User = Depends(require_root_superadmin),
                             db: Session = Depends(get_db)):
    row = db.query(KnowledgeArticleFeedback).filter_by(id=feedback_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Knowledge feedback not found")
    previous = row.status
    row.status = payload.status
    db.add(AuditEvent(organization_id=row.organization_id, actor_user_id=user.id,
        action="knowledge_base.feedback.reviewed", resource_type="knowledge_article_feedback",
        resource_id=str(row.id), detail=f"{previous}->{payload.status}; {payload.note}"[:500]))
    db.commit()
    return {"id": row.id, "status": row.status}



@router.get("/managed-files")
def list_attachable_organization_files(membership=Depends(active_membership),
                                      user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.execute(text("""
        SELECT id, name, content_type, size_bytes, sha256
        FROM managed_files
        WHERE organization_id = :organization_id
          AND deleted_at IS NULL AND is_folder = false AND scan_status = 'clean'
        ORDER BY created_at DESC LIMIT 200
    """), {"organization_id": membership.organization_id}).mappings().all()
    return [{"id": row["id"], "name": row["name"], "content_type": row["content_type"],
             "size_bytes": row["size_bytes"], "sha256": row["sha256"]} for row in rows]



@router.post("/platform/feedback/{feedback_id}/correction", status_code=201)
def create_correction_from_feedback(feedback_id: int, payload: ReviewIn,
                                    user: User = Depends(require_root_superadmin),
                                    db: Session = Depends(get_db)):
    feedback = db.query(KnowledgeArticleFeedback).filter_by(id=feedback_id).with_for_update().first()
    if not feedback:
        raise HTTPException(404, "Knowledge feedback not found")
    if not feedback.evidence_reference.strip():
        raise HTTPException(422, "Evidence reference is required before creating a correction candidate")
    existing_candidates = db.query(KnowledgeBaseArticle).filter_by(
        audience="platform_internal", category="ai-correction"
    ).all()
    feedback_tag = "feedback:" + str(feedback.id)
    if any(feedback_tag in (candidate.tags or []) for candidate in existing_candidates):
        raise HTTPException(409, "A correction candidate already exists for this feedback")
    candidate = KnowledgeBaseArticle(
        organization_id=None, audience="platform_internal", title=("Correction: " + feedback.article_title)[:180],
        summary=("Evidence-backed correction from organisation feedback. " + feedback.comment)[:500],
        content=("Proposed correction requires source review.\n\nReader feedback:\n" + feedback.comment +
                 "\n\nEvidence reference:\n" + feedback.evidence_reference +
                 "\n\nReviewer note:\n" + payload.note)[:50000],
        category="ai-correction", tags=["feedback:" + str(feedback.id), "source-article:" + str(feedback.article_id)],
        status="draft", created_by=user.id, updated_by=user.id,
    )
    db.add(candidate); db.flush()
    db.add(KnowledgeArticleVersion(article_id=candidate.id, version_number=1,
        snapshot={"title":candidate.title,"summary":candidate.summary,"content":candidate.content,
                  "category":candidate.category,"tags":candidate.tags,"audience":candidate.audience,"status":"draft"},
        change_note="Created from evidence-backed reader feedback", created_by=user.id))
    db.add(KnowledgeArticleSource(article_id=candidate.id, label="Reader-submitted evidence",
        source_type="document", source_reference=feedback.evidence_reference[:1000],
        excerpt=feedback.comment[:2000], created_by=user.id))
    feedback.status = "triaged"
    db.add(AuditEvent(organization_id=None, actor_user_id=user.id,
        action="knowledge_base.correction.created_from_feedback", resource_type="knowledge_base_article",
        resource_id=str(candidate.id), detail=f"feedback_id={feedback.id}; source_article_id={feedback.article_id}"))
    db.commit()
    return {"id": candidate.id, "status": candidate.status, "approval_endpoint": f"/api/v1/knowledge-base/platform/corrections/{candidate.id}/approve"}



@router.get("/public/articles/{article_id}/sources")
def list_public_article_sources(article_id: int, db: Session = Depends(get_db)):
    article = db.query(KnowledgeBaseArticle).filter_by(
        id=article_id, organization_id=None, audience="platform_public", status="published"
    ).first()
    if not article:
        raise HTTPException(404, "Public knowledge article not found")
    rows = db.query(KnowledgeArticleSource).filter_by(article_id=article.id).all()
    return [{"id": x.id, "label": x.label, "source_type": x.source_type,
             "source_reference": x.source_reference, "excerpt": x.excerpt} for x in rows]





@router.get("/developer/articles/{article_id}/versions")
def list_developer_article_versions(article_id: int, membership=Depends(active_membership),
                                    user: User = Depends(current_user), db: Session = Depends(get_db)):
    if membership.role != "developer":
        raise HTTPException(403, "Developer knowledge access is required")
    article = db.query(KnowledgeBaseArticle).filter_by(
        id=article_id, organization_id=None, audience="developer", status="published"
    ).first()
    if not article:
        raise HTTPException(404, "Developer knowledge article not found")
    rows = db.query(KnowledgeArticleVersion).filter_by(article_id=article.id).order_by(
        KnowledgeArticleVersion.version_number.desc()).all()
    return [{"id": x.id, "version": x.version_number, "snapshot": x.snapshot,
             "change_note": x.change_note, "created_at": x.created_at.isoformat()} for x in rows]


@router.get("/developer/articles/{article_id}/sources")
def list_developer_article_sources(article_id: int, membership=Depends(active_membership),
                                   user: User = Depends(current_user), db: Session = Depends(get_db)):
    if membership.role != "developer":
        raise HTTPException(403, "Developer knowledge access is required")
    article = db.query(KnowledgeBaseArticle).filter_by(
        id=article_id, organization_id=None, audience="developer", status="published"
    ).first()
    if not article:
        raise HTTPException(404, "Developer knowledge article not found")
    rows = db.query(KnowledgeArticleSource).filter_by(article_id=article.id).all()
    return [{"id": x.id, "label": x.label, "source_type": x.source_type,
             "source_reference": x.source_reference, "excerpt": x.excerpt} for x in rows]



@router.get("/public/articles/{article_id}/attachments")
def list_public_article_attachments(article_id: int, db: Session = Depends(get_db)):
    article = db.query(KnowledgeBaseArticle).filter_by(
        id=article_id, organization_id=None, audience="platform_public", status="published"
    ).first()
    if not article:
        raise HTTPException(404, "Public knowledge article not found")
    rows = db.query(KnowledgeArticleAttachment).filter_by(article_id=article.id, scan_status="clean").all()
    return [{"id": x.id, "filename": x.filename, "content_type": x.content_type,
             "byte_size": x.byte_size} for x in rows]


@router.get("/public/articles/{article_id}/attachments/{attachment_id}/download")
def download_public_article_attachment(article_id: int, attachment_id: int, db: Session = Depends(get_db)):
    article = db.query(KnowledgeBaseArticle).filter_by(
        id=article_id, organization_id=None, audience="platform_public", status="published"
    ).first()
    if not article:
        raise HTTPException(404, "Public knowledge article not found")
    row = db.query(KnowledgeArticleAttachment).filter_by(
        id=attachment_id, article_id=article.id, scan_status="clean"
    ).first()
    if not row or not row.object_key:
        raise HTTPException(404, "Public knowledge attachment not found")
    try:
        url = _s3().generate_presigned_url("get_object", Params={
            "Bucket": settings.s3_bucket, "Key": row.object_key,
        }, ExpiresIn=300)
    except Exception as exc:
        raise HTTPException(502, "Private object storage could not issue a download link") from exc
    return {"url": url, "filename": row.filename, "expires_in_seconds": 300}


@router.get("/developer/articles/{article_id}/attachments")
def list_developer_article_attachments(article_id: int, membership=Depends(active_membership),
                                       user: User = Depends(current_user), db: Session = Depends(get_db)):
    if membership.role != "developer":
        raise HTTPException(403, "Developer knowledge access is required")
    article = db.query(KnowledgeBaseArticle).filter_by(
        id=article_id, organization_id=None, audience="developer", status="published"
    ).first()
    if not article:
        raise HTTPException(404, "Developer knowledge article not found")
    rows = db.query(KnowledgeArticleAttachment).filter_by(article_id=article.id, scan_status="clean").all()
    return [{"id": x.id, "filename": x.filename, "content_type": x.content_type,
             "byte_size": x.byte_size} for x in rows]


@router.get("/developer/articles/{article_id}/attachments/{attachment_id}/download")
def download_developer_article_attachment(article_id: int, attachment_id: int,
                                          membership=Depends(active_membership),
                                          user: User = Depends(current_user), db: Session = Depends(get_db)):
    if membership.role != "developer":
        raise HTTPException(403, "Developer knowledge access is required")
    article = db.query(KnowledgeBaseArticle).filter_by(
        id=article_id, organization_id=None, audience="developer", status="published"
    ).first()
    if not article:
        raise HTTPException(404, "Developer knowledge article not found")
    row = db.query(KnowledgeArticleAttachment).filter_by(
        id=attachment_id, article_id=article.id, scan_status="clean"
    ).first()
    if not row or not row.object_key:
        raise HTTPException(404, "Developer knowledge attachment not found")
    try:
        url = _s3().generate_presigned_url("get_object", Params={
            "Bucket": settings.s3_bucket, "Key": row.object_key,
        }, ExpiresIn=300)
    except Exception as exc:
        raise HTTPException(502, "Private object storage could not issue a download link") from exc
    return {"url": url, "filename": row.filename, "expires_in_seconds": 300}
