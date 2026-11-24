"""Real PostgreSQL concurrency acceptance for inventory reservations.

Set ONECORE_POSTGRES_ACCEPTANCE_URL to a migrated, disposable staging database.
This test intentionally skips on SQLite and never uses the production URL.
"""
import os
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.core.database import get_db
from app.core.models import (
    AuditEvent, Branch, InventoryProduct, InventoryStockMovement,
    Membership, Organization, User,
)
from app.core.inventory_models import InventoryReservation, InventoryWarehouse, InventoryBatch
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.main import app


POSTGRES_URL = os.getenv("ONECORE_POSTGRES_ACCEPTANCE_URL", "").strip()
pytestmark = pytest.mark.skipif(
    not POSTGRES_URL.startswith(("postgresql://", "postgresql+psycopg://", "postgresql+psycopg2://")),
    reason="Requires a dedicated migrated PostgreSQL staging database",
)


def test_postgres_concurrent_reservations_never_oversell_one_product():
    parsed_url = make_url(POSTGRES_URL)
    database_name = (parsed_url.database or "").lower()
    assert re.search(r"(test|staging|acceptance|ci)", database_name), (
        "Refusing to run destructive acceptance fixtures against a database "
        "whose name does not explicitly identify it as test/staging/acceptance/CI"
    )
    engine = create_engine(POSTGRES_URL, pool_size=5, max_overflow=0, pool_pre_ping=True)
    assert engine.dialect.name == "postgresql", "Concurrency acceptance must run on PostgreSQL"
    database_name = make_url(POSTGRES_URL).database or ""
    assert (
        database_name == "onecore_test"
        or database_name.endswith(("_test", "_staging", "_acceptance"))
    ), "Refusing inventory concurrency acceptance against a database not explicitly named for test/staging"
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    suffix = uuid4().hex[:16]
    user = User(email=f"inventory-race-{suffix}@example.test", full_name="Inventory Race", password_hash="test-only")
    org = Organization(name=f"Inventory Race {suffix}", slug=f"inventory-race-{suffix}", industry="general")
    db = SessionLocal()
    state = {}
    try:
        db.add_all([user, org])
        db.flush()
        org.owner_user_id = user.id
        branch = Branch(
            id=f"inv-race-{suffix}", organization_id=org.id,
            code="RACE", name="Concurrency acceptance",
        )
        db.add(branch)
        db.flush()
        membership = Membership(
            user_id=user.id, organization_id=org.id, role="org_admin",
            branch_scope="*", is_active=True,
        )
        product = InventoryProduct(
            organization_id=org.id, sku=f"RACE-{suffix}", name="Concurrency probe",
            unit="unit", sale_price=Decimal("1.00"), cost_price=Decimal("1.00"),
            created_by=user.id,
        )
        db.add_all([membership, product])
        db.flush()
        warehouse = InventoryWarehouse(
            organization_id=org.id, branch_id=branch.id,
            code=f"RACE-{suffix}", name="Concurrency warehouse",
        )
        db.add(warehouse)
        db.flush()
        db.add(InventoryStockMovement(
            organization_id=org.id, product_id=product.id, branch_id=branch.id,
            warehouse_id=warehouse.id, quantity_delta=Decimal("10.000"),
            movement_type="receipt", reference=f"OPEN-{suffix}",
            idempotency_key=f"opening-{suffix}", created_by=user.id,
        ))
        db.commit()
        state.update(user=user, membership=membership, org_id=org.id,
                     product_id=product.id, warehouse_id=warehouse.id)

        def override_db():
            session = SessionLocal()
            try:
                yield session
            finally:
                session.close()

        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[current_user] = lambda: state["user"]
        app.dependency_overrides[active_membership] = lambda: state["membership"]

        payloads = [
            {
                "warehouse_id": state["warehouse_id"],
                "product_id": state["product_id"],
                "source_type": "pos_order",
                "source_reference": f"RACE-ORDER-{index}-{suffix}",
                "quantity": "6.000",
                "expires_at": (datetime.now(timezone.utc) + timedelta(minutes=15)).isoformat(),
                "idempotency_key": f"race-key-{index}-{suffix}",
            }
            for index in (1, 2)
        ]

        def reserve(payload):
            with TestClient(app) as client:
                return client.post(
                    "/api/v1/inventory/reservations",
                    json=payload,
                    headers={
                        "X-Organization-ID": str(state["org_id"]),
                        "X-Branch-ID": branch.id,
                    },
                )

        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(reserve, payloads))

        assert sorted(response.status_code for response in responses) == [201, 409], [
            (response.status_code, response.text) for response in responses
        ]

        with SessionLocal() as verify:
            reservations = verify.query(InventoryReservation).filter_by(
                organization_id=state["org_id"], product_id=state["product_id"],
                status="active",
            ).all()
            assert len(reservations) == 1
            assert sum((Decimal(row.quantity) for row in reservations), Decimal("0")) == Decimal("6.000")
            movements = verify.query(InventoryStockMovement).filter_by(
                organization_id=state["org_id"], product_id=state["product_id"],
            ).all()
            on_hand = sum((Decimal(row.quantity_delta) for row in movements), Decimal("0"))
            reserved = sum((Decimal(row.quantity) for row in reservations), Decimal("0"))
            assert on_hand == Decimal("10.000")
            assert reserved <= on_hand
    finally:
        app.dependency_overrides.clear()
        # Remove only this test's rows; the test never truncates or drops staging tables.
        try:
            db.rollback()
            if state.get("org_id"):
                db.query(InventoryReservation).filter_by(organization_id=state["org_id"]).delete(synchronize_session=False)
                db.query(InventoryStockMovement).filter_by(organization_id=state["org_id"]).delete(synchronize_session=False)
                db.query(InventoryWarehouse).filter_by(organization_id=state["org_id"]).delete(synchronize_session=False)
                db.query(InventoryProduct).filter_by(organization_id=state["org_id"]).delete(synchronize_session=False)
                db.query(Membership).filter_by(organization_id=state["org_id"]).delete(synchronize_session=False)
                db.query(Branch).filter_by(organization_id=state["org_id"]).delete(synchronize_session=False)
                db.query(AuditEvent).filter_by(organization_id=state["org_id"]).delete(synchronize_session=False)
                db.query(Organization).filter_by(id=state["org_id"]).delete(synchronize_session=False)
                db.query(User).filter_by(email=f"inventory-race-{suffix}@example.test").delete(synchronize_session=False)
                db.commit()
        except Exception:
            db.rollback()
            raise
        db.close()
        engine.dispose()


