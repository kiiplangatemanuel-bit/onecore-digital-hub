import asyncio
import hashlib
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.database import Base
from app.core.models import AuditEvent, Membership, Organization, User, SupportTicket, SupportMessage
from app.core.platform_commerce_models import (
    ManagedFile, ManagedFileShare, ManagedFileVersion, OrganizationSubscription, SubscriptionPayment, SubscriptionPlan,
)
from app.core.platform_catalog_models import PlatformProduct, PlatformModule, TenantEntitlement
from app.core.tenancy import _has_active_module_entitlement


def _db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return engine


def test_platform_commerce_models_and_routes_are_registered():
    from app.main import app
    assert SubscriptionPlan.__tablename__ == "subscription_plans"
    assert OrganizationSubscription.__tablename__ == "organization_subscriptions"
    assert SubscriptionPayment.__tablename__ == "subscription_payments"
    assert ManagedFile.__tablename__ == "managed_files"
    assert ManagedFileShare.__tablename__ == "managed_file_shares"
    assert ManagedFileVersion.__tablename__ == "managed_file_versions"
    paths = set(app.openapi()["paths"])
    for path in (
        "/api/v1/subscription-plans", "/api/v1/subscriptions", "/api/v1/subscriptions/current",
        "/api/v1/subscriptions/{subscription_id}/payments", "/api/v1/files",
        "/api/v1/files/upload", "/api/v1/files/folders", "/api/v1/files/{file_id}/download",
        "/api/v1/files/{file_id}/shares", "/api/v1/files/shared/{token}/download",
        "/api/v1/files/{file_id}/versions", "/api/v1/files/{file_id}/versions/{version_id}/download",
        "/api/v1/admin/platform/subscription-payments/{payment_id}/review",
        "/api/v1/admin/platform/integrations/overview",
        "/api/v1/pos/sales", "/api/v1/procurement/supplier-statements",
    ):
        assert path in paths




def test_superadmin_overview_counts_open_unanswered_and_unassigned_support_tickets():
    from app.api.platform_admin import platform_overview

    engine = _db()
    with Session(engine) as db:
        root = User(email="root@example.test", full_name="Root", password_hash="test",
                    platform_role="root_superadmin")
        db.add(root)
        db.flush()
        unanswered = SupportTicket(
            ticket_number="OCS-UNANSWERED", subject="Cannot sign in", contact_name="Customer",
            contact_email="customer@example.test", status="open", priority="high",
        )
        answered = SupportTicket(
            ticket_number="OCS-ANSWERED", subject="Billing question", contact_name="Customer Two",
            contact_email="customer2@example.test", status="in_progress", priority="normal",
            assigned_to_user_id=root.id,
        )
        closed = SupportTicket(
            ticket_number="OCS-CLOSED", subject="Resolved", contact_name="Customer Three",
            contact_email="customer3@example.test", status="closed", priority="low",
        )
        db.add_all([unanswered, answered, closed])
        db.flush()
        db.add_all([
            SupportMessage(ticket_id=unanswered.id, author_name="Customer", body="Please help", is_staff=False),
            SupportMessage(ticket_id=answered.id, author_user_id=root.id, author_name="Support", body="Resolved", is_staff=True),
        ])
        db.commit()
        overview = platform_overview(root, db)
        assert overview["open_support_tickets"] == 2
        assert overview["unanswered_support_tickets"] == 1
        assert overview["unassigned_support_tickets"] == 1
    engine.dispose()


def test_platform_integration_overview_never_returns_secret_values(monkeypatch):
    from app.api.platform_admin import platform_integrations_overview
    from app.core.config import settings

    monkeypatch.setattr(settings, "integration_mpesa_enabled", True)
    monkeypatch.setattr(settings, "mpesa_consumer_key", "test-consumer-key")
    monkeypatch.setattr(settings, "mpesa_consumer_secret", "do-not-return-this-secret")
    monkeypatch.setattr(settings, "mpesa_shortcode", "123456")
    monkeypatch.setattr(settings, "mpesa_passkey", "test-passkey")
    monkeypatch.setattr(settings, "mpesa_callback_url", "https://example.test/callback")

    result = platform_integrations_overview(None)
    mpesa = next(item for item in result["providers"] if item["provider"] == "mpesa")
    assert mpesa["enabled"] is True
    assert mpesa["configured"] is True
    assert mpesa["connection_verified"] is False
    serialized = str(result)
    assert "do-not-return-this-secret" not in serialized
    assert "test-consumer-key" not in serialized
    assert "test-passkey" not in serialized


