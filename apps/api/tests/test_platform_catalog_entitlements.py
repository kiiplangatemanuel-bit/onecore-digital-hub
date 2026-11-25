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
                                          reason="Approved update", is_current=True, approval_status="approved", approved_by_user_id=actor.id, approved_at=datetime.now(timezone.utc), approval_reason="Independent approval", created_by_user_id=actor.id)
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


def test_category_level_price_is_a_valid_publication_price_for_every_mapped_capability():
    from app.api.platform_admin import _category_priced_module_keys, _module_publication_blocker
    from app.core.platform_solution_models import (
        PlatformSolutionCategory, PlatformSolutionCapability, PlatformSolutionCategoryPrice,
    )
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, PlatformProduct.__table__, PlatformModule.__table__,
        PlatformSolutionCategory.__table__, PlatformSolutionCapability.__table__,
        PlatformSolutionCategoryPrice.__table__,
    ])
    try:
        with Session(engine) as db:
            actor = User(email="catalogue-price@example.test", full_name="Catalogue Admin", password_hash="x")
            product = PlatformProduct(product_key="onecore-test", name="OneCore", status="active")
            db.add_all([actor, product]); db.flush()
            module = PlatformModule(product_id=product.id, module_key="finance", name="Finance", status="development", metadata_json={})
            category = PlatformSolutionCategory(category_key="finance-accounting", name="Finance & Accounting", status="active")
            db.add_all([module, category]); db.flush()
            db.add(PlatformSolutionCapability(category_id=category.id, module_key="finance", is_required=True))
            db.add(PlatformSolutionCategoryPrice(
                category_id=category.id, version=1, monthly_amount=300, annual_amount=3000,
                currency="KES", is_current=True, approval_status="approved", approved_by_user_id=actor.id, approved_at=datetime.now(timezone.utc), approval_reason="Independent approval", effective_from=datetime.now(timezone.utc)-timedelta(days=1),
                created_by_user_id=actor.id, change_reason="Approved category package price",
            ))
            db.flush()
            priced = _category_priced_module_keys(db)
            assert priced == {"finance"}
            assert _module_publication_blocker(module, set(), priced) is None
            assert _module_publication_blocker(module, set(), set()) == "Customer registration pricing is not enabled"
    finally:
        engine.dispose()


def test_bos_category_price_requires_independent_checker_before_publication():
    from fastapi import HTTPException
    from app.api.platform_admin import (
        CategoryPriceDraftIn, CategoryPriceEditIn, PublicationDecisionIn,
        create_solution_category_price, edit_solution_category_price, approve_solution_category_price,
        _category_priced_module_keys,
    )
    from app.api.solution_catalog import list_solution_categories
    from app.core.models import AuditEvent
    from app.core.platform_solution_models import (
        PlatformSolutionCategory, PlatformSolutionCapability, PlatformSolutionCategoryPrice,
    )

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, AuditEvent.__table__, PlatformProduct.__table__, PlatformModule.__table__,
        PlatformSolutionCategory.__table__, PlatformSolutionCapability.__table__,
        PlatformSolutionCategoryPrice.__table__,
    ])
    try:
        with Session(engine) as db:
            maker = User(email="price-maker@example.test", full_name="Price Maker",
                         password_hash="x", platform_role="platform_admin")
            checker = User(email="price-checker@example.test", full_name="Price Checker",
                           password_hash="x", platform_role="release_manager")
            product = PlatformProduct(product_key="bos-price-test", name="BOS", status="active")
            db.add_all([maker, checker, product])
            db.flush()
            category = PlatformSolutionCategory(category_key="finance-accounting",
                name="Finance & Accounting", status="active")
            db.add(category)
            db.flush()
            for key in ("finance", "billing"):
                module = PlatformModule(product_id=product.id, module_key=key, name=key.title(), status="active")
                db.add(module)
                db.flush()
                db.add(PlatformSolutionCapability(category_id=category.id, module_key=key, is_required=True))
            db.commit()

            starts = datetime.now(timezone.utc) - timedelta(minutes=1)
            created = create_solution_category_price(CategoryPriceDraftIn(
                category_key="finance-accounting", monthly_amount=3500, annual_amount=35000,
                effective_from=starts, reason="Owner-approved Finance & Accounting price"),
                maker, db)
            price_id = created["id"]
            assert created["version"] == 1
            assert created["approval_status"] == "pending_approval"
            edited = edit_solution_category_price(price_id, CategoryPriceEditIn(
                monthly_amount=3500, annual_amount=35000, effective_from=starts,
                reason="Confirmed monthly and annual amounts"), maker, db)
            assert edited["version"] == 1
            assert edited["change_reason"] == "Confirmed monthly and annual amounts"
            assert _category_priced_module_keys(db) == set()
            public_before = {row["key"]: row for row in list_solution_categories(db)}
            assert public_before["finance-accounting"]["category_price"] is None

            with pytest.raises(HTTPException) as self_approval:
                approve_solution_category_price(price_id, PublicationDecisionIn(reason="Attempted self approval"), maker, db)
            assert self_approval.value.status_code == 403

            approved = approve_solution_category_price(
                price_id, PublicationDecisionIn(reason="Verified pricing and effective date"), checker, db)
            assert approved["approval_status"] == "approved"
            assert approved["approved_by_user_id"] == checker.id
            assert approved["approved_at"] is not None
            assert approved["approval_reason"] == "Verified pricing and effective date"
            assert approved["version"] == 1
            assert _category_priced_module_keys(db) == {"finance", "billing"}
            public_after = {row["key"]: row for row in list_solution_categories(db)}
            assert public_after["finance-accounting"]["category_price"]["monthly_amount"] == "3500.00"
            assert db.query(AuditEvent).filter(
                AuditEvent.action == "platform.solution_category_price.approved"
            ).count() == 1
    finally:
        engine.dispose()
