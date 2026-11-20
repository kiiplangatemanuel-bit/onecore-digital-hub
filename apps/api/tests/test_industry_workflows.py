import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from types import SimpleNamespace

from app.api.industry_workflows import RESOURCE_TYPES, TRANSITIONS, _kind, _apply_linked_transition, _assert_industry_branch
from app.core.authorization import require_permission
from app.core.database import Base
from app.core.models import Organization, User, Record


def test_industry_domains_have_registered_operational_resources():
    assert {"properties", "leases", "rent_invoices", "maintenance"} <= RESOURCE_TYPES["property"]
    assert {"rooms", "reservations", "housekeeping", "folios"} <= RESOURCE_TYPES["hotel"]
    assert {"menu", "tables", "orders", "kitchen_tickets", "shifts", "waste"} <= RESOURCE_TYPES["restaurant"]
    assert {"work_orders", "assets", "quality_inspections", "field_activities"} <= RESOURCE_TYPES["industry"]
    assert {"service_catalog", "bookings", "appointments", "job_cards", "technicians", "projects", "tasks", "quotations", "contracts", "recurring_billing", "support_cases", "equipment", "service_history", "completion_reports", "feedback"} <= RESOURCE_TYPES["services"]


def test_every_registered_domain_resource_resolves():
    for domain, kinds in RESOURCE_TYPES.items():
        for kind in kinds:
            assert _kind(domain, kind) == kind


def test_unknown_industry_resource_is_not_exposed():
    try:
        _kind("property", "arbitrary_table")
    except HTTPException as exc:
        assert exc.status_code == 404
    else:
        raise AssertionError("Unknown industry resources must be rejected")


def test_lifecycle_transitions_are_explicit_and_nonempty():
    for kind, states in TRANSITIONS.items():
        assert states, kind
        for current, targets in states.items():
            assert targets, f"{kind}:{current} has no valid next state"
            assert current not in targets, f"{kind}:{current} cannot transition to itself"


def test_shared_resource_names_use_industry_specific_lifecycles():
    from app.api.industry_workflows import allowed_transitions

    assert allowed_transitions("hotel", "reservations", "confirmed") == {
        "checked_in", "cancelled", "no_show"
    }
    assert allowed_transitions("restaurant", "reservations", "confirmed") == {
        "seated", "cancelled", "no_show"
    }
    assert allowed_transitions("hotel", "reservations", "checked_in") == {"checked_out"}
    assert allowed_transitions("restaurant", "reservations", "seated") == {
        "completed", "cancelled"
    }


def test_domain_without_override_uses_generic_resource_lifecycle():
    from app.api.industry_workflows import allowed_transitions

    assert allowed_transitions("property", "reservations", "confirmed") == set(
        TRANSITIONS["reservations"]["confirmed"]
    )



def test_industry_create_update_and_transition_use_matching_permission_actions():
    creator = SimpleNamespace(_effective_permissions={"create"})
    updater = SimpleNamespace(_effective_permissions={"update"})
    require_permission(creator, "create")
    require_permission(updater, "update")

    for membership, action in ((creator, "manage"), (updater, "manage")):
        try:
            require_permission(membership, action)
        except HTTPException as exc:
            assert exc.status_code == 403
        else:
            raise AssertionError("Create/update permissions must not be silently widened to manage")


def test_industry_transition_post_is_classified_as_update():
    from app.core.authorization import request_module_action

    assert request_module_action("/api/v1/industry/property/leases/12/transition", "POST") == ("industry", "update")
    assert request_module_action("/api/v1/industry/property/leases", "POST") == ("industry", "create")


def test_property_hotel_and_restaurant_linked_lifecycle_consistency():
    from app.core.pos_completion_models import POSDevice

    assert POSDevice.__table__.metadata is Base.metadata
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    try:
        org = Organization(name="Industry Lifecycle", slug="industry-lifecycle", currency="KES")
        user = User(email="industry-lifecycle@example.test", full_name="Operator", password_hash="x")
        db.add_all([org, user])
        db.flush()
        membership = SimpleNamespace(organization_id=org.id)

        room = Record(organization_id=org.id, module_key="industry_operations",
            record_type="hotel.rooms", data={"status": "available"}, branch_id="branch-a", created_by=user.id)
        hotel_reservation = Record(organization_id=org.id, module_key="industry_operations",
            record_type="hotel.reservations", data={"status": "draft", "room_id": 0},
            branch_id="branch-a", created_by=user.id)
        db.add_all([room, hotel_reservation])
        db.flush()
        hotel_reservation.data = {"status": "draft", "room_id": room.id}
        _apply_linked_transition(db, membership, hotel_reservation, "hotel", "reservations", "confirmed")
        assert room.data["status"] == "reserved"
        assert room.data["reservation_id"] == hotel_reservation.id
        _apply_linked_transition(db, membership, hotel_reservation, "hotel", "reservations", "checked_in")
        assert room.data["status"] == "occupied"
        _apply_linked_transition(db, membership, hotel_reservation, "hotel", "reservations", "checked_out")
        assert room.data["status"] == "dirty"
        assert "reservation_id" not in room.data

        unit = Record(organization_id=org.id, module_key="industry_operations",
            record_type="property.units", data={"status": "available"}, branch_id="branch-a", created_by=user.id)
        lease = Record(organization_id=org.id, module_key="industry_operations",
            record_type="property.leases", data={"status": "pending_approval", "unit_id": 0},
            branch_id="branch-a", created_by=user.id)
        db.add_all([unit, lease])
        db.flush()
        lease.data = {"status": "pending_approval", "unit_id": unit.id}
        _apply_linked_transition(db, membership, lease, "property", "leases", "active")
        assert unit.data == {"status": "occupied", "active_lease_id": lease.id}
        _apply_linked_transition(db, membership, lease, "property", "leases", "terminated")
        assert unit.data == {"status": "available", "last_lease_id": lease.id}

        table = Record(organization_id=org.id, module_key="industry_operations",
            record_type="restaurant.tables", data={"status": "available"}, branch_id="branch-a", created_by=user.id)
        reservation = Record(organization_id=org.id, module_key="industry_operations",
            record_type="restaurant.reservations", data={"status": "draft", "table_id": 0},
            branch_id="branch-a", created_by=user.id)
        db.add_all([table, reservation])
        db.flush()
        reservation.data = {"status": "draft", "table_id": table.id}
        _apply_linked_transition(db, membership, reservation, "restaurant", "reservations", "confirmed")
        assert table.data["status"] == "reserved"
        _apply_linked_transition(db, membership, reservation, "restaurant", "reservations", "seated")
        assert table.data["status"] == "seated"
        _apply_linked_transition(db, membership, reservation, "restaurant", "reservations", "completed")
        assert table.data["status"] == "available"

        foreign_room = Record(organization_id=org.id, module_key="industry_operations",
            record_type="hotel.rooms", data={"status": "available"}, branch_id="branch-b", created_by=user.id)
        db.add(foreign_room)
        db.flush()
        invalid_reservation = Record(organization_id=org.id, module_key="industry_operations",
            record_type="hotel.reservations", data={"room_id": foreign_room.id},
            branch_id="branch-a", created_by=user.id)
        db.add(invalid_reservation)
        db.flush()
        with pytest.raises(HTTPException) as denied:
            _apply_linked_transition(db, membership, invalid_reservation, "hotel", "reservations", "confirmed")
        assert denied.value.status_code == 409
    finally:
        db.close()
        Base.metadata.drop_all(engine)
        engine.dispose()




def test_industry_linked_resources_are_validated_before_record_creation():
    from app.api.industry_workflows import _validate_initial_linked_relationship

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    try:
        org = Organization(name="Linked Resource Validation", slug="linked-resource-validation", currency="KES")
        user = User(email="linked-resource@example.test", full_name="Operator", password_hash="x")
        db.add_all([org, user])
        db.flush()
        membership = SimpleNamespace(organization_id=org.id, branch_scope="branch-a")
        room = Record(
            organization_id=org.id, module_key="industry_operations",
            record_type="hotel.rooms", data={"status": "available"},
            branch_id="branch-a", created_by=user.id,
        )
        db.add(room)
        db.flush()
        reservation = Record(
            organization_id=org.id, module_key="industry_operations",
            record_type="hotel.reservations", data={"room_id": room.id},
            branch_id="branch-a", created_by=user.id,
        )
        db.add(reservation)
        db.flush()
        _validate_initial_linked_relationship(db, membership, reservation, "hotel", "reservations")

        foreign_room = Record(
            organization_id=org.id, module_key="industry_operations",
            record_type="hotel.rooms", data={"status": "available"},
            branch_id="branch-b", created_by=user.id,
        )
        db.add(foreign_room)
        db.flush()
        reservation.data = {"room_id": foreign_room.id}
        with pytest.raises(HTTPException) as cross_branch:
            _validate_initial_linked_relationship(db, membership, reservation, "hotel", "reservations")
        assert cross_branch.value.status_code == 409

        reservation.data = {"room_id": 999999}
        with pytest.raises(HTTPException) as missing:
            _validate_initial_linked_relationship(db, membership, reservation, "hotel", "reservations")
        assert missing.value.status_code == 409
    finally:
        db.close()
        Base.metadata.drop_all(engine)
        engine.dispose()



