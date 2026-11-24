from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api.platform_admin import ProductIn, ModuleIn, TenantEntitlementIn, tenant_entitlement_state
from app.core.database import Base
from app.core.models import User, Organization
from app.core.platform_catalog_models import PlatformProduct, PlatformModule, PlatformGlobalConfig, TenantEntitlement
from app.core.platform_commerce_models import SubscriptionPlan, OrganizationSubscription


def test_product_and_module_payloads_validate_keys_and_dependencies():
    product = ProductIn(product_key="school-os", name="School OS", status="active")
    assert product.product_key == "school-os"
    with pytest.raises(ValidationError):
        ProductIn(product_key="Invalid Key", name="Invalid")
    with pytest.raises(ValidationError):
        ModuleIn(product_id=1, module_key="bad key", name="Invalid")


def test_tenant_entitlement_requires_timezone_aware_valid_window():
    now = datetime.now(timezone.utc)
    with pytest.raises(ValidationError):
        TenantEntitlementIn(entitlement_key="hospital.billing", enabled=True,
                            reason="Approved exception", starts_at=now.replace(tzinfo=None))
    with pytest.raises(ValidationError):
        TenantEntitlementIn(entitlement_key="hospital.billing", enabled=True,
                            reason="Approved exception", starts_at=now,
                            expires_at=now - timedelta(minutes=1))


def test_effective_tenant_entitlement_plan_then_override_then_expiry():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, SubscriptionPlan.__table__,
        OrganizationSubscription.__table__, TenantEntitlement.__table__,
    ])
    try:
        with Session(engine) as db:
            actor = User(email="entitlement-admin@example.test", full_name="Admin", password_hash="x")
            org = Organization(name="Tenant", slug="tenant-entitlement-test", owner_user_id=None)
            db.add_all([actor, org]); db.flush()
            plan = SubscriptionPlan(code="entitlement-test", name="Test", amount=0, currency="KES",
                                    interval="monthly", entitlements={"hospital.billing": True, "modules": ["school"]}, is_active=True)
            db.add(plan); db.flush()
            subscription = OrganizationSubscription(
                organization_id=org.id, plan_id=plan.id, status="active", amount=0, currency="KES",
                billing_interval="monthly", starts_at=datetime.now(timezone.utc)-timedelta(days=1),
                ends_at=datetime.now(timezone.utc)+timedelta(days=1), created_by=actor.id,
            )
            db.add(subscription); db.flush()
            assert tenant_entitlement_state(db, org.id, "hospital.billing")["enabled"] is True
            assert tenant_entitlement_state(db, org.id, "school")["enabled"] is True
            override = TenantEntitlement(
                organization_id=org.id, entitlement_key="hospital.billing", enabled=False,
                source="manual", reason="Suspended by review", created_by_user_id=actor.id,
            )
            db.add(override); db.flush()
            assert tenant_entitlement_state(db, org.id, "hospital.billing")["enabled"] is False
            override.enabled = True
            override.expires_at = datetime.now(timezone.utc)-timedelta(seconds=1)
            db.flush()
            assert tenant_entitlement_state(db, org.id, "hospital.billing")["enabled"] is False
            assert tenant_entitlement_state(db, 99999, "hospital.billing")["enabled"] is False
    finally:
        engine.dispose()


def test_global_configuration_versions_are_append_only_records():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[User.__table__, PlatformGlobalConfig.__table__])
    try:
        with Session(engine) as db:
            actor = User(email="config-admin@example.test", full_name="Admin", password_hash="x")
            db.add(actor); db.flush()
            first = PlatformGlobalConfig(config_key="regional.defaults", version=1, value={"currency": "KES"},
                                         reason="Initial defaults", is_current=False, created_by_user_id=actor.id)
            second = PlatformGlobalConfig(config_key="regional.defaults", version=2, value={"currency": "KES", "timezone": "Africa/Nairobi"},
                                          reason="Approved update", is_current=True, created_by_user_id=actor.id)
            db.add_all([first, second]); db.commit()
            assert db.query(PlatformGlobalConfig).filter_by(config_key="regional.defaults").count() == 2
            assert db.query(PlatformGlobalConfig).filter_by(config_key="regional.defaults", is_current=True).one().version == 2
    finally:
        engine.dispose()