def test_subscription_payment_is_idempotent_and_activates_only_after_admin_verification():
    from app.api.platform_commerce import (
        SubscriptionStartIn, SubscriptionPaymentIn, PaymentReviewIn,
        start_subscription, submit_subscription_payment, review_subscription_payment,
    )
    engine = _db()
    with Session(engine) as db:
        admin = User(email="admin@example.com", full_name="Tenant Admin", password_hash="unused")
        platform_admin = User(email="root@example.com", full_name="Platform Admin",
                              password_hash="unused", platform_role="root_superadmin")
        org = Organization(name="Tenant A", slug="tenant-a", currency="KES")
        db.add_all([admin, platform_admin, org]); db.flush()
        membership = Membership(user_id=admin.id, organization_id=org.id, role="org_admin", is_active=True)
        db.add(membership)
        product = PlatformProduct(product_key="onecore-school", name="School", status="active")
        db.add(product); db.flush()
        module = PlatformModule(product_id=product.id, module_key="school", name="School Management", status="active")
        plan = SubscriptionPlan(code="starter", name="Starter", amount=Decimal("2500.00"),
                                currency="KES", interval="monthly", entitlements={"seats": 5, "modules": ["school"]}, is_active=True)
        db.add_all([module, plan]); db.commit()
        subscription = start_subscription(SubscriptionStartIn(plan_id=plan.id), membership, admin, db)
        assert subscription["status"] == "pending_payment"
        payload = SubscriptionPaymentIn(method="mpesa", external_reference="QAB123XYZ",
                                        idempotency_key="subscription-pay-0001")
        created = submit_subscription_payment(subscription["id"], payload, membership, admin, db)
        assert created["status"] == "pending_verification"
        replay = submit_subscription_payment(subscription["id"], payload, membership, admin, db)
        assert replay["idempotent_replay"] is True
        with pytest.raises(HTTPException) as concurrent_pending:
            submit_subscription_payment(
                subscription["id"],
                SubscriptionPaymentIn(
                    method="bank_transfer", external_reference="BANK-SECOND-REF",
                    idempotency_key="subscription-pay-0002",
                ),
                membership, admin, db,
            )
        assert concurrent_pending.value.status_code == 409
        row = db.query(OrganizationSubscription).filter_by(id=subscription["id"]).one()
        assert row.status == "pending_payment"
        assert row.commercial_snapshot["package_code"] == "starter"
        assert row.commercial_snapshot["quoted_total"] == "2500.00"
        assert row.commercial_snapshot["capability_keys"] == ["school"]
        # A later catalogue/plan edit must not rewrite this paid-contract quote.
        plan.amount = Decimal("3900.00")
        db.flush()
        from app.api.platform_commerce import _subscription_out
        frozen = _subscription_out(row, plan)["commercial_snapshot"]
        assert frozen["quoted_total"] == "2500.00"
        assert row.amount == Decimal("2500.00")
        plan.amount = Decimal("2500.00")
        assert _has_active_module_entitlement(db, org.id, "school") is False
        assert row.amount == Decimal("2500.00")
        assert row.currency == "KES"
        reviewed = review_subscription_payment(created["id"], PaymentReviewIn(decision="verified", note="Matched"),
                                                platform_admin, db)
        assert reviewed["payment_status"] == "verified"
        assert reviewed["subscription_status"] == "active"
        assert row.starts_at is not None and row.ends_at is not None
        assert _has_active_module_entitlement(db, org.id, "school") is True
        first_end = row.ends_at
        renewal_payload = SubscriptionPaymentIn(method="mpesa", external_reference="QAB123XYZ2",
                                                idempotency_key="subscription-pay-0002")
        renewal = submit_subscription_payment(subscription["id"], renewal_payload, membership, admin, db)
        renewed = review_subscription_payment(renewal["id"], PaymentReviewIn(decision="verified", note="Renewal checked"),
                                              platform_admin, db)
        assert renewed["subscription_status"] == "active"
        assert row.ends_at > first_end
        assert _has_active_module_entitlement(db, org.id, "school") is True
        row.ends_at = datetime(2020, 1, 1, tzinfo=timezone.utc)
        db.commit()
        assert _has_active_module_entitlement(db, org.id, "school") is False
        from app.api.platform_commerce import _subscription_out
        assert _subscription_out(row, plan)["status"] == "expired"

        # An expired term can be renewed, but access starts only after the
        # independent reviewer confirms the new settlement.
        expired_renewal = submit_subscription_payment(
            subscription["id"],
            SubscriptionPaymentIn(
                method="mpesa", external_reference="QAB123XYZ3",
                idempotency_key="subscription-pay-0003",
            ),
            membership, admin, db,
        )
        assert expired_renewal["status"] == "pending_verification"
        assert _has_active_module_entitlement(db, org.id, "school") is False
        expired_review = review_subscription_payment(
            expired_renewal["id"],
            PaymentReviewIn(decision="verified", note="Expired renewal settled"),
            platform_admin, db,
        )
        assert expired_review["subscription_status"] == "active"
        renewed_start = row.starts_at
        renewed_end = row.ends_at
        if renewed_start.tzinfo is None:
            renewed_start = renewed_start.replace(tzinfo=timezone.utc)
        if renewed_end.tzinfo is None:
            renewed_end = renewed_end.replace(tzinfo=timezone.utc)
        assert renewed_start > datetime(2020, 1, 1, tzinfo=timezone.utc)
        assert renewed_end > datetime.now(timezone.utc)
        assert _has_active_module_entitlement(db, org.id, "school") is True

        # A rejected renewal must not revoke an already-paid active term.
        rejected_renewal = submit_subscription_payment(
            subscription["id"],
            SubscriptionPaymentIn(
                method="bank_transfer", external_reference="BANK-RENEWAL-REJECT",
                idempotency_key="subscription-pay-0004",
            ),
            membership, admin, db,
        )
        rejected = review_subscription_payment(
            rejected_renewal["id"],
            PaymentReviewIn(decision="rejected", note="Bank credit not found"),
            platform_admin, db,
        )
        assert rejected["subscription_status"] == "active"
        assert row.status == "active"
        assert _has_active_module_entitlement(db, org.id, "school") is True
        assert db.query(AuditEvent).filter(AuditEvent.action.like("subscription.%")).count() >= 2
    engine.dispose()


def test_subscription_requires_org_admin_and_rejects_cross_org_payment():
    from app.api.platform_commerce import SubscriptionStartIn, start_subscription
    engine = _db()
    with Session(engine) as db:
        user = User(email="staff@example.com", password_hash="unused")
        org = Organization(name="Tenant A", slug="tenant-a")
        db.add_all([user, org]); db.flush()
        membership = Membership(user_id=user.id, organization_id=org.id, role="staff", is_active=True)
        plan = SubscriptionPlan(code="pro", name="Pro", amount=Decimal("5000"), currency="KES")
        db.add_all([membership, plan]); db.commit()
        with pytest.raises(HTTPException) as denied:
            start_subscription(SubscriptionStartIn(plan_id=plan.id), membership, user, db)
        assert denied.value.status_code == 403
    engine.dispose()


def test_platform_admin_routes_are_protected_and_member_admin_routes_exist():
    from app.main import app
    paths = set(app.openapi()["paths"])
    for path in (
        "/api/v1/admin/platform/overview", "/api/v1/admin/platform/organizations",
        "/api/v1/admin/platform/organizations/{organization_id}/status",
        "/api/v1/admin/platform/users", "/api/v1/admin/platform/users/{user_id}/status",
        "/api/v1/admin/platform/subscriptions", "/api/v1/admin/platform/subscription-plans",
        "/api/v1/admin/platform/audit", "/api/v1/members", "/api/v1/members/{membership_id}",
    ):
        assert path in paths


def test_file_storage_fails_closed_without_private_object_storage_or_malware_scanner(monkeypatch):
    from app.api.platform_commerce import _s3, _scan
    from app.core.config import settings
    monkeypatch.setattr(settings, "integration_object_storage_enabled", False)
    with pytest.raises(HTTPException) as storage:
        _s3()
    assert storage.value.status_code == 503
    monkeypatch.setattr(settings, "support_attachment_scanning_enabled", False)
    with pytest.raises(HTTPException) as scanner:
        _scan(b"sample")
    assert scanner.value.status_code == 503


def test_document_and_subscription_migration_is_chained_and_enforces_rls():
    from pathlib import Path
    path = Path(__file__).parents[1] / "migrations" / "versions" / "0071_platform_commerce_documents.py"
    source = path.read_text()
    assert 'revision = "0071_platform_commerce_documents"' in source
    assert 'down_revision = "0070_sacco_loan_repayments"' in source
    assert 'for table in ("organization_subscriptions", "subscription_payments", "managed_files", "managed_file_shares")' in source
    assert "ENABLE ROW LEVEL SECURITY" in source
    assert "FORCE ROW LEVEL SECURITY" in source
    assert "file_share_token_read" in source
    assert "subscription_plan_admin_write" in source

def test_document_classification_access_is_role_limited():
    from app.api.platform_commerce import _classification_allowed
    assert _classification_allowed("staff", "internal")
    assert not _classification_allowed("staff", "confidential")
    assert not _classification_allowed("manager", "confidential")
    assert _classification_allowed("org_admin", "confidential")
    assert not _classification_allowed("manager", "restricted")
    assert _classification_allowed("org_admin", "restricted")