def test_industry_linked_relationship_ids_cannot_be_reassigned_after_creation():
    from app.api.industry_workflows import _assert_linked_relationship_immutable

    for domain, kind, field in (
        ("property", "leases", "unit_id"),
        ("hotel", "reservations", "room_id"),
        ("restaurant", "reservations", "table_id"),
        ("services", "appointments", "booking_id"),
        ("services", "job_cards", "booking_id"),
        ("services", "work_orders", "equipment_id"),
        ("services", "tasks", "project_id"),
        ("services", "contracts", "quotation_id"),
        ("services", "recurring_billing", "contract_id"),
    ):
        with pytest.raises(HTTPException) as denied:
            _assert_linked_relationship_immutable(domain, kind, {field: 999})
        assert denied.value.status_code == 422

    # Ordinary mutable fields remain editable.
    _assert_linked_relationship_immutable("hotel", "reservations", {"guest_note": "late arrival"})



def test_branch_scoped_industry_records_cannot_be_created_or_mutated_unscoped():
    scoped = SimpleNamespace(branch_scope="branch-a")
    _assert_industry_branch(scoped, "branch-a", require_branch=True)
    with pytest.raises(HTTPException) as missing:
        _assert_industry_branch(scoped, None, require_branch=True)
    assert missing.value.status_code == 422
    with pytest.raises(HTTPException) as unscoped_mutation:
        _assert_industry_branch(scoped, None)
    assert unscoped_mutation.value.status_code == 404
    with pytest.raises(HTTPException) as foreign:
        _assert_industry_branch(scoped, "branch-b", require_branch=True)
    assert foreign.value.status_code == 404
    unrestricted = SimpleNamespace(branch_scope="*")
    _assert_industry_branch(unrestricted, None, require_branch=True)


