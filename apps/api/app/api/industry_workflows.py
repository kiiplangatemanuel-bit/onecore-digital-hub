"""Tenant-isolated operational registers for property, hospitality, restaurant and field industries.

The register keeps organization-owned operational records in the shared records table.
Lifecycle changes are explicit, validated and audited; this is not a substitute for
specialist accounting, food-safety, lodging-tax or statutory integrations.
"""
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import AuditEvent, Record, User, Organization, InventoryProduct, InventoryStockMovement, POSSale, POSPayment, POSAccountingLink, AccountingJournal
from app.core.inventory_models import InventoryWarehouse, InventoryReservation
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.core.authorization import require_permission, can_access_branch, branch_scope_ids

router = APIRouter(prefix="/api/v1/industry", tags=["industry operations"])

RESOURCE_TYPES = {
    "property": {"properties", "units", "tenants", "leases", "rent_invoices", "maintenance", "inspections"},
    "hotel": {"rooms", "guests", "reservations", "housekeeping", "folios", "maintenance"},
    "restaurant": {"menu", "recipes", "tables", "orders", "kitchen_tickets", "reservations", "shifts", "waste"},
    "industry": {"work_orders", "assets", "maintenance", "quality_inspections", "field_activities", "sites"},
    "services": {
        "service_catalog", "bookings", "appointments", "job_cards", "work_orders",
        "technicians", "projects", "tasks", "quotations", "contracts",
        "recurring_billing", "contract_amendments", "support_cases", "equipment", "service_history",
        "completion_reports", "feedback",
    },
}
TRANSITIONS = {
    "properties": {"draft": {"active", "inactive"}, "active": {"inactive"}, "inactive": {"active"}},
    "units": {"draft": {"available", "maintenance"}, "available": {"occupied", "maintenance", "inactive"}, "occupied": {"available", "maintenance"}, "maintenance": {"available", "inactive"}},
    "tenants": {"draft": {"active", "inactive"}, "active": {"inactive"}},
    "leases": {"draft": {"pending_approval", "active", "cancelled"}, "pending_approval": {"active", "rejected"}, "active": {"terminated", "expired"}},
    "rent_invoices": {"draft": {"issued", "cancelled"}, "issued": {"part_paid", "paid", "overdue"}, "part_paid": {"paid", "overdue"}, "overdue": {"part_paid", "paid"}},
    "maintenance": {"draft": {"assigned", "cancelled"}, "assigned": {"in_progress", "cancelled"}, "in_progress": {"completed", "on_hold"}, "on_hold": {"in_progress", "cancelled"}},
    "inspections": {"draft": {"scheduled", "cancelled"}, "scheduled": {"completed"}, "completed": {"approved", "rejected"}},
    "rooms": {"draft": {"available", "out_of_service"}, "available": {"reserved", "occupied", "dirty", "out_of_service"}, "reserved": {"occupied", "available", "out_of_service"}, "occupied": {"dirty", "available"}, "dirty": {"cleaning"}, "cleaning": {"available", "out_of_service"}, "out_of_service": {"available"}},
    "guests": {"draft": {"active", "inactive"}, "active": {"inactive"}},
    "reservations": {"draft": {"confirmed", "cancelled"}, "confirmed": {"checked_in", "cancelled", "no_show"}, "checked_in": {"checked_out"},},
    "housekeeping": {"draft": {"assigned"}, "assigned": {"in_progress", "cancelled"}, "in_progress": {"completed", "inspection_required"}, "inspection_required": {"completed", "rework"}},
    "folios": {"draft": {"open"}, "open": {"part_paid", "settled"}, "part_paid": {"settled"}},
    "menu": {"draft": {"active", "inactive"}, "active": {"inactive"}},
    "recipes": {"draft": {"active", "inactive"}, "active": {"inactive"}},
    "tables": {"draft": {"available"}, "available": {"seated", "reserved", "inactive"}, "reserved": {"seated", "available"}, "seated": {"available"}},
    "orders": {"draft": {"submitted", "cancelled"}, "submitted": {"in_kitchen", "cancelled"}, "in_kitchen": {"ready", "cancelled"}, "ready": {"served"}, "served": {"settled"}},
    "kitchen_tickets": {"queued": {"preparing", "cancelled"}, "preparing": {"ready", "cancelled"}, "ready": {"collected"}},
    "shifts": {"draft": {"open"}, "open": {"closing"}, "closing": {"closed"}},
    "waste": {"draft": {"recorded", "rejected"}},
    "work_orders": {"draft": {"assigned", "cancelled"}, "assigned": {"in_progress", "cancelled"}, "in_progress": {"completed", "on_hold"}, "on_hold": {"in_progress", "cancelled"}},
    "assets": {"draft": {"active", "retired"}, "active": {"maintenance", "retired"}, "maintenance": {"active", "retired"}},
    "quality_inspections": {"draft": {"in_review", "rejected"}, "in_review": {"approved", "rejected"}},
    "field_activities": {"draft": {"scheduled", "cancelled"}, "scheduled": {"in_progress", "cancelled"}, "in_progress": {"completed"}},
    "sites": {"draft": {"active", "inactive"}, "active": {"inactive"}},
    "service_catalog": {"draft": {"active", "inactive"}, "active": {"inactive"}, "inactive": {"active"}},
    "bookings": {"draft": {"confirmed", "cancelled"}, "confirmed": {"in_progress", "cancelled", "no_show"}, "in_progress": {"completed"}},
    "appointments": {"draft": {"scheduled", "cancelled"}, "scheduled": {"checked_in", "cancelled", "no_show"}, "checked_in": {"completed"}},
    "job_cards": {"draft": {"assigned", "cancelled"}, "assigned": {"in_progress", "cancelled"}, "in_progress": {"awaiting_review", "on_hold"}, "awaiting_review": {"completed", "rework"}, "on_hold": {"in_progress", "cancelled"}},
    "work_orders": {"draft": {"assigned", "cancelled"}, "assigned": {"in_progress", "cancelled"}, "in_progress": {"completed", "on_hold"}, "on_hold": {"in_progress", "cancelled"}},
    "technicians": {"draft": {"active", "inactive"}, "active": {"inactive"}, "inactive": {"active"}},
    "projects": {"draft": {"planned", "cancelled"}, "planned": {"in_progress", "cancelled"}, "in_progress": {"on_hold", "completed"}, "on_hold": {"in_progress", "cancelled"}},
    "tasks": {"draft": {"assigned", "cancelled"}, "assigned": {"in_progress", "cancelled"}, "in_progress": {"completed", "blocked"}, "blocked": {"assigned", "cancelled"}},
    "quotations": {"draft": {"sent", "cancelled"}, "sent": {"accepted", "rejected", "expired"}, "accepted": {"converted"}},
    "contracts": {"draft": {"pending_approval", "active", "cancelled"}, "pending_approval": {"active", "rejected"}, "active": {"expired", "terminated"}},
    "recurring_billing": {"draft": {"active", "cancelled"}, "active": {"paused", "cancelled"}, "paused": {"active", "cancelled"}},
    "support_cases": {"draft": {"open", "cancelled"}, "open": {"assigned", "resolved"}, "assigned": {"in_progress", "resolved"}, "in_progress": {"waiting_customer", "resolved"}, "waiting_customer": {"in_progress", "closed"}, "resolved": {"closed", "reopened"}, "reopened": {"assigned", "in_progress"}},
    "equipment": {"draft": {"active", "retired"}, "active": {"maintenance", "retired"}, "maintenance": {"active", "retired"}},
    "service_history": {"draft": {"recorded", "voided"}},
    "completion_reports": {"draft": {"submitted"}, "submitted": {"approved", "rejected"}, "rejected": {"submitted"}},
    "feedback": {"draft": {"submitted"}, "submitted": {"reviewed", "rejected"}},
}