def test_document_version_migration_is_chained_and_forced_rls():
    from pathlib import Path
    path = Path(__file__).parents[1] / "migrations" / "versions" / "0072_managed_file_versions.py"
    source = path.read_text()
    assert 'revision = "0072_managed_file_versions"' in source
    assert 'down_revision = "0071_platform_commerce_documents"' in source
    assert "ALTER TABLE public.managed_file_versions ENABLE ROW LEVEL SECURITY" in source
    assert "ALTER TABLE public.managed_file_versions FORCE ROW LEVEL SECURITY" in source


def test_platform_user_suspension_increments_auth_version_and_protects_root():
    from app.api.platform_admin import UserStatusIn, set_user_status
    engine = _db()
    with Session(engine) as db:
        root = User(email="root@example.com", password_hash="unused", platform_role="root_superadmin")
        customer = User(email="customer@example.com", password_hash="unused", auth_version=4)
        second_root = User(email="root2@example.com", password_hash="unused", platform_role="root_superadmin")
        db.add_all([root, customer, second_root]); db.commit()
        result = set_user_status(customer.id, UserStatusIn(is_active=False, reason="Security review"), root, db)
        assert result["is_active"] is False
        assert db.get(User, customer.id).auth_version == 5
        with pytest.raises(HTTPException) as self_suspend:
            set_user_status(root.id, UserStatusIn(is_active=False, reason="Self suspend"), root, db)
        assert self_suspend.value.status_code == 409
        with pytest.raises(HTTPException) as root_suspend:
            set_user_status(second_root.id, UserStatusIn(is_active=False, reason="Suspend root"), root, db)
        assert root_suspend.value.status_code == 403
    engine.dispose()


def test_platform_organization_status_change_is_persisted_and_audited():
    from app.api.platform_admin import OrganizationStatusIn, set_organization_status
    engine = _db()
    with Session(engine) as db:
        root = User(email="root@example.com", password_hash="unused", platform_role="root_superadmin")
        org = Organization(name="Tenant", slug="tenant")
        db.add_all([root, org]); db.commit()
        result = set_organization_status(org.id, OrganizationStatusIn(is_active=False, reason="Contract ended"), root, db)
        assert result["is_active"] is False
        assert db.query(AuditEvent).filter_by(action="platform.organization_status_changed").count() == 1
    engine.dispose()


def test_document_upload_scans_hashes_versions_and_writes_private_object(monkeypatch):
    import app.api.platform_commerce as files_api

    engine = _db()
    class FakeStorage:
        def __init__(self):
            self.objects = {}
        def put_object(self, **kwargs):
            self.objects[kwargs["Key"]] = kwargs
        def delete_object(self, **kwargs):
            self.objects.pop(kwargs["Key"], None)

    class FakeUpload:
        filename = "../../quarterly-report.pdf"
        content_type = "application/pdf"
        async def read(self, _limit):
            return b"%PDF-1.7 onecore-test-document"

    storage = FakeStorage()
    scanned = []
    monkeypatch.setattr(files_api, "_s3", lambda: storage)
    monkeypatch.setattr(files_api, "_scan", lambda data: scanned.append(hashlib.sha256(data).hexdigest()))

    with Session(engine) as db:
        org = Organization(name="Document Tenant", slug="document-tenant", currency="KES")
        user = User(email="docs@example.test", full_name="Documents Admin", password_hash="unused")
        db.add_all([org, user])
        db.flush()
        membership = Membership(
            user_id=user.id, organization_id=org.id, role="org_admin",
            is_active=True, branch_scope="*",
        )
        db.add(membership)
        db.commit()

        result = asyncio.run(files_api.upload_file(
            file=FakeUpload(), parent_id=None, classification="confidential",
            membership=membership, user=user, db=db,
        ))
        row = db.query(ManagedFile).filter_by(id=result["id"], organization_id=org.id).one()
        version = db.query(ManagedFileVersion).filter_by(file_id=row.id, organization_id=org.id).one()
        assert row.name == "quarterly-report.pdf"
        assert row.object_key.startswith(f"organizations/{org.id}/files/")
        assert row.sha256 == hashlib.sha256(b"%PDF-1.7 onecore-test-document").hexdigest()
        assert version.version_number == 1
        assert version.object_key == row.object_key
        assert row.object_key in storage.objects
        assert scanned == [row.sha256]
        assert db.query(AuditEvent).filter_by(
            organization_id=org.id, action="file.uploaded"
        ).count() == 1

    engine.dispose()



def test_organization_registration_migration_is_chained_and_forces_token_scoped_rls():
    path = Path(__file__).parents[1] / "migrations" / "versions" / "0090_organization_registration_orders.py"
    source = path.read_text(encoding="utf-8")
    assert 'revision = "0090_organization_registration_orders"' in source
    assert 'down_revision = "0089_qa_tenant_marker"' in source
    assert "organization_registration_orders" in source
    assert "registration_payment_hash" in source
    assert "registration_callback_hash" in source
    assert "ENABLE ROW LEVEL SECURITY" in source
    assert "FORCE ROW LEVEL SECURITY" in source
    assert "organization_registration" in source


def test_product_catalogue_migration_seeds_runtime_rows_and_select_rls():
    from pathlib import Path
    migration = Path(__file__).parents[1] / "migrations" / "versions" / "0088_seed_product_module_entitlements.py"
    source = migration.read_text()
    assert 'revision = "0088_seed_product_module_entitlements"' in source
    assert 'down_revision = "0087_platform_catalog_entitlements"' in source
    assert '("school", "School Management", "onecore-school")' in source
    assert "platform_products_tenant_catalog_read" in source
    assert "platform_modules_tenant_catalog_read" in source
    assert "tenant_entitlements_own_tenant_read" in source
    assert "USING (true)" in source



def test_runtime_entitlement_precedence_product_grant_module_deny_and_lifecycle_kill_switch():
    engine = _db()
    with Session(engine) as db:
        actor = User(email="licensing-admin@example.test", password_hash="unused")
        org = Organization(name="Licensed Tenant", slug="licensed-tenant")
        db.add_all([actor, org]); db.flush()
        product = PlatformProduct(product_key="onecore-school", name="School", status="active")
        db.add(product); db.flush()
        module = PlatformModule(product_id=product.id, module_key="school", name="School", status="active")
        plan = SubscriptionPlan(
            code="school-contract", name="School Contract", amount=Decimal("0"),
            currency="KES", interval="monthly", entitlements={}, is_active=True,
        )
        db.add_all([module, plan]); db.flush()
        db.add(OrganizationSubscription(
            organization_id=org.id, plan_id=plan.id, amount=Decimal("0"),
            currency="KES", billing_interval="monthly", status="active",
            starts_at=datetime.now(timezone.utc)-timedelta(days=1),
            ends_at=datetime.now(timezone.utc)+timedelta(days=30), created_by=actor.id,
        ))
        db.flush()
        product_grant = TenantEntitlement(
            organization_id=org.id, entitlement_key="onecore-school", enabled=True,
            source="contract", reason="Contract grant", created_by_user_id=actor.id,
        )
        db.add(product_grant); db.flush()
        assert _has_active_module_entitlement(db, org.id, "school") is True

        module_deny = TenantEntitlement(
            organization_id=org.id, entitlement_key="school", enabled=False,
            source="manual", reason="Module suspended", created_by_user_id=actor.id,
        )
        db.add(module_deny); db.flush()
        assert _has_active_module_entitlement(db, org.id, "school") is False

        db.delete(module_deny); db.flush()
        product.status = "disabled"
        db.flush()
        assert _has_active_module_entitlement(db, org.id, "school") is False
    engine.dispose()