def test_industry_api_branch_scope_excludes_org_wide_records_and_requires_branch_on_create():
    from app.api.industry_workflows import list_industry_records, create_industry_record

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    try:
        org = Organization(name="Industry Branch Scope", slug="industry-branch-scope", currency="KES")
        user = User(email="industry-branch@example.test", full_name="Branch Operator", password_hash="x")
        db.add_all([org, user])
        db.flush()
        db.add_all([
            Record(organization_id=org.id, module_key="industry_operations",
                record_type="property.properties", data={"name": "Branch A"},
                branch_id="branch-a", created_by=user.id),
            Record(organization_id=org.id, module_key="industry_operations",
                record_type="property.properties", data={"name": "Branch B"},
                branch_id="branch-b", created_by=user.id),
            Record(organization_id=org.id, module_key="industry_operations",
                record_type="property.properties", data={"name": "Organization wide"},
                branch_id=None, created_by=user.id),
        ])
        db.commit()
        unscoped = db.query(Record).filter_by(
            organization_id=org.id, branch_id=None, record_type="property.properties",
        ).one()
        membership = SimpleNamespace(
            organization_id=org.id, branch_scope="branch-a",
            _effective_permissions={"read", "create", "update"},
        )
        visible = list_industry_records(
            "property", "properties", status=None, branch_id=None,
            membership=membership, db=db,
        )
        assert [row["name"] for row in visible] == ["Branch A"]
        from app.api.industry_workflows import update_industry_record, transition_industry_record
        with pytest.raises(HTTPException) as blocked_update:
            update_industry_record(
                "property", "properties", unscoped.id, {"name": "Unauthorized"},
                membership=membership, user=user, db=db,
            )
        assert blocked_update.value.status_code == 404
        with pytest.raises(HTTPException) as blocked_transition:
            transition_industry_record(
                "property", "properties", unscoped.id,
                {"status": "active", "reason": "Branch isolation test"},
                membership=membership, user=user, db=db,
            )
        assert blocked_transition.value.status_code == 404
        with pytest.raises(HTTPException) as missing_branch:
            create_industry_record(
                "property", "properties", {"name": "Must be scoped"},
                membership=membership, user=user, db=db,
            )
        assert missing_branch.value.status_code == 422
    finally:
        db.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_services_reject_overlapping_technician_assignments_and_inactive_technicians():
    from app.api.industry_workflows import _assert_service_technician_capacity

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    try:
        org = Organization(name="Service Capacity", slug="service-capacity", currency="KES")
        user = User(email="service-capacity@example.test", full_name="Dispatcher", password_hash="x")
        db.add_all([org, user])
        db.flush()
        membership = SimpleNamespace(organization_id=org.id)
        technician = Record(
            organization_id=org.id, module_key="industry_operations",
            record_type="services.technicians", data={"status": "active", "name": "Technician A"},
            branch_id="branch-a", created_by=user.id,
        )
        db.add(technician)
        db.flush()
        existing = Record(
            organization_id=org.id, module_key="industry_operations",
            record_type="services.appointments",
            data={"status": "scheduled", "technician_id": technician.id,
                  "scheduled_start": "2026-11-16T09:00:00Z",
                  "scheduled_end": "2026-11-16T10:00:00Z"},
            branch_id="branch-a", created_by=user.id,
        )
        candidate = Record(
            organization_id=org.id, module_key="industry_operations",
            record_type="services.job_cards",
            data={"status": "assigned", "technician_id": technician.id,
                  "scheduled_start": "2026-11-16T09:30:00+00:00",
                  "scheduled_end": "2026-11-16T11:00:00+00:00"},
            branch_id="branch-a", created_by=user.id,
        )
        db.add_all([existing, candidate])
        db.flush()
        with pytest.raises(HTTPException) as overlap:
            _assert_service_technician_capacity(db, membership, candidate, "job_cards")
        assert overlap.value.status_code == 409

        candidate.data = {
            "status": "assigned", "technician_id": technician.id,
            "scheduled_start": "2026-11-16T10:00:00Z",
            "scheduled_end": "2026-11-16T11:00:00Z",
        }
        _assert_service_technician_capacity(db, membership, candidate, "job_cards")

        technician.data = {"status": "inactive"}
        with pytest.raises(HTTPException) as inactive:
            _assert_service_technician_capacity(db, membership, candidate, "job_cards")
        assert inactive.value.status_code == 409
    finally:
        db.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_services_relationships_reject_cross_branch_and_dangling_links():
    from app.api.industry_workflows import _validate_initial_linked_relationship

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    try:
        org = Organization(name="Service Links", slug="service-links", currency="KES")
        user = User(email="service-links@example.test", full_name="Dispatcher", password_hash="x")
        db.add_all([org, user])
        db.flush()
        membership = SimpleNamespace(organization_id=org.id)
        technician = Record(
            organization_id=org.id, module_key="industry_operations",
            record_type="services.technicians", data={"status": "active"},
            branch_id="branch-a", created_by=user.id,
        )
        booking = Record(
            organization_id=org.id, module_key="industry_operations",
            record_type="services.bookings", data={"status": "confirmed"},
            branch_id="branch-a", created_by=user.id,
        )
        db.add_all([technician, booking])
        db.flush()
        appointment = Record(
            organization_id=org.id, module_key="industry_operations",
            record_type="services.appointments",
            data={"status": "draft", "booking_id": booking.id, "technician_id": technician.id},
            branch_id="branch-a", created_by=user.id,
        )
        db.add(appointment)
        db.flush()
        _validate_initial_linked_relationship(db, membership, appointment, "services", "appointments")

        foreign_technician = Record(
            organization_id=org.id, module_key="industry_operations",
            record_type="services.technicians", data={"status": "active"},
            branch_id="branch-b", created_by=user.id,
        )
        db.add(foreign_technician)
        db.flush()
        appointment.data = {"booking_id": booking.id, "technician_id": foreign_technician.id}
        with pytest.raises(HTTPException) as cross_branch:
            _validate_initial_linked_relationship(db, membership, appointment, "services", "appointments")
        assert cross_branch.value.status_code == 409
    finally:
        db.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_service_quotation_converts_to_contract_and_recurring_invoice_posts_to_gl():
    from datetime import date, datetime, timezone
    from decimal import Decimal
    from app.api.services_billing import (
        convert_service_quotation_to_contract, create_service_recurring_billing,
        generate_service_recurring_invoice, reconcile_service_recurring_billing,
        create_service_contract_amendment, decide_service_contract_amendment,
    )
    from app.core.models import (
        AccountingAccount, AccountingInvoice, AccountingInvoiceLine, AccountingInvoicePayment,
        AccountingJournal, AccountingJournalLine, CRMContact,
    )

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    try:
        org = Organization(name="Service Billing", slug="service-billing", currency="KES")
        user = User(email="service-billing@example.test", full_name="Service Manager", password_hash="x")
        approver = User(email="service-approver@example.test", full_name="Service Approver", password_hash="x")
        db.add_all([org, user, approver])
        db.flush()
        contact = CRMContact(
            organization_id=org.id, full_name="Service Customer",
            email="service-customer@example.test", created_by=user.id,
        )
        receivable = AccountingAccount(
            organization_id=org.id, code="1100", name="Accounts receivable",
            account_type="asset", created_by=user.id,
        )
        revenue = AccountingAccount(
            organization_id=org.id, code="4100", name="Service revenue",
            account_type="revenue", created_by=user.id,
        )
        tax = AccountingAccount(
            organization_id=org.id, code="2200", name="Output tax",
            account_type="liability", created_by=user.id,
        )
        cash = AccountingAccount(
            organization_id=org.id, code="1000", name="Bank",
            account_type="asset", created_by=user.id,
        )
        db.add_all([contact, receivable, revenue, tax, cash])
        db.flush()
        membership = SimpleNamespace(
            organization_id=org.id, branch_scope="*",
            _effective_permissions={"create", "read", "update", "manage"},
        )
        quotation = Record(
            organization_id=org.id, module_key="industry_operations",
            record_type="services.quotations",
            data={"status": "accepted", "contact_id": contact.id, "currency": "KES",
                  "description": "Annual equipment maintenance", "total_amount": "12000.00"},
            branch_id=None, created_by=user.id,
        )
        db.add(quotation)
        db.flush()

        converted = convert_service_quotation_to_contract(
            quotation.id, {}, membership=membership, user=user, db=db,
        )
        contract = db.query(Record).filter_by(id=converted["contract_id"]).one()
        assert quotation.data["status"] == "converted"
        replay_conversion = convert_service_quotation_to_contract(
            quotation.id, {}, membership=membership, user=user, db=db,
        )
        assert replay_conversion["status"] == "already_converted"
        assert replay_conversion["contract_id"] == contract.id
        assert contract.data["quotation_id"] == quotation.id
        assert contract.data["amount"] == "12000.00"
        contract.data = {
            **contract.data,
            "status": "active",
            "start_date": "2026-01-01",
            "end_date": "2027-12-31",
        }
        db.flush()

        schedule = create_service_recurring_billing(
            contract.id,
            {
                "frequency_months": 1, "due_days": 14,
                "next_invoice_date": "2026-10-31", "amount": "1000.00",
                "control_account_id": receivable.id, "revenue_account_id": revenue.id,
                "tax_rate": "16", "tax_account_id": tax.id,
            },
            membership=membership, user=user, db=db,
        )
        billing = db.query(Record).filter_by(id=schedule["recurring_billing_id"]).one()
        billing.data = {**billing.data, "status": "active"}
        db.flush()

        generated = generate_service_recurring_invoice(
            billing.id, as_of=date(2026, 11, 15),
            membership=membership, user=user, db=db,
        )
        assert generated["status"] == "generated"
        assert generated["amount"] == "1160.00"
        assert generated["next_invoice_date"] == "2026-11-30"

        invoice = db.query(AccountingInvoice).filter_by(id=generated["invoice_id"]).one()
        assert invoice.status == "posted"
        assert invoice.total == Decimal("1160.00")
        line = db.query(AccountingInvoiceLine).filter_by(invoice_id=invoice.id).one()
        assert line.tax_amount == Decimal("160.00")
        journal = db.query(AccountingJournal).filter_by(id=generated["journal_id"]).one()
        journal_lines = db.query(AccountingJournalLine).filter_by(journal_id=journal.id).all()
        assert sum((Decimal(str(row.debit)) for row in journal_lines), Decimal("0")) == Decimal("1160.00")
        assert sum((Decimal(str(row.credit)) for row in journal_lines), Decimal("0")) == Decimal("1160.00")
        assert billing.data["generated_invoices"][0]["invoice_id"] == invoice.id
        replay = generate_service_recurring_invoice(
            billing.id, as_of=date(2026, 11, 15),
            membership=membership, user=user, db=db,
        )
        assert replay["status"] == "not_due"
        assert db.query(AccountingInvoice).filter_by(organization_id=org.id).count() == 1

        from app.api.routes import _accounting_make_journal
        payment_journal = _accounting_make_journal(
            db, membership, user, date(2026, 11, 15), "SRV-PAY-001", "Service invoice payment",
            [
                {"account_id": cash.id, "description": "Customer receipt", "debit": Decimal("500.00"), "credit": Decimal("0")},
                {"account_id": receivable.id, "description": "Reduce service receivable", "debit": Decimal("0"), "credit": Decimal("500.00")},
            ], None,
        )
        db.add(AccountingInvoicePayment(
            organization_id=org.id, invoice_id=invoice.id, payment_account_id=cash.id,
            journal_id=payment_journal.id, amount=Decimal("500.00"),
            payment_date=datetime(2026, 11, 15, tzinfo=timezone.utc),
            reference="SRV-PAY-001", idempotency_key="srv-payment-001", created_by=user.id,
        ))
        invoice.amount_paid = Decimal("500.00")
        invoice.status = "partially_paid"
        db.flush()
        reconciliation = reconcile_service_recurring_billing(
            billing.id, membership=membership, db=db,
        )
        assert reconciliation["status"] == "reconciled"
        assert reconciliation["outstanding"] == "660.00"

        # Invoice-to-ledger reconciliation must fail closed if the journal
        # reference or an individual journal line's branch is altered.
        original_reference = journal.reference
        journal.reference = "UNRELATED-SERVICE-JOURNAL"
        db.flush()
        assert reconcile_service_recurring_billing(
            billing.id, membership=membership, db=db,
        )["status"] == "exception"
        journal.reference = original_reference
        first_journal_line = journal_lines[0]
        original_branch = first_journal_line.branch_id
        first_journal_line.branch_id = "unexpected-service-branch"
        db.flush()
        assert reconcile_service_recurring_billing(
            billing.id, membership=membership, db=db,
        )["status"] == "exception"
        first_journal_line.branch_id = original_branch
        db.flush()
        assert reconcile_service_recurring_billing(
            billing.id, membership=membership, db=db,
        )["status"] == "reconciled"

        amendment = create_service_contract_amendment(
            contract.id,
            {"amount": "1500.00", "end_date": "2027-12-31", "reason": "Annual contract rate revision"},
            membership=membership, user=user, db=db,
        )
        with pytest.raises(HTTPException) as self_approval:
            decide_service_contract_amendment(
                amendment["amendment_id"], {"decision": "approved"},
                membership=membership, user=user, db=db,
            )
        assert self_approval.value.status_code == 403
        decision = decide_service_contract_amendment(
            amendment["amendment_id"], {"decision": "approved", "note": "Reviewed and accepted"},
            membership=membership, user=approver, db=db,
        )
        assert decision["status"] == "approved"
        assert contract.data["amount"] == "1500.00"
        assert billing.data["amount"] == "1500.00"
        assert contract.data["amendment_history"][-1]["amendment_id"] == amendment["amendment_id"]
    finally:
        db.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_service_recurring_invoice_retry_uses_backoff_and_stops_after_five_failures(monkeypatch):
    from datetime import datetime, timezone
    import app.api.services_billing as service_billing

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    try:
        org = Organization(name="Service Retry", slug="service-retry", currency="KES")
        user = User(email="service-retry@example.test", full_name="Billing Manager", password_hash="x")
        db.add_all([org, user])
        db.flush()
        billing = Record(
            organization_id=org.id, module_key="industry_operations",
            record_type="services.recurring_billing",
            data={"status": "active", "retry_attempts": 0, "retry_exhausted": False},
            branch_id=None, created_by=user.id,
        )
        db.add(billing)
        db.flush()
        db.commit()
        membership = SimpleNamespace(
            organization_id=org.id, branch_scope="*",
            _effective_permissions={"manage", "create", "read"},
        )

        def fail_generation(*args, **kwargs):
            raise HTTPException(503, "Simulated accounting dependency failure")

        monkeypatch.setattr(service_billing, "generate_service_recurring_invoice", fail_generation)
        first = service_billing.retry_service_recurring_invoice(
            billing.id, membership=membership, user=user, db=db,
        )
        assert first["status"] == "retry_scheduled"
        assert first["attempts"] == 1
        billing = db.query(Record).filter_by(id=billing.id).one()
        billing.data = {**billing.data, "next_retry_at": None, "retry_attempts": 4}
        db.commit()
        fifth = service_billing.retry_service_recurring_invoice(
            billing.id, membership=membership, user=user, db=db,
        )
        assert fifth["status"] == "retry_exhausted"
        assert fifth["attempts"] == 5
        db.refresh(billing)
        assert billing.data["retry_exhausted"] is True
    finally:
        db.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_services_recurring_billing_schedule_and_history_are_immutable_via_generic_patch():
    from app.api.industry_workflows import _assert_linked_relationship_immutable
    for protected in ("generated_invoices", "next_invoice_date", "amount", "control_account_id", "retry_attempts", "next_retry_at", "last_error", "retry_exhausted"):
        with pytest.raises(HTTPException) as denied:
            _assert_linked_relationship_immutable("services", "recurring_billing", {protected: "tampered"})
        assert denied.value.status_code == 422