def _assert_industry_branch(membership, branch_id, *, require_branch=False):
    """Prevent branch-scoped members from creating or mutating org-wide records."""
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        if branch_id is None:
            raise HTTPException(422 if require_branch else 404,
                "A branch-scoped member cannot create or modify an organization-wide industry record")
        if str(branch_id) not in allowed:
            raise HTTPException(404, "Resource not found")
    elif branch_id is not None and not can_access_branch(membership, str(branch_id)):
        raise HTTPException(404, "Branch not found")


def _kind(domain: str, resource_type: str):
    if domain not in RESOURCE_TYPES or resource_type not in RESOURCE_TYPES[domain]:
        raise HTTPException(404, "Unknown industry resource")
    return resource_type

# Some resource names are shared across industries but represent different
# operational state machines. Domain overrides take precedence over the
# generic resource lifecycle map.
DOMAIN_TRANSITIONS = {
    "services": {
        "job_cards": {
            "draft": {"assigned", "cancelled"},
            "assigned": {"in_progress", "cancelled"},
            "in_progress": {"awaiting_review", "on_hold"},
            "awaiting_review": {"completed", "rework"},
            "rework": {"in_progress"},
            "on_hold": {"in_progress", "cancelled"},
        },
        "work_orders": {
            "draft": {"assigned", "cancelled"},
            "assigned": {"in_progress", "cancelled"},
            "in_progress": {"awaiting_review", "on_hold"},
            "awaiting_review": {"completed", "rework"},
            "rework": {"in_progress"},
            "on_hold": {"in_progress", "cancelled"},
        },
    },
    "hotel": {
        "reservations": {
            "draft": {"confirmed", "cancelled"},
            "confirmed": {"checked_in", "cancelled", "no_show"},
            "checked_in": {"checked_out"},
        },
    },
    "restaurant": {
        "reservations": {
            "draft": {"confirmed", "cancelled"},
            "confirmed": {"seated", "cancelled", "no_show"},
            "seated": {"completed", "cancelled"},
        },
    },
}