def test_runtime_entitlement_does_not_grant_pending_or_expired_subscription():
    from datetime import timedelta
    from app.core.platform_commerce_models import SubscriptionPlan, OrganizationSubscription
    engine = _db()
    with Session(engine) as db:
        actor = User(email="subscription-admin@example.test", password_hash="unused")
        org = Organization(name="Pending Tenant", slug="pending-tenant")
        db.add_all([actor, org]); db.flush()
        product = PlatformProduct(product_key="onecore-school", name="School", status="active")
        db.add(product); db.flush()
        module = PlatformModule(product_id=product.id, module_key="school", name="School", status="active")
        plan = SubscriptionPlan(code="school-plan", name="School Plan", amount=Decimal("10"),
                                currency="KES", interval="monthly", entitlements={"modules": ["school"]},
                                is_active=True)
        db.add_all([module, plan]); db.flush()
        pending = OrganizationSubscription(
            organization_id=org.id, plan_id=plan.id, status="pending_payment",
            amount=Decimal("10"), currency="KES", billing_interval="monthly", created_by=actor.id,
        )
        db.add(pending); db.flush()
        assert _has_active_module_entitlement(db, org.id, "school") is False
        pending.status = "active"
        pending.starts_at = datetime.now(timezone.utc) - timedelta(days=60)
        pending.ends_at = datetime.now(timezone.utc) - timedelta(days=1)
        db.flush()
        assert _has_active_module_entitlement(db, org.id, "school") is False
    engine.dispose()



def test_all_registered_product_api_families_resolve_to_entitlement_modules():
    from app.core.authorization import module_for_request_path
    expected = {
        "/api/v1/crm/campaigns": "crm",
        "/api/v1/accounting/journals": "finance",
        "/api/v1/inventory/items": "inventory",
        "/api/v1/procurement/suppliers": "procurement",
        "/api/v1/pos/sales": "pos",
        "/api/v1/school/exam-timetables": "school",
        "/api/v1/healthcare/admissions": "hospital",
        "/api/v1/pharmacy/medicines": "pharmacy",
        "/api/v1/lab/orders": "laboratory",
        "/api/v1/sacco/loan-applications": "sacco",
        "/api/v1/property/leases": "property",
        "/api/v1/hotel/folios/1": "hotel",
        "/api/v1/restaurant/orders/1": "restaurant",
        "/api/v1/industry/work-orders": "industry",
        "/api/v1/hr/employees": "hr",
        "/api/v1/payroll/runs": "hr",
        "/api/v1/workflows/definitions": "workflows",
        "/api/v1/ai/assistants": "ai",
        "/api/v1/developer/api-keys": "developer",
        "/api/v1/documents/files": "documents",
        "/api/v1/reports/summary": "reports",
        "/api/v1/records/school/students": "school",
        "/api/v1/industry/manufacturing/work-orders": "industry",
        "/api/v1/hr/employees": "hr",
        "/api/v1/payroll/runs": "hr",
        "/api/v1/workflows/instances": "workflows",
        "/api/v1/ai/assist": "ai",
        "/api/v1/developer/api-keys": "developer",
        "/api/v1/documents": "documents",
        "/api/v1/reports": "reports",
        "/api/v1/services/quotations": "billing",
        "/api/v1/integrations/mpesa/callback": "billing",
    }
    for path, module in expected.items():
        assert module_for_request_path(path) == module, path



def test_product_level_plan_entitlement_grants_all_catalogued_child_modules():
    engine = _db()
    with Session(engine) as db:
        actor = User(email="product-plan@example.test", full_name="Admin", password_hash="unused")
        org = Organization(name="Product Plan Tenant", slug="product-plan-tenant")
        db.add_all([actor, org]); db.flush()
        product = PlatformProduct(product_key="onecore-school", name="School", status="active")
        db.add(product); db.flush()
        module = PlatformModule(product_id=product.id, module_key="school", name="School", status="active")
        plan = SubscriptionPlan(code="product-plan", name="Product Plan", amount=Decimal("100"),
                                currency="KES", interval="monthly",
                                entitlements={"products": ["onecore-school"]}, is_active=True)
        db.add_all([module, plan]); db.flush()
        subscription = OrganizationSubscription(
            organization_id=org.id, plan_id=plan.id, status="active", amount=Decimal("100"),
            currency="KES", billing_interval="monthly",
            starts_at=datetime.now(timezone.utc), ends_at=datetime.now(timezone.utc) + timedelta(days=365),
            created_by=actor.id,
        )
        db.add(subscription); db.flush()
        assert _has_active_module_entitlement(db, org.id, "school") is True
        assert _has_active_module_entitlement(db, org.id, "hospital") is False
    engine.dispose()


def test_organization_provision_rejects_malformed_timezone_as_validation_error():
    import pytest
    from fastapi import HTTPException
    from unittest.mock import MagicMock
    from app.api.platform_admin import OrganizationProvisionIn, provision_platform_organization

    payload = OrganizationProvisionIn(
        name="Malformed timezone tenant", slug="malformed-timezone-tenant",
        owner_email="owner@example.test", timezone="\\x00", reason="Testing invalid timezone",
    )
    db = MagicMock()
    with pytest.raises(HTTPException) as error:
        provision_platform_organization(payload, user=MagicMock(id=1), db=db)
    assert error.value.status_code == 422
    assert error.value.detail == "Unknown organization timezone"
    db.add.assert_not_called()
    db.commit.assert_not_called()


def test_root_superadmin_can_provision_tenant_with_existing_owner_and_initial_branch():
    from app.api.platform_admin import OrganizationProvisionIn, provision_platform_organization
    from app.core.models import Branch

    engine = _db()
    with Session(engine) as db:
        root = User(email="root@example.com", password_hash="unused", platform_role="root_superadmin")
        owner = User(email="owner@example.com", password_hash="unused")
        db.add_all([root, owner])
        db.commit()
        payload = OrganizationProvisionIn(
            name="Provisioned Tenant", slug="provisioned-tenant",
            owner_email="owner@example.com", industry="education",
            initial_branch_code="HQ", initial_branch_name="Head Office",
            reason="Approved customer onboarding",
        )
        result = provision_platform_organization(payload, user=root, db=db)
        org = db.query(Organization).filter_by(slug="provisioned-tenant").one()
        membership = db.query(Membership).filter_by(
            organization_id=org.id, user_id=owner.id
        ).one()
        branch = db.query(Branch).filter_by(organization_id=org.id).one()
        assert result["owner_status"] == "assigned"
        assert result["invitation_token"] is None
        assert org.owner_user_id == owner.id
        assert membership.role == "org_admin" and membership.branch_scope == "*"
        assert branch.code == "HQ" and branch.is_active is True
        assert db.query(AuditEvent).filter_by(
            action="platform.organization_provisioned", organization_id=org.id
        ).count() == 1
    engine.dispose()


