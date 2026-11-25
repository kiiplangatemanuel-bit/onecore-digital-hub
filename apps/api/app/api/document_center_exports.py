"""Authenticated document register search, inline preview and bounded bulk export.

This router intentionally delegates rendering and access checks to the existing
Document Centre implementation. It does not introduce a second storage model.
"""
from datetime import datetime, timezone
from io import BytesIO
import re
import zipfile

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api import document_center as core
from app.core.authorization import can_access_branch, require_permission
from app.core.database import get_db
from app.core.models import AuditEvent, Record, User
from app.core.security import current_user
from app.core.tenancy import active_membership

router = APIRouter(tags=["document centre exports"])


class BulkExportIn(BaseModel):
    document_ids: list[int] = Field(min_length=1, max_length=25)


MAX_BULK_EXPORT_BYTES = 50 * 1024 * 1024


def _check_bulk_export_size(total_bytes: int) -> None:
    if total_bytes > MAX_BULK_EXPORT_BYTES:
        raise HTTPException(413, "Bulk PDF export exceeds the 50 MB safety limit")


def _visible_document(db, membership, user, document_id):
    row = core._record(db, membership, document_id, core.DOCUMENT_TYPE)
    core._require_document_access(membership, user, row)
    if not can_access_branch(membership, row.branch_id):
        raise HTTPException(404, "Document not found")
    return row


def _audit(db, membership, user, action, resource_id, detail=""):
    db.add(AuditEvent(
        actor_user_id=user.id, organization_id=membership.organization_id,
        action=action, resource_type="document", resource_id=str(resource_id),
        detail=str(detail)[:500],
    ))


@router.get("/search")
def search_documents(
    q: str = Query(default="", max_length=120),
    category: str | None = Query(default=None, max_length=80),
    status: str | None = Query(default=None, max_length=40),
    branch_id: str | None = Query(default=None, max_length=100),
    created_from: datetime | None = None,
    created_to: datetime | None = None,
    page: int = Query(default=1, ge=1, le=10000),
    page_size: int = Query(default=25, ge=1, le=100),
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Search only records the caller is allowed to see; paginate after authorization."""
    require_permission(membership, "read")
    if created_from and created_from.tzinfo is None:
        created_from = created_from.replace(tzinfo=timezone.utc)
    if created_to and created_to.tzinfo is None:
        created_to = created_to.replace(tzinfo=timezone.utc)
    if created_from and created_to and created_from > created_to:
        raise HTTPException(422, "created_from must be earlier than created_to")
    if branch_id and not can_access_branch(membership, branch_id):
        raise HTTPException(404, "Branch not found")
    rows = db.query(Record).filter_by(
        organization_id=membership.organization_id,
        module_key=core.DOCUMENT_MODULE, record_type=core.DOCUMENT_TYPE,
    ).order_by(Record.id.desc()).limit(2000).all()
    needle = q.strip().casefold()
    visible = []
    for row in rows:
        if not can_access_branch(membership, row.branch_id):
            continue
        if branch_id and str(row.branch_id or "") != branch_id:
            continue
        try:
            core._require_document_access(membership, user, row)
        except HTTPException:
            continue
        data = row.data or {}
        if category and data.get("category") != category:
            continue
        if status and data.get("status") != status:
            continue
        created_at = row.created_at
        if created_at and created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)
        if created_from and (not created_at or created_at < created_from):
            continue
        if created_to and (not created_at or created_at > created_to):
            continue
        if needle and needle not in " ".join([
            str(data.get("title", "")), str(data.get("category", "")),
            str(data.get("document_key", "")),
        ]).casefold():
            continue
        visible.append(row)
    total = len(visible)
    start = (page - 1) * page_size
    return {
        "items": [core._document_view(row) for row in visible[start:start + page_size]],
        "page": page, "page_size": page_size, "total": total,
        "has_more": start + page_size < total,
    }


@router.get("/{document_id}/preview")
def preview_document_pdf(
    document_id: int,
    purpose: str = Query(default="preview", max_length=12),
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Return the same tenant-branded PDF as download, displayed inline."""
    require_permission(membership, "read")
    if purpose not in {"preview", "print"}:
        raise HTTPException(422, "purpose must be preview or print")
    row = _visible_document(db, membership, user, document_id)
    if (row.data or {}).get("status") not in {"published", "in_review"}:
        raise HTTPException(409, "Only reviewed or published documents can be previewed")
    response = core.download_document_pdf(document_id, membership, user, db)
    response.headers["Content-Disposition"] = response.headers.get(
        "Content-Disposition", "attachment; filename=document.pdf"
    ).replace("attachment;", "inline;", 1)
    response.headers["Cache-Control"] = "private, no-store"
    _audit(db, membership, user, "document.print_requested" if purpose == "print" else "document.previewed",
           row.id, "PDF print requested" if purpose == "print" else "PDF preview requested")
    db.commit()
    return response


@router.get("/{document_id}/download")
def download_document_pdf_audited(
    document_id: int,
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Authenticated PDF download with a privacy-safe audit event."""
    require_permission(membership, "read")
    row = _visible_document(db, membership, user, document_id)
    if (row.data or {}).get("status") not in {"published", "in_review"}:
        raise HTTPException(409, "Only reviewed or published documents can be downloaded")
    response = core.download_document_pdf(document_id, membership, user, db)
    _audit(db, membership, user, "document.downloaded", row.id, "PDF download requested")
    db.commit()
    return response


@router.post("/bulk-export")
async def bulk_export_documents(
    payload: BulkExportIn,
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Create a bounded ZIP only after every requested document passes authorization."""
    require_permission(membership, "read")
    if len(set(payload.document_ids)) != len(payload.document_ids):
        raise HTTPException(422, "Duplicate document IDs are not allowed")
    rows = []
    for document_id in payload.document_ids:
        row = _visible_document(db, membership, user, document_id)
        if (row.data or {}).get("status") not in {"published", "in_review"}:
            raise HTTPException(409, "Bulk export accepts only reviewed or published documents")
        rows.append(row)

    archive = BytesIO()
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        used_names = set()
        total_pdf_bytes = 0
        for row in rows:
            response = core.download_document_pdf(row.id, membership, user, db)
            chunks = []
            async for chunk in response.body_iterator:
                chunks.append(chunk if isinstance(chunk, bytes) else str(chunk).encode())
            pdf_bytes = b"".join(chunks)
            total_pdf_bytes += len(pdf_bytes)
            _check_bulk_export_size(total_pdf_bytes)
            data = row.data or {}
            stem = re.sub(r"[^A-Za-z0-9_-]+", "-", str(data.get("title", "document"))).strip("-")[:60] or "document"
            base_name = f"{stem}-v{data.get('version', 1)}.pdf"
            name = base_name
            if name.casefold() in used_names:
                name = f"{stem}-{row.id}-v{data.get('version', 1)}.pdf"
            used_names.add(name.casefold())
            bundle.writestr(name, pdf_bytes)
            _audit(db, membership, user, "document.bulk_exported", row.id, "PDF included in bounded bulk export")
    db.commit()
    archive.seek(0)
    return StreamingResponse(
        archive, media_type="application/zip",
        headers={
            "Content-Disposition": 'attachment; filename="onecore-documents.zip"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