def allowed_transitions(domain: str, resource_type: str, current_status: str) -> set[str]:
    """Return the lifecycle targets for this specific industry resource."""
    states = DOMAIN_TRANSITIONS.get(domain, {}).get(resource_type)
    if states is None:
        states = TRANSITIONS.get(resource_type, {})
    return set(states.get(current_status, set()))


def _view(row: Record):
    return {**(row.data or {}), "id": row.id, "organization_id": row.organization_id,
            "branch_id": row.branch_id, "created_at": row.created_at.isoformat(),
            "updated_at": row.updated_at.isoformat()}


def _audit(db: Session, user: User, org_id: int, action: str, kind: str, row_id: int, detail: str = ""):
    db.add(AuditEvent(actor_user_id=user.id, organization_id=org_id, action=action,
                      resource_type=kind, resource_id=str(row_id), detail=detail[:1000]))


@router.get("/{domain}/{resource_type}")
def list_industry_records(domain: str, resource_type: str,
                          status: str | None = Query(default=None, max_length=40),
                          branch_id: str | None = Query(default=None, max_length=100),
                          membership=Depends(active_membership), db: Session = Depends(get_db)):
    kind = _kind(domain, resource_type)
    require_permission(membership, "read")
    query = db.query(Record).filter_by(organization_id=membership.organization_id,
                                       module_key="industry_operations", record_type=f"{domain}.{kind}")
    if branch_id:
        if not can_access_branch(membership, branch_id):
            raise HTTPException(404, "Resource not found")
        query = query.filter_by(branch_id=branch_id)
    allowed_branches = branch_scope_ids(membership)
    if allowed_branches is not None:
        if not allowed_branches:
            return []
        query = query.filter(Record.branch_id.in_(allowed_branches))
    if status:
        query = query.filter(Record.data["status"].as_string() == status)
    return [_view(row) for row in query.order_by(Record.id.desc()).limit(500).all()]


@router.post("/{domain}/{resource_type}", status_code=201)
def create_industry_record(domain: str, resource_type: str, payload: dict[str, Any] = Body(...),
                           membership=Depends(active_membership), user: User = Depends(current_user),
                           db: Session = Depends(get_db)):
    kind = _kind(domain, resource_type)
    require_permission(membership, "create")
    if not isinstance(payload, dict) or not payload:
        raise HTTPException(422, "A non-empty operational record is required")
    data = dict(payload)
    branch_id = data.pop("branch_id", None)
    branch_id = str(branch_id) if branch_id not in (None, "") else None
    _assert_industry_branch(membership, branch_id, require_branch=True)
    initial_status = "queued" if kind == "kitchen_tickets" else "draft"
    supplied_status = data.get("status")
    if supplied_status not in (None, initial_status):
        raise HTTPException(422, "New operational records must begin in their initial lifecycle state")
    data["status"] = initial_status
    if domain == "hotel" and kind == "folios":
        protected_folio_fields = {"entries", "balance_due", "deposit_balance"}
        if protected_folio_fields.intersection(data):
            raise HTTPException(422, "Folio ledger entries and balances are created only by the folio accounting API")
        data.update(entries=[], balance_due="0.00", deposit_balance="0.00")
    if domain == "restaurant" and kind == "orders" and {"pos_sale_id", "pos_accounting_journal_id"}.intersection(data):
        raise HTTPException(422, "POS checkout links can be assigned only through the restaurant POS reconciliation API")
    row = Record(organization_id=membership.organization_id, module_key="industry_operations",
                 record_type=f"{domain}.{kind}", data=data, branch_id=str(branch_id) if branch_id else None,
                 created_by=user.id)
    db.add(row)
    db.flush()
    _validate_initial_linked_relationship(db, membership, row, domain, kind)
    _audit(db, user, membership.organization_id, f"industry.{domain}.{kind}.created", f"{domain}.{kind}", row.id)
    db.commit()
    db.refresh(row)
    return _view(row)


