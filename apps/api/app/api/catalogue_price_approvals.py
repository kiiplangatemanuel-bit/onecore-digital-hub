"""Superadmin-controlled, versioned approval workflow for BOS catalogue prices."""
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import AuditEvent, User
from app.core.platform_solution_models import PlatformSolutionCategory, PlatformSolutionCategoryPrice
from app.core.security import require_root_superadmin, require_platform_permission

router = APIRouter(prefix="/api/v1/admin/platform/catalogue/prices", tags=["catalogue price approvals"])


class PriceDraftIn(BaseModel):
    category_key: str = Field(min_length=2, max_length=80)
    monthly_amount: Decimal
    annual_amount: Decimal
    currency: str = Field(default="KES", min_length=3, max_length=3)
    effective_from: datetime
    effective_to: Optional[datetime] = None
    reason: str = Field(min_length=5, max_length=500)

    @field_validator("currency")
    @classmethod
    def currency_upper(cls, value):
        value = value.strip().upper()
        if value != "KES":
            raise ValueError("BOS catalogue checkout currently supports KES pricing only")
        return value

    @field_validator("monthly_amount", "annual_amount")
    @classmethod
    def positive_amount(cls, value):
        if (not value.is_finite() or value <= 0
                or value > Decimal("9999999999999999.99")
                or value != value.quantize(Decimal("1"))):
            raise ValueError("KES price must be a finite positive whole amount")
        return value

    @field_validator("effective_from", "effective_to")
    @classmethod
    def timezone_required(cls, value):
        if value is not None and value.tzinfo is None:
            raise ValueError("Effective dates must include a timezone")
        return value

    @field_validator("effective_to")
    @classmethod
    def valid_window(cls, value, info):
        start = info.data.get("effective_from")
        if value is not None and start is not None and value <= start:
            raise ValueError("effective_to must be later than effective_from")
        return value


class PriceDecisionIn(BaseModel):
    reason: str = Field(min_length=5, max_length=500)


def _serialize(row):
    return {
        "id": row.id, "category_id": row.category_id, "version": row.version,
        "monthly_amount": str(row.monthly_amount), "annual_amount": str(row.annual_amount),
        "currency": row.currency, "status": row.approval_status,
        "effective_from": row.effective_from.isoformat(),
        "effective_to": row.effective_to.isoformat() if row.effective_to else None,
        "change_reason": row.change_reason, "created_by_user_id": row.created_by_user_id,
        "created_at": row.created_at.isoformat(),
        "approved_by_user_id": row.approved_by_user_id,
        "approved_at": row.approved_at.isoformat() if row.approved_at else None,
        "approval_reason": row.approval_reason,
    }


@router.get("")
def list_price_versions(
    category_key: str | None = None,
    _actor: User = Depends(require_platform_permission("catalogue.prices.approve")),
    db: Session = Depends(get_db),
):
    query = db.query(PlatformSolutionCategoryPrice, PlatformSolutionCategory).join(
        PlatformSolutionCategory, PlatformSolutionCategory.id == PlatformSolutionCategoryPrice.category_id
    )
    if category_key:
        query = query.filter(PlatformSolutionCategory.category_key == category_key)
    rows = query.order_by(
        PlatformSolutionCategory.category_key, PlatformSolutionCategoryPrice.version.desc()
    ).limit(500).all()
    return [{"category_key": category.category_key, **_serialize(price)} for price, category in rows]


@router.post("", status_code=201)
def create_price_version(
    payload: PriceDraftIn,
    actor: User = Depends(require_root_superadmin),
    db: Session = Depends(get_db),
):
    """Create a new immutable pending version; never publish at draft creation."""
    category = db.query(PlatformSolutionCategory).filter_by(
        category_key=payload.category_key
    ).with_for_update().first()
    if not category:
        raise HTTPException(404, "Solution category not found")
    if payload.effective_to and payload.effective_to <= payload.effective_from:
        raise HTTPException(422, "effective_to must be later than effective_from")
    latest = db.query(func.max(PlatformSolutionCategoryPrice.version)).filter_by(
        category_id=category.id
    ).scalar() or 0
    row = PlatformSolutionCategoryPrice(
        category_id=category.id, version=int(latest) + 1,
        monthly_amount=payload.monthly_amount, annual_amount=payload.annual_amount,
        currency=payload.currency, is_current=False,
        effective_from=payload.effective_from, effective_to=payload.effective_to,
        change_reason=payload.reason, created_by_user_id=actor.id,
        approval_status="pending", approval_reason="",
    )
    db.add(row)
    db.flush()
    db.add(AuditEvent(
        actor_user_id=actor.id, organization_id=None,
        action="catalogue.price.version_created", resource_type="solution_category_price",
        resource_id=str(row.id),
        detail=f"category={category.category_key};version={row.version};reason={payload.reason}",
    ))
    db.commit()
    db.refresh(row)
    return {"category_key": category.category_key, **_serialize(row)}