def test_root_superadmin_provisioning_invites_owner_without_exposing_token_digest():
    import hashlib
    from app.api.platform_admin import OrganizationProvisionIn, provision_platform_organization
    from app.core.models import OrganizationInvitation

    engine = _db()
    with Session(engine) as db:
        root = User(email="root@example.com", password_hash="unused", platform_role="root_superadmin")
        db.add(root)
        db.commit()
        result = provision_platform_organization(
            OrganizationProvisionIn(
                name="New Tenant", slug="new-tenant", owner_email="new-owner@example.com",
                reason="Approved customer onboarding",
            ),
            user=root, db=db,
        )
        invitation = db.query(OrganizationInvitation).one()
        assert result["owner_status"] == "invitation_pending"
        assert result["invitation_token"]
        assert invitation.token_hash == hashlib.sha256(
            result["invitation_token"].encode("utf-8")
        ).hexdigest()
        assert result["invitation_token"] != invitation.token_hash
        assert invitation.role == "org_admin"
        assert invitation.expires_at > datetime.now(timezone.utc)
    engine.dispose()


def test_platform_session_invalidation_increments_auth_version_and_audits_reason():
    from app.api.platform_admin import UserSessionRevokeIn, revoke_all_user_sessions
    from app.api.user_sessions import list_user_sessions
    from app.core.identity_models import UserSession
    from app.core.security import create_access_token, current_user
    from uuid import uuid4

    engine = _db()
    with Session(engine) as db:
        root = User(email="root@example.com", password_hash="unused", platform_role="root_superadmin")
        customer = User(email="customer@example.com", password_hash="unused", auth_version=12)
        db.add_all([root, customer])
        db.commit()
        expires = datetime.now(timezone.utc) + timedelta(hours=1)
        tracked = UserSession(
            id=str(uuid4()), user_id=customer.id, auth_version=customer.auth_version,
            auth_method="password", mfa_verified=False, device_name="Customer laptop",
            user_agent="Test browser", created_at=datetime.now(timezone.utc),
            last_seen_at=datetime.now(timezone.utc), expires_at=expires,
        )
        db.add(tracked)
        db.commit()
        token = create_access_token(
            customer.id, customer.auth_version, session_id=tracked.id, expires_at=expires
        )
        result = revoke_all_user_sessions(
            customer.id,
            UserSessionRevokeIn(reason="Suspected compromised device"),
            user=root,
            db=db,
        )
        db.refresh(customer)
        event = db.query(AuditEvent).filter_by(
            action="platform.user_sessions_invalidated"
        ).one()
        assert result["sessions_invalidated"] is True
        assert customer.auth_version == 13
        assert "Suspected compromised device" in event.detail
        with pytest.raises(HTTPException) as invalidated:
            current_user(token=token, db=db)
        assert invalidated.value.status_code == 401
        db.info["onecore_session_id"] = tracked.id
        inventory = list_user_sessions(user=customer, db=db)
        assert inventory["sessions"][0]["invalidated_by_auth_version"] is True
        with pytest.raises(HTTPException) as denied:
            revoke_all_user_sessions(
                root.id,
                UserSessionRevokeIn(reason="Protect root account"),
                user=root,
                db=db,
            )
        assert denied.value.status_code == 403
    engine.dispose()


def test_platform_branch_lifecycle_is_tenant_bound_and_audited():
    from app.core.models import Branch
    from app.api.platform_admin import (
        PlatformBranchIn, PlatformBranchStatusIn,
        create_platform_organization_branch, list_platform_organization_branches,
        set_platform_branch_status,
    )

    engine = _db()
    with Session(engine) as db:
        root = User(email="root@example.com", password_hash="unused", platform_role="root_superadmin")
        org_a = Organization(name="Tenant A", slug="tenant-a")
        org_b = Organization(name="Tenant B", slug="tenant-b")
        db.add_all([root, org_a, org_b])
        db.commit()
        branch = create_platform_organization_branch(
            org_a.id,
            PlatformBranchIn(code="HQ", name="Head Office", reason="Initial branch setup"),
            user=root, db=db,
        )
        assert branch["is_active"] is True
        rows = list_platform_organization_branches(org_a.id, user=root, db=db)
        assert len(rows) == 1 and rows[0]["id"] == branch["id"]
        with pytest.raises(HTTPException) as duplicate:
            create_platform_organization_branch(
                org_a.id,
                PlatformBranchIn(code="HQ", name="Duplicate", reason="Duplicate test"),
                user=root, db=db,
            )
        assert duplicate.value.status_code == 409
        result = set_platform_branch_status(
            org_a.id, branch["id"],
            PlatformBranchStatusIn(is_active=False, reason="Branch closed"),
            user=root, db=db,
        )
        assert result["is_active"] is False
        assert db.query(AuditEvent).filter_by(
            action="platform.branch_status_changed", organization_id=org_a.id
        ).count() == 1
        assert db.query(Branch).filter_by(organization_id=org_b.id).count() == 0
    engine.dispose()


def test_platform_invitation_is_scoped_to_organization_and_token_is_single_use_digest():
    import hashlib
    from app.api.platform_admin import (
        PlatformInvitationIn, create_platform_organization_invitation,
        list_platform_organization_invitations, revoke_platform_organization_invitation,
        UserSessionRevokeIn,
    )
    from app.core.models import Branch, OrganizationInvitation

    engine = _db()
    with Session(engine) as db:
        root = User(email="root@example.com", password_hash="unused", platform_role="root_superadmin")
        org_a = Organization(name="Tenant A", slug="tenant-a")
        org_b = Organization(name="Tenant B", slug="tenant-b")
        db.add_all([root, org_a, org_b])
        db.flush()
        branch = Branch(id="branch-a", organization_id=org_a.id, code="A1", name="Branch A")
        db.add(branch)
        db.commit()
        created = create_platform_organization_invitation(
            org_a.id,
            PlatformInvitationIn(
                email="staff@example.com", role="branch_admin",
                branch_scope="branch-a", reason="Approved staff onboarding",
            ),
            user=root, db=db,
        )
        row = db.query(OrganizationInvitation).filter_by(id=created["id"]).one()
        assert row.organization_id == org_a.id
        assert row.token_hash == hashlib.sha256(created["invitation_token"].encode()).hexdigest()
        assert row.token_hash != created["invitation_token"]
        listed = list_platform_organization_invitations(org_a.id, user=root, db=db)
        assert len(listed) == 1 and "token_hash" not in listed[0]
        assert list_platform_organization_invitations(org_b.id, user=root, db=db) == []
        revoke_platform_organization_invitation(
            org_a.id, row.id, UserSessionRevokeIn(reason="Invitation no longer needed"),
            user=root, db=db,
        )
        db.refresh(row)
        assert row.revoked_at is not None
        # Repeated revocation is deliberately idempotent.
        assert revoke_platform_organization_invitation(
            org_a.id, row.id, UserSessionRevokeIn(reason="Repeat revoke"),
            user=root, db=db,
        ) is None
    engine.dispose()