def test_service_contract_amendment_history_and_decision_fields_are_immutable_via_generic_patch():
    from app.api.industry_workflows import _assert_linked_relationship_immutable
    for protected in ("contract_id", "status", "decided_by", "decided_at"):
        with pytest.raises(HTTPException) as denied:
            _assert_linked_relationship_immutable("services", "contract_amendments", {protected: "tampered"})
        assert denied.value.status_code == 422
    with pytest.raises(HTTPException) as history:
        _assert_linked_relationship_immutable("services", "contracts", {"amendment_history": []})
    assert history.value.status_code == 422


def test_service_recurring_invoice_waits_until_schedule_is_due():
    from datetime import date
    from app.api.services_billing import generate_service_recurring_invoice
    from app.core.models import AccountingAccount, CRMContact

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    try:
        org = Organization(name="Service Billing Not Due", slug="service-billing-not-due", currency="KES")
        user = User(email="service-billing-not-due@example.test", full_name="Manager", password_hash="x")
        db.add_all([org, user])
        db.flush()
        contact = CRMContact(organization_id=org.id, full_name="Customer", created_by=user.id)
        receivable = AccountingAccount(
            organization_id=org.id, code="1100", name="Receivables",
            account_type="asset", created_by=user.id,
        )
        revenue = AccountingAccount(
            organization_id=org.id, code="4100", name="Revenue",
            account_type="revenue", created_by=user.id,
        )
        db.add_all([contact, receivable, revenue])
        db.flush()
        contract = Record(
            organization_id=org.id, module_key="industry_operations",
            record_type="services.contracts",
            data={"status": "active"}, branch_id=None, created_by=user.id,
        )
        billing = Record(
            organization_id=org.id, module_key="industry_operations",
            record_type="services.recurring_billing",
            data={"status": "active", "contract_id": 0, "contact_id": contact.id,
                  "amount": "1000.00", "currency": "KES", "frequency_months": 1,
                  "due_days": 14, "next_invoice_date": "2026-12-01",
                  "control_account_id": receivable.id, "revenue_account_id": revenue.id,
                  "tax_rate": "0", "generated_invoices": []},
            branch_id=None, created_by=user.id,
        )
        db.add_all([contract, billing])
        db.flush()
        billing.data = {**billing.data, "contract_id": contract.id}
        membership = SimpleNamespace(
            organization_id=org.id, branch_scope="*",
            _effective_permissions={"create"},
        )
        result = generate_service_recurring_invoice(
            billing.id, as_of=date(2026, 11, 30),
            membership=membership, user=user, db=db,
        )
        assert result["status"] == "not_due"
        assert db.query(Record).filter_by(
            organization_id=org.id, record_type="services.recurring_billing",
        ).one().data["generated_invoices"] == []
    finally:
        db.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_hotel_housekeeping_and_maintenance_keep_room_state_consistent():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    try:
        org = Organization(name="Hotel Operations", slug="hotel-operations", currency="KES")
        user = User(email="hotel-operations@example.test", full_name="Hotel Operator", password_hash="x")
        db.add_all([org, user])
        db.flush()
        membership = SimpleNamespace(organization_id=org.id)
        room = Record(
            organization_id=org.id, module_key="industry_operations",
            record_type="hotel.rooms", data={"status": "dirty"},
            branch_id="branch-a", created_by=user.id,
        )
        housekeeping = Record(
            organization_id=org.id, module_key="industry_operations",
            record_type="hotel.housekeeping", data={"status": "assigned", "room_id": 0},
            branch_id="branch-a", created_by=user.id,
        )
        db.add_all([room, housekeeping])
        db.flush()
        housekeeping.data = {"status": "assigned", "room_id": room.id}
        _apply_linked_transition(db, membership, housekeeping, "hotel", "housekeeping", "in_progress")
        assert room.data == {"status": "cleaning", "housekeeping_task_id": housekeeping.id}
        _apply_linked_transition(db, membership, housekeeping, "hotel", "housekeeping", "completed")
        assert room.data == {
            "status": "available",
            "last_housekeeping_task_id": housekeeping.id,
        }

        maintenance = Record(
            organization_id=org.id, module_key="industry_operations",
            record_type="hotel.maintenance", data={"status": "assigned", "room_id": room.id},
            branch_id="branch-a", created_by=user.id,
        )
        db.add(maintenance)
        db.flush()
        _apply_linked_transition(db, membership, maintenance, "hotel", "maintenance", "in_progress")
        assert room.data["status"] == "out_of_service"
        assert room.data["maintenance_work_order_id"] == maintenance.id
        _apply_linked_transition(db, membership, maintenance, "hotel", "maintenance", "completed")
        assert room.data == {
            "status": "dirty",
            "last_housekeeping_task_id": housekeeping.id,
            "last_maintenance_work_order_id": maintenance.id,
        }

        second_task = Record(
            organization_id=org.id, module_key="industry_operations",
            record_type="hotel.housekeeping", data={"status": "assigned", "room_id": room.id},
            branch_id="branch-a", created_by=user.id,
        )
        db.add(second_task)
        db.flush()
        _apply_linked_transition(
            db, membership, second_task, "hotel", "housekeeping", "in_progress",
        )
        assert room.data == {
            "status": "cleaning",
            "housekeeping_task_id": second_task.id,
            "last_housekeeping_task_id": housekeeping.id,
            "last_maintenance_work_order_id": maintenance.id,
        }
    finally:
        db.close()
        Base.metadata.drop_all(engine)
        engine.dispose()



def test_hotel_folios_and_operational_tasks_reject_dangling_or_cross_branch_links():
    from app.api.industry_workflows import _validate_initial_linked_relationship

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    try:
        org = Organization(name="Hotel Link Validation", slug="hotel-link-validation", currency="KES")
        user = User(email="hotel-links@example.test", full_name="Hotel Operator", password_hash="x")
        db.add_all([org, user])
        db.flush()
        membership = SimpleNamespace(organization_id=org.id)
        guest = Record(
            organization_id=org.id, module_key="industry_operations",
            record_type="hotel.guests", data={"status": "active"},
            branch_id="branch-a", created_by=user.id,
        )
        reservation = Record(
            organization_id=org.id, module_key="industry_operations",
            record_type="hotel.reservations", data={"guest_id": 0, "room_id": 0},
            branch_id="branch-a", created_by=user.id,
        )
        room = Record(
            organization_id=org.id, module_key="industry_operations",
            record_type="hotel.rooms", data={"status": "available"},
            branch_id="branch-a", created_by=user.id,
        )
        db.add_all([guest, reservation, room])
        db.flush()
        reservation.data = {"guest_id": guest.id, "room_id": room.id}
        _validate_initial_linked_relationship(db, membership, reservation, "hotel", "reservations")

        folio = Record(
            organization_id=org.id, module_key="industry_operations",
            record_type="hotel.folios",
            data={"reservation_id": reservation.id, "guest_id": guest.id, "room_id": room.id},
            branch_id="branch-a", created_by=user.id,
        )
        db.add(folio)
        db.flush()
        _validate_initial_linked_relationship(db, membership, folio, "hotel", "folios")

        foreign_room = Record(
            organization_id=org.id, module_key="industry_operations",
            record_type="hotel.rooms", data={"status": "available"},
            branch_id="branch-b", created_by=user.id,
        )
        db.add(foreign_room)
        db.flush()
        folio.data = {"reservation_id": reservation.id, "guest_id": guest.id, "room_id": foreign_room.id}
        with pytest.raises(HTTPException) as cross_branch:
            _validate_initial_linked_relationship(db, membership, folio, "hotel", "folios")
        assert cross_branch.value.status_code == 409
    finally:
        db.close()
        Base.metadata.drop_all(engine)
        engine.dispose()



