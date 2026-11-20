from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.models import (
    Organization, User, Membership, Branch, InventoryProduct, InventoryStockMovement,
)
from app.core.inventory_models import InventoryWarehouse, InventoryTransfer
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.main import app


def test_inventory_transfer_moves_stock_once_and_enforces_both_branch_scopes():
    from contextlib import asynccontextmanager

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    testing_session = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    db = testing_session()
    user = User(email="inventory-admin@example.test", full_name="Inventory Admin", password_hash="x")
    org = Organization(name="Inventory Transfer Test", slug="inventory-transfer-test", industry="general")
    db.add_all([user, org])
    db.flush()
    org.owner_user_id = user.id
    branch_a = Branch(id="inventory-branch-a", organization_id=org.id, code="A", name="Warehouse A")
    branch_b = Branch(id="inventory-branch-b", organization_id=org.id, code="B", name="Warehouse B")
    db.add_all([branch_a, branch_b])
    db.flush()
    membership = Membership(
        user_id=user.id, organization_id=org.id, role="org_admin",
        branch_scope="*", is_active=True,
    )
    product = InventoryProduct(
        organization_id=org.id, sku="FLOUR-001", name="Maize Flour",
        unit="bag", sale_price=Decimal("120.00"), cost_price=Decimal("80.00"),
        created_by=user.id,
    )
    db.add_all([membership, product])
    db.flush()
    source = InventoryWarehouse(
        organization_id=org.id, branch_id=branch_a.id, code="WH-A", name="Source Warehouse",
    )
    destination = InventoryWarehouse(
        organization_id=org.id, branch_id=branch_b.id, code="WH-B", name="Destination Warehouse",
    )
    db.add_all([source, destination])
    db.flush()
    db.add(InventoryStockMovement(
        organization_id=org.id, product_id=product.id, branch_id=branch_a.id,
        warehouse_id=source.id, quantity_delta=Decimal("12.000"),
        movement_type="receipt", reference="OPENING-STOCK",
        idempotency_key="inventory-transfer-opening-stock", created_by=user.id,
    ))
    db.commit()
    org_id, product_id, source_id, destination_id = org.id, product.id, source.id, destination.id
    state = {"user": user, "membership": membership}

    def override_db():
        session = testing_session()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[current_user] = lambda: state["user"]
    app.dependency_overrides[active_membership] = lambda: state["membership"]
    original_lifespan = app.router.lifespan_context

    @asynccontextmanager
    async def test_lifespan(_app):
        yield

    app.router.lifespan_context = test_lifespan

    try:
        with TestClient(app) as client:
            created = client.post("/api/v1/inventory/transfers", json={
                "source_warehouse_id": source_id,
                "destination_warehouse_id": destination_id,
                "lines": [{"product_id": product_id, "quantity": "5.000"}],
            })
            assert created.status_code == 201, created.text
            transfer_id = created.json()["id"]

            dispatched = client.post(
                f"/api/v1/inventory/transfers/{transfer_id}/dispatch",
                json={"tracking_reference": "TRUCK-001"},
            )
            assert dispatched.status_code == 200, dispatched.text
            assert dispatched.json()["status"] == "in_transit"

            source_balance = client.get(f"/api/v1/inventory/warehouses/{source_id}/stock")
            assert source_balance.status_code == 200, source_balance.text
            source_row = next(item for item in source_balance.json() if item["product_id"] == product_id)
            assert Decimal(str(source_row["on_hand"])) == Decimal("7.000")

            duplicate_dispatch = client.post(
                f"/api/v1/inventory/transfers/{transfer_id}/dispatch", json={},
            )
            assert duplicate_dispatch.status_code == 409

            received = client.post(f"/api/v1/inventory/transfers/{transfer_id}/receive")
            assert received.status_code == 200, received.text
            assert received.json()["status"] == "received"

            destination_balance = client.get(f"/api/v1/inventory/warehouses/{destination_id}/stock")
            assert destination_balance.status_code == 200, destination_balance.text
            destination_row = next(item for item in destination_balance.json() if item["product_id"] == product_id)
            assert Decimal(str(destination_row["on_hand"])) == Decimal("5.000")

            duplicate_receive = client.post(f"/api/v1/inventory/transfers/{transfer_id}/receive")
            assert duplicate_receive.status_code == 409

            # Reservation idempotency must replay the original reservation
            # and reject reuse of the same key for a different payload.
            reservation_payload = {
                "warehouse_id": source_id,
                "product_id": product_id,
                "source_type": "pos_order",
                "source_reference": "POS-RESERVE-001",
                "quantity": "2.000",
                "expires_at": "2099-01-01T00:00:00+00:00",
                "idempotency_key": "reservation-replay-001",
            }
            first_reservation = client.post("/api/v1/inventory/reservations", json=reservation_payload)
            assert first_reservation.status_code == 201, first_reservation.text
            replay_reservation = client.post("/api/v1/inventory/reservations", json=reservation_payload)
            assert replay_reservation.status_code == 201, replay_reservation.text
            assert replay_reservation.json()["id"] == first_reservation.json()["id"]
            conflicting_payload = {**reservation_payload, "quantity": "3.000"}
            conflicting_reservation = client.post("/api/v1/inventory/reservations", json=conflicting_payload)
            assert conflicting_reservation.status_code == 409, conflicting_reservation.text

            # A branch-scoped administrator cannot create or list transfers
            # spanning a warehouse outside their assigned branch.
            state["membership"].branch_scope = branch_a.id
            cross_branch_create = client.post("/api/v1/inventory/transfers", json={
                "source_warehouse_id": source_id,
                "destination_warehouse_id": destination_id,
                "lines": [{"product_id": product_id, "quantity": "1.000"}],
            })
            assert cross_branch_create.status_code == 404
            visible_transfers = client.get("/api/v1/inventory/transfers")
            assert visible_transfers.status_code == 200
            assert visible_transfers.json() == []

            # A transfer identifier from another tenant remains indistinguishable
            # from a missing transfer.
            hidden = client.post("/api/v1/inventory/transfers/999999/receive")
            assert hidden.status_code == 404
    finally:
        app.router.lifespan_context = original_lifespan
        app.dependency_overrides.clear()
        db.close()
        Base.metadata.drop_all(engine)
        engine.dispose()