def test_unpublished_catalog_modules_are_not_assignable_at_runtime():
    from app.core.tenancy import _catalog_module_available

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[PlatformProduct.__table__, PlatformModule.__table__])
    try:
        with Session(engine) as db:
            product = PlatformProduct(product_key="test-suite", name="Test Suite", status="active")
            db.add(product); db.flush()
            module = PlatformModule(product_id=product.id, module_key="test-suite.billing",
                                    name="Billing", status="draft")
            db.add(module); db.flush()
            assert _catalog_module_available(db, module.module_key) == (False, None)
            module.status = "active"
            assert _catalog_module_available(db, module.module_key) == (True, "test-suite")
            product.status = "disabled"
            assert _catalog_module_available(db, module.module_key) == (False, None)
    finally:
        engine.dispose()


def test_marking_module_in_development_publishes_global_notice_and_keeps_module_unavailable():
    from fastapi import HTTPException
    from app.api.platform_admin import mark_module_in_development
    from app.core.models import AuditEvent, SystemNotice, NoticeDismissal
    from app.core.tenancy import _catalog_module_available

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, AuditEvent.__table__, SystemNotice.__table__, NoticeDismissal.__table__,
        PlatformProduct.__table__, PlatformModule.__table__,
    ])
    try:
        with Session(engine) as db:
            actor = User(email="module-release-admin@example.test", full_name="Release Admin", password_hash="x")
            recipient = User(email="module-release-user@example.test", full_name="Customer User", password_hash="x")
            db.add_all([actor, recipient])
            db.flush()
            product = PlatformProduct(product_key="development-suite", name="Development Suite", status="active")
            db.add(product)
            db.flush()
            module = PlatformModule(product_id=product.id, module_key="development-suite.payroll",
                                    name="Payroll", description="Employee and payroll management",
                                    status="draft", metadata_json={})
            db.add(module)
            db.flush()

            result = mark_module_in_development(module.id, actor, db)

            db.refresh(module)
            notice = db.get(SystemNotice, result["notice_id"])
            assert module.status == "development"
            assert result["notice_status"] == "published"
            assert result["audience"] == "all_authenticated_users"
            assert notice.organization_id is None
            assert notice.status == "published"
            assert notice.audience == {}
            assert notice.title == "Payroll is in development"
            from app.api.platform_routes import active_notices
            assert any(item["id"] == notice.id for item in active_notices(actor, None, db))
            assert any(item["id"] == notice.id for item in active_notices(recipient, None, db))
            assert _catalog_module_available(db, module.module_key) == (False, None)
            assert db.query(AuditEvent).filter(
                AuditEvent.action == "platform.module_marked_in_development"
            ).count() == 1
            assert db.query(AuditEvent).filter(
                AuditEvent.action == "platform.module_development_notice_published"
            ).count() == 1

            with pytest.raises(HTTPException) as duplicate:
                mark_module_in_development(module.id, actor, db)
            assert duplicate.value.status_code == 409
    finally:
        engine.dispose()


def _entitlement_test_db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, SubscriptionPlan.__table__,
        OrganizationSubscription.__table__, TenantEntitlement.__table__,
        PlatformModule.__table__, PlatformProduct.__table__,
    ])
    return engine


