"""OneCore-owned client, product catalogue, quotation and delivery workflows.

These records are company-owned. They never provision customer organisations,
tenant memberships, customer accounts, or hosted customer workspaces.
"""
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Literal
import json
import re
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import AuditEvent, PortalWorkflowRecord, User
from app.core.security import require_platform_permission

router = APIRouter(tags=["OneCore internal client delivery"])
PORTAL = "onecore_delivery"
KINDS = {"client", "product", "quotation", "delivery", "activity"}
STATUSES = {
    "client": {"active", "inactive"},
    "product": {"active", "inactive"},
    "quotation": {"received", "reviewing", "drafting", "submitted", "accepted", "declined", "cancelled"},
    "delivery": {"planned", "repository_selected", "customizing", "testing", "ready_for_deployment", "deployed", "handed_over", "support", "blocked"},
    "activity": {"logged"},
}
TRANSITIONS = {
    "client": {"active": {"inactive"}, "inactive": {"active"}},
    "product": {"active": {"inactive"}, "inactive": {"active"}},
    "quotation": {
        "received": {"reviewing", "cancelled"},
        "reviewing": {"drafting", "declined", "cancelled"},
        "drafting": {"submitted", "declined", "cancelled"},
        "submitted": {"accepted", "declined", "cancelled"},
        "accepted": set(), "declined": set(), "cancelled": set(),
    },
    "activity": {},
    "delivery": {
        "planned": {"repository_selected", "blocked"},
        "repository_selected": {"customizing", "blocked"},
        "customizing": {"testing", "blocked"},
        "testing": {"customizing", "ready_for_deployment", "blocked"},
        "ready_for_deployment": {"deployed", "blocked"},
        "deployed": {"handed_over", "support"},
        "handed_over": {"support"},
        "support": {"support"},
        "blocked": {"planned", "customizing", "testing"},
    },
}
SECRET_KEY_PARTS = ("password", "secret", "token", "api_key", "private_key", "credential", "access_key")
SECRET_VALUE_PATTERNS = (
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9_-]{20,}|AKIA[0-9A-Z]{16})\b"),
    re.compile(r"(?i)\b(?:password|api[_-]?key|access[_-]?token|client[_-]?secret)\s*[:=]\s*[^\s,;]{8,}"),
    re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/-]{20,}"),
)


class RecordIn(BaseModel):
    kind: Literal["client", "product", "quotation", "delivery", "activity"]
    payload: dict = Field(min_length=1)


class RecordPatch(BaseModel):
    payload: dict | None = None
    status: str | None = Field(default=None, min_length=2, max_length=40)


def _query(db: Session, kind: str | None = None):
    q = db.query(PortalWorkflowRecord).filter_by(portal_key=PORTAL, organization_id=None)
    return q.filter_by(record_type=kind) if kind else q


def _get(db: Session, kind: str, record_id: int):
    row = _query(db, kind).filter_by(id=record_id).first()
    if not row:
        raise HTTPException(422, f"Referenced {kind} record {record_id} does not exist")
    return row


def _out(row: PortalWorkflowRecord):
    payload = row.payload if isinstance(row.payload, dict) else {}
    return {
        "id": row.id, "kind": row.record_type, "status": row.status,
        "payload": payload, "created_at": row.created_at.isoformat(),
        "updated_at": row.updated_at.isoformat(), "created_by_user_id": row.owner_user_id,
    }


def _assigned_out(row: PortalWorkflowRecord):
    payload = row.payload if isinstance(row.payload, dict) else {}
    return {
        **_out(row),
        "client_name": str(payload.get("client_name", "Client")),
        "product_name": str(payload.get("product_name", payload.get("product", "Product"))),
        "quotation_reference": str(payload.get("quotation_reference", f"Quote #{payload.get('quotation_id', '')}")),
    }


def _audit(db: Session, user: User, row: PortalWorkflowRecord, action: str, detail: str = ""):
    db.add(AuditEvent(
        organization_id=None, actor_user_id=user.id, action=action,
        resource_type=f"onecore_internal_{row.record_type}",
        resource_id=str(row.id), detail=detail[:500],
    ))


