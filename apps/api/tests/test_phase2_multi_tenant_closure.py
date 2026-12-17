"""Task 3 regression suite: multi-tenant API, DB RLS, file/export, worker, callback, superadmin, and deployment model isolation."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import os
import secrets
import uuid

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from pydantic import ValidationError
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings, settings
from app.core.database import Base, get_db
from app.core.identity_models import UserSession
from app.core.inventory_models import InventoryBatch, InventoryWarehouse
from app.core.models import (
    AuditEvent,
    Branch,
    InventoryProduct,
    Membership,
    MpesaPaymentIntent,
    Organization,
    POSPayment,
    POSSale,
    POSShift,
    Record,
    User,
)
from app.core.platform_commerce_models import (
    ManagedFile,
    OrganizationSubscription,
    SubscriptionPlan,
)
from app.core.security import (
    create_access_token,
    hash_password,
    set_verified_branch_scope,
    set_verified_organization_context,
    set_verified_user_context,
)
from app.main import app


def _pg_url() -> str:
    return (
        os.getenv("ONECORE_POSTGRES_ACCEPTANCE_URL")
        or os.getenv("SUPABASE_DB_URL")
        or ""
    ).strip()


def _sqlite_session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    conn = engine.connect()
    Base.metadata.create_all(conn)
    SessionLocal = sessionmaker(bind=conn, autoflush=False, autocommit=False)

    def _override_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    return engine, conn, SessionLocal


def test_cross_org_api_branch_and_document_export_isolation():
    engine, conn, SessionLocal = _sqlite_session()
    try:
        with SessionLocal() as db:
            user_a = User(
                email="tenant-a@example.com",
                full_name="Tenant A Admin",
                password_hash=hash_password("TenantA!Pass#2026"),
                is_active=True,
            )
            user_b = User(
                email="tenant-b@example.com",
                full_name="Tenant B User",
                password_hash=hash_password("TenantB!Pass#2026"),
                is_active=True,
            )
            user_branch_a1 = User(
                email="branch-a1@example.com",
                full_name="Branch A1 Staff",
                password_hash=hash_password("BranchA1!Pass#2026"),
                is_active=True,
            )
            db.add_all([user_a, user_b, user_branch_a1])
            db.flush()

            org_a = Organization(name="Tenant A", slug="tenant-a", owner_user_id=user_a.id, is_active=True)
            org_b = Organization(name="Tenant B", slug="tenant-b", owner_user_id=user_b.id, is_active=True)
            db.add_all([org_a, org_b])
            db.flush()

            db.add_all([
                Branch(id="a1", organization_id=org_a.id, name="Branch A1", code="A1", is_active=True),
                Branch(id="a2", organization_id=org_a.id, name="Branch A2", code="A2", is_active=True),
                Branch(id="b1", organization_id=org_b.id, name="Branch B1", code="B1", is_active=True),
                Membership(user_id=user_a.id, organization_id=org_a.id, role="org_admin", branch_scope="*", is_active=True),
                Membership(user_id=user_branch_a1.id, organization_id=org_a.id, role="staff", branch_scope="a1", is_active=True),
                Membership(user_id=user_b.id, organization_id=org_b.id, role="org_admin", branch_scope="*", is_active=True),
            ])
            plan = SubscriptionPlan(
                code="all-suite",
                name="All Suite",
                amount=Decimal("1000.00"),
                currency="KES",
                interval="monthly",
                entitlements={"modules": "*"},
                is_active=True,
            )
            db.add(plan)
            db.flush()
            now = datetime.now(timezone.utc)
            db.add_all([
                OrganizationSubscription(
                    organization_id=org_a.id,
                    plan_id=plan.id,
                    status="active",
                    amount=Decimal("1000.00"),
                    billing_interval="monthly",
                    created_by=user_a.id,
                    starts_at=now - timedelta(days=1),
                    ends_at=now + timedelta(days=30),
                ),
                OrganizationSubscription(
                    organization_id=org_b.id,
                    plan_id=plan.id,
                    status="active",
                    amount=Decimal("1000.00"),
                    billing_interval="monthly",
                    created_by=user_b.id,
                    starts_at=now - timedelta(days=1),
                    ends_at=now + timedelta(days=30),
                ),
                Record(
                    organization_id=org_a.id,
                    branch_id="a2",
                    module_key="documents",
                    record_type="document",
                    created_by=user_a.id,
                    data={
                        "title": "Confidential A2 Policy",
                        "category": "policy",
                        "document_key": "DOC-A2-1",
                        "status": "published",
                        "version": 1,
                        "content": "Restricted Branch A2 text",
                    },
                ),
                ManagedFile(
                    organization_id=org_a.id,
                    parent_id=None,
                    uploaded_by=user_a.id,
                    name="secret-a2.pdf",
                    is_folder=False,
                    object_key="org/a/secret-a2.pdf",
                    content_type="application/pdf",
                    size_bytes=1024,
                    sha256="a" * 64,
                    scan_status="clean",
                ),
            ])
            db.commit()
            doc_a2_id = db.query(Record).filter_by(organization_id=org_a.id, record_type="document").one().id
            file_a2_id = db.query(ManagedFile).filter_by(organization_id=org_a.id).one().id
            org_a_id, org_b_id = org_a.id, org_b.id
            tok_b = create_access_token(user_b.id, 0)
            tok_a1 = create_access_token(user_branch_a1.id, 0)

        with TestClient(app, base_url="http://localhost:8000") as client:
            # 1) Tenant B user spoofing X-Organization-ID of Tenant A -> 403 across documents & commerce files
            assert client.get(
                f"/api/v1/workspace/documents/{doc_a2_id}/download",
                headers={"Authorization": f"Bearer {tok_b}", "X-Organization-ID": str(org_a_id)},
            ).status_code == 403
            assert client.get(
                f"/api/v1/files/{file_a2_id}/download",
                headers={"Authorization": f"Bearer {tok_b}", "X-Organization-ID": str(org_a_id)},
            ).status_code == 403

            # 2) Tenant B user with OWN X-Organization-ID attempting cross-tenant ID enumeration -> 404
            assert client.get(
                f"/api/v1/workspace/documents/{doc_a2_id}/preview",
                headers={"Authorization": f"Bearer {tok_b}", "X-Organization-ID": str(org_b_id)},
            ).status_code == 404
            assert client.post(
                "/api/v1/workspace/documents/bulk-export",
                json={"document_ids": [doc_a2_id]},
                headers={"Authorization": f"Bearer {tok_b}", "X-Organization-ID": str(org_b_id)},
            ).status_code == 404
            assert client.get(
                f"/api/v1/files/{file_a2_id}/download",
                headers={"Authorization": f"Bearer {tok_b}", "X-Organization-ID": str(org_b_id)},
            ).status_code == 404

            # 3) Within Tenant A, branch a1 staff cannot read/export Branch A2 document or select X-Branch-ID: a2
            assert client.get(
                "/api/v1/workspace/documents/search",
                headers={
                    "Authorization": f"Bearer {tok_a1}",
                    "X-Organization-ID": str(org_a_id),
                    "X-Branch-ID": "a2",
                },
            ).status_code == 403
            assert client.post(
                "/api/v1/workspace/documents/bulk-export",
                json={"document_ids": [doc_a2_id]},
                headers={"Authorization": f"Bearer {tok_a1}", "X-Organization-ID": str(org_a_id)},
            ).status_code == 404
    finally:
        app.dependency_overrides.clear()
        conn.close()
        engine.dispose()


def test_postgres_live_rls_enforces_tenant_and_branch_boundaries_under_onecore_api():
    db_url = _pg_url()
    if not db_url:
        pytest.skip("PostgreSQL acceptance URL not configured")

    pg_engine = create_engine(db_url)
    suffix = uuid.uuid4().hex[:10]
    email_a = f"rls-a-{suffix}@example.com"
    email_b = f"rls-b-{suffix}@example.com"
    branch_a1 = f"b-a1-{suffix}"
    branch_a2 = f"b-a2-{suffix}"
    branch_b1 = f"b-b1-{suffix}"
    created_ids = {}
    try:
        PgSession = sessionmaker(bind=pg_engine, autoflush=False, autocommit=False)
        with PgSession() as db:
            ua = User(email=email_a, full_name="RLS A", password_hash=hash_password("RlsTest!Pass#2026"), is_active=True)
            ub = User(email=email_b, full_name="RLS B", password_hash=hash_password("RlsTest!Pass#2026"), is_active=True)
            db.add_all([ua, ub])
            db.flush()
            oa = Organization(name=f"Org A {suffix}", slug=f"org-a-{suffix}", owner_user_id=ua.id, is_active=True)
            ob = Organization(name=f"Org B {suffix}", slug=f"org-b-{suffix}", owner_user_id=ub.id, is_active=True)
            db.add_all([oa, ob])
            db.flush()
            db.add_all([
                Branch(id=branch_a1, organization_id=oa.id, name="A1", code="A1", is_active=True),
                Branch(id=branch_a2, organization_id=oa.id, name="A2", code="A2", is_active=True),
                Branch(id=branch_b1, organization_id=ob.id, name="B1", code="B1", is_active=True),
                Membership(user_id=ua.id, organization_id=oa.id, role="org_admin", branch_scope="*", is_active=True),
                Membership(user_id=ub.id, organization_id=ob.id, role="org_admin", branch_scope="*", is_active=True),
            ])
            ra1 = Record(organization_id=oa.id, branch_id=branch_a1, module_key="crm", record_type="note", created_by=ua.id, data={"k": "a1"})
            ra2 = Record(organization_id=oa.id, branch_id=branch_a2, module_key="crm", record_type="note", created_by=ua.id, data={"k": "a2"})
            rb1 = Record(organization_id=ob.id, branch_id=branch_b1, module_key="crm", record_type="note", created_by=ub.id, data={"k": "b1"})
            db.add_all([ra1, ra2, rb1])
            db.commit()
            created_ids = {"ua": ua.id, "ub": ub.id, "oa": oa.id, "ob": ob.id}

        # Verify onecore_api is NOSUPERUSER NOBYPASSRLS and enforces cross-tenant + cross-branch RLS.
        with PgSession() as rls_db:
            rls_db.execute(text("SET LOCAL ROLE onecore_api"))
            role_row = rls_db.execute(text(
                "SELECT current_user, rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user"
            )).mappings().one()
            assert role_row["current_user"] == "onecore_api"
            assert role_row["rolsuper"] is False
            assert role_row["rolbypassrls"] is False

            set_verified_user_context(rls_db, created_ids["ua"])
            set_verified_organization_context(rls_db, created_ids["oa"])
            set_verified_branch_scope(rls_db, branch_a1)

            visible_records = rls_db.query(Record).all()
            assert len(visible_records) == 1
            assert visible_records[0].organization_id == created_ids["oa"]
            assert visible_records[0].branch_id == branch_a1

            # Cross-tenant write attempt must fail with RLS privilege error.
            with pytest.raises(DBAPIError):
                with rls_db.begin_nested():
                    rls_db.execute(text(
                        "INSERT INTO records (organization_id, branch_id, module_key, record_type, data, created_by) "
                        "VALUES (:org_b, :branch_b, 'crm', 'note', '{}'::jsonb, :uid)"
                    ), {"org_b": created_ids["ob"], "branch_b": branch_b1, "uid": created_ids["ua"]})

            # Cross-branch write attempt inside the SAME tenant must also fail restrictive branch RLS.
            with pytest.raises(DBAPIError):
                with rls_db.begin_nested():
                    rls_db.execute(text(
                        "INSERT INTO records (organization_id, branch_id, module_key, record_type, data, created_by) "
                        "VALUES (:org_a, :branch_a2, 'crm', 'note', '{}'::jsonb, :uid)"
                    ), {"org_a": created_ids["oa"], "branch_a2": branch_a2, "uid": created_ids["ua"]})

            # Switching context to Org B reveals only Org B rows.
            set_verified_user_context(rls_db, created_ids["ub"])
            set_verified_organization_context(rls_db, created_ids["ob"])
            set_verified_branch_scope(rls_db, "*")
            org_b_records = rls_db.query(Record).all()
            assert len(org_b_records) == 1
            assert org_b_records[0].organization_id == created_ids["ob"]
            assert rls_db.query(Membership).count() == 1
    finally:
        if created_ids:
            with pg_engine.begin() as conn:
                conn.execute(text("DELETE FROM records WHERE organization_id IN (:oa, :ob)"), {"oa": created_ids["oa"], "ob": created_ids["ob"]})
                conn.execute(text("DELETE FROM memberships WHERE organization_id IN (:oa, :ob)"), {"oa": created_ids["oa"], "ob": created_ids["ob"]})
                conn.execute(text("DELETE FROM branches WHERE organization_id IN (:oa, :ob)"), {"oa": created_ids["oa"], "ob": created_ids["ob"]})
                conn.execute(text("DELETE FROM organizations WHERE id IN (:oa, :ob)"), {"oa": created_ids["oa"], "ob": created_ids["ob"]})
                conn.execute(text("DELETE FROM users WHERE id IN (:ua, :ub)"), {"ua": created_ids["ua"], "ub": created_ids["ub"]})
        pg_engine.dispose()


def test_background_job_and_payment_callback_tenant_boundaries(monkeypatch):
    engine, conn, SessionLocal = _sqlite_session()
    monkeypatch.setattr(settings, "inventory_expiry_job_token", "job-secret-token-2026")
    try:
        raw_token_a = secrets.token_urlsafe(32)
        digest_a = hashlib.sha256(raw_token_a.encode()).hexdigest()
        with SessionLocal() as db:
            ua = User(email="job-a@example.com", full_name="Job A", password_hash=hash_password("JobA!Pass#2026"), is_active=True)
            ub = User(email="job-b@example.com", full_name="Job B", password_hash=hash_password("JobB!Pass#2026"), is_active=True)
            db.add_all([ua, ub])
            db.flush()
            oa = Organization(name="Job Org A", slug="job-org-a", owner_user_id=ua.id, is_active=True)
            ob = Organization(name="Job Org B", slug="job-org-b", owner_user_id=ub.id, is_active=True)
            db.add_all([oa, ob])
            db.flush()
            db.add_all([
                Branch(id="ja1", organization_id=oa.id, name="JA1", code="JA1", is_active=True),
                Branch(id="jb1", organization_id=ob.id, name="JB1", code="JB1", is_active=True),
                Membership(user_id=ua.id, organization_id=oa.id, role="org_admin", branch_scope="*", is_active=True),
            ])
            plan = SubscriptionPlan(
                code="inv-plan", name="Inv", amount=Decimal("100.00"),
                currency="KES", interval="monthly", entitlements={"modules": "*"}, is_active=True,
            )
            db.add(plan)
            db.flush()
            now = datetime.now(timezone.utc)
            db.add(OrganizationSubscription(
                organization_id=oa.id, plan_id=plan.id, status="active",
                amount=Decimal("100.00"), billing_interval="monthly", created_by=ua.id,
                starts_at=now - timedelta(days=1), ends_at=now + timedelta(days=30),
            ))
            wh_a = InventoryWarehouse(organization_id=oa.id, branch_id="ja1", name="WH A", code="WHA", is_active=True)
            wh_b = InventoryWarehouse(organization_id=ob.id, branch_id="jb1", name="WH B", code="WHB", is_active=True)
            prod_a = InventoryProduct(organization_id=oa.id, sku="SKU-A", name="Prod A", unit="pcs", is_active=True, created_by=ua.id)
            prod_b = InventoryProduct(organization_id=ob.id, sku="SKU-B", name="Prod B", unit="pcs", is_active=True, created_by=ub.id)
            db.add_all([wh_a, wh_b, prod_a, prod_b])
            db.flush()
            yesterday = now - timedelta(days=2)
            shift = POSShift(organization_id=oa.id, branch_id="ja1", cashier_user_id=ua.id)
            db.add(shift)
            db.flush()
            sale = POSSale(
                organization_id=oa.id, branch_id="ja1", shift_id=shift.id, cashier_user_id=ua.id,
                client_transaction_id="job-sale-1", request_hash="a" * 64, total_amount=Decimal("100.00"),
            )
            db.add(sale)
            db.flush()
            payment = POSPayment(organization_id=oa.id, sale_id=sale.id, method="mpesa", amount=Decimal("100.00"))
            db.add(payment)
            db.flush()
            db.add_all([
                InventoryBatch(
                    organization_id=oa.id, product_id=prod_a.id, warehouse_id=wh_a.id,
                    lot_number="LOT-A", quantity_on_hand=Decimal("5"),
                    unit_cost=Decimal("10.00"), expiry_date=yesterday, status="available",
                ),
                InventoryBatch(
                    organization_id=ob.id, product_id=prod_b.id, warehouse_id=wh_b.id,
                    lot_number="LOT-B", quantity_on_hand=Decimal("5"),
                    unit_cost=Decimal("10.00"), expiry_date=yesterday, status="available",
                ),
                MpesaPaymentIntent(
                    organization_id=oa.id, branch_id="ja1", payment_id=payment.id, requested_by=ua.id,
                    phone_number="254712345678", amount=Decimal("100.00"),
                    callback_token_hash=digest_a, checkout_request_id="ws_CO_TENANT_A", status="pending",
                ),
            ])
            db.commit()
            oa_id, ob_id, tok_ua = oa.id, ob.id, create_access_token(ua.id, 0)

        with TestClient(app, base_url="http://localhost:8000") as client:
            # Invalid job token denied 401
            assert client.post(
                "/api/v1/inventory/jobs/expire",
                headers={"Authorization": f"Bearer {tok_ua}", "X-Organization-ID": str(oa_id), "X-OneCore-Job-Token": "wrong"},
            ).status_code == 401
            # Valid job runs ONLY on Org A; Org B's expired batch remains untouched
            ok = client.post(
                "/api/v1/inventory/jobs/expire",
                headers={"Authorization": f"Bearer {tok_ua}", "X-Organization-ID": str(oa_id), "X-OneCore-Job-Token": "job-secret-token-2026"},
            )
            assert ok.status_code == 200, ok.text
            assert ok.json()["batches_expired"] == 1

            # Wrong callback token or mismatched CheckoutRequestID cannot mutate Tenant A's payment intent
            import app.api.mpesa as mpesa_module
            monkeypatch.setattr(mpesa_module, "SessionLocal", SessionLocal)
            assert client.post(
                "/api/v1/integrations/mpesa/callbacks/stk/wrong-token",
                json={"Body": {"stkCallback": {"CheckoutRequestID": "ws_CO_TENANT_A", "ResultCode": 0}}},
            ).status_code == 404
            assert client.post(
                f"/api/v1/integrations/mpesa/callbacks/stk/{raw_token_a}",
                json={"Body": {"stkCallback": {"CheckoutRequestID": "ws_CO_OTHER_TENANT", "ResultCode": 0}}},
            ).status_code == 404

        with SessionLocal() as db:
            assert db.query(InventoryBatch).filter_by(organization_id=oa_id).one().status == "expired"
            assert db.query(InventoryBatch).filter_by(organization_id=ob_id).one().status == "available"
            assert db.query(MpesaPaymentIntent).filter_by(organization_id=oa_id).one().status == "pending"
    finally:
        app.dependency_overrides.clear()
        conn.close()
        engine.dispose()


def test_superadmin_role_and_mfa_authorization_boundaries():
    engine, conn, SessionLocal = _sqlite_session()
    try:
        with SessionLocal() as db:
            customer = User(email="cust@example.com", full_name="Customer", password_hash=hash_password("Cust!Pass#2026"), is_active=True, platform_role="customer")
            admin = User(email="padmin@example.com", full_name="Platform Admin", password_hash=hash_password("Admin!Pass#2026"), is_active=True, platform_role="platform_admin")
            root = User(email="root@example.com", full_name="Root Admin", password_hash=hash_password("Root!Pass#2026"), is_active=True, platform_role="root_superadmin")
            db.add_all([customer, admin, root])
            db.commit()
            cust_tok = create_access_token(customer.id, 0, mfa_verified=True)
            unverified_admin_tok = create_access_token(admin.id, 0, mfa_verified=False)
            verified_admin_tok = create_access_token(admin.id, 0, mfa_verified=True)
            verified_root_tok = create_access_token(root.id, 0, mfa_verified=True)
            customer_id = customer.id

        with TestClient(app, base_url="http://localhost:8000") as client:
            assert client.get("/api/v1/admin/platform/roles", headers={"Authorization": f"Bearer {cust_tok}"}).status_code == 403
            assert client.get("/api/v1/admin/platform/roles", headers={"Authorization": f"Bearer {unverified_admin_tok}"}).status_code == 403
            assert client.get("/api/v1/admin/platform/roles", headers={"Authorization": f"Bearer {verified_admin_tok}"}).status_code == 200
            # Platform admin cannot invoke root_superadmin-only permission override endpoint
            assert client.put(
                f"/api/v1/admin/platform/users/{customer_id}/permissions",
                json={"permission": "security.manage", "effect": "grant", "reason": "Unauthorized escalation"},
                headers={"Authorization": f"Bearer {verified_admin_tok}"},
            ).status_code == 403
            # Root superadmin with verified MFA succeeds
            assert client.get(
                f"/api/v1/admin/platform/users/{customer_id}/permissions",
                headers={"Authorization": f"Bearer {verified_root_tok}"},
            ).status_code == 200
    finally:
        app.dependency_overrides.clear()
        conn.close()
        engine.dispose()


def test_shared_hosted_and_dedicated_deployment_security_assumptions(monkeypatch):
    fernet_key = Fernet.generate_key().decode()
    common = {
        "APP_ENV": "production",
        "DEBUG": "false",
        "SECRET_KEY": "a" * 48,
        "MFA_ENCRYPTION_KEY": fernet_key,
        "CORS_ORIGINS": "https://onecore.co.ke,https://app.onecore.co.ke",
        "TRUSTED_HOSTS": "api.onecore.co.ke",
        "FORCE_HTTPS": "true",
        "PORTAL_REDIRECT_ORIGINS": "https://portal.onecore.co.ke",
    }

    # 1) Shared-hosted (Supabase pooler) requires project-qualified username (postgres.<ref>)
    monkeypatch.delenv("RENDER", raising=False)
    for k, v in common.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://postgres:pw@aws-0-eu.pooler.supabase.com:6543/postgres")
    monkeypatch.setenv("ALEMBIC_DATABASE_URL", "postgresql+psycopg://postgres:pw@aws-0-eu.pooler.supabase.com:6543/postgres")
    with pytest.raises(ValidationError):
        Settings()

    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://postgres.projref123:pw@aws-0-eu.pooler.supabase.com:6543/postgres")
    monkeypatch.setenv("ALEMBIC_DATABASE_URL", "postgresql+psycopg://postgres.projref123:pw@aws-0-eu.pooler.supabase.com:6543/postgres")
    shared_cfg = Settings()
    assert shared_cfg.is_production_like is True

    # 2) Dedicated deployment (Render PostgreSQL .render.com/.internal) accepted ONLY when RENDER=true
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://onecore:pw@dpg-isolated.oregon-postgres.render.com:5432/onecore_prod")
    monkeypatch.setenv("ALEMBIC_DATABASE_URL", "postgresql+psycopg://onecore:pw@dpg-isolated.oregon-postgres.render.com:5432/onecore_prod")
    with pytest.raises(ValidationError):
        Settings()

    monkeypatch.setenv("RENDER", "true")
    dedicated_cfg = Settings()
    assert dedicated_cfg.is_production_like is True

    # Mismatched ORM vs Alembic database is rejected under both models
    monkeypatch.setenv("ALEMBIC_DATABASE_URL", "postgresql+psycopg://onecore:pw@dpg-isolated.oregon-postgres.render.com:5432/other_db")
    with pytest.raises(ValidationError):
        Settings()