LINKED_RELATIONSHIP_FIELDS = {
    ("property", "leases"): {"unit_id"},
    ("hotel", "reservations"): {"room_id", "guest_id"},
    ("hotel", "folios"): {"reservation_id", "guest_id", "room_id"},
    ("hotel", "housekeeping"): {"room_id"},
    ("hotel", "maintenance"): {"room_id"},
    ("restaurant", "reservations"): {"table_id"},
    ("services", "appointments"): {"booking_id"},
    ("services", "job_cards"): {"booking_id", "accounting_invoice_id", "accounting_invoice_number", "accounting_journal_id", "accounting_invoice_total", "accounting_invoice_currency"},
    ("services", "work_orders"): {"equipment_id", "accounting_invoice_id", "accounting_invoice_number", "accounting_journal_id", "accounting_invoice_total", "accounting_invoice_currency"},
    ("services", "tasks"): {"project_id"},
    ("services", "contracts"): {"quotation_id", "amendment_history"},
    ("services", "contract_amendments"): {"contract_id", "status", "decided_by", "decided_at"},
    ("services", "recurring_billing"): {
        "contract_id", "generated_invoices", "next_invoice_date", "amount", "currency",
        "frequency_months", "due_days", "control_account_id", "revenue_account_id",
        "tax_rate", "tax_account_id", "retry_attempts", "next_retry_at",
        "last_error", "retry_exhausted",
    },
    ("restaurant", "menu"): {"recipe_id", "pos_product_id"},
    ("restaurant", "kitchen_tickets"): {"order_id"},
    ("restaurant", "orders"): {
        "pos_sale_id", "pos_accounting_journal_id", "total_amount", "lines",
    },
}


def _assert_linked_relationship_immutable(domain: str, kind: str, payload: dict[str, Any]):
    protected = set(LINKED_RELATIONSHIP_FIELDS.get((domain, kind), set()))
    if (domain, kind) == ("hotel", "folios"):
        protected.update({"entries", "balance_due", "deposit_balance"})
    changed = protected.intersection(payload)
    if changed:
        field = sorted(changed)[0]
        raise HTTPException(
            422,
            f"{field} cannot be changed after creation; cancel or close the existing record and create a new one",
        )


@router.patch("/{domain}/{resource_type}/{record_id}")
def update_industry_record(domain: str, resource_type: str, record_id: int,
                           payload: dict[str, Any] = Body(...),
                           membership=Depends(active_membership), user: User = Depends(current_user),
                           db: Session = Depends(get_db)):
    kind = _kind(domain, resource_type)
    require_permission(membership, "update")
    row = db.query(Record).filter_by(id=record_id, organization_id=membership.organization_id,
        module_key="industry_operations", record_type=f"{domain}.{kind}").with_for_update().first()
    if not row:
        raise HTTPException(404, "Resource not found")
    if "status" in payload:
        raise HTTPException(422, "Use the lifecycle transition endpoint to change status")
    if "branch_id" in payload:
        raise HTTPException(422, "Branch ownership cannot be changed after record creation")
    _assert_linked_relationship_immutable(domain, kind, payload)
    _assert_industry_branch(membership, row.branch_id)
    candidate = type("IndustryCandidate", (), {})()
    candidate.data = {**(row.data or {}), **payload}
    candidate.branch_id = row.branch_id
    _validate_initial_linked_relationship(db, membership, candidate, domain, kind)
    row.data = candidate.data
    row.updated_at = datetime.now(timezone.utc)
    _audit(db, user, membership.organization_id, f"industry.{domain}.{kind}.updated", f"{domain}.{kind}", row.id)
    db.commit()
    db.refresh(row)
    return _view(row)


def _linked_record(db, membership, source, domain, resource_type, field):
    data = source.data or {}
    linked_id = data.get(field)
    if linked_id in (None, ""):
        return None
    try:
        linked_id = int(linked_id)
    except (TypeError, ValueError):
        raise HTTPException(422, f"{field} must be a valid resource ID")
    linked = db.query(Record).filter_by(
        id=linked_id, organization_id=membership.organization_id,
        module_key="industry_operations", record_type=f"{domain}.{resource_type}",
    ).with_for_update().first()
    if not linked or linked.branch_id != source.branch_id:
        raise HTTPException(409, f"Linked {resource_type} record is missing or belongs to another branch")
    return linked



def _validate_initial_linked_relationship(db, membership, source, domain, kind):
    """Reject dangling or cross-branch links before an operational record is committed."""
    relationships = {
        ("property", "leases"): (("units", "unit_id"),),
        ("hotel", "reservations"): (("rooms", "room_id"), ("guests", "guest_id")),
        ("hotel", "folios"): (("reservations", "reservation_id"), ("guests", "guest_id"), ("rooms", "room_id")),
        ("hotel", "housekeeping"): (("rooms", "room_id"),),
        ("hotel", "maintenance"): (("rooms", "room_id"),),
        ("restaurant", "reservations"): (("tables", "table_id"),),
        ("services", "appointments"): (("bookings", "booking_id"), ("technicians", "technician_id")),
        ("services", "job_cards"): (("bookings", "booking_id"), ("technicians", "technician_id")),
        ("services", "work_orders"): (("equipment", "equipment_id"), ("technicians", "technician_id")),
        ("services", "tasks"): (("projects", "project_id"), ("technicians", "technician_id")),
        ("services", "recurring_billing"): (("contracts", "contract_id"),),
        ("services", "contracts"): (("quotations", "quotation_id"),),
        ("services", "contract_amendments"): (("contracts", "contract_id"),),
    }.get((domain, kind), ())
    for resource_type, field in relationships:
        _linked_record(db, membership, source, domain, resource_type, field)
    if domain == "restaurant" and kind == "menu":
        product_id = (source.data or {}).get("pos_product_id")
        if product_id not in (None, ""):
            try:
                product_id = int(product_id)
            except (TypeError, ValueError):
                raise HTTPException(422, "Menu POS product mapping must be a valid inventory product ID")
            product = db.query(InventoryProduct).filter_by(
                id=product_id, organization_id=membership.organization_id, is_active=True,
            ).first()
            if not product:
                raise HTTPException(409, "Menu POS product mapping is missing, inactive or belongs to another organization")