def test_hotel_folio_charges_deposits_and_applications_post_balanced_idempotent_journals():
    from datetime import date
    from decimal import Decimal
    from app.api.hotel_accounting import FolioEntryIn, _post_folio_entry, _reconcile_hotel_folio
    from app.core.models import AccountingAccount, AccountingJournal, AccountingJournalLine

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    try:
        org = Organization(name="Hotel Folio Ledger", slug="hotel-folio-ledger", currency="KES")
        user = User(email="hotel-folio-ledger@example.test", full_name="Hotel Accountant", password_hash="x")
        db.add_all([org, user])
        db.flush()
        membership = SimpleNamespace(organization_id=org.id)
        receivable = AccountingAccount(organization_id=org.id, code="1100", name="Guest receivables",
                                       account_type="asset", created_by=user.id)
        cash = AccountingAccount(organization_id=org.id, code="1000", name="Cash",
                                 account_type="asset", created_by=user.id)
        revenue = AccountingAccount(organization_id=org.id, code="4000", name="Room revenue",
                                    account_type="revenue", created_by=user.id)
        deposit_liability = AccountingAccount(organization_id=org.id, code="2200", name="Guest deposits",
                                              account_type="liability", created_by=user.id)
        db.add_all([receivable, cash, revenue, deposit_liability])
        db.flush()
        folio = Record(
            organization_id=org.id, module_key="industry_operations", record_type="hotel.folios",
            data={"status": "open", "balance_due": "0.00", "deposit_balance": "0.00", "entries": []},
            branch_id=None, created_by=user.id,
        )
        db.add(folio)
        db.flush()

        charge = FolioEntryIn(
            entry_type="charge", amount=Decimal("12000.00"), description="Two nights accommodation",
            effective_date=date(2026, 11, 15), idempotency_key="folio-charge-001",
            receivable_account_id=receivable.id, revenue_account_id=revenue.id,
        )
        first = _post_folio_entry(db, membership, user, folio, charge)
        assert first["status"] == "posted"
        assert first["balance_due"] == "12000.00"

        deposit = FolioEntryIn(
            entry_type="deposit", amount=Decimal("5000.00"), description="Guest arrival deposit",
            effective_date=date(2026, 11, 15), idempotency_key="folio-deposit-001",
            cash_account_id=cash.id, guest_deposit_liability_account_id=deposit_liability.id,
        )
        second = _post_folio_entry(db, membership, user, folio, deposit)
        assert second["deposit_balance"] == "5000.00"

        apply = FolioEntryIn(
            entry_type="apply_deposit", amount=Decimal("4000.00"), description="Apply deposit at checkout",
            effective_date=date(2026, 11, 15), idempotency_key="folio-apply-001",
            receivable_account_id=receivable.id, guest_deposit_liability_account_id=deposit_liability.id,
        )
        third = _post_folio_entry(db, membership, user, folio, apply)
        assert third["balance_due"] == "8000.00"
        assert third["deposit_balance"] == "1000.00"

        replay = _post_folio_entry(db, membership, user, folio, apply)
        assert replay["status"] == "already_applied"
        assert db.query(AccountingJournal).count() == 3

        conflicting = FolioEntryIn(
            entry_type="apply_deposit", amount=Decimal("3000.00"), description="Different amount",
            effective_date=date(2026, 11, 15), idempotency_key="folio-apply-001",
            receivable_account_id=receivable.id, guest_deposit_liability_account_id=deposit_liability.id,
        )
        with pytest.raises(HTTPException) as reused_key:
            _post_folio_entry(db, membership, user, folio, conflicting)
        assert reused_key.value.status_code == 409

        excessive = FolioEntryIn(
            entry_type="apply_deposit", amount=Decimal("2000.00"), description="Excess deposit",
            effective_date=date(2026, 11, 15), idempotency_key="folio-apply-002",
            receivable_account_id=receivable.id, guest_deposit_liability_account_id=deposit_liability.id,
        )
        with pytest.raises(HTTPException) as overdrawn:
            _post_folio_entry(db, membership, user, folio, excessive)
        assert overdrawn.value.status_code == 422

        refund = FolioEntryIn(
            entry_type="refund_deposit", amount=Decimal("1000.00"), description="Refund unused guest deposit",
            effective_date=date(2026, 11, 15), idempotency_key="folio-refund-001",
            cash_account_id=cash.id, guest_deposit_liability_account_id=deposit_liability.id,
        )
        refunded = _post_folio_entry(db, membership, user, folio, refund)
        assert refunded["deposit_balance"] == "0.00"

        journals = db.query(AccountingJournal).all()
        assert len(journals) == 4
        for journal in journals:
            lines = db.query(AccountingJournalLine).filter_by(journal_id=journal.id).all()
            assert sum((Decimal(str(line.debit)) for line in lines), Decimal("0")) == sum(
                (Decimal(str(line.credit)) for line in lines), Decimal("0")
            )
        db.commit()
        assert folio.data["balance_due"] == "8000.00"
        assert folio.data["deposit_balance"] == "0.00"
        assert len(folio.data["entries"]) == 4
        reconciliation = _reconcile_hotel_folio(db, membership, folio)
        assert reconciliation["status"] == "reconciled"
        assert reconciliation["entry_count"] == 4
        assert reconciliation["verified_journal_count"] == 4
        assert reconciliation["recomputed_balance_due"] == "8000.00"
        assert reconciliation["recomputed_deposit_balance"] == "0.00"

        # A balanced journal is not sufficient if its effective date or line branch
        # no longer matches the immutable folio source event.
        first_entry = folio.data["entries"][0]
        first_journal = db.query(AccountingJournal).filter_by(id=first_entry["journal_id"]).one()
        original_entry_date = first_journal.entry_date
        first_journal.entry_date = original_entry_date.replace(day=16)
        db.commit()
        assert _reconcile_hotel_folio(db, membership, folio)["status"] == "exception"
        first_journal.entry_date = original_entry_date
        first_line = db.query(AccountingJournalLine).filter_by(journal_id=first_journal.id).first()
        original_line_branch = first_line.branch_id
        first_line.branch_id = "unexpected-branch"
        db.commit()
        assert _reconcile_hotel_folio(db, membership, folio)["status"] == "exception"
        first_line.branch_id = original_line_branch
        db.commit()
        assert _reconcile_hotel_folio(db, membership, folio)["status"] == "reconciled"
    finally:
        db.close()
        Base.metadata.drop_all(engine)
        engine.dispose()