def test_postgres_concurrent_batch_issues_reconcile_quantity_and_valuation():
    parsed_url = make_url(POSTGRES_URL)
    database_name = (parsed_url.database or "").lower()
    assert database_name == "onecore_test" or database_name.endswith(("_test", "_staging", "_acceptance"))
    engine = create_engine(POSTGRES_URL, pool_size=5, max_overflow=0, pool_pre_ping=True)
    assert engine.dialect.name == "postgresql"
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    suffix = uuid4().hex[:16]
    user = User(email=f"inventory-batch-race-{suffix}@example.test", full_name="Batch Race", password_hash="test-only")
    org = Organization(name=f"Batch Race {suffix}", slug=f"inventory-batch-race-{suffix}", industry="general")
    db = SessionLocal()
    state = {}
    try:
        db.add_all([user, org]); db.flush(); org.owner_user_id = user.id
        branch = Branch(id=f"batch-race-{suffix}", organization_id=org.id, code="BATCH-RACE", name="Batch race")
        db.add(branch); db.flush()
        membership = Membership(user_id=user.id, organization_id=org.id, role="org_admin", branch_scope="*", is_active=True)
        product = InventoryProduct(organization_id=org.id, sku=f"BATCH-{suffix}", name="Costed concurrency probe",
                                   unit="unit", sale_price=Decimal("20.00"), cost_price=Decimal("7.2500"), created_by=user.id)
        db.add_all([membership, product]); db.flush()
        warehouse = InventoryWarehouse(organization_id=org.id, branch_id=branch.id, code=f"BATCH-{suffix}", name="Batch warehouse")
        db.add(warehouse); db.flush()
        batch = InventoryBatch(organization_id=org.id, warehouse_id=warehouse.id, product_id=product.id,
                                lot_number=f"LOT-{suffix}", quantity_on_hand=Decimal("10.000"),
                                unit_cost=Decimal("7.2500"), status="available")
        db.add(batch)
        db.add(InventoryStockMovement(organization_id=org.id, product_id=product.id, branch_id=branch.id,
            warehouse_id=warehouse.id, quantity_delta=Decimal("10.000"), movement_type="batch_receipt",
            reference=f"batch:{suffix}", idempotency_key=f"batch-open-{suffix}", created_by=user.id))
        db.commit()
        state.update(user=user, membership=membership, org_id=org.id, product_id=product.id,
                     warehouse_id=warehouse.id, batch_id=batch.id, branch_id=branch.id)

        def override_db():
            session = SessionLocal()
            try: yield session
            finally: session.close()
        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[current_user] = lambda: state["user"]
        app.dependency_overrides[active_membership] = lambda: state["membership"]

        payloads = [{"warehouse_id": state["warehouse_id"], "product_id": state["product_id"],
                     "quantity": "6.000", "method": "FIFO", "idempotency_key": f"batch-race-{i}-{suffix}"}
                    for i in (1, 2)]
        def issue(payload):
            with TestClient(app) as client:
                return client.post("/api/v1/inventory/batches/issue", json=payload,
                    headers={"X-Organization-ID": str(state["org_id"]), "X-Branch-ID": state["branch_id"]})
        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(issue, payloads))
        assert sorted(response.status_code for response in responses) == [200, 409], [
            (response.status_code, response.text) for response in responses
        ]

        with SessionLocal() as verify:
            current_batch = verify.query(InventoryBatch).filter_by(
                id=state["batch_id"], organization_id=state["org_id"]).one()
            movements = verify.query(InventoryStockMovement).filter_by(
                organization_id=state["org_id"], product_id=state["product_id"],
                warehouse_id=state["warehouse_id"]).all()
            movement_quantity = sum((Decimal(row.quantity_delta) for row in movements), Decimal("0"))
            inventory_value = (Decimal(current_batch.quantity_on_hand) * Decimal(current_batch.unit_cost)).quantize(Decimal("0.01"))
            assert Decimal(current_batch.quantity_on_hand) == Decimal("4.000")
            assert movement_quantity == Decimal("4.000")
            assert inventory_value == Decimal("29.00")
            assert Decimal(current_batch.quantity_on_hand) >= 0
    finally:
        app.dependency_overrides.clear()
        try:
            db.rollback()
            if state.get("org_id"):
                db.query(InventoryBatch).filter_by(organization_id=state["org_id"]).delete(synchronize_session=False)
                db.query(InventoryReservation).filter_by(organization_id=state["org_id"]).delete(synchronize_session=False)
                db.query(InventoryStockMovement).filter_by(organization_id=state["org_id"]).delete(synchronize_session=False)
                db.query(InventoryWarehouse).filter_by(organization_id=state["org_id"]).delete(synchronize_session=False)
                db.query(InventoryProduct).filter_by(organization_id=state["org_id"]).delete(synchronize_session=False)
                db.query(Membership).filter_by(organization_id=state["org_id"]).delete(synchronize_session=False)
                db.query(Branch).filter_by(organization_id=state["org_id"]).delete(synchronize_session=False)
                db.query(AuditEvent).filter_by(organization_id=state["org_id"]).delete(synchronize_session=False)
                db.query(Organization).filter_by(id=state["org_id"]).delete(synchronize_session=False)
                db.query(User).filter_by(email=f"inventory-batch-race-{suffix}@example.test").delete(synchronize_session=False)
                db.commit()
        except Exception:
            db.rollback()
            raise
        db.close()
        engine.dispose()