def _service_datetime(value, field_name):
    if not value:
        raise HTTPException(422, f"Service assignment requires {field_name}")
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        raise HTTPException(422, f"{field_name} must be an ISO-8601 datetime")
    return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)


def _assert_service_technician_capacity(db, membership, source, kind):
    """Require an active same-branch technician and prevent overlapping assigned work."""
    data = source.data or {}
    technician_id = data.get("technician_id")
    if technician_id in (None, ""):
        raise HTTPException(422, "A technician must be assigned before work can start")
    try:
        technician_id = int(technician_id)
    except (TypeError, ValueError):
        raise HTTPException(422, "technician_id must be a valid resource ID")
    technician = db.query(Record).filter_by(
        id=technician_id, organization_id=membership.organization_id,
        module_key="industry_operations", record_type="services.technicians",
        branch_id=source.branch_id,
    ).with_for_update().first()
    if not technician or (technician.data or {}).get("status") != "active":
        raise HTTPException(409, "Assigned technician is missing, inactive or belongs to another branch")
    start = _service_datetime(data.get("scheduled_start") or data.get("start_at"), "scheduled_start")
    end = _service_datetime(data.get("scheduled_end") or data.get("end_at"), "scheduled_end")
    if end <= start:
        raise HTTPException(422, "Service assignment end time must be after its start time")
    active_states = {"scheduled", "checked_in", "assigned", "in_progress"}
    candidates = db.query(Record).filter(
        Record.organization_id == membership.organization_id,
        Record.module_key == "industry_operations",
        Record.record_type.in_({
            "services.appointments", "services.job_cards", "services.work_orders",
        }),
        Record.branch_id == source.branch_id,
        Record.id != source.id,
    ).with_for_update().all()
    for candidate in candidates:
        other = candidate.data or {}
        if str(other.get("technician_id")) != str(technician_id) or other.get("status") not in active_states:
            continue
        other_start_value = other.get("scheduled_start") or other.get("start_at")
        other_end_value = other.get("scheduled_end") or other.get("end_at")
        if not other_start_value or not other_end_value:
            continue
        other_start = _service_datetime(other_start_value, "scheduled_start")
        other_end = _service_datetime(other_end_value, "scheduled_end")
        if other_start < other_end and start < other_end and end > other_start:
            raise HTTPException(409, "Technician already has overlapping scheduled work")