def test_hotel_guest_partial_payment_reduces_folio_and_posts_balanced_journal_once():
    from datetime import date
    from decimal import Decimal
    from app.api.hotel_accounting import FolioEntryIn, _post_folio_entry
    from app.core.models import AccountingAccount, AccountingJournal, Organization, Record, User

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    try:
        org = Organization(name="Hotel Guest Payment", slug="hotel-guest-payment", currency="KES")
        user = User(email="hotel-guest-payment@example.test", full_name="Front Desk", password_hash="x")
        db.add_all([org, user])
        db.flush()
        cash = AccountingAccount(organization_id=org.id, code="1000", name="Cash", account_type="asset", created_by=user.id)
        receivable = AccountingAccount(organization_id=org.id, code="1100", name="Guest receivable", account_type="asset", created_by=user.id)
        db.add_all([cash, receivable])
        folio = Record(
            organization_id=org.id, module_key="industry_operations", record_type="hotel.folios",
            data={"status": "open", "balance_due": "10000.00", "deposit_balance": "0.00", "entries": []},
            branch_id=None, created_by=user.id,
        )
        db.add(folio)
        db.flush()
        membership = SimpleNamespace(organization_id=org.id)
        payment = FolioEntryIn(
            entry_type="payment", amount=Decimal("3500.00"), description="Guest cash partial payment",
            effective_date=date(2026, 11, 15), idempotency_key="hotel-payment-001",
            payment_account_id=cash.id, receivable_account_id=receivable.id,
            payment_method="cash", provider_reference="FRONTDESK-001",
        )
        result = _post_folio_entry(db, membership, user, folio, payment)
        assert result["balance_due"] == "6500.00"
        assert folio.data["status"] == "part_paid"
        replay = _post_folio_entry(db, membership, user, folio, payment)
        assert replay["status"] == "already_applied"
        assert db.query(AccountingJournal).count() == 1
        missing_card_reference = FolioEntryIn(
            entry_type="payment", amount=Decimal("100.00"), description="Card payment",
            effective_date=date(2026, 11, 15), idempotency_key="hotel-payment-card-001",
            payment_account_id=cash.id, receivable_account_id=receivable.id, payment_method="card",
        )
        with pytest.raises(HTTPException) as missing_reference:
            _post_folio_entry(db, membership, user, folio, missing_card_reference)
        assert missing_reference.value.status_code == 422
        duplicate_reference = FolioEntryIn(
            entry_type="payment", amount=Decimal("100.00"), description="Duplicate bank reference",
            effective_date=date(2026, 11, 15), idempotency_key="hotel-payment-bank-001",
            payment_account_id=cash.id, receivable_account_id=receivable.id,
            payment_method="bank_transfer", provider_reference="FRONTDESK-001",
        )
        with pytest.raises(HTTPException) as reused_reference:
            _post_folio_entry(db, membership, user, folio, duplicate_reference)
        assert reused_reference.value.status_code == 409
        excessive = FolioEntryIn(
            entry_type="payment", amount=Decimal("7000.00"), description="Overpayment attempt",
            effective_date=date(2026, 11, 15), idempotency_key="hotel-payment-002",
            payment_account_id=cash.id, receivable_account_id=receivable.id,
        )
        with pytest.raises(HTTPException) as overpayment:
            _post_folio_entry(db, membership, user, folio, excessive)
        assert overpayment.value.status_code == 422
    finally:
        db.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_restaurant_order_depletes_recipe_stock_and_advances_kitchen_ticket():
    from decimal import Decimal
    from sqlalchemy import func
    from app.api.industry_workflows import _validate_initial_linked_relationship
    from app.core.models import InventoryProduct, InventoryStockMovement

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    try:
        org = Organization(name="Restaurant Recipe", slug="restaurant-recipe", currency="KES")
        user = User(email="restaurant-recipe@example.test", full_name="Chef", password_hash="x")
        db.add_all([org, user])
        db.flush()
        membership = SimpleNamespace(organization_id=org.id)
        flour = InventoryProduct(
            organization_id=org.id, sku="FLOUR-01", name="Flour", unit="kg",
            sale_price=Decimal("100"), cost_price=Decimal("50"), tax_rate=Decimal("0"),
            is_active=True, created_by=user.id,
        )
        db.add(flour)
        db.flush()
        db.add(InventoryStockMovement(
            organization_id=org.id, product_id=flour.id, branch_id=None, warehouse_id=None,
            quantity_delta=Decimal("20"), movement_type="receipt", reference="opening",
            idempotency_key="restaurant-recipe-opening", created_by=user.id,
        ))
        recipe = Record(
            organization_id=org.id, module_key="industry_operations",
            record_type="restaurant.recipes",
            data={"status": "active", "ingredients": [{"product_id": flour.id, "quantity": "0.5"}]},
            branch_id=None, created_by=user.id,
        )
        db.add(recipe)
        db.flush()
        menu_item = Record(
            organization_id=org.id, module_key="industry_operations",
            record_type="restaurant.menu",
            data={"status": "active", "recipe_id": recipe.id, "name": "Chapati"},
            branch_id=None, created_by=user.id,
        )
        db.add(menu_item)
        db.flush()
        _validate_initial_linked_relationship(db, membership, menu_item, "restaurant", "menu")
        order = Record(
            organization_id=org.id, module_key="industry_operations",
            record_type="restaurant.orders",
            data={"status": "draft", "lines": [{"menu_item_id": menu_item.id, "quantity": "3"}]},
            branch_id=None, created_by=user.id,
        )
        db.add(order)
        db.flush()

        _apply_linked_transition(db, membership, order, "restaurant", "orders", "submitted")
        db.flush()
        balance = db.query(InventoryStockMovement).filter_by(
            organization_id=org.id, product_id=flour.id, branch_id=None, warehouse_id=None,
        ).with_entities(func.coalesce(func.sum(InventoryStockMovement.quantity_delta), 0)).scalar()
        assert Decimal(str(balance)) == Decimal("18.5")
        ticket = db.query(Record).filter_by(
            organization_id=org.id, module_key="industry_operations",
            record_type="restaurant.kitchen_tickets",
        ).one()
        assert ticket.data["status"] == "queued"
        assert ticket.data["order_id"] == order.id

        _apply_linked_transition(db, membership, order, "restaurant", "orders", "in_kitchen")
        assert ticket.data["status"] == "preparing"
        _apply_linked_transition(db, membership, order, "restaurant", "orders", "ready")
        assert ticket.data["status"] == "ready"
        _apply_linked_transition(db, membership, order, "restaurant", "orders", "served")
        assert ticket.data["status"] == "collected"
        issues = db.query(InventoryStockMovement).filter_by(
            organization_id=org.id, product_id=flour.id, movement_type="issue",
            reference=f"restaurant-order:{order.id}",
        ).all()
        assert len(issues) == 1
        assert Decimal(str(issues[0].quantity_delta)) == Decimal("-1.5")
    finally:
        db.close()
        Base.metadata.drop_all(engine)
        engine.dispose()



def test_restaurant_recipe_depletion_is_atomic_when_ingredient_stock_is_insufficient():
    from decimal import Decimal
    from fastapi import HTTPException
    from app.core.models import InventoryProduct, InventoryStockMovement

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    try:
        org = Organization(name="Restaurant Stock Guard", slug="restaurant-stock-guard", currency="KES")
        user = User(email="restaurant-stock-guard@example.test", full_name="Chef", password_hash="x")
        db.add_all([org, user])
        db.flush()
        membership = SimpleNamespace(organization_id=org.id)
        ingredient = InventoryProduct(
            organization_id=org.id, sku="RICE-01", name="Rice", unit="kg",
            sale_price=Decimal("100"), cost_price=Decimal("50"), tax_rate=Decimal("0"),
            is_active=True, created_by=user.id,
        )
        db.add(ingredient)
        db.flush()
        db.add(InventoryStockMovement(
            organization_id=org.id, product_id=ingredient.id, branch_id=None, warehouse_id=None,
            quantity_delta=Decimal("1"), movement_type="receipt", reference="opening",
            idempotency_key="restaurant-stock-opening", created_by=user.id,
        ))
        recipe = Record(
            organization_id=org.id, module_key="industry_operations",
            record_type="restaurant.recipes",
            data={"status": "active", "ingredients": [{"product_id": ingredient.id, "quantity": "2"}]},
            branch_id=None, created_by=user.id,
        )
        db.add(recipe)
        db.flush()
        menu_item = Record(
            organization_id=org.id, module_key="industry_operations",
            record_type="restaurant.menu",
            data={"status": "active", "recipe_id": recipe.id},
            branch_id=None, created_by=user.id,
        )
        db.add(menu_item)
        db.flush()
        order = Record(
            organization_id=org.id, module_key="industry_operations",
            record_type="restaurant.orders",
            data={"status": "draft", "lines": [{"menu_item_id": menu_item.id, "quantity": "1"}]},
            branch_id=None, created_by=user.id,
        )
        db.add(order)
        db.flush()
        with pytest.raises(HTTPException) as insufficient:
            _apply_linked_transition(db, membership, order, "restaurant", "orders", "submitted")
        assert insufficient.value.status_code == 409
        issue_count = db.query(InventoryStockMovement).filter_by(
            organization_id=org.id, product_id=ingredient.id, movement_type="issue",
        ).count()
        assert issue_count == 0
        ticket_count = db.query(Record).filter_by(
            organization_id=org.id, module_key="industry_operations",
            record_type="restaurant.kitchen_tickets",
        ).count()
        assert ticket_count == 0
    finally:
        db.close()
        Base.metadata.drop_all(engine)
        engine.dispose()



