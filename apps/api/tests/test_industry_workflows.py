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
    assert {"menu", "recipes", "tables", "orders", "kitchen_tickets", "shifts", "waste"} <= RESOURCE_TYPES["restaurant"]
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


def test_restaurant_order_depletes_recipe_stock_and_advances_kitchen_ticket():
    from decimal import Decimal
    from sqlalchemy import func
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
    from app.api.restaurant_pos import _validate_menu_sale_items
    from app.core.models import Branch, InventoryProduct, POSShift, POSSale, POSSaleLine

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
        order.data = {"status": "served", "lines": [{"menu_item_id": menu.id, "quantity": "2"}]}
        db.add(POSSaleLine(
            organization_id=org.id, sale_id=sale.id, product_id=product.id,
            quantity=Decimal("2"), unit_price=Decimal("850.00"),
            discount_percent=Decimal("0"), discount_amount=Decimal("0"),
            loyalty_discount_amount=Decimal("0"), tax_rate=Decimal("0"),
            tax_amount=Decimal("0"), line_total=Decimal("1700.00"),
        ))
        db.flush()
        membership = SimpleNamespace(organization_id=org.id)
        _validate_menu_sale_items(db, membership, order, sale)
        order.data = {"status": "served", "lines": [{"menu_item_id": menu.id, "quantity": "3"}]}
        with pytest.raises(HTTPException) as mismatch:
            _validate_menu_sale_items(db, membership, order, sale)
        assert mismatch.value.status_code == 409
    finally:
        db.close()
        Base.metadata.drop_all(engine)
        engine.dispose()