def _apply_linked_transition(db, membership, source, domain, kind, target):
    """Keep key linked operational resources consistent in the same transaction."""
    data = source.data or {}
    if domain == "services" and kind in {"appointments", "job_cards", "work_orders"} and target in {"checked_in", "in_progress"}:
        _assert_service_technician_capacity(db, membership, source, kind)
    if domain == "property" and kind == "leases":
        unit = _linked_record(db, membership, source, domain, "units", "unit_id")
        if not unit:
            return
        unit_data = dict(unit.data or {})
        if target == "active":
            if unit_data.get("status") != "available":
                raise HTTPException(409, "The lease unit is not available")
            unit_data.update(status="occupied", active_lease_id=source.id)
        elif target in {"terminated", "expired"}:
            if unit_data.get("active_lease_id") != source.id:
                raise HTTPException(409, "The lease does not own the unit occupancy")
            unit_data.update(status="available", last_lease_id=source.id)
            unit_data.pop("active_lease_id", None)
        else:
            return
        unit.data = unit_data
        unit.updated_at = datetime.now(timezone.utc)

    elif domain == "hotel" and kind == "reservations":
        room = _linked_record(db, membership, source, domain, "rooms", "room_id")
        if not room:
            return
        room_data = dict(room.data or {})
        if target == "confirmed":
            if room_data.get("status") != "available":
                raise HTTPException(409, "The hotel room is not available for reservation")
            room_data.update(status="reserved", reservation_id=source.id)
        elif target == "checked_in":
            if room_data.get("status") not in {"available", "reserved"}:
                raise HTTPException(409, "The reserved hotel room is not available for check-in")
            if room_data.get("reservation_id") not in (None, source.id):
                raise HTTPException(409, "The hotel room is reserved by another reservation")
            room_data.update(status="occupied", reservation_id=source.id)
        elif target == "checked_out":
            if room_data.get("status") != "occupied" or room_data.get("reservation_id") != source.id:
                raise HTTPException(409, "The reservation does not own the occupied hotel room")
            room_data.update(status="dirty", last_reservation_id=source.id)
            room_data.pop("reservation_id", None)
        elif target in {"cancelled", "no_show"}:
            if room_data.get("status") == "reserved" and room_data.get("reservation_id") == source.id:
                room_data.update(status="available", last_reservation_id=source.id)
                room_data.pop("reservation_id", None)
        else:
            return
        room.data = room_data
        room.updated_at = datetime.now(timezone.utc)

    elif domain == "hotel" and kind == "housekeeping":
        room = _linked_record(db, membership, source, domain, "rooms", "room_id")
        if not room:
            return
        room_data = dict(room.data or {})
        if target == "in_progress":
            if room_data.get("status") != "dirty":
                raise HTTPException(409, "Housekeeping can start only for a dirty room")
            room_data.update(status="cleaning", housekeeping_task_id=source.id)
        elif target == "completed":
            if room_data.get("status") != "cleaning" or room_data.get("housekeeping_task_id") != source.id:
                raise HTTPException(409, "This housekeeping task does not own the room cleaning state")
            room_data.update(status="available", last_housekeeping_task_id=source.id)
            room_data.pop("housekeeping_task_id", None)
        elif target == "rework":
            if room_data.get("housekeeping_task_id") != source.id:
                raise HTTPException(409, "This housekeeping task does not own the room cleaning state")
            room_data.update(status="dirty")
            room_data.pop("housekeeping_task_id", None)
        else:
            return
        room.data = room_data
        room.updated_at = datetime.now(timezone.utc)

    elif domain == "hotel" and kind == "maintenance":
        room = _linked_record(db, membership, source, domain, "rooms", "room_id")
        if not room:
            return
        room_data = dict(room.data or {})
        if target == "in_progress":
            if room_data.get("status") not in {"available", "dirty", "out_of_service"}:
                raise HTTPException(409, "Room cannot enter maintenance from its current state")
            room_data.update(status="out_of_service", maintenance_work_order_id=source.id)
        elif target == "completed":
            if room_data.get("maintenance_work_order_id") != source.id:
                raise HTTPException(409, "This maintenance work order does not own the room")
            room_data.update(status="dirty", last_maintenance_work_order_id=source.id)
            room_data.pop("maintenance_work_order_id", None)
        elif target == "cancelled":
            if room_data.get("maintenance_work_order_id") == source.id:
                room_data.update(status="dirty", last_maintenance_work_order_id=source.id)
                room_data.pop("maintenance_work_order_id", None)
        else:
            return
        room.data = room_data
        room.updated_at = datetime.now(timezone.utc)

    elif domain == "restaurant" and kind == "orders":
        order_data = dict(source.data or {})
        tickets = [
            ticket for ticket in db.query(Record).filter_by(
                organization_id=membership.organization_id,
                module_key="industry_operations",
                record_type="restaurant.kitchen_tickets",
                branch_id=source.branch_id,
            ).with_for_update().all()
            if str((ticket.data or {}).get("order_id")) == str(source.id)
        ]
        if target == "submitted":
            if tickets:
                raise HTTPException(409, "A kitchen ticket already exists for this order")
            lines = order_data.get("lines") or []
            if not isinstance(lines, list) or not lines:
                raise HTTPException(422, "Restaurant orders require at least one menu item")
            required_by_product = {}
            for line in lines:
                if not isinstance(line, dict):
                    raise HTTPException(422, "Each restaurant order line must be an object")
                try:
                    menu_id = int(line.get("menu_item_id"))
                    quantity = Decimal(str(line.get("quantity")))
                except (TypeError, ValueError, InvalidOperation):
                    raise HTTPException(422, "Restaurant order lines require valid menu_item_id and quantity")
                if quantity <= 0:
                    raise HTTPException(422, "Restaurant order quantities must be greater than zero")
                menu_item = db.query(Record).filter_by(
                    organization_id=membership.organization_id,
                    module_key="industry_operations", record_type="restaurant.menu", id=menu_id,
                    branch_id=source.branch_id,
                ).with_for_update().first()
                if not menu_item or (menu_item.data or {}).get("status") != "active":
                    raise HTTPException(409, "Order menu item is missing, inactive or belongs to another branch")
                recipe_id = (menu_item.data or {}).get("recipe_id")
                recipe = db.query(Record).filter_by(
                    organization_id=membership.organization_id,
                    module_key="industry_operations", record_type="restaurant.recipes",
                    id=recipe_id, branch_id=source.branch_id,
                ).with_for_update().first()
                if not recipe or (recipe.data or {}).get("status") != "active":
                    raise HTTPException(409, "Menu item has no active recipe in this branch")
                ingredients = (recipe.data or {}).get("ingredients") or []
                if not isinstance(ingredients, list) or not ingredients:
                    raise HTTPException(409, "Active restaurant recipes must contain ingredients")
                for ingredient in ingredients:
                    try:
                        product_id = int(ingredient.get("product_id"))
                        per_item = Decimal(str(ingredient.get("quantity")))
                    except (AttributeError, TypeError, ValueError, InvalidOperation):
                        raise HTTPException(422, "Recipe ingredients require product_id and quantity")
                    if per_item <= 0:
                        raise HTTPException(422, "Recipe ingredient quantities must be positive")
                    product = db.query(InventoryProduct).filter_by(
                        id=product_id, organization_id=membership.organization_id, is_active=True,
                    ).with_for_update().first()
                    if not product:
                        raise HTTPException(409, "Recipe ingredient is missing or inactive")
                    required_by_product[product_id] = required_by_product.get(product_id, Decimal("0")) + (per_item * quantity)
            issue_lines = []
            warehouses = db.query(InventoryWarehouse).filter_by(
                organization_id=membership.organization_id, branch_id=source.branch_id, is_active=True,
            ).order_by(InventoryWarehouse.id).all()
            for product_id, required in sorted(required_by_product.items()):
                remaining = required
                allocations = []
                if warehouses:
                    for warehouse in warehouses:
                        on_hand = Decimal(str(db.query(func.coalesce(func.sum(InventoryStockMovement.quantity_delta), 0)).filter(
                            InventoryStockMovement.organization_id == membership.organization_id,
                            InventoryStockMovement.product_id == product_id,
                            InventoryStockMovement.branch_id == source.branch_id,
                            InventoryStockMovement.warehouse_id == warehouse.id,
                        ).scalar() or 0))
                        reservations = db.query(InventoryReservation).filter_by(
                            organization_id=membership.organization_id, warehouse_id=warehouse.id,
                            product_id=product_id, status="active",
                        ).all()
                        reserved = Decimal("0")
                        now_utc = datetime.now(timezone.utc)
                        for reservation in reservations:
                            expiry = reservation.expires_at
                            if expiry.tzinfo is None:
                                expiry = expiry.replace(tzinfo=timezone.utc)
                            if expiry > now_utc:
                                reserved += Decimal(str(reservation.quantity))
                        available = max(Decimal("0"), on_hand - reserved)
                        take = min(available, remaining)
                        if take > 0:
                            allocations.append((warehouse.id, take))
                            remaining -= take
                        if remaining <= 0:
                            break
                else:
                    on_hand = Decimal(str(db.query(func.coalesce(func.sum(InventoryStockMovement.quantity_delta), 0)).filter(
                        InventoryStockMovement.organization_id == membership.organization_id,
                        InventoryStockMovement.product_id == product_id,
                        InventoryStockMovement.branch_id == source.branch_id,
                        InventoryStockMovement.warehouse_id.is_(None),
                    ).scalar() or 0))
                    take = min(max(Decimal("0"), on_hand), remaining)
                    if take > 0:
                        allocations.append((None, take))
                        remaining -= take
                if remaining > 0:
                    raise HTTPException(409, f"Insufficient unreserved ingredient stock for product {product_id}: need {required}, short {remaining}")
                issue_lines.extend((product_id, warehouse_id, quantity) for warehouse_id, quantity in allocations)
            for product_id, warehouse_id, required in issue_lines:
                warehouse_key = str(warehouse_id) if warehouse_id is not None else "unassigned"
                key = f"restaurant-order:{source.id}:product:{product_id}:warehouse:{warehouse_key}"
                if db.query(InventoryStockMovement.id).filter_by(
                    organization_id=membership.organization_id, idempotency_key=key,
                ).first():
                    raise HTTPException(409, "Restaurant recipe stock was already issued for this order")
                db.add(InventoryStockMovement(
                    organization_id=membership.organization_id, product_id=product_id,
                    branch_id=source.branch_id, warehouse_id=warehouse_id, quantity_delta=-required,
                    movement_type="issue", reference=f"restaurant-order:{source.id}",
                    idempotency_key=key, created_by=source.created_by,
                ))
            db.add(Record(
                organization_id=membership.organization_id, module_key="industry_operations",
                record_type="restaurant.kitchen_tickets",
                data={"status": "queued", "order_id": source.id, "lines": lines},
                branch_id=source.branch_id, created_by=source.created_by,
            ))
        elif target == "settled":
            sale_id = order_data.get("pos_sale_id")
            try:
                sale_id = int(sale_id)
            except (TypeError, ValueError):
                raise HTTPException(409, "Restaurant order cannot settle before POS checkout is reconciled")
            sale = db.query(POSSale).filter_by(
                id=sale_id, organization_id=membership.organization_id,
                branch_id=source.branch_id, status="posted",
            ).with_for_update().first()
            accounting_link = db.query(POSAccountingLink).filter_by(
                organization_id=membership.organization_id, branch_id=source.branch_id,
                source_type="sale", source_id=sale_id, status="posted",
            ).with_for_update().first()
            payments = db.query(POSPayment).filter_by(
                organization_id=membership.organization_id, sale_id=sale_id,
            ).all()
            paid_total = sum((Decimal(str(payment.amount)) for payment in payments), Decimal("0"))
            organization = db.query(Organization).filter_by(id=membership.organization_id, is_active=True).first()
            try:
                order_total = Decimal(str(order_data.get("total_amount", "0")))
            except Exception:
                raise HTTPException(422, "Restaurant order total_amount is invalid")
            journal = db.query(AccountingJournal).filter_by(
                id=accounting_link.journal_id if accounting_link else None,
                organization_id=membership.organization_id, status="posted",
            ).first()
            if (not sale or not organization or sale.currency != organization.currency
                    or not accounting_link or not accounting_link.journal_id or not journal or not payments
                    or any(payment.status == "unsettled" for payment in payments)
                    or paid_total != Decimal(str(sale.total_amount))
                    or order_total != Decimal(str(sale.total_amount))):
                raise HTTPException(409, "Restaurant POS tender and general-ledger reconciliation is incomplete")
        elif target in {"in_kitchen", "ready", "served"}:
            expected, next_state = {
                "in_kitchen": ("queued", "preparing"),
                "ready": ("preparing", "ready"),
                "served": ("ready", "collected"),
            }[target]
            if len(tickets) != 1 or (tickets[0].data or {}).get("status") != expected:
                raise HTTPException(409, "Restaurant kitchen ticket is missing or not in the expected state")
            ticket = tickets[0]
            ticket.data = {**(ticket.data or {}), "status": next_state}
            ticket.updated_at = datetime.now(timezone.utc)

    elif domain == "restaurant" and kind == "reservations":
        table = _linked_record(db, membership, source, domain, "tables", "table_id")
        if not table:
            return
        table_data = dict(table.data or {})
        if target == "confirmed":
            if table_data.get("status") != "available":
                raise HTTPException(409, "The restaurant table is not available for reservation")
            table_data.update(status="reserved", reservation_id=source.id)
        elif target == "seated":
            if table_data.get("status") != "reserved" or table_data.get("reservation_id") != source.id:
                raise HTTPException(409, "The restaurant table is not reserved by this reservation")
            table_data.update(status="seated")
        elif target in {"completed", "cancelled"}:
            if table_data.get("reservation_id") == source.id:
                table_data.update(status="available", last_reservation_id=source.id)
                table_data.pop("reservation_id", None)
        else:
            return
        table.data = table_data
        table.updated_at = datetime.now(timezone.utc)


