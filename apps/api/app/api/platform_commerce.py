"""Tenant-scoped subscription lifecycle and private document storage APIs."""
import hashlib
import json
import secrets
import socket
import struct
import uuid
from calendar import monthrange
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Literal

import boto3
from botocore.config import Config
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import and_, or_, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.models import AuditEvent, Organization, Record, User
from app.core.integration_registry_models import OrganizationBrandProfile
from app.core.platform_commerce_models import (
    ManagedFile, ManagedFileShare, ManagedFileVersion, OrganizationSubscription, SubscriptionPayment, SubscriptionPlan, SubscriptionChangeRequest,
)
from app.core.security import current_user, require_platform_admin
from app.core.tenancy import active_membership
from app.core.authorization import require_permission

router = APIRouter(prefix="/api/v1", tags=["platform commerce and files"])
MAX_FILE_BYTES = 20 * 1024 * 1024


class SubscriptionStartIn(BaseModel):
    plan_id: int = Field(gt=0)
    auto_renew: bool = False


class SubscriptionPaymentIn(BaseModel):
    method: Literal["mpesa", "bank_transfer", "card", "cash"]
    external_reference: str = Field(min_length=4, max_length=120)
    idempotency_key: str = Field(min_length=12, max_length=100)


class FolderIn(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    parent_id: int | None = Field(default=None, gt=0)


class FileMoveIn(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    parent_id: int | None = Field(default=None, gt=0)


class ShareIn(BaseModel):
    expires_in_hours: int = Field(default=24, ge=1, le=720)
    max_downloads: int = Field(default=1, ge=1, le=100)


def _utc():
    return datetime.now(timezone.utc)


def _add_months(value: datetime, months: int) -> datetime:
    month_index = value.month - 1 + months
    year = value.year + month_index // 12
    month = month_index % 12 + 1
    return value.replace(year=year, month=month, day=min(value.day, monthrange(year, month)[1]))


def _audit(db, user_id, organization_id, action, resource_type, resource_id, detail=""):
    db.add(AuditEvent(actor_user_id=user_id, organization_id=organization_id, action=action,
                      resource_type=resource_type, resource_id=str(resource_id), detail=detail))


def _plan_out(row):
    return {"id": row.id, "code": row.code, "name": row.name, "description": row.description,
            "amount": str(row.amount), "currency": row.currency, "interval": row.interval,
            "entitlements": row.entitlements or {}, "is_active": row.is_active}


def _subscription_effective_status(row, now=None):
    """Expose expiry consistently without mutating subscription state during a read."""
    now = now or _utc()
    starts = row.starts_at
    ends = row.ends_at
    if starts is not None and starts.tzinfo is None:
        starts = starts.replace(tzinfo=timezone.utc)
    if ends is not None and ends.tzinfo is None:
        ends = ends.replace(tzinfo=timezone.utc)
    if row.status in {"active", "trialing"}:
        if starts is not None and starts > now:
            return "scheduled"
        if ends is not None and ends <= now:
            return "expired"
    return row.status


def _subscription_out(row, plan=None):
    return {"id": row.id, "organization_id": row.organization_id, "plan_id": row.plan_id,
            "plan": _plan_out(plan) if plan else None, "amount": str(row.amount), "currency": row.currency,
            "billing_interval": row.billing_interval, "status": _subscription_effective_status(row),
            "starts_at": row.starts_at.isoformat() if row.starts_at else None,
            "ends_at": row.ends_at.isoformat() if row.ends_at else None,
            "auto_renew": row.auto_renew, "created_at": row.created_at.isoformat()}


@router.get("/subscription-plans")
def list_subscription_plans(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [_plan_out(x) for x in db.query(SubscriptionPlan).filter_by(is_active=True).order_by(SubscriptionPlan.amount).all()]


@router.get("/subscriptions/current")
def current_subscription(membership=Depends(active_membership), db: Session = Depends(get_db)):
    rows = db.query(OrganizationSubscription).filter_by(organization_id=membership.organization_id).order_by(
        OrganizationSubscription.created_at.desc()).limit(10).all()
    result = []
    for row in rows:
        result.append(_subscription_out(row, db.get(SubscriptionPlan, row.plan_id)))
    return result


@router.post("/subscriptions", status_code=201)
def start_subscription(payload: SubscriptionStartIn, membership=Depends(active_membership),
                       user: User = Depends(current_user), db: Session = Depends(get_db)):
    if membership.role != "org_admin":
        raise HTTPException(403, "Organization administrator role required")
    if payload.auto_renew:
        raise HTTPException(422, "Automatic renewal is not enabled until a recurring payment mandate is configured")
    # Serialize subscription creation per tenant. Without locking the tenant
    # row, two simultaneous checkout requests can both observe no active
    # subscription and create parallel pending subscriptions.
    organization = db.query(Organization).filter_by(
        id=membership.organization_id, is_active=True
    ).with_for_update().first()
    if not organization:
        raise HTTPException(404, "Active organization not found")
    plan = db.query(SubscriptionPlan).filter_by(id=payload.plan_id, is_active=True).first()
    if not plan:
        raise HTTPException(404, "Subscription plan not found")
    active = db.query(OrganizationSubscription).filter(
        OrganizationSubscription.organization_id == membership.organization_id,
        OrganizationSubscription.status.in_(["pending_payment", "active", "trialing", "past_due"])
    ).first()
    if active:
        raise HTTPException(409, "An active or pending subscription already exists; contact OneCore to change plans")
    row = OrganizationSubscription(organization_id=membership.organization_id, plan_id=plan.id,
                                    status="pending_payment", amount=plan.amount, currency=plan.currency,
                                    billing_interval=plan.interval, auto_renew=False, created_by=user.id)
    db.add(row); db.flush()
    _audit(db, user.id, membership.organization_id, "subscription.started", "subscription", row.id,
           f"plan={plan.code};status=pending_payment")
    db.commit(); db.refresh(row)
    return _subscription_out(row, plan)



class SubscriptionChangeRequestIn(BaseModel):
    requested_plan_id: int = Field(gt=0)
    reason: str = Field(min_length=3, max_length=500)


def _subscription_change_out(row, current_plan=None, requested_plan=None):
    return {
        "id": row.id, "organization_id": row.organization_id,
        "subscription_id": row.subscription_id,
        "current_plan_id": row.current_plan_id,
        "current_plan_name": current_plan.name if current_plan else None,
        "requested_plan_id": row.requested_plan_id,
        "requested_plan_name": requested_plan.name if requested_plan else None,
        "change_type": row.change_type, "status": row.status,
        "request_reason": row.request_reason, "decision_note": row.decision_note,
        "created_at": row.created_at.isoformat(),
        "decided_at": row.decided_at.isoformat() if row.decided_at else None,
    }


@router.post("/subscriptions/{subscription_id}/change-requests", status_code=201)
def request_subscription_change(
    subscription_id: int,
    payload: SubscriptionChangeRequestIn,
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Submit an upgrade/downgrade for review; never changes entitlements immediately."""
    if membership.role != "org_admin":
        raise HTTPException(403, "Organization administrator role required")
    now = _utc()
    subscription = db.query(OrganizationSubscription).filter_by(
        id=subscription_id, organization_id=membership.organization_id
    ).filter(
        OrganizationSubscription.status.in_(("active", "trialing", "past_due")),
        or_(OrganizationSubscription.starts_at.is_(None), OrganizationSubscription.starts_at <= now),
        or_(OrganizationSubscription.ends_at.is_(None), OrganizationSubscription.ends_at > now),
    ).with_for_update().first()
    if not subscription:
        raise HTTPException(404, "Active subscription not found")
    current_plan = db.get(SubscriptionPlan, subscription.plan_id)
    requested_plan = db.query(SubscriptionPlan).filter_by(
        id=payload.requested_plan_id, is_active=True
    ).first()
    if not current_plan or not requested_plan:
        raise HTTPException(404, "Current or requested subscription plan not found")
    if current_plan.id == requested_plan.id:
        raise HTTPException(422, "The requested plan is already active")
    if current_plan.currency != requested_plan.currency:
        raise HTTPException(422, "Plan changes across currencies require a separately reviewed billing conversion")
    def monthly_price(plan):
        return Decimal(str(plan.amount)) / Decimal("12") if plan.interval == "yearly" else Decimal(str(plan.amount))
    current_value = monthly_price(current_plan)
    requested_value = monthly_price(requested_plan)
    if current_value == requested_value:
        raise HTTPException(422, "The requested plan has the same normalized price; contact OneCore for a manual plan review")
    change_type = "upgrade" if requested_value > current_value else "downgrade"
    existing = db.query(SubscriptionChangeRequest).filter_by(
        organization_id=membership.organization_id, status="pending_review"
    ).first()
    if existing:
        raise HTTPException(409, "A subscription plan change is already awaiting Superadmin review")
    row = SubscriptionChangeRequest(
        organization_id=membership.organization_id, subscription_id=subscription.id,
        current_plan_id=current_plan.id, requested_plan_id=requested_plan.id,
        change_type=change_type, status="pending_review",
        request_reason=payload.reason.strip(), created_by=user.id,
    )
    db.add(row)
    db.flush()
    _audit(db, user.id, membership.organization_id, "subscription.change_requested",
           "subscription_change_request", row.id,
           f"subscription_id={subscription.id};from={current_plan.code};to={requested_plan.code};type={change_type}")
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "A subscription plan change is already awaiting review")
    db.refresh(row)
    return _subscription_change_out(row, current_plan, requested_plan)


@router.get("/subscriptions/change-requests")
def list_subscription_change_requests(
    membership=Depends(active_membership),
    db: Session = Depends(get_db),
):
    rows = db.query(SubscriptionChangeRequest).filter_by(
        organization_id=membership.organization_id
    ).order_by(SubscriptionChangeRequest.created_at.desc()).limit(100).all()
    plan_ids = {value for row in rows for value in (row.current_plan_id, row.requested_plan_id)}
    plans = {plan.id: plan for plan in db.query(SubscriptionPlan).filter(SubscriptionPlan.id.in_(plan_ids)).all()} if plan_ids else {}
    return [_subscription_change_out(row, plans.get(row.current_plan_id), plans.get(row.requested_plan_id)) for row in rows]


@router.post("/subscriptions/{subscription_id}/cancel")
def cancel_subscription(subscription_id: int, membership=Depends(active_membership),
                        user: User = Depends(current_user), db: Session = Depends(get_db)):
    if membership.role != "org_admin":
        raise HTTPException(403, "Organization administrator role required")
    row = db.query(OrganizationSubscription).filter_by(
        id=subscription_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not row or row.status not in {"pending_payment", "active", "trialing", "past_due"}:
        raise HTTPException(404, "Cancelable subscription not found")
    row.status = "canceled"
    row.auto_renew = False
    _audit(db, user.id, membership.organization_id, "subscription.canceled", "subscription", row.id)
    db.commit()
    return _subscription_out(row, db.get(SubscriptionPlan, row.plan_id))


@router.get("/subscriptions/payments")
def list_subscription_payments(membership=Depends(active_membership), db: Session = Depends(get_db)):
    rows = db.query(SubscriptionPayment).filter_by(organization_id=membership.organization_id).order_by(
        SubscriptionPayment.created_at.desc()).limit(100).all()
    return [{"id": x.id, "subscription_id": x.subscription_id, "amount": str(x.amount),
             "currency": x.currency, "method": x.method, "external_reference": x.external_reference,
             "status": x.status, "review_note": x.review_note, "created_at": x.created_at.isoformat(),
             "verified_at": x.verified_at.isoformat() if x.verified_at else None} for x in rows]


@router.post("/subscriptions/{subscription_id}/payments", status_code=201)
def submit_subscription_payment(subscription_id: int, payload: SubscriptionPaymentIn,
                                 membership=Depends(active_membership), user: User = Depends(current_user),
                                 db: Session = Depends(get_db)):
    if membership.role != "org_admin":
        raise HTTPException(403, "Organization administrator role required")
    # Serialize payment submissions for this subscription so different
    # idempotency keys cannot race past the single-pending-payment check.
    now = _utc()
    subscription = db.query(OrganizationSubscription).filter_by(
        id=subscription_id, organization_id=membership.organization_id
    ).filter(or_(
        OrganizationSubscription.status.in_(["pending_payment", "active", "past_due"]),
        and_(
            OrganizationSubscription.status.in_(["active", "trialing", "past_due"]),
            OrganizationSubscription.ends_at.is_not(None),
            OrganizationSubscription.ends_at <= now,
        ),
    )).with_for_update().first()
    if not subscription:
        raise HTTPException(404, "Pending subscription not found")
    plan = db.get(SubscriptionPlan, subscription.plan_id)
    fingerprint = hashlib.sha256(json.dumps({
        "subscription_id": subscription.id, "method": payload.method,
        "reference": payload.external_reference.strip().upper(), "amount": str(subscription.amount),
        "currency": subscription.currency,
    }, sort_keys=True).encode()).hexdigest()
    existing = db.query(SubscriptionPayment).filter_by(
        organization_id=membership.organization_id, idempotency_key=payload.idempotency_key
    ).first()
    if existing:
        if existing.request_hash != fingerprint:
            raise HTTPException(409, "Idempotency key was already used with different payment details")
        return {"id": existing.id, "status": existing.status, "idempotent_replay": True}
    pending = db.query(SubscriptionPayment).filter_by(subscription_id=subscription.id, status="pending_verification").first()
    if pending:
        raise HTTPException(409, "A payment for this subscription is already awaiting verification")
    row = SubscriptionPayment(
        organization_id=membership.organization_id, subscription_id=subscription.id,
        amount=subscription.amount, currency=subscription.currency, method=payload.method,
        external_reference=payload.external_reference.strip(), idempotency_key=payload.idempotency_key,
        request_hash=fingerprint, status="pending_verification", created_by=user.id,
    )
    db.add(row); db.flush()
    _audit(db, user.id, membership.organization_id, "subscription.payment_submitted", "subscription_payment",
           row.id, f"method={row.method};reference={row.external_reference}")
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Duplicate payment request")
    db.refresh(row)
    return {"id": row.id, "status": row.status, "amount": str(row.amount), "currency": row.currency,
            "message": ("Renewal payment reference recorded. The expired subscription and its entitlements remain inactive until OneCore verifies settlement."
                        if _subscription_effective_status(subscription) == "expired" else
                        "Payment reference recorded. Subscription activates or renews only after OneCore verifies settlement.")}


def _s3():
    if not settings.integration_object_storage_enabled or not settings.s3_bucket or not settings.s3_access_key_id or not settings.s3_secret_access_key:
        raise HTTPException(503, "Private object storage is not configured on the OneCore API")
    return boto3.client("s3", endpoint_url=settings.s3_endpoint_url or None,
                        aws_access_key_id=settings.s3_access_key_id,
                        aws_secret_access_key=settings.s3_secret_access_key,
                        region_name=settings.s3_region or "us-east-1",
                        config=Config(signature_version="s3v4"))


BLOCKED_ACTIVE_CONTENT_TYPES = frozenset({
    "text/html",
    "application/xhtml+xml",
    "image/svg+xml",
    "application/javascript",
    "text/javascript",
    "application/x-javascript",
    "text/ecmascript",
    "application/ecmascript",
})
BLOCKED_ACTIVE_EXTENSIONS = frozenset({".html", ".htm", ".xhtml", ".svg", ".svgz", ".js", ".mjs"})


def _validated_upload_content_type(filename: str, raw_content_type: str | None) -> str:
    lower_name = (filename or "").strip().lower()
    if any(lower_name.endswith(ext) for ext in BLOCKED_ACTIVE_EXTENSIONS):
        raise HTTPException(415, "Active web scripts and markup files cannot be uploaded")
    base_type = (raw_content_type or "application/octet-stream").split(";", 1)[0].strip().lower()
    if base_type in BLOCKED_ACTIVE_CONTENT_TYPES:
        raise HTTPException(415, "Active web scripts and markup files cannot be uploaded")
    return (base_type or "application/octet-stream")[:160]


def _safe_disposition_name(filename: str) -> str:
    cleaned = "".join(ch if (ch.isalnum() or ch in "._ -") else "_" for ch in (filename or "download")).strip()
    return cleaned[:150] or "download"


def _scan(data: bytes):
    if not settings.support_attachment_scanning_enabled or not settings.clamav_host:
        raise HTTPException(503, "File upload is disabled until the malware scanner is configured")
    try:
        with socket.create_connection((settings.clamav_host, settings.clamav_port),
                                      timeout=settings.clamav_timeout_seconds) as sock:
            sock.settimeout(settings.clamav_timeout_seconds)
            sock.sendall(b"zINSTREAM" + bytes([0]))
            for offset in range(0, len(data), 64 * 1024):
                chunk = data[offset:offset + 64 * 1024]
                sock.sendall(struct.pack("!I", len(chunk)) + chunk)
            sock.sendall(struct.pack("!I", 0))
            response = sock.recv(4096).decode("utf-8", "replace")
        if response.endswith("OK"):
            return
        if "FOUND" in response:
            raise HTTPException(422, "The file was blocked by malware scanning")
        raise HTTPException(503, "The malware scanner returned an inconclusive result")
    except HTTPException:
        raise
    except OSError:
        raise HTTPException(503, "The malware scanner is unavailable; file upload was not accepted")


def _file_out(row):
    return {"id": row.id, "parent_id": row.parent_id, "name": row.name, "is_folder": row.is_folder,
            "content_type": row.content_type, "size_bytes": row.size_bytes, "sha256": row.sha256,
            "classification": row.classification, "scan_status": row.scan_status,
            "created_at": row.created_at.isoformat()}



def _classification_allowed(role: str, classification: str) -> bool:
    role = (role or "").lower()
    if classification == "restricted":
        return role == "org_admin"
    if classification == "confidential":
        return role == "org_admin"
    return classification == "internal"


def _require_file_access(membership, row):
    if not _classification_allowed(membership.role, row.classification):
        raise HTTPException(404, "File not found")


def _parent_folder(db, organization_id, parent_id, membership=None):
    if parent_id is None:
        return None
    row = db.query(ManagedFile).filter_by(id=parent_id, organization_id=organization_id,
                                          is_folder=True, deleted_at=None).first()
    if not row:
        raise HTTPException(404, "Parent folder not found")
    if membership is not None:
        _require_file_access(membership, row)
    return row


@router.get("/files")
def list_files(parent_id: int | None = Query(default=None, gt=0), q: str = Query(default="", max_length=120),
               membership=Depends(active_membership), db: Session = Depends(get_db)):
    require_permission(membership, "read")
    _parent_folder(db, membership.organization_id, parent_id, membership)
    query = db.query(ManagedFile).filter_by(organization_id=membership.organization_id,
                                            parent_id=parent_id, deleted_at=None)
    if membership.role == "org_admin":
        pass
    elif _classification_allowed(membership.role, "confidential"):
        query = query.filter(ManagedFile.classification.in_(["internal", "confidential"]))
    else:
        query = query.filter(ManagedFile.classification == "internal")
    if q.strip():
        query = query.filter(ManagedFile.name.ilike(f"%{q.strip()}%"))
    return [_file_out(x) for x in query.order_by(ManagedFile.is_folder.desc(), ManagedFile.name).limit(500).all()]


@router.post("/files/folders", status_code=201)
def create_folder(payload: FolderIn, membership=Depends(active_membership),
                  user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_permission(membership, "create")
    parent = _parent_folder(db, membership.organization_id, payload.parent_id, membership)
    row = ManagedFile(organization_id=membership.organization_id, parent_id=payload.parent_id,
                      uploaded_by=user.id, name=payload.name.strip(), object_key=f"folders/{membership.organization_id}/{uuid.uuid4().hex}",
                      content_type="inode/directory", size_bytes=0, sha256=hashlib.sha256(b"").hexdigest(),
                      classification=parent.classification if parent else "internal", scan_status="clean", is_folder=True)
    db.add(row); db.flush()
    _audit(db, user.id, membership.organization_id, "file.folder_created", "managed_file", row.id, row.name)
    db.commit(); db.refresh(row)
    return _file_out(row)


@router.get("/workspace/communication/brand/logo")
def get_organization_logo_preview(membership=Depends(active_membership), db: Session = Depends(get_db)):
    require_permission(membership, "read")
    profile = db.query(OrganizationBrandProfile).filter_by(
        organization_id=membership.organization_id,
    ).first()
    logo_ref = profile.logo_url if profile else ""
    if not isinstance(logo_ref, str) or not logo_ref.startswith("managed-file:"):
        raise HTTPException(404, "No private organisation logo is configured")
    try:
        file_id = int(logo_ref.partition(":")[2])
    except (TypeError, ValueError):
        raise HTTPException(404, "Organisation logo reference is invalid")
    row = db.query(ManagedFile).filter_by(
        id=file_id, organization_id=membership.organization_id, is_folder=False,
        deleted_at=None, scan_status="clean", classification="restricted",
        content_type="image/png",
    ).first()
    if not row or not row.object_key.startswith(f"organizations/{membership.organization_id}/brand/"):
        raise HTTPException(404, "Organisation logo not found")
    try:
        url = _s3().generate_presigned_url(
            "get_object", Params={"Bucket": settings.s3_bucket, "Key": row.object_key,
                                  "ResponseContentType": "image/png",
                                  "ResponseContentDisposition": "inline"},
            ExpiresIn=300,
        )
    except Exception:
        raise HTTPException(502, "Private storage could not issue a logo preview link")
    return {"url": url, "expires_in": 300}


@router.post("/workspace/communication/brand/logo", status_code=201)
async def upload_organization_logo(
    file: UploadFile = File(...),
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Upload a private, scanned PNG logo and bind it to the active tenant."""
    require_permission(membership, "create")
    if (membership.role or "").lower() != "org_admin":
        raise HTTPException(403, "Only an organisation administrator can change its logo")
    name = (file.filename or "organisation-logo.png").replace(chr(92), "/").split("/")[-1].strip()
    if not name or len(name) > 255:
        raise HTTPException(422, "Invalid logo filename")
    data = await file.read(2 * 1024 * 1024 + 1)
    if not data or len(data) > 2 * 1024 * 1024:
        raise HTTPException(413, "Organisation logo must be between 1 byte and 2 MB")
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise HTTPException(415, "Organisation logo must be a PNG image")
    _scan(data)
    client = _s3()
    key = f"organizations/{membership.organization_id}/brand/{uuid.uuid4().hex}.png"
    digest = hashlib.sha256(data).hexdigest()
    try:
        client.put_object(
            Bucket=settings.s3_bucket, Key=key, Body=data, ContentType="image/png",
            Metadata={"sha256": digest, "organization_id": str(membership.organization_id)},
        )
    except Exception:
        raise HTTPException(502, "Private object storage rejected the organisation logo")
    row = ManagedFile(
        organization_id=membership.organization_id, parent_id=None, uploaded_by=user.id,
        name=name, object_key=key, content_type="image/png", size_bytes=len(data),
        sha256=digest, classification="restricted", scan_status="clean", is_folder=False,
    )
    db.add(row)
    db.flush()
    db.add(ManagedFileVersion(
        organization_id=membership.organization_id, file_id=row.id, version_number=1,
        uploaded_by=user.id, object_key=key, content_type="image/png",
        size_bytes=len(data), sha256=digest, scan_status="clean",
    ))
    profile = db.query(OrganizationBrandProfile).filter_by(
        organization_id=membership.organization_id,
    ).with_for_update().first()
    if profile is None:
        profile = OrganizationBrandProfile(
            organization_id=membership.organization_id, display_name="",
            logo_url=f"managed-file:{row.id}", updated_by_user_id=user.id,
        )
        db.add(profile)
    else:
        profile.logo_url = f"managed-file:{row.id}"
        profile.updated_by_user_id = user.id
    _audit(db, user.id, membership.organization_id, "workspace.organization_logo_uploaded",
           "managed_file", row.id, f"size={len(data)};sha256={digest};content_type=image/png")
    try:
        db.commit()
    except Exception:
        db.rollback()
        try:
            client.delete_object(Bucket=settings.s3_bucket, Key=key)
        except Exception:
            pass
        raise
    db.refresh(row)
    return {"file_id": row.id, "name": row.name, "content_type": row.content_type,
            "size_bytes": row.size_bytes, "sha256": row.sha256, "scan_status": row.scan_status}


@router.post("/files/upload", status_code=201)
async def upload_file(file: UploadFile = File(...), parent_id: int | None = Query(default=None, gt=0),
                      classification: Literal["internal", "confidential", "restricted"] = Form(default="internal"),
                      membership=Depends(active_membership), user: User = Depends(current_user),
                      db: Session = Depends(get_db)):
    require_permission(membership, "create")
    if not _classification_allowed(membership.role, classification):
        raise HTTPException(403, "Your organization role cannot upload files at this classification")
    parent = _parent_folder(db, membership.organization_id, parent_id, membership)
    if parent and not _classification_allowed(membership.role, parent.classification):
        raise HTTPException(404, "Parent folder not found")
    if parent and {"internal": 0, "confidential": 1, "restricted": 2}[classification] < {"internal": 0, "confidential": 1, "restricted": 2}[parent.classification]:
        raise HTTPException(422, "A child file cannot have a lower classification than its parent folder")
    name = (file.filename or "upload").replace("\\", "/").split("/")[-1].strip()
    if not name or len(name) > 255 or any(ord(c) < 32 for c in name):
        raise HTTPException(422, "Invalid file name")
    data = await file.read(MAX_FILE_BYTES + 1)
    if not data or len(data) > MAX_FILE_BYTES:
        raise HTTPException(413, "File must be between 1 byte and 20 MB")
    _scan(data)
    key = f"organizations/{membership.organization_id}/files/{uuid.uuid4().hex}"
    digest = hashlib.sha256(data).hexdigest()
    content_type = _validated_upload_content_type(name, file.content_type)
    client = _s3()
    try:
        client.put_object(Bucket=settings.s3_bucket, Key=key, Body=data, ContentType=content_type,
                          Metadata={"sha256": digest, "organization_id": str(membership.organization_id)})
    except Exception:
        raise HTTPException(502, "Private object storage rejected the upload")
    row = ManagedFile(organization_id=membership.organization_id, parent_id=parent_id, uploaded_by=user.id,
                      name=name, object_key=key, content_type=content_type, size_bytes=len(data), sha256=digest,
                      classification=classification, scan_status="clean", is_folder=False)
    db.add(row); db.flush()
    db.add(ManagedFileVersion(organization_id=membership.organization_id, file_id=row.id, version_number=1,
        uploaded_by=user.id, object_key=key, content_type=content_type, size_bytes=len(data), sha256=digest, scan_status="clean"))
    _audit(db, user.id, membership.organization_id, "file.uploaded", "managed_file", row.id,
           f"size={len(data)};sha256={digest};classification={classification};version=1")
    try:
        db.commit()
    except Exception:
        db.rollback()
        try: client.delete_object(Bucket=settings.s3_bucket, Key=key)
        except Exception: pass
        raise
    db.refresh(row)
    return _file_out(row)


@router.patch("/files/{file_id}")
def move_or_rename_file(file_id: int, payload: FileMoveIn, membership=Depends(active_membership),
                        user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_permission(membership, "manage")
    row = db.query(ManagedFile).filter_by(id=file_id, organization_id=membership.organization_id,
                                          deleted_at=None).first()
    if not row:
        raise HTTPException(404, "File not found")
    _require_file_access(membership, row)
    parent = _parent_folder(db, membership.organization_id, payload.parent_id, membership)
    if parent and {"internal": 0, "confidential": 1, "restricted": 2}[row.classification] < {"internal": 0, "confidential": 1, "restricted": 2}[parent.classification]:
        raise HTTPException(422, "A file cannot be moved into a folder with a higher classification")
    if row.is_folder and payload.parent_id:
        ancestor = parent
        while ancestor is not None:
            if ancestor.id == row.id:
                raise HTTPException(409, "A folder cannot be moved into itself or one of its descendants")
            ancestor = db.query(ManagedFile).filter_by(id=ancestor.parent_id, organization_id=membership.organization_id,
                                                       is_folder=True, deleted_at=None).first() if ancestor.parent_id else None
    row.name = payload.name.strip()
    row.parent_id = payload.parent_id
    _audit(db, user.id, membership.organization_id, "file.updated", "managed_file", row.id, row.name)
    db.commit(); db.refresh(row)
    return _file_out(row)


@router.delete("/files/{file_id}", status_code=204)
def delete_file(file_id: int, membership=Depends(active_membership), user: User = Depends(current_user),
                db: Session = Depends(get_db)):
    require_permission(membership, "manage")
    row = db.query(ManagedFile).filter_by(id=file_id, organization_id=membership.organization_id,
                                          deleted_at=None).first()
    if not row:
        raise HTTPException(404, "File not found")
    _require_file_access(membership, row)
    if row.is_folder and db.query(ManagedFile).filter_by(organization_id=membership.organization_id,
            parent_id=row.id, deleted_at=None).first():
        raise HTTPException(409, "Move or delete folder contents before deleting this folder")
    if not row.is_folder:
        brand = db.query(OrganizationBrandProfile).filter_by(
            organization_id=membership.organization_id, logo_url=f"managed-file:{row.id}",
        ).first()
        if brand is not None:
            raise HTTPException(409, "The active organisation logo cannot be deleted; replace the logo first")
        linked_documents = db.query(Record).filter_by(
            organization_id=membership.organization_id, module_key="document_center",
            record_type="document",
        ).all()

        def document_references_file(value, file_id):
            if isinstance(value, dict):
                for key, child in value.items():
                    if key in {"signed_file_id", "managed_file_id", "file_id",
                               "evidence_file_id", "attachment_file_id"}:
                        try:
                            if int(child) == int(file_id):
                                return True
                        except (TypeError, ValueError):
                            pass
                    if key in {"linked_file_ids", "managed_file_ids", "file_ids"} and isinstance(child, list):
                        try:
                            if int(file_id) in {int(item) for item in child}:
                                return True
                        except (TypeError, ValueError):
                            pass
                    if document_references_file(child, file_id):
                        return True
            elif isinstance(value, list):
                return any(document_references_file(item, file_id) for item in value)
            return False

        for document_record in linked_documents:
            document_data = document_record.data or {}
            if document_data.get("retention_hold") and document_references_file(document_data, row.id):
                raise HTTPException(409, "A linked document is under legal hold; this file cannot be deleted")
            if document_data.get("signed_file_id") == row.id:
                raise HTTPException(409, "A signed document file is immutable and cannot be deleted")
        try:
            client = _s3()
            versions = db.query(ManagedFileVersion).filter_by(file_id=row.id, organization_id=membership.organization_id).all()
            keys = {row.object_key, *(x.object_key for x in versions)}
            for key in keys:
                if key: client.delete_object(Bucket=settings.s3_bucket, Key=key)
        except Exception:
            raise HTTPException(502, "Private object storage could not delete this file and its versions")
    row.deleted_at = _utc()
    db.query(ManagedFileShare).filter_by(file_id=row.id, revoked_at=None).update({"revoked_at": _utc()})
    _audit(db, user.id, membership.organization_id, "file.deleted", "managed_file", row.id, row.name)
    db.commit()



@router.get("/files/{file_id}/versions")
def list_file_versions(file_id: int, membership=Depends(active_membership), db: Session = Depends(get_db)):
    require_permission(membership, "read")
    row = db.query(ManagedFile).filter_by(id=file_id, organization_id=membership.organization_id, deleted_at=None).first()
    if not row or row.is_folder:
        raise HTTPException(404, "File not found")
    _require_file_access(membership, row)
    versions = db.query(ManagedFileVersion).filter_by(
        file_id=file_id, organization_id=membership.organization_id
    ).order_by(ManagedFileVersion.version_number.desc()).all()
    return [{"id": x.id, "version_number": x.version_number, "content_type": x.content_type,
             "size_bytes": x.size_bytes, "sha256": x.sha256, "scan_status": x.scan_status,
             "created_at": x.created_at.isoformat()} for x in versions]


@router.post("/files/{file_id}/versions", status_code=201)
async def upload_file_version(file_id: int, file: UploadFile = File(...),
                              membership=Depends(active_membership), user: User = Depends(current_user),
                              db: Session = Depends(get_db)):
    require_permission(membership, "manage")
    row = db.query(ManagedFile).filter_by(id=file_id, organization_id=membership.organization_id,
                                          deleted_at=None, is_folder=False).with_for_update().first()
    if not row:
        raise HTTPException(404, "File not found")
    _require_file_access(membership, row)
    name = (file.filename or row.name).replace(chr(92), "/").split("/")[-1].strip()
    if not name or len(name) > 255:
        raise HTTPException(422, "Invalid file name")
    data = await file.read(MAX_FILE_BYTES + 1)
    if not data or len(data) > MAX_FILE_BYTES:
        raise HTTPException(413, "File must be between 1 byte and 20 MB")
    _scan(data)
    client = _s3()
    key = f"organizations/{membership.organization_id}/files/{uuid.uuid4().hex}"
    digest = hashlib.sha256(data).hexdigest()
    content_type = _validated_upload_content_type(name, file.content_type)
    try:
        client.put_object(Bucket=settings.s3_bucket, Key=key, Body=data, ContentType=content_type,
                          Metadata={"sha256": digest, "organization_id": str(membership.organization_id)})
    except Exception:
        raise HTTPException(502, "Private object storage rejected the new version")
    latest = db.query(ManagedFileVersion).filter_by(file_id=row.id, organization_id=membership.organization_id).order_by(
        ManagedFileVersion.version_number.desc()).first()
    version_number = (latest.version_number if latest else 0) + 1
    version = ManagedFileVersion(organization_id=membership.organization_id, file_id=row.id,
        version_number=version_number, uploaded_by=user.id, object_key=key, content_type=content_type,
        size_bytes=len(data), sha256=digest, scan_status="clean")
    db.add(version)
    row.name = name
    row.object_key = key
    row.content_type = content_type
    row.size_bytes = len(data)
    row.sha256 = digest
    row.scan_status = "clean"
    _audit(db, user.id, membership.organization_id, "file.version_uploaded", "managed_file", row.id,
           f"version={version_number};size={len(data)};sha256={digest}")
    try:
        db.commit()
    except Exception:
        db.rollback()
        try: client.delete_object(Bucket=settings.s3_bucket, Key=key)
        except Exception: pass
        raise
    return {"file_id": row.id, "version_id": version.id, "version_number": version_number,
            "name": row.name, "size_bytes": len(data), "sha256": digest, "scan_status": "clean"}


@router.post("/files/{file_id}/versions/{version_id}/restore")
def restore_file_version(file_id: int, version_id: int,
                         membership=Depends(active_membership),
                         user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Restore a previously scanned-clean version as a new immutable version."""
    require_permission(membership, "manage")
    row = db.query(ManagedFile).filter_by(
        id=file_id, organization_id=membership.organization_id,
        deleted_at=None, is_folder=False,
    ).with_for_update().first()
    if not row:
        raise HTTPException(404, "File not found")
    _require_file_access(membership, row)
    source = db.query(ManagedFileVersion).filter_by(
        id=version_id, file_id=file_id,
        organization_id=membership.organization_id, scan_status="clean",
    ).first()
    if not source:
        raise HTTPException(404, "File version not found or not cleared for restore")

    client = _s3()
    restored_key = f"organizations/{membership.organization_id}/files/{uuid.uuid4().hex}"
    try:
        client.copy_object(
            Bucket=settings.s3_bucket, Key=restored_key,
            CopySource={"Bucket": settings.s3_bucket, "Key": source.object_key},
            MetadataDirective="COPY",
        )
    except Exception:
        raise HTTPException(502, "Private object storage could not restore the selected version")

    latest = db.query(ManagedFileVersion).filter_by(
        file_id=row.id, organization_id=membership.organization_id,
    ).order_by(ManagedFileVersion.version_number.desc()).with_for_update().first()
    next_version = (latest.version_number if latest else 0) + 1
    restored = ManagedFileVersion(
        organization_id=membership.organization_id, file_id=row.id,
        version_number=next_version, uploaded_by=user.id, object_key=restored_key,
        content_type=source.content_type, size_bytes=source.size_bytes,
        sha256=source.sha256, scan_status="clean",
    )
    db.add(restored)
    row.object_key = restored_key
    row.content_type = source.content_type
    row.size_bytes = source.size_bytes
    row.sha256 = source.sha256
    row.scan_status = "clean"
    _audit(db, user.id, membership.organization_id, "file.version_restored",
           "managed_file", row.id,
           f"source_version={source.version_number};new_version={next_version};sha256={source.sha256}")
    try:
        db.commit()
    except Exception:
        db.rollback()
        try:
            client.delete_object(Bucket=settings.s3_bucket, Key=restored_key)
        except Exception:
            pass
        raise
    db.refresh(row)
    return {
        "file_id": row.id, "source_version_id": source.id,
        "version_id": restored.id, "version_number": next_version,
        "sha256": row.sha256, "scan_status": row.scan_status,
    }


@router.get("/files/{file_id}/versions/{version_id}/download")
def download_file_version(file_id: int, version_id: int, membership=Depends(active_membership),
                          db: Session = Depends(get_db)):
    require_permission(membership, "read")
    file_row = db.query(ManagedFile).filter_by(id=file_id, organization_id=membership.organization_id, deleted_at=None).first()
    if not file_row:
        raise HTTPException(404, "File not found")
    _require_file_access(membership, file_row)
    version = db.query(ManagedFileVersion).filter_by(
        id=version_id, file_id=file_id, organization_id=membership.organization_id, scan_status="clean"
    ).first()
    if not version:
        raise HTTPException(404, "File version not found or not cleared for download")
    try:
        url = _s3().generate_presigned_url(
            "get_object",
            Params={
                "Bucket": settings.s3_bucket,
                "Key": version.object_key,
                "ResponseContentDisposition": f'attachment; filename="{_safe_disposition_name(file_row.name)}"',
                "ResponseContentType": "application/octet-stream",
            },
            ExpiresIn=300,
        )
    except Exception:
        raise HTTPException(502, "Private object storage could not issue a version download link")
    return {"url": url, "expires_in": 300, "version_number": version.version_number}

@router.get("/files/{file_id}/download")
def download_file(file_id: int, membership=Depends(active_membership), db: Session = Depends(get_db)):
    require_permission(membership, "read")
    row = db.query(ManagedFile).filter_by(id=file_id, organization_id=membership.organization_id,
                                          deleted_at=None, is_folder=False, scan_status="clean").first()
    if not row:
        raise HTTPException(404, "File not found or not cleared for download")
    _require_file_access(membership, row)
    try:
        url = _s3().generate_presigned_url(
            "get_object",
            Params={
                "Bucket": settings.s3_bucket,
                "Key": row.object_key,
                "ResponseContentDisposition": f'attachment; filename="{_safe_disposition_name(row.name)}"',
                "ResponseContentType": "application/octet-stream",
            },
            ExpiresIn=300,
        )
    except Exception:
        raise HTTPException(502, "Private object storage could not issue a download link")
    return {"url": url, "expires_in": 300, "name": row.name}


@router.post("/files/{file_id}/shares", status_code=201)
def create_file_share(file_id: int, payload: ShareIn, membership=Depends(active_membership),
                      user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_permission(membership, "manage")
    row = db.query(ManagedFile).filter_by(id=file_id, organization_id=membership.organization_id,
                                          deleted_at=None, is_folder=False, scan_status="clean").first()
    if not row:
        raise HTTPException(404, "File not found or not cleared for sharing")
    _require_file_access(membership, row)
    token = secrets.token_urlsafe(32)
    share = ManagedFileShare(organization_id=membership.organization_id, file_id=row.id, created_by=user.id,
                             token_hash=hashlib.sha256(token.encode()).hexdigest(),
                             expires_at=_utc() + timedelta(hours=payload.expires_in_hours),
                             max_downloads=payload.max_downloads)
    db.add(share); db.flush()
    _audit(db, user.id, membership.organization_id, "file.share_created", "managed_file_share", share.id, row.name)
    db.commit()
    return {"id": share.id, "token": token, "download_path": f"/api/v1/files/shared/{token}/download",
            "expires_at": share.expires_at.isoformat(), "max_downloads": share.max_downloads}


@router.get("/files/shared/{token}/download")
def download_shared_file(token: str, db: Session = Depends(get_db)):
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    db.execute(text("SELECT set_config('app.file_share_hash', :value, true)"), {"value": token_hash})
    share = db.query(ManagedFileShare).filter_by(token_hash=token_hash, revoked_at=None).with_for_update().first()
    if not share or share.expires_at <= _utc() or share.downloads >= share.max_downloads:
        raise HTTPException(404, "Share link is invalid, expired or exhausted")
    row = db.query(ManagedFile).filter_by(id=share.file_id, organization_id=share.organization_id,
                                          deleted_at=None, is_folder=False, scan_status="clean").first()
    if not row:
        raise HTTPException(404, "Shared file is unavailable")
    try:
        url = _s3().generate_presigned_url(
            "get_object",
            Params={
                "Bucket": settings.s3_bucket,
                "Key": row.object_key,
                "ResponseContentDisposition": f'attachment; filename="{_safe_disposition_name(row.name)}"',
                "ResponseContentType": "application/octet-stream",
            },
            ExpiresIn=300,
        )
    except Exception:
        raise HTTPException(502, "Private object storage could not issue a download link")
    share.downloads += 1
    db.commit()
    return {"url": url, "expires_in": 300, "name": row.name}


@router.get("/files/shares")
def list_file_shares(membership=Depends(active_membership), db: Session = Depends(get_db)):
    require_permission(membership, "manage")
    rows = db.query(ManagedFileShare).filter_by(organization_id=membership.organization_id).order_by(
        ManagedFileShare.created_at.desc()).limit(200).all()
    return [{"id": x.id, "file_id": x.file_id, "expires_at": x.expires_at.isoformat(),
             "max_downloads": x.max_downloads, "downloads": x.downloads,
             "revoked_at": x.revoked_at.isoformat() if x.revoked_at else None} for x in rows]


@router.post("/files/shares/{share_id}/revoke")
def revoke_file_share(share_id: int, membership=Depends(active_membership), user: User = Depends(current_user),
                      db: Session = Depends(get_db)):
    require_permission(membership, "manage")
    row = db.query(ManagedFileShare).filter_by(id=share_id, organization_id=membership.organization_id).first()
    if not row:
        raise HTTPException(404, "Share not found")
    row.revoked_at = _utc()
    _audit(db, user.id, membership.organization_id, "file.share_revoked", "managed_file_share", row.id)
    db.commit()
    return {"id": row.id, "revoked": True}


@router.get("/admin/platform/subscription-payments")
def admin_subscription_payments(status: str = Query(default="pending_verification"),
                                user: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    query = db.query(SubscriptionPayment)
    if status != "all":
        query = query.filter_by(status=status)
    rows = query.order_by(SubscriptionPayment.created_at.desc()).limit(500).all()
    return [{"id": x.id, "organization_id": x.organization_id, "subscription_id": x.subscription_id,
             "amount": str(x.amount), "currency": x.currency, "method": x.method,
             "external_reference": x.external_reference, "status": x.status,
             "created_at": x.created_at.isoformat()} for x in rows]


class PaymentReviewIn(BaseModel):
    decision: Literal["verified", "rejected"]
    note: str = Field(default="", max_length=500)


@router.post("/admin/platform/subscription-payments/{payment_id}/review")
def review_subscription_payment(payment_id: int, payload: PaymentReviewIn,
                                user: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    payment = db.query(SubscriptionPayment).filter_by(id=payment_id).with_for_update().first()
    if not payment or payment.status != "pending_verification":
        raise HTTPException(404, "Pending subscription payment not found")
    subscription = db.query(OrganizationSubscription).filter_by(
        id=payment.subscription_id, organization_id=payment.organization_id).with_for_update().first()
    if not subscription:
        raise HTTPException(409, "Subscription record is inconsistent")
    change_request = None
    requested_change_plan = None
    if payment.idempotency_key.startswith("plan-change-"):
        try:
            change_request_id = int(payment.idempotency_key.removeprefix("plan-change-"))
        except ValueError as exc:
            raise HTTPException(409, "Plan-change payment reference is malformed") from exc
        change_request = db.query(SubscriptionChangeRequest).filter_by(
            id=change_request_id, organization_id=payment.organization_id,
            subscription_id=subscription.id, status="approved",
        ).with_for_update().first()
        if not change_request:
            raise HTTPException(409, "Approved plan-change request not found")
        requested_change_plan = db.query(SubscriptionPlan).filter_by(
            id=change_request.requested_plan_id, is_active=True
        ).first()
        if not requested_change_plan:
            raise HTTPException(409, "Requested plan is no longer active")
    payment.status = payload.decision
    payment.verified_by = user.id
    payment.verified_at = _utc()
    payment.review_note = payload.note.strip()
    if payload.decision == "verified":
        plan = requested_change_plan or db.get(SubscriptionPlan, subscription.plan_id)
        if not plan or not plan.is_active:
            raise HTTPException(409, "The subscription plan is inactive; payment cannot activate or renew it")
        if payment.amount != plan.amount or payment.currency != plan.currency:
            raise HTTPException(409, "Verified payment does not match the target plan amount and currency")
        if change_request:
            subscription.plan_id = plan.id
            subscription.amount = plan.amount
            subscription.currency = plan.currency
            subscription.billing_interval = plan.interval
        now = _utc()
        months = 12 if subscription.billing_interval == "yearly" else 1
        effective_status = _subscription_effective_status(subscription, now)
        if effective_status in {"pending_payment", "expired"}:
            # A first activation or an expired-term renewal starts a fresh term
            # from settlement confirmation; it never backdates access.
            subscription.starts_at = now
            subscription.ends_at = _add_months(now, months)
        elif subscription.status in {"active", "past_due", "trialing"}:
            base = subscription.ends_at or now
            if base.tzinfo is None:
                base = base.replace(tzinfo=timezone.utc)
            # Renewal never shortens an unexpired term; overdue subscriptions
            # resume from the verification time rather than extending an expired term.
            if base <= now:
                base = now
            subscription.ends_at = _add_months(base, months)
            if subscription.starts_at is None:
                subscription.starts_at = now
        else:
            raise HTTPException(409, "Subscription cannot be activated or renewed in its current state")
        subscription.status = "active"
    else:
        if change_request:
            change_request.status = "rejected"
            change_request.decided_by = user.id
            change_request.decided_at = _utc()
            change_request.decision_note = payload.note.strip()
        elif subscription.status == "pending_payment":
            # A rejected first payment must not leave a phantom active contract.
            # Rejected renewals never revoke an already-paid or expired term.
            subscription.status = "payment_rejected"
    _audit(db, user.id, payment.organization_id, "subscription.payment_reviewed",
           "subscription_payment", payment.id, f"decision={payload.decision};note={payment.review_note}")
    db.commit()
    return {
        "payment_id": payment.id,
        "payment_status": payment.status,
        "subscription_status": _subscription_effective_status(subscription),
    }