def test_manual_grant_cannot_bypass_missing_or_expired_subscription():
    from app.services.entitlement_service import resolve_tenant_entitlement

    engine = _entitlement_test_db()
    try:
        with Session(engine) as db:
            actor = User(email="manual-gate@example.test", full_name="Admin", password_hash="x")
            org = Organization(name="Tenant", slug="manual-gate-tenant", owner_user_id=None)
            db.add_all([actor, org]); db.flush()
            db.add(TenantEntitlement(
                organization_id=org.id, entitlement_key="finance", enabled=True,
                source="manual", reason="Temporary grant", created_by_user_id=actor.id,
            ))
            db.flush()
            state = resolve_tenant_entitlement(db, org.id, "finance")
            assert state["enabled"] is False
            assert state["source"] == "no_active_subscription"

            plan = SubscriptionPlan(code="manual-gate", name="Gate", amount=0, currency="KES",
                                    interval="monthly", entitlements={}, is_active=True)
            db.add(plan); db.flush()
            db.add(OrganizationSubscription(
                organization_id=org.id, plan_id=plan.id, status="active", amount=0,
                currency="KES", billing_interval="monthly",
                starts_at=datetime.now(timezone.utc)-timedelta(days=3),
                ends_at=datetime.now(timezone.utc)-timedelta(seconds=1),
                created_by=actor.id,
            ))
            db.flush()
            state = resolve_tenant_entitlement(db, org.id, "finance")
            assert state["enabled"] is False
            assert state["source"] == "subscription_outside_term"
    finally:
        engine.dispose()


def test_manual_override_extends_feature_set_only_within_active_subscription():
    from app.services.entitlement_service import resolve_tenant_entitlement

    engine = _entitlement_test_db()
    try:
        with Session(engine) as db:
            actor = User(email="manual-active@example.test", full_name="Admin", password_hash="x")
            org = Organization(name="Tenant", slug="manual-active-tenant", owner_user_id=None)
            db.add_all([actor, org]); db.flush()
            plan = SubscriptionPlan(code="manual-active", name="Active", amount=0, currency="KES",
                                    interval="monthly", entitlements={"solution_categories": ["finance-accounting"]},
                                    is_active=True)
            db.add(plan); db.flush()
            db.add(OrganizationSubscription(
                organization_id=org.id, plan_id=plan.id, status="active", amount=0,
                currency="KES", billing_interval="monthly",
                starts_at=datetime.now(timezone.utc)-timedelta(days=1),
                ends_at=datetime.now(timezone.utc)+timedelta(days=1),
                created_by=actor.id,
            ))
            db.add(TenantEntitlement(
                organization_id=org.id, entitlement_key="people-workforce", enabled=True,
                source="manual", reason="Approved additional category", created_by_user_id=actor.id,
            ))
            db.flush()
            state = resolve_tenant_entitlement(db, org.id, "people-workforce")
            assert state["enabled"] is True
            assert state["source"] == "manual_override"
            deny = TenantEntitlement(
                organization_id=org.id, entitlement_key="finance-accounting", enabled=False,
                source="contract", reason="Contract exclusion", created_by_user_id=actor.id,
            )
            db.add(deny); db.flush()
            state = resolve_tenant_entitlement(db, org.id, "finance-accounting")
            assert state["enabled"] is False
            assert state["source"] == "contract_override"
    finally:
        engine.dispose()


def test_all_nine_bos_solution_categories_resolve_from_subscription_contract():
    from app.services.entitlement_service import resolve_tenant_entitlement

    categories = [
        "finance-accounting", "people-workforce", "inventory-supply-chain",
        "sales-customer-operations", "education-management", "healthcare-management",
        "hospitality-property", "financial-institutions", "platform-intelligence",
    ]
    engine = _entitlement_test_db()
    try:
        with Session(engine) as db:
            actor = User(email="nine-categories@example.test", full_name="Admin", password_hash="x")
            org = Organization(name="Tenant", slug="nine-category-tenant", owner_user_id=None)
            db.add_all([actor, org]); db.flush()
            plan = SubscriptionPlan(code="all-categories", name="All Categories", amount=0,
                                    currency="KES", interval="monthly",
                                    entitlements={"solution_categories": categories}, is_active=True)
            db.add(plan); db.flush()
            db.add(OrganizationSubscription(
                organization_id=org.id, plan_id=plan.id, status="active", amount=0,
                currency="KES", billing_interval="monthly",
                starts_at=datetime.now(timezone.utc)-timedelta(days=1),
                ends_at=datetime.now(timezone.utc)+timedelta(days=1),
                commercial_snapshot={"solution_categories": categories},
                created_by=actor.id,
            ))
            db.flush()
            assert all(resolve_tenant_entitlement(db, org.id, key)["enabled"] for key in categories)
    finally:
        engine.dispose()