@router.post("/{domain}/{resource_type}/{record_id}/transition")
def transition_industry_record(domain: str, resource_type: str, record_id: int,
                               payload: dict[str, str] = Body(...),
                               membership=Depends(active_membership), user: User = Depends(current_user),
                               db: Session = Depends(get_db)):
    kind = _kind(domain, resource_type)
    require_permission(membership, "update")
    target = str(payload.get("status", "")).strip()
    reason = str(payload.get("reason", "")).strip()
    if not target or len(target) > 40 or len(reason) < 3 or len(reason) > 1000:
        raise HTTPException(422, "Provide a valid target status and an audit reason of at least three characters")
    row = db.query(Record).filter_by(id=record_id, organization_id=membership.organization_id,
        module_key="industry_operations", record_type=f"{domain}.{kind}").with_for_update().first()
    if not row:
        raise HTTPException(404, "Resource not found")
    _assert_industry_branch(membership, row.branch_id)
    current = str((row.data or {}).get("status", "draft"))
    allowed = allowed_transitions(domain, kind, current)
    if target not in allowed:
        raise HTTPException(409, f"Invalid {kind} transition: {current} -> {target}")
    _apply_linked_transition(db, membership, row, domain, kind, target)
    row.data = {**(row.data or {}), "status": target,
                "status_reason": reason, "status_changed_at": datetime.now(timezone.utc).isoformat(),
                "status_changed_by": user.id}
    row.updated_at = datetime.now(timezone.utc)
    _audit(db, user, membership.organization_id, f"industry.{domain}.{kind}.{target}",
           f"{domain}.{kind}", row.id, reason)
    db.commit()
    db.refresh(row)
    return _view(row)