def test_restaurant_order_cannot_settle_without_reconciled_pos_sale():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    try:
        org = Organization(name="Restaurant POS Gate", slug="restaurant-pos-gate", currency="KES")
        user = User(email="restaurant-pos-gate@example.test", full_name="Cashier", password_hash="x")
        db.add_all([org, user])
        db.flush()
        membership = SimpleNamespace(organization_id=org.id)
        order = Record(
            organization_id=org.id, module_key="industry_operations",
            record_type="restaurant.orders",
            data={"status": "served", "total_amount": "2500.00"},
            branch_id=None, created_by=user.id,
        )
        db.add(order)
        db.flush()
        with pytest.raises(HTTPException) as not_paid:
            _apply_linked_transition(db, membership, order, "restaurant", "orders", "settled")
        assert not_paid.value.status_code == 409
    finally:
        db.close()
        Base.metadata.drop_all(engine)
        engine.dispose()



def test_restaurant_pos_sale_link_is_immutable_after_checkout():
    from app.api.industry_workflows import _assert_linked_relationship_immutable
    with pytest.raises(HTTPException) as changed_sale:
        _assert_linked_relationship_immutable("restaurant", "orders", {"pos_sale_id": 999})
    assert changed_sale.value.status_code == 422
    for protected in ("total_amount", "lines"):
        with pytest.raises(HTTPException) as changed_order:
            _assert_linked_relationship_immutable("restaurant", "orders", {protected: "tampered"})
        assert changed_order.value.status_code == 422



def test_restaurant_menu_item_mapping_requires_exact_pos_product_quantities():
    from decimal import Decimal
    from app.api.restaurant_pos import _validate_menu_sale_items
    from app.core.models import (
        AccountingAccount, AccountingJournal, AccountingJournalLine, Branch,
        InventoryProduct, POSAccountingLink, POSPayment, POSShift, POSSale,
        POSSaleLine,
    )
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    try:
        org = Organization(name="Restaurant POS Mapping", slug="restaurant-pos-mapping", currency="KES")
        user = User(email="restaurant-pos-mapping@example.test", full_name="Cashier", password_hash="x")
        db.add_all([org, user])
        db.flush()
        branch = Branch(id="restaurant-branch", organization_id=org.id, code="MAIN", name="Main")
        db.add(branch)
        db.flush()
        cash_account = AccountingAccount(
            organization_id=org.id, code="1000", name="Cash",
            account_type="asset", created_by=user.id,
        )
        revenue_account = AccountingAccount(
            organization_id=org.id, code="4100", name="Restaurant revenue",
            account_type="revenue", created_by=user.id,
        )
        db.add_all([cash_account, revenue_account])
        db.flush()
        shift = POSShift(organization_id=org.id, branch_id=branch.id, cashier_user_id=user.id)
        db.add(shift)
        db.flush()
        product = InventoryProduct(
            organization_id=org.id, sku="MEAL-001", name="Grilled chicken",
            sale_price=Decimal("850.00"), cost_price=Decimal("400.00"), created_by=user.id,
        )
        db.add(product)
        db.flush()
        menu = Record(
            organization_id=org.id, module_key="industry_operations", record_type="restaurant.menu",
            data={"status": "active", "pos_product_id": product.id}, branch_id=branch.id, created_by=user.id,
        )
        order = Record(
            organization_id=org.id, module_key="industry_operations", record_type="restaurant.orders",
            data={"status": "served", "lines": [{"menu_item_id": 1, "quantity": "2"}]},
            branch_id=branch.id, created_by=user.id,
        )
        sale = POSSale(
            organization_id=org.id, branch_id=branch.id, shift_id=shift.id, cashier_user_id=user.id,
            client_transaction_id="restaurant-pos-mapping-sale", request_hash="b" * 64,
            total_amount=Decimal("1700.00"), currency="KES", status="posted",
        )
        db.add_all([menu, order, sale])
        db.flush()
        order.data = {
            "status": "served",
            "pos_sale_id": sale.id,
            "total_amount": "1700.00",
            "lines": [{"menu_item_id": menu.id, "quantity": "2"}],
        }
        db.add(POSSaleLine(
            organization_id=org.id, sale_id=sale.id, product_id=product.id,
            quantity=Decimal("2"), unit_price=Decimal("850.00"),
            discount_percent=Decimal("0"), discount_amount=Decimal("0"),
            loyalty_discount_amount=Decimal("0"), tax_rate=Decimal("0"),
            tax_amount=Decimal("0"), line_total=Decimal("1700.00"),
        ))
        db.add(POSPayment(
            organization_id=org.id, sale_id=sale.id, method="cash",
            amount=Decimal("1700.00"), status="settled",
        ))
        journal = AccountingJournal(
            organization_id=org.id, branch_id=branch.id,
            journal_number="POS-RESTAURANT-001", reference=f"POS-SALE:{sale.id}",
            memo="Restaurant POS sale", status="posted", entry_date=sale.created_at,
            created_by=user.id, posted_by=user.id,
        )
        db.add(journal)
        db.flush()
        db.add_all([
            AccountingJournalLine(
                organization_id=org.id, journal_id=journal.id,
                account_id=cash_account.id, branch_id=branch.id,
                debit=Decimal("1700.00"), credit=Decimal("0.00"),
            ),
            AccountingJournalLine(
                organization_id=org.id, journal_id=journal.id,
                account_id=revenue_account.id, branch_id=branch.id,
                debit=Decimal("0.00"), credit=Decimal("1700.00"),
            ),
        ])
        db.add(POSAccountingLink(
            organization_id=org.id, branch_id=branch.id, source_type="sale",
            source_id=sale.id, journal_id=journal.id, status="posted",
        ))
        db.flush()
        membership = SimpleNamespace(organization_id=org.id)
        _validate_menu_sale_items(db, membership, order, sale)
        order.data = {
            "status": "served",
            "pos_sale_id": sale.id,
            "total_amount": "1700.00",
            "lines": [{"menu_item_id": menu.id, "quantity": "3"}],
        }
        with pytest.raises(HTTPException) as mismatch:
            _validate_menu_sale_items(db, membership, order, sale)
        assert mismatch.value.status_code == 409
    finally:
        db.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_hotel_folio_reconciliation_route_is_registered():
    from app.main import app
    assert "/api/v1/hotel/folios/{folio_id}/reconciliation" in app.openapi()["paths"]

def test_restaurant_order_accounting_reconciliation_route_is_registered():
    from app.main import app
    assert "/api/v1/restaurant/orders/{order_id}/accounting-reconciliation" in app.openapi()["paths"]


def test_hotel_folio_frontend_uses_accounting_and_reconciliation_endpoints():
    from pathlib import Path
    root = Path(__file__).resolve().parents[3]
    for relative in ("src/routes/app.$module.tsx", "apps/web/src/routes/app.$module.tsx"):
        source = (root / relative).read_text(encoding="utf-8")
        assert "/hotel/folios/{id}/entries" in source
        assert "/hotel/folios/{id}/statement" in source
        assert "/hotel/folios/{id}/reconciliation" in source
        assert 'method:"GET"' in source


def test_property_rent_accounting_routes_are_registered():
    from app.main import app
    paths = app.openapi()["paths"]
    assert "/api/v1/property/rent-invoices" in paths
    assert "/api/v1/property/rent-invoices/{invoice_id}/entries" in paths
    assert "/api/v1/property/rent-invoices/{invoice_id}/reconciliation" in paths
    assert "/api/v1/property/rent-arrears" in paths


def test_restaurant_ingredient_waste_and_shift_controls_are_registered():
    from app.main import app
    paths = app.openapi()["paths"]
    assert "/api/v1/restaurant/orders/{order_id}/ingredient-consumption/posting" in paths
    assert "/api/v1/restaurant/waste/{waste_id}/accounting-posting" in paths
    assert "/api/v1/restaurant/waste/{waste_id}/accounting-reconciliation" in paths
    assert "/api/v1/restaurant/orders/{order_id}/returns" in paths
    assert "/api/v1/pos/shifts/{shift_id}/reconciliation" in paths
    assert "/api/v1/pos/shifts/{shift_id}/close" in paths


def test_property_and_restaurant_frontend_use_domain_accounting_actions():
    from pathlib import Path
    root = Path(__file__).resolve().parents[3]
    for relative in ("src/routes/app.$module.tsx", "apps/web/src/routes/app.$module.tsx"):
        source = (root / relative).read_text(encoding="utf-8")
        assert "/property/rent-invoices/{id}/entries" in source
        assert "/property/rent-invoices/{id}/reconciliation" in source
        assert "/property/rent-arrears" in source
        assert "/restaurant/orders/{id}/ingredient-consumption/posting" in source
        assert "/restaurant/waste/{id}/accounting-posting" in source
        assert "/restaurant/waste/{id}/accounting-reconciliation" in source
        assert "/pos/shifts/{id}/reconciliation" in source