def test_platform_identity_lifecycle_routes_are_registered():
    from app.main import app

    paths = set(app.openapi()["paths"])
    assert "/api/v1/admin/platform/organizations" in paths
    assert "/api/v1/admin/platform/organizations/{organization_id}" in paths
    assert "patch" in paths["/api/v1/admin/platform/organizations/{organization_id}"]
    assert "/api/v1/admin/platform/organizations/{organization_id}/branches" in paths
    assert "/api/v1/admin/platform/organizations/{organization_id}/invitations" in paths
    assert "/api/v1/admin/platform/users/{user_id}/sessions/revoke-all" in paths


def test_platform_provisioning_rejects_existing_inactive_owner_account():
    from app.api.platform_admin import OrganizationProvisionIn, provision_platform_organization

    engine = _db()
    with Session(engine) as db:
        root = User(email="root@example.com", password_hash="unused", platform_role="root_superadmin")
        inactive_owner = User(email="inactive-owner@example.com", password_hash="unused", is_active=False)
        db.add_all([root, inactive_owner])
        db.commit()
        with pytest.raises(HTTPException) as denied:
            provision_platform_organization(
                OrganizationProvisionIn(
                    name="Blocked Tenant", slug="blocked-tenant",
                    owner_email="inactive-owner@example.com", reason="Approved onboarding",
                ),
                user=root, db=db,
            )
        assert denied.value.status_code == 409
        assert db.query(Organization).filter_by(slug="blocked-tenant").count() == 0
    engine.dispose()


def test_platform_invitation_rejects_branch_from_another_tenant():
    from app.api.platform_admin import PlatformInvitationIn, create_platform_organization_invitation
    from app.core.models import Branch

    engine = _db()
    with Session(engine) as db:
        root = User(email="root@example.com", password_hash="unused", platform_role="root_superadmin")
        org_a = Organization(name="Tenant A", slug="tenant-a")
        org_b = Organization(name="Tenant B", slug="tenant-b")
        db.add_all([root, org_a, org_b])
        db.flush()
        db.add(Branch(id="branch-b", organization_id=org_b.id, code="B1", name="Branch B"))
        db.commit()
        with pytest.raises(HTTPException) as denied:
            create_platform_organization_invitation(
                org_a.id,
                PlatformInvitationIn(
                    email="staff@example.com", role="branch_admin",
                    branch_scope="branch-b", reason="Cross-tenant scope attempt",
                ),
                user=root, db=db,
            )
        assert denied.value.status_code == 422
    engine.dispose()


def test_platform_provisioning_cannot_assign_root_superadmin_as_tenant_owner():
    from app.api.platform_admin import OrganizationProvisionIn, provision_platform_organization

    engine = _db()
    with Session(engine) as db:
        root = User(email="root@example.com", password_hash="unused", platform_role="root_superadmin")
        db.add(root)
        db.commit()
        with pytest.raises(HTTPException) as denied:
            provision_platform_organization(
                OrganizationProvisionIn(
                    name="Root Tenant", slug="root-tenant", owner_email="root@example.com",
                    reason="Should be rejected",
                ),
                user=root, db=db,
            )
        assert denied.value.status_code == 409
        assert db.query(Organization).filter_by(slug="root-tenant").count() == 0
    engine.dispose()


def test_platform_invitation_cannot_grant_tenant_role_to_root_superadmin():
    from app.api.platform_admin import PlatformInvitationIn, create_platform_organization_invitation

    engine = _db()
    with Session(engine) as db:
        root = User(email="root@example.com", password_hash="unused", platform_role="root_superadmin")
        org = Organization(name="Tenant", slug="tenant")
        db.add_all([root, org])
        db.commit()
        with pytest.raises(HTTPException) as denied:
            create_platform_organization_invitation(
                org.id,
                PlatformInvitationIn(
                    email="root@example.com", role="org_admin", reason="Should be rejected",
                ),
                user=root, db=db,
            )
        assert denied.value.status_code == 409
    engine.dispose()


def test_superadmin_can_update_organization_profile_with_reason_and_immutable_slug():
    from app.api.platform_admin import (
        PlatformOrganizationProfileUpdateIn,
        update_platform_organization,
    )

    engine = _db()
    try:
        with Session(engine) as db:
            root = User(email="root-profile@example.test", password_hash="unused", platform_role="root_superadmin")
            org = Organization(
                name="Old Organization", slug="immutable-profile-slug",
                industry="general", country="KE", currency="KES", timezone="Africa/Nairobi",
            )
            db.add_all([root, org])
            db.commit()

            result = update_platform_organization(
                org.id,
                PlatformOrganizationProfileUpdateIn(
                    name="Updated Organization", industry="education",
                    country="KE", currency="KES", timezone="Africa/Nairobi",
                    reason="Correct organization registration details",
                ),
                user=root, db=db,
            )

            db.refresh(org)
            assert result["name"] == "Updated Organization"
            assert org.industry == "education"
            assert org.slug == "immutable-profile-slug"
            event = db.query(AuditEvent).filter_by(
                organization_id=org.id, action="platform.organization_profile_updated",
            ).one()
            assert event.actor_user_id == root.id
            assert "Correct organization registration details" in event.detail
            assert "Old Organization" in event.detail
            assert "Updated Organization" in event.detail
    finally:
        engine.dispose()


def test_superadmin_organization_profile_update_rejects_invalid_or_empty_changes():
    from app.api.platform_admin import PlatformOrganizationProfileUpdateIn

    with pytest.raises(ValueError):
        PlatformOrganizationProfileUpdateIn(timezone="Not/A_Real_Zone", reason="Correct timezone")
    with pytest.raises(ValueError):
        PlatformOrganizationProfileUpdateIn(reason="No fields supplied")
    with pytest.raises(ValueError):
        PlatformOrganizationProfileUpdateIn(name=None, reason="Null is not an update")
    with pytest.raises(ValueError):
        PlatformOrganizationProfileUpdateIn(name="x", reason="Too short")
    with pytest.raises(ValueError):
        PlatformOrganizationProfileUpdateIn(name="   ", reason="Valid reason")
    with pytest.raises(ValueError):
        PlatformOrganizationProfileUpdateIn(name="Valid Name", reason="   ")