def _reject_secrets(value, path="payload"):
    if isinstance(value, dict):
        for key, child in value.items():
            normalized = str(key).lower().replace("-", "_")
            if any(part in normalized for part in SECRET_KEY_PARTS):
                raise HTTPException(422, f"Do not store secrets or credentials ({path}.{key})")
            _reject_secrets(child, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _reject_secrets(child, f"{path}[{index}]")
    elif isinstance(value, str) and any(pattern.search(value) for pattern in SECRET_VALUE_PATTERNS):
        raise HTTPException(422, f"Potential credential material detected in {path}; use the approved secret manager")


def _required(payload: dict, keys: tuple[str, ...]):
    missing = [key for key in keys if not str(payload.get(key, "")).strip()]
    if missing:
        raise HTTPException(422, f"Missing required fields: {', '.join(missing)}")


def _integer(payload: dict, key: str) -> int:
    try:
        value = int(payload[key])
        if value <= 0:
            raise ValueError()
        return value
    except (KeyError, TypeError, ValueError):
        raise HTTPException(422, f"{key} must be a positive record ID")


def _validate_payload(db: Session, kind: str, payload: dict):
    if len(json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")) > 48_000:
        raise HTTPException(413, "Internal workflow record exceeds 48 KB")
    _reject_secrets(payload)
    required = {
        "client": ("name", "primary_contact"),
        "product": ("name", "frontend_repository", "backend_repository"),
        "quotation": ("client_id", "product", "request_summary", "source_reference"),
        "delivery": ("client_id", "quotation_id", "product_id", "scope"),
        "activity": ("client_id", "activity_type", "summary"),
    }[kind]
    _required(payload, required)

    if kind == "client":
        for key in ("name", "primary_contact", "email", "phone", "source_reference", "notes"):
            if key in payload and len(str(payload[key])) > 2000:
                raise HTTPException(422, f"{key} is too long")
        _validate_staff_assignment(db, payload, "assigned_staff_user_id")
    elif kind == "product":
        repositories = []
        for key in ("frontend_repository", "backend_repository"):
            value = str(payload[key]).strip()
            if len(value) > 500 or not value:
                raise HTTPException(422, f"{key} must be a repository URL or identifier up to 500 characters")
            repositories.append(value.casefold())
        if repositories[0] == repositories[1]:
            raise HTTPException(422, "Frontend and backend must reference separate reusable repositories")
    elif kind == "quotation":
        client = _get(db, "client", _integer(payload, "client_id"))
        if client.status != "active":
            raise HTTPException(409, "Cannot create or update a quotation for an inactive client")
        if len(str(payload["request_summary"])) > 12000:
            raise HTTPException(422, "request_summary is too long")
        requested_product = str(payload["product"]).strip().casefold()
        catalogue_products = _query(db, "product").filter_by(status="active").all()
        if not any(str((item.payload or {}).get("name", "")).strip().casefold() == requested_product for item in catalogue_products):
            raise HTTPException(422, "Requested product must match an active OneCore product catalogue entry")
        _validate_staff_assignment(db, payload, "assigned_staff_user_id")
        if payload.get("quoted_amount") not in (None, ""):
            try:
                amount = Decimal(str(payload["quoted_amount"]))
                if not amount.is_finite() or amount < 0 or amount > Decimal("999999999999"):
                    raise InvalidOperation()
            except (InvalidOperation, ValueError):
                raise HTTPException(422, "quoted_amount must be a valid non-negative amount")
        if payload.get("currency") and not (len(str(payload["currency"])) == 3 and str(payload["currency"]).isalpha()):
            raise HTTPException(422, "currency must be a three-letter code")
        for key in ("valid_until", "follow_up_at"):
            if payload.get(key):
                try:
                    date.fromisoformat(str(payload[key])[:10])
                except ValueError:
                    raise HTTPException(422, f"{key} must be a valid ISO date")
    elif kind == "activity":
        client = _get(db, "client", _integer(payload, "client_id"))
        if payload["activity_type"] not in {"email", "phone", "meeting", "message", "internal_note", "follow_up"}:
            raise HTTPException(422, "activity_type must be email, phone, meeting, message, internal_note or follow_up")
        if len(str(payload["summary"])) > 12000:
            raise HTTPException(422, "activity summary is too long")
        if payload.get("quotation_id") not in (None, ""):
            quote = _get(db, "quotation", _integer(payload, "quotation_id"))
            if _integer(quote.payload or {}, "client_id") != client.id:
                raise HTTPException(422, "Activity quotation does not belong to the selected client")
        if payload.get("occurred_at"):
            try:
                datetime.fromisoformat(str(payload["occurred_at"]))
            except ValueError:
                raise HTTPException(422, "occurred_at must be a valid ISO date-time")
        if payload.get("follow_up_at"):
            try:
                date.fromisoformat(str(payload["follow_up_at"])[:10])
            except ValueError:
                raise HTTPException(422, "follow_up_at must be a valid ISO date")
        _validate_staff_assignment(db, payload, "assigned_staff_user_id")
    elif kind == "delivery":
        client = _get(db, "client", _integer(payload, "client_id"))
        quote = _get(db, "quotation", _integer(payload, "quotation_id"))
        product = _get(db, "product", _integer(payload, "product_id"))
        if client.status != "active":
            raise HTTPException(409, "Cannot create delivery for an inactive client")
        if quote.status != "accepted":
            raise HTTPException(409, "Delivery can only be created from an accepted quotation")
        quote_payload = quote.payload if isinstance(quote.payload, dict) else {}
        if _integer(quote_payload, "client_id") != client.id:
            raise HTTPException(422, "Quotation does not belong to the selected client")
        if product.status != "active":
            raise HTTPException(409, "Selected product is inactive")
        product_payload = product.payload if isinstance(product.payload, dict) else {}
        quote_product = str(quote_payload.get("product", "")).strip().casefold()
        catalogue_product = str(product_payload.get("name", "")).strip().casefold()
        if quote_product != catalogue_product:
            raise HTTPException(422, "The selected product does not match the accepted quotation")
        payload["product"] = product_payload["name"]
        payload["client_name"] = str((client.payload or {}).get("name", "Client"))
        payload["product_name"] = str(product_payload["name"])
        payload["quotation_reference"] = str(quote_payload.get("quote_reference", f"Quote #{quote.id}"))
        payload["frontend_repository"] = product_payload["frontend_repository"]
        payload["backend_repository"] = product_payload["backend_repository"]
        _validate_developer_assignment(db, payload)
        for key in ("scope", "milestones", "acceptance_reference", "deployment_url", "environment", "version"):
            if key in payload and len(str(payload[key])) > 12000:
                raise HTTPException(422, f"{key} is too long")
        if payload.get("deployment_url") and not str(payload["deployment_url"]).startswith("https://"):
            raise HTTPException(422, "deployment_url must use HTTPS")


def _get_user(db: Session, value):
    try:
        user_id = int(value)
    except (TypeError, ValueError):
        raise HTTPException(422, "Staff assignment must use a valid OneCore user ID")
    user = db.query(User).filter_by(id=user_id).first()
    if not user:
        raise HTTPException(422, "Assigned staff account does not exist")
    return user


def _validate_developer_assignment(db: Session, payload: dict):
    value = payload.get("assigned_developer_user_id")
    if value in (None, ""):
        return
    user = _get_user(db, value)
    if not user.is_active or user.platform_role != "product_developer":
        raise HTTPException(422, "Assign delivery work to an active OneCore Product Delivery Developer account")


def _validate_staff_assignment(db: Session, payload: dict, key: str):
    value = payload.get(key)
    if value in (None, ""):
        return
    user = _get_user(db, value)
    if user.platform_role == "customer" or not user.is_active:
        raise HTTPException(422, "Assigned person must be an active OneCore staff account")


def _validate_delivery_scope_immutable(row: PortalWorkflowRecord, patch: dict):
    current = row.payload if isinstance(row.payload, dict) else {}
    immutable_fields = {"client_id", "quotation_id", "product_id", "scope", "frontend_repository", "backend_repository"}
    changed = [key for key in immutable_fields if key in patch and patch[key] != current.get(key)]
    if changed:
        raise HTTPException(
            409,
            "Approved delivery scope and its client, quotation, product and repository snapshots are immutable; issue a revised quotation and create a new delivery",
        )


def _validate_status_readiness(row: PortalWorkflowRecord, status: str):
    payload = row.payload if isinstance(row.payload, dict) else {}
    if row.record_type == "quotation" and status == "accepted":
        if row.status != "submitted":
            raise HTTPException(409, "Only a submitted quotation can be accepted")
        if not payload.get("quote_reference") or payload.get("quoted_amount") in (None, "") or not payload.get("currency"):
            raise HTTPException(409, "Record the issued quotation reference, amount and currency before accepting the quotation")
        valid_until = payload.get("valid_until")
        if valid_until:
            try:
                if date.fromisoformat(str(valid_until)[:10]) < date.today():
                    raise HTTPException(409, "An expired quotation cannot be accepted")
            except ValueError:
                raise HTTPException(422, "valid_until must be a valid ISO date")
    if row.record_type == "delivery":
        if status in {"ready_for_deployment", "deployed", "handed_over", "support"}:
            if not payload.get("assigned_developer_user_id") or not payload.get("version") or not payload.get("environment") or not payload.get("acceptance_reference"):
                raise HTTPException(409, "Before release, assign a developer and record version, target environment, and test/acceptance evidence reference")
        if status in {"deployed", "handed_over", "support"}:
            if not payload.get("deployment_url"):
                raise HTTPException(409, "Record the independently deployed application URL before marking it deployed")
            if not str(payload["deployment_url"]).startswith("https://"):
                raise HTTPException(422, "The independent deployment URL must use HTTPS")


@router.get("/api/v1/admin/internal-delivery/staff")
def list_internal_delivery_staff(
    limit: int = Query(default=250, ge=1, le=500),
    user: User = Depends(require_platform_permission("internal_clients.read")),
    db: Session = Depends(get_db),
):
    rows = db.query(User).filter(
        User.is_active.is_(True), User.platform_role != "customer"
    ).order_by(User.full_name.asc()).limit(limit).all()
    return [
        {"id": person.id, "full_name": person.full_name, "email": person.email, "platform_role": person.platform_role}
        for person in rows
    ]


@router.get("/api/v1/admin/internal-delivery/assigned")
def list_assigned_internal_deliveries(
    limit: int = Query(default=100, ge=1, le=250),
    user: User = Depends(require_platform_permission("internal_deliveries.assigned.read")),
    db: Session = Depends(get_db),
):
    rows = _query(db, "delivery").filter(
        PortalWorkflowRecord.payload["assigned_developer_user_id"].as_string() == str(user.id)
    ).order_by(PortalWorkflowRecord.updated_at.desc()).limit(limit).all()
    return [_assigned_out(row) for row in rows]


@router.patch("/api/v1/admin/internal-delivery/{record_id}/assigned")
def update_assigned_internal_delivery(
    record_id: int,
    data: RecordPatch,
    user: User = Depends(require_platform_permission("internal_deliveries.assigned.manage")),
    db: Session = Depends(get_db),
):
    row = _query(db, "delivery").filter_by(id=record_id).with_for_update().first()
    if row is None:
        raise HTTPException(404, "Assigned delivery not found")
    payload = row.payload if isinstance(row.payload, dict) else {}
    if str(payload.get("assigned_developer_user_id", "")) != str(user.id):
        raise HTTPException(404, "Assigned delivery not found")

    if data.payload is not None:
        if row.status in {"deployed", "handed_over", "support"}:
            raise HTTPException(409, "Released delivery evidence is immutable; management must create a new release record")
        allowed_fields = {"version", "environment", "acceptance_reference", "deployment_url", "milestones"}
        if set(data.payload) - allowed_fields:
            raise HTTPException(403, "Developers may update release evidence only; client, quotation, scope, product and assignment are manager-controlled")
        _reject_secrets(data.payload)
        merged = {**payload, **data.payload}
        if len(json.dumps(merged, ensure_ascii=False, default=str).encode("utf-8")) > 48_000:
            raise HTTPException(413, "Internal workflow record exceeds 48 KB")
        if merged.get("deployment_url") and not str(merged["deployment_url"]).startswith("https://"):
            raise HTTPException(422, "deployment_url must use HTTPS")
        row.payload = merged
        payload = merged

    if data.status is not None:
        developer_transitions = {
            "planned": {"repository_selected", "blocked"},
            "repository_selected": {"customizing", "blocked"},
            "customizing": {"testing", "blocked"},
            "testing": {"customizing", "ready_for_deployment", "blocked"},
            "blocked": {"customizing", "testing"},
        }
        if data.status not in developer_transitions.get(row.status, set()):
            raise HTTPException(403, "Developers can progress assigned work up to release readiness; deployment and handover require management approval")
        _validate_developer_assignment(db, payload)
        _validate_status_readiness(row, data.status)
        row.status = data.status

    row.updated_at = datetime.now(timezone.utc)
    _audit(db, user, row, "internal_delivery.assigned_developer_updated", f"status={row.status}")
    db.commit()
    db.refresh(row)
    return _assigned_out(row)


@router.get("/api/v1/admin/internal-delivery")
def list_internal_delivery(
    kind: str | None = Query(default=None),
    limit: int = Query(default=250, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(require_platform_permission("internal_clients.read")),
    db: Session = Depends(get_db),
):
    if kind and kind not in KINDS:
        raise HTTPException(422, "Unknown record kind")
    rows = _query(db, kind).order_by(PortalWorkflowRecord.updated_at.desc()).offset(offset).limit(limit).all()
    return [_out(row) for row in rows]


@router.post("/api/v1/admin/internal-delivery", status_code=201)
def create_internal_delivery(
    data: RecordIn,
    user: User = Depends(require_platform_permission("internal_clients.manage")),
    db: Session = Depends(get_db),
):
    payload = dict(data.payload)
    _validate_payload(db, data.kind, payload)
    default_status = {"client": "active", "product": "active", "quotation": "received", "delivery": "planned", "activity": "logged"}[data.kind]
    status = payload.pop("status", default_status)
    if status not in STATUSES[data.kind] or status != default_status:
        raise HTTPException(422, "New records must begin at their initial workflow status")
    payload["record_key"] = str(uuid.uuid4())
    payload["created_by_user_id"] = user.id
    row = PortalWorkflowRecord(
        portal_key=PORTAL, record_type=data.kind, organization_id=None,
        owner_user_id=user.id, visibility="private", status=status, payload=payload,
    )
    db.add(row)
    db.flush()
    _audit(
        db, user, row, f"internal_delivery.{data.kind}.created",
        f"status={status};fields={','.join(sorted(key for key in payload if key != 'record_key'))}",
    )
    db.commit()
    db.refresh(row)
    return _out(row)


@router.patch("/api/v1/admin/internal-delivery/{record_id}")
def update_internal_delivery(
    record_id: int,
    data: RecordPatch,
    user: User = Depends(require_platform_permission("internal_clients.manage")),
    db: Session = Depends(get_db),
):
    row = _query(db).filter_by(id=record_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Internal OneCore record not found")
    if row.record_type == "activity":
        raise HTTPException(409, "Client correspondence and follow-up entries are append-only; create a new activity record")
    previous_status = row.status
    changed_fields = sorted(data.payload.keys()) if data.payload is not None else []
    if data.payload is not None:
        if row.record_type == "delivery":
            _validate_delivery_scope_immutable(row, data.payload)
        if row.record_type == "quotation" and row.status == "accepted":
            raise HTTPException(409, "Accepted quotations are immutable; create a formally revised quotation record instead")
        if "status" in data.payload:
            raise HTTPException(422, "Use the status field for workflow transitions")
        current = row.payload if isinstance(row.payload, dict) else {}
        merged = {**current, **data.payload}
        _validate_payload(db, row.record_type, merged)
        row.payload = merged
    if data.status is not None:
        if data.status not in STATUSES[row.record_type]:
            raise HTTPException(422, "Invalid status for this record type")
        allowed = TRANSITIONS[row.record_type].get(row.status, set())
        if data.status not in allowed:
            raise HTTPException(409, f"Invalid workflow transition: {row.status} -> {data.status}")
        if row.record_type == "delivery" and data.status in {"ready_for_deployment", "deployed", "handed_over", "support"}:
            _validate_developer_assignment(db, row.payload if isinstance(row.payload, dict) else {})
        _validate_status_readiness(row, data.status)
        row.status = data.status
    row.updated_at = datetime.now(timezone.utc)
    _audit(
        db, user, row, f"internal_delivery.{row.record_type}.updated",
        f"status={previous_status}->{row.status};fields={','.join(changed_fields)}",
    )
    db.commit()
    db.refresh(row)
    return _out(row)