def test_services_job_card_and_work_order_invoice_reconciliation_routes_are_registered():
    from app.api.services_billing import router as services_billing_router

    registered = {
        (route.path, method)
        for route in services_billing_router.routes
        for method in (route.methods or set())
    }
    assert ("/api/v1/services/{source_kind}/{source_id}/invoice", "POST") in registered
    assert ("/api/v1/services/{source_kind}/{source_id}/invoice-reconciliation", "GET") in registered
    assert ("/api/v1/services/recurring-billing/{billing_id}/reconciliation", "GET") in registered

def test_all_industry_families_expose_source_to_ledger_reconciliation_controls():
    from app.main import app
    paths = app.openapi()["paths"]
    expected = (
        "/api/v1/school/fees/learners/{learner_id}/accounting-reconciliation",
        "/api/v1/healthcare/accounting/reconciliation/{resource_id}",
        "/api/v1/pharmacy/reports/stock-reconciliation",
        "/api/v1/lab/reports/billing-reconciliation",
        "/api/v1/sacco/loan-portfolio/accounting-reconciliation",
        "/api/v1/property/rent-invoices/{invoice_id}/reconciliation",
        "/api/v1/hotel/folios/{folio_id}/reconciliation",
        "/api/v1/restaurant/orders/{order_id}/accounting-reconciliation",
        "/api/v1/services/{source_kind}/{source_id}/invoice-reconciliation",
    )
    assert all(path in paths for path in expected)

def test_completed_service_work_order_invoices_collects_payment_and_reconciles_source_to_gl():
    from datetime import date
    from decimal import Decimal
    from app.api.services_billing import (
        ServiceWorkOrderInvoiceIn, invoice_completed_service_work,
        record_service_work_payment, reconcile_service_work_invoice,
    )
    from app.core.schemas import AccountingInvoicePaymentIn
    from app.core.models import (
        AccountingAccount, AccountingInvoice, AccountingInvoiceLine,
        AccountingInvoicePayment, AccountingJournal, AccountingJournalLine, CRMContact,
    )

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    try:
        org = Organization(name="Service Work Acceptance", slug="service-work-acceptance", currency="KES")
        user = User(email="service-work@example.test", full_name="Service Manager", password_hash="x")
        db.add_all([org, user])
        db.flush()
        contact = CRMContact(
            organization_id=org.id, full_name="Customer", email="customer@example.test",
            created_by=user.id,
        )
        receivable = AccountingAccount(
            organization_id=org.id, code="1100", name="Receivable",
            account_type="asset", created_by=user.id,
        )
        revenue = AccountingAccount(
            organization_id=org.id, code="4100", name="Service revenue",
            account_type="revenue", created_by=user.id,
        )
        tax = AccountingAccount(
            organization_id=org.id, code="2200", name="Output tax",
            account_type="liability", created_by=user.id,
        )
        cash = AccountingAccount(
            organization_id=org.id, code="1000", name="Bank",
            account_type="asset", created_by=user.id,
        )
        db.add_all([contact, receivable, revenue, tax, cash])
        db.flush()
        membership = SimpleNamespace(
            organization_id=org.id, branch_scope="*",
            _effective_permissions={"create", "read", "update", "manage"},
        )
        work = Record(
            organization_id=org.id, module_key="industry_operations",
            record_type="services.work_orders", branch_id=None, created_by=user.id,
            data={"status": "completed", "contact_id": contact.id, "work_order_number": "WO-ACCEPT-001"},
        )
        db.add(work)
        db.flush()
        payload = ServiceWorkOrderInvoiceIn(
            invoice_number="SRV-ACCEPT-001", contact_id=contact.id,
            issue_date=date(2026, 11, 19), due_date=date(2026, 12, 3),
            control_account_id=receivable.id,
            lines=[{"account_id": revenue.id, "description": "Completed repair",
                    "quantity": "1", "unit_price": "10000.00",
                    "tax_rate": "16", "tax_account_id": tax.id}],
        )
        created = invoice_completed_service_work(
            "work-orders", work.id, payload, membership=membership, user=user, db=db,
        )
        assert created["status"] == "invoiced"
        invoice = db.query(AccountingInvoice).filter_by(id=created["invoice_id"]).one()
        assert invoice.status == "posted"
        assert invoice.total == Decimal("11600.00")
        assert work.data["accounting_invoice_id"] == invoice.id
        assert db.query(AccountingInvoiceLine).filter_by(invoice_id=invoice.id).count() == 1
        assert db.query(AccountingJournalLine).filter_by(journal_id=invoice.journal_id).count() == 3

        payment_payload = AccountingInvoicePaymentIn(
            payment_account_id=cash.id, amount=Decimal("11600.00"),
            payment_date=date(2026, 11, 19), reference="SRV-ACCEPT-PAY-001",
            idempotency_key="service-work-payment-accept-001",
        )
        paid = record_service_work_payment(
            "work-orders", work.id, payment_payload,
            membership=membership, user=user, db=db,
        )
        assert paid["status"] == "paid"
        assert paid["amount_paid"] == "11600.00"
        assert db.query(AccountingInvoicePayment).filter_by(invoice_id=invoice.id).count() == 1

        reconciliation = reconcile_service_work_invoice(
            "work-orders", work.id, membership=membership, db=db,
        )
        assert reconciliation["status"] == "reconciled"
        assert reconciliation["reconciled"] is True
        assert reconciliation["balance_due"] == "0.00"

        payment_row = db.query(AccountingInvoicePayment).filter_by(invoice_id=invoice.id).one()
        payment_journal_lines = db.query(AccountingJournalLine).filter_by(
            organization_id=org.id, journal_id=payment_row.journal_id,
        ).all()
        cash_debit = next(line for line in payment_journal_lines if line.account_id == cash.id)
        cash_debit.debit = Decimal("11599.99")
        db.flush()
        payment_mismatch = reconcile_service_work_invoice(
            "work-orders", work.id, membership=membership, db=db,
        )
        assert payment_mismatch["status"] == "exception"
        assert any(issue.startswith("service_payment_journal_mismatch") for issue in payment_mismatch["issues"])
        cash_debit.debit = Decimal("11600.00")
        db.flush()

        invoice_line = db.query(AccountingInvoiceLine).filter_by(invoice_id=invoice.id).one()
        invoice_line.tax_amount = Decimal("1599.99")
        db.flush()
        line_mismatch = reconcile_service_work_invoice(
            "work-orders", work.id, membership=membership, db=db,
        )
        assert line_mismatch["status"] == "exception"
        assert "service_invoice_line_totals_mismatch" in line_mismatch["issues"]
        invoice_line.tax_amount = Decimal("1600.00")
        db.flush()

        replay = invoice_completed_service_work(
            "work-orders", work.id, payload, membership=membership, user=user, db=db,
        )
        assert replay["status"] == "already_invoiced"
        assert replay["invoice_id"] == invoice.id

        with pytest.raises(HTTPException) as immutable:
            from app.api.industry_workflows import _assert_linked_relationship_immutable
            _assert_linked_relationship_immutable(
                "services", "work_orders", {"accounting_invoice_id": 999}
            )
        assert immutable.value.status_code == 422
    finally:
        db.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_service_work_invoice_endpoints_are_registered_and_exposed_in_workspace():
    from pathlib import Path
    from app.main import app
    paths = app.openapi()["paths"]
    assert "/api/v1/services/{source_kind}/{source_id}/invoice" in paths
    assert "/api/v1/services/{source_kind}/{source_id}/payment" in paths
    assert "/api/v1/services/{source_kind}/{source_id}/invoice-reconciliation" in paths
    root = Path(__file__).resolve().parents[3]
    web = (root / "apps/web/src/routes/app.$module.tsx").read_text(encoding="utf-8")
    assert "/api/v1/services/job-cards/{id}/invoice" in web
    assert "/api/v1/services/work-orders/{id}/invoice" in web
    assert "/api/v1/services/work-orders/{id}/payment" in web
    assert "/api/v1/services/work-orders/{id}/invoice-reconciliation" in web


def test_service_job_cards_and_work_orders_require_review_before_completion():
    from app.api.industry_workflows import allowed_transitions
    for resource_type in ("job_cards", "work_orders"):
        assert allowed_transitions("services", resource_type, "in_progress") == {"awaiting_review", "on_hold"}
        assert allowed_transitions("services", resource_type, "awaiting_review") == {"completed", "rework"}
        assert allowed_transitions("services", resource_type, "completed") == set()