def test_platform_subscription_lifecycle_transitions_are_audited_and_term_checked():
    from app.api.platform_admin import (
        PlatformSubscriptionLifecycleIn, change_platform_subscription_lifecycle,
    )
    engine = _db()
    try:
        with Session(engine) as db:
            root = User(email="lifecycle-root@example.test", password_hash="unused",
                        platform_role="root_superadmin")
            org = Organization(name="Lifecycle Tenant", slug="lifecycle-tenant", is_active=True)
            plan = SubscriptionPlan(code="lifecycle", name="Lifecycle", amount=Decimal("1000"),
                                    currency="KES", interval="monthly", is_active=True)
            db.add_all([root, org, plan])
            db.flush()
            now = datetime.now(timezone.utc)
            subscription = OrganizationSubscription(
                organization_id=org.id, plan_id=plan.id, amount=Decimal("1000"),
                currency="KES", billing_interval="monthly", status="active",
                starts_at=now - timedelta(days=1), ends_at=now + timedelta(days=20),
                auto_renew=True, created_by=root.id,
            )
            db.add(subscription)
            db.commit()
            suspended = change_platform_subscription_lifecycle(
                subscription.id, PlatformSubscriptionLifecycleIn(action="suspend", reason="Compliance review"), root, db)
            assert suspended["status"] == "suspended"
            from app.services.organization_access import resolve_organization_access
            assert resolve_organization_access(db, org.id)["state"] == "subscription_suspended"
            reactivated = change_platform_subscription_lifecycle(
                subscription.id, PlatformSubscriptionLifecycleIn(action="reactivate", reason="Review cleared"), root, db)
            assert reactivated["status"] == "active"
            assert resolve_organization_access(db, org.id)["allowed"] is True
            cancelled = change_platform_subscription_lifecycle(
                subscription.id, PlatformSubscriptionLifecycleIn(action="cancel", reason="Contract terminated"), root, db)
            assert cancelled["status"] == "canceled" and cancelled["auto_renew"] is False
            assert resolve_organization_access(db, org.id)["state"] == "subscription_canceled"
            events = db.query(AuditEvent).filter(
                AuditEvent.organization_id == org.id,
                AuditEvent.action.in_(["platform.subscription_suspend", "platform.subscription_reactivate", "platform.subscription_cancel"]),
            ).all()
            assert len(events) == 3
            assert all("reason=" in event.detail for event in events)
    finally:
        engine.dispose()


def test_platform_subscription_reactivation_rejects_expired_term_and_bad_transitions():
    from app.api.platform_admin import (
        PlatformSubscriptionLifecycleIn, change_platform_subscription_lifecycle,
    )
    engine = _db()
    try:
        with Session(engine) as db:
            root = User(email="expired-root@example.test", password_hash="unused", platform_role="root_superadmin")
            org = Organization(name="Expired Tenant", slug="expired-tenant", is_active=True)
            plan = SubscriptionPlan(code="expired-plan", name="Expired", amount=Decimal("1000"), is_active=True)
            db.add_all([root, org, plan])
            db.flush()
            subscription = OrganizationSubscription(
                organization_id=org.id, plan_id=plan.id, amount=Decimal("1000"),
                currency="KES", billing_interval="monthly", status="suspended",
                starts_at=datetime(2020, 1, 1, tzinfo=timezone.utc),
                ends_at=datetime(2020, 2, 1, tzinfo=timezone.utc), created_by=root.id,
            )
            db.add(subscription)
            db.commit()
            with pytest.raises(HTTPException) as expired:
                change_platform_subscription_lifecycle(
                    subscription.id, PlatformSubscriptionLifecycleIn(action="reactivate", reason="Expired attempt"), root, db)
            assert expired.value.status_code == 409
            assert db.get(OrganizationSubscription, subscription.id).status == "suspended"
    finally:
        engine.dispose()


def test_platform_subscription_lifecycle_route_is_registered():
    from app.main import app
    path = "/api/v1/admin/platform/subscriptions/{subscription_id}/lifecycle"
    assert "post" in app.openapi()["paths"][path]


def test_platform_subscription_reactivation_preserves_trialing_and_pending_payment_states():
    from app.api.platform_admin import PlatformSubscriptionLifecycleIn, change_platform_subscription_lifecycle
    engine = _db()
    try:
        with Session(engine) as db:
            root = User(email="lifecycle-state-root@example.test", password_hash="unused",
                        platform_role="root_superadmin")
            org = Organization(name="Lifecycle State Tenant", slug="lifecycle-state-tenant", is_active=True)
            plan = SubscriptionPlan(code="lifecycle-state-plan", name="Lifecycle State",
                                    amount=Decimal("100"), currency="KES", is_active=True)
            db.add_all([root, org, plan]); db.flush()
            now = datetime.now(timezone.utc)
            subscriptions = []
            for status in ("trialing", "pending_payment"):
                row = OrganizationSubscription(
                    organization_id=org.id, plan_id=plan.id, amount=Decimal("100"),
                    currency="KES", billing_interval="monthly", status=status,
                    starts_at=now - timedelta(days=1), ends_at=now + timedelta(days=10),
                    auto_renew=False, created_by=root.id,
                )
                db.add(row); subscriptions.append((row, status))
            db.commit()
            for row, expected in subscriptions:
                change_platform_subscription_lifecycle(
                    row.id, PlatformSubscriptionLifecycleIn(action="suspend", reason="Administrative hold"), root, db,
                )
                result = change_platform_subscription_lifecycle(
                    row.id, PlatformSubscriptionLifecycleIn(action="reactivate", reason="Administrative hold cleared"), root, db,
                )
                assert result["status"] == expected
    finally:
        engine.dispose()


def test_platform_subscription_lifecycle_reason_is_normalized_and_nonblank():
    from app.api.platform_admin import PlatformSubscriptionLifecycleIn

    with pytest.raises(ValueError):
        PlatformSubscriptionLifecycleIn(action="suspend", reason="   ")
    with pytest.raises(ValueError):
        PlatformSubscriptionLifecycleIn(action="cancel", reason="  x  ")

    payload = PlatformSubscriptionLifecycleIn(
        action="suspend",
        reason="  Compliance review  ",
    )
    assert payload.reason == "Compliance review"


