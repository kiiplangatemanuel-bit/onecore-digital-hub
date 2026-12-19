"""Internal OneCore client intake, quotations and independent delivery tracking.

These records are company-owned workflow records. They never create customer
organisations, tenant memberships, or customer portal accounts.
"""
from datetime import datetime, timezone
from typing import Literal
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, HttpUrl
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import AuditEvent, PortalWorkflowRecord, User
from app.core.security import require_platform_permission

router = APIRouter(tags=["OneCore internal client delivery"])
PORTAL = "onecore_internal_delivery"
KINDS = {"client", "quotation", "delivery"}
STATUSES = {
    "client": {"active", "inactive"},
    "quotation": {"received", "reviewing", "drafting", "submitted", "accepted", "declined", "cancelled"},
    "delivery": {"planned", "repository_selected", "customizing", "testing", "ready_for_deployment", "deployed", "handed_over", "support", "blocked"},
}


class RecordIn(BaseModel):
    kind: Literal["client", "quotation", "delivery"]
    payload: dict = Field(min_length=1)


class RecordPatch(BaseModel):
    payload: dict | None = None
    status: str | None = Field(default=None, min_length=2, max_length=40)


def _query(db: Session, kind: str | None = None):
    q = db.query(PortalWorkflowRecord).filter_by(
        portal_key=PORTAL, organization_id=None
    )
    return q.filter_by(record_type=kind) if kind else q


def _out(row: PortalWorkflowRecord):
    payload = row.payload if isinstance(row.payload, dict) else {}
    return {
        "id": row.id, "kind": row.record_type, "status": row.status,
        "payload": payload, "created_at": row.created_at.isoformat(),
        "updated_at": row.updated_at.isoformat(), "created_by_user_id": row.owner_user_id,
    }


def _audit(db: Session, user: User, row: PortalWorkflowRecord, action: str, detail: str = ""):
    db.add(AuditEvent(
        organization_id=None, actor_user_id=user.id, action=action,
        resource_type=f"onecore_internal_{row.record_type}",
        resource_id=str(row.id), detail=detail[:500],
    ))


def _validate_payload(kind: str, payload: dict):
    required = {
        "client": ("name", "primary_contact"),
        "quotation": ("client_id", "product", "request_summary", "source_reference"),
        "delivery": ("client_id", "quotation_id", "product", "scope", "frontend_repository", "backend_repository"),
    }[kind]
    missing = [key for key in required if not str(payload.get(key, "")).strip()]
    if missing:
        raise HTTPException(422, f"Missing required fields: {', '.join(missing)}")
    if kind == "delivery":
        # Repository references and deployment URLs are metadata only. Never store credentials.
        forbidden = {"password", "secret", "token", "api_key", "private_key", "credential"}
        if any(any(word in str(key).lower() for word in forbidden) for key in payload):
            raise HTTPException(422, "Do not store secrets or credentials in delivery records")
        for key in ("frontend_repository", "backend_repository"):
            if len(str(payload[key])) > 500:
                raise HTTPException(422, f"{key} is too long")


@router.get("/api/v1/admin/internal-delivery")
def list_internal_delivery(
    kind: str | None = None,
    user: User = Depends(require_platform_permission("legal_documents.manage")),
    db: Session = Depends(get_db),
):
    if kind and kind not in KINDS:
        raise HTTPException(422, "Unknown record kind")
    rows = _query(db, kind).order_by(PortalWorkflowRecord.updated_at.desc()).limit(1000).all()
    return [_out(row) for row in rows]


@router.post("/api/v1/admin/internal-delivery", status_code=201)
def create_internal_delivery(
    data: RecordIn,
    user: User = Depends(require_platform_permission("legal_documents.manage")),
    db: Session = Depends(get_db),
):
    payload = dict(data.payload)
    _validate_payload(data.kind, payload)
    status = payload.pop("status", "active" if data.kind == "client" else "received" if data.kind == "quotation" else "planned")
    if status not in STATUSES[data.kind]:
        raise HTTPException(422, "Invalid initial status")
    payload["record_key"] = str(uuid.uuid4())
    payload["created_by_user_id"] = user.id
    row = PortalWorkflowRecord(
        portal_key=PORTAL, record_type=data.kind, organization_id=None,
        owner_user_id=user.id, visibility="private", status=status, payload=payload,
    )
    db.add(row)
    db.flush()
    _audit(db, user, row, f"internal_delivery.{data.kind}.created", f"status={status}")
    db.commit()
    db.refresh(row)
    return _out(row)


@router.patch("/api/v1/admin/internal-delivery/{record_id}")
def update_internal_delivery(
    record_id: int,
    data: RecordPatch,
    user: User = Depends(require_platform_permission("legal_documents.manage")),
    db: Session = Depends(get_db),
):
    row = _query(db).filter_by(id=record_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Internal OneCore record not found")
    if data.status is not None:
        if data.status not in STATUSES[row.record_type]:
            raise HTTPException(422, "Invalid status for this record type")
        row.status = data.status
    if data.payload is not None:
        current = row.payload if isinstance(row.payload, dict) else {}
        merged = {**current, **data.payload}
        _validate_payload(row.record_type, merged)
        row.payload = merged
    row.updated_at = datetime.now(timezone.utc)
    _audit(db, user, row, f"internal_delivery.{row.record_type}.updated", f"status={row.status}")
    db.commit()
    db.refresh(row)
    return _out(row)