@router.post("/{price_id}/approve")
def approve_price_version(
    price_id: int,
    payload: PriceDecisionIn,
    actor: User = Depends(require_platform_permission("catalogue.prices.approve")),
    db: Session = Depends(get_db),
):
    """Approve a pending version as Root Superadmin or explicitly delegated approver."""
    row = db.query(PlatformSolutionCategoryPrice).filter_by(id=price_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Price version not found")
    if row.approval_status != "pending":
        raise HTTPException(409, "Only pending price versions can be approved")
    latest = db.query(func.max(PlatformSolutionCategoryPrice.version)).filter_by(
        category_id=row.category_id
    ).scalar()
    if row.version != latest:
        raise HTTPException(409, "A newer price version exists; approve the latest version only")
    now = datetime.now(timezone.utc)
    effective_from = row.effective_from
    if effective_from.tzinfo is None:
        effective_from = effective_from.replace(tzinfo=timezone.utc)
    if effective_from < now:
        raise HTTPException(422, "A price cannot be approved with a past effective_from date")
    latest_approved_start = db.query(func.max(PlatformSolutionCategoryPrice.effective_from)).filter(
        PlatformSolutionCategoryPrice.category_id == row.category_id,
        PlatformSolutionCategoryPrice.approval_status == "approved",
    ).scalar()
    if latest_approved_start is not None:
        if latest_approved_start.tzinfo is None:
            latest_approved_start = latest_approved_start.replace(tzinfo=timezone.utc)
        if latest_approved_start >= effective_from:
            raise HTTPException(409, "The new price must start after the latest approved price version")
    effective_to = row.effective_to
    if effective_to is not None and effective_to.tzinfo is None:
        effective_to = effective_to.replace(tzinfo=timezone.utc)
    if effective_to is not None and effective_to <= effective_from:
        raise HTTPException(422, "Invalid effective date window")
    row.approval_status = "approved"
    row.approved_by_user_id = actor.id
    row.approved_at = now
    row.approval_reason = payload.reason
    # Close the preceding approved period at this version's start. Amounts and
    # version identifiers remain unchanged; only the effective boundary is set.
    previous = db.query(PlatformSolutionCategoryPrice).filter(
        PlatformSolutionCategoryPrice.category_id == row.category_id,
        PlatformSolutionCategoryPrice.approval_status == "approved",
        PlatformSolutionCategoryPrice.effective_from < effective_from,
        PlatformSolutionCategoryPrice.id != row.id,
    ).order_by(PlatformSolutionCategoryPrice.effective_from.desc()).with_for_update().first()
    if previous:
        previous_end = previous.effective_to
        if previous_end is not None and previous_end.tzinfo is None:
            previous_end = previous_end.replace(tzinfo=timezone.utc)
        if previous_end is None or previous_end > effective_from:
            previous.effective_to = effective_from
    category = db.get(PlatformSolutionCategory, row.category_id)
    db.add(AuditEvent(
        actor_user_id=actor.id, organization_id=None,
        action="catalogue.price.version_approved", resource_type="solution_category_price",
        resource_id=str(row.id),
        detail=f"category={category.category_key};version={row.version};reason={payload.reason}",
    ))
    db.commit()
    db.refresh(row)
    return {"category_key": category.category_key, **_serialize(row)}


@router.post("/{price_id}/reject")
def reject_price_version(
    price_id: int,
    payload: PriceDecisionIn,
    actor: User = Depends(require_platform_permission("catalogue.prices.approve")),
    db: Session = Depends(get_db),
):
    row = db.query(PlatformSolutionCategoryPrice).filter_by(id=price_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Price version not found")
    if row.approval_status != "pending":
        raise HTTPException(409, "Only pending price versions can be rejected")
    row.approval_status = "rejected"
    row.approval_reason = payload.reason
    category = db.get(PlatformSolutionCategory, row.category_id)
    db.add(AuditEvent(
        actor_user_id=actor.id, organization_id=None,
        action="catalogue.price.version_rejected", resource_type="solution_category_price",
        resource_id=str(row.id),
        detail=f"category={category.category_key};version={row.version};reason={payload.reason}",
    ))
    db.commit()
    db.refresh(row)
    return {"category_key": category.category_key, **_serialize(row)}