def test_annual_subscription_payment_grants_twelve_months_not_one():
    from app.api.platform_commerce import (
        SubscriptionStartIn, SubscriptionPaymentIn, PaymentReviewIn,
        start_subscription, submit_subscription_payment, review_subscription_payment,
    )
    engine = _db()
    try:
        with Session(engine) as db:
            admin = User(email="annual-admin@example.test", full_name="Annual Admin", password_hash="unused")
            root = User(email="annual-root@example.test", full_name="Platform Admin",
                        password_hash="unused", platform_role="root_superadmin")
            org = Organization(name="Annual Tenant", slug="annual-tenant", is_active=True)
            db.add_all([admin, root, org]); db.flush()
            membership = Membership(user_id=admin.id, organization_id=org.id, role="org_admin", is_active=True)
            plan = SubscriptionPlan(code="annual-plan", name="Annual", amount=Decimal("24000"),
                                    currency="KES", interval="annual", entitlements={"modules": ["finance"]},
                                    is_active=True)
            db.add_all([membership, plan]); db.commit()
            subscription = start_subscription(SubscriptionStartIn(plan_id=plan.id), membership, admin, db)
            payment = submit_subscription_payment(
                subscription["id"],
                SubscriptionPaymentIn(method="bank_transfer", external_reference="ANNUAL-SETTLEMENT-01",
                                      idempotency_key="annual-settlement-0001"),
                membership, admin, db,
            )
            # Catalogue price changes after purchase must not change this
            # contract or cause a valid renewal payment to be rejected.
            plan.amount = Decimal("30000")
            db.flush()
            review_subscription_payment(
                payment["id"], PaymentReviewIn(decision="verified", note="Annual settlement confirmed"),
                root, db,
            )
            row = db.query(OrganizationSubscription).filter_by(id=subscription["id"]).one()
            assert row.amount == Decimal("24000.00")
            assert row.commercial_snapshot["quoted_total"] == "24000.00"
            assert row.billing_interval == "annual"
            assert row.ends_at > row.starts_at + timedelta(days=360)
            assert row.ends_at < row.starts_at + timedelta(days=370)
    finally:
        engine.dispose()


def test_subscription_snapshot_migration_is_chained_after_bos_catalogue():
    from pathlib import Path
    path = Path(__file__).parents[1] / "migrations" / "versions" / "0147_subscription_commercial_snapshot.py"
    source = path.read_text()
    assert 'revision = "0147_subscription_commercial_snapshot"' in source
    assert 'down_revision = "0146_bos_commercial_catalogue"' in source
    assert '"commercial_snapshot"' in source
    assert "UPDATE organization_subscriptions" in source


def test_subscription_payment_admin_routes_enforce_read_and_review_permissions():
    from app.api import platform_commerce
    from app.core.database import get_db
    from app.core.security import current_user

    engine = _db()
    with Session(engine) as db:
        root = User(
            email="payments-root@example.test", full_name="Root", password_hash="unused",
            platform_role="root_superadmin",
        )
        recruiter = User(
            email="payments-recruiter@example.test", full_name="Recruiter", password_hash="unused",
            platform_role="recruitment_admin",
        )
        db.add_all([root, recruiter])
        db.commit()
        actor = {"user": root}
        app = FastAPI()
        app.include_router(platform_commerce.router)
        app.dependency_overrides[platform_commerce.get_db] = lambda: db
        app.dependency_overrides[get_db] = lambda: db
        app.dependency_overrides[current_user] = lambda: actor["user"]
        client = TestClient(app)
        try:
            assert client.get("/api/v1/admin/platform/subscription-payments").status_code == 200
            actor["user"] = recruiter
            assert client.get("/api/v1/admin/platform/subscription-payments").status_code == 403
            denied = client.post(
                "/api/v1/admin/platform/subscription-payments/1/review",
                json={"decision": "verified", "note": "Provider receipt checked"},
            )
            assert denied.status_code == 403
        finally:
            client.close()
    engine.dispose()


def test_shared_organization_access_resolver_distinguishes_suspended_expired_and_active():
    from app.services.organization_access import resolve_organization_access

    engine = _db()
    try:
        with Session(engine) as db:
            actor = User(email="lifecycle@example.test", full_name="Lifecycle Admin", password_hash="x")
            org = Organization(name="Lifecycle Tenant", slug="lifecycle-tenant", is_active=False)
            db.add_all([actor, org]); db.flush()
            plan = SubscriptionPlan(code="lifecycle", name="Lifecycle", amount=0,
                                    currency="KES", interval="monthly", entitlements={"modules": ["finance"]},
                                    is_active=True)
            db.add(plan); db.flush()
            subscription = OrganizationSubscription(
                organization_id=org.id, plan_id=plan.id, status="active", amount=0,
                currency="KES", billing_interval="monthly",
                starts_at=datetime.now(timezone.utc)-timedelta(days=1),
                ends_at=datetime.now(timezone.utc)+timedelta(days=1), created_by=actor.id,
            )
            db.add(subscription); db.flush()
            assert resolve_organization_access(db, org.id)["state"] == "organization_suspended"
            assert resolve_organization_access(db, org.id, allow_suspended=True)["allowed"] is True

            org.is_active = True
            subscription.ends_at = datetime.now(timezone.utc)-timedelta(seconds=1)
            db.flush()
            assert resolve_organization_access(db, org.id)["state"] == "subscription_expired"

            subscription.ends_at = datetime.now(timezone.utc)+timedelta(days=1)
            db.flush()
            state = resolve_organization_access(db, org.id)
            assert state["allowed"] is True
            assert state["state"] == "active"
    finally:
        engine.dispose()


def test_superadmin_cannot_reactivate_organization_without_valid_subscription():
    from app.api.platform_admin import OrganizationStatusIn, set_organization_status

    engine = _db()
    try:
        with Session(engine) as db:
            root = User(email="root-lifecycle@example.test", full_name="Root", password_hash="x",
                        platform_role="root_superadmin")
            org = Organization(name="Suspended Tenant", slug="suspended-tenant", is_active=False)
            db.add_all([root, org]); db.commit()
            with pytest.raises(HTTPException) as exc:
                set_organization_status(org.id, OrganizationStatusIn(
                    is_active=True, reason="Restore customer access"
                ), root, db)
            assert exc.value.status_code == 409
            assert db.get(Organization, org.id).is_active is False
    finally:
        engine.dispose()


def test_newest_subscription_state_cannot_fall_back_to_older_active_contract():
    from app.services.organization_access import resolve_organization_access

    engine = _db()
    try:
        with Session(engine) as db:
            actor = User(email="latest-contract@example.test", full_name="Admin", password_hash="x")
            org = Organization(name="Latest Contract Tenant", slug="latest-contract-tenant")
            plan = SubscriptionPlan(code="latest-contract", name="Latest Contract", amount=0,
                                    currency="KES", interval="monthly", entitlements={}, is_active=True)
            db.add_all([actor, org, plan]); db.flush()
            now = datetime.now(timezone.utc)
            db.add(OrganizationSubscription(
                organization_id=org.id, plan_id=plan.id, status="active", amount=0,
                currency="KES", billing_interval="monthly",
                starts_at=now-timedelta(days=10), ends_at=now+timedelta(days=20),
                created_by=actor.id,
            ))
            db.flush()
            db.add(OrganizationSubscription(
                organization_id=org.id, plan_id=plan.id, status="canceled", amount=0,
                currency="KES", billing_interval="monthly", created_by=actor.id,
            ))
            db.flush()
            state = resolve_organization_access(db, org.id)
            assert state["allowed"] is False
            assert state["state"] == "subscription_canceled"
    finally:
        engine.dispose()
