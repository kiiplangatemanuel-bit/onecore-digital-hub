from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.database import Base
from app.core.models import (
    AuditEvent, Branch, Membership, Organization, OrganizationRolePermission,
    Record, User,
)
from app.core.platform_catalog_models import TenantEntitlement
from app.core.platform_commerce_models import OrganizationSubscription, SubscriptionPlan
from app.services.organization_provisioning import provision_organization


def test_organization_provisioning_is_idempotent_and_tenant_scoped():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, Membership.__table__, Branch.__table__,
        OrganizationRolePermission.__table__, Record.__table__, AuditEvent.__table__,
        TenantEntitlement.__table__, SubscriptionPlan.__table__,
        OrganizationSubscription.__table__,
    ])
    try:
        with Session(engine) as db:
            owner = User(
                email="owner@provisioning.test", full_name="Tenant Owner",
                password_hash="test-hash", is_active=False, platform_role="customer",
            )
            org = Organization(
                name="Provisioning Tenant", slug="provisioning-tenant",
                owner_user_id=None, is_active=False,
            )
            db.add_all([owner, org])
            db.flush()
            org.owner_user_id = owner.id
            membership = Membership(
                user_id=owner.id, organization_id=org.id,
                role="org_admin", branch_scope="*", is_active=True,
            )
            plan = SubscriptionPlan(
                code="bos-starter-test", name="BOS Starter",
                amount=Decimal("2500"), currency="KES", interval="monthly",
                entitlements={
                    "modules": ["finance", "billing"],
                    "solution_categories": ["finance-accounting"],
                },
                is_active=True,
            )
            db.add_all([membership, plan])
            db.flush()
            now = datetime.now(timezone.utc)
            subscription = OrganizationSubscription(
                organization_id=org.id, plan_id=plan.id, status="active",
                amount=Decimal("2500"), currency="KES", billing_interval="monthly",
                commercial_snapshot={
                    "schema_version": 1, "solution_categories": ["finance-accounting"],
                    "capability_keys": ["finance", "billing"],
                },
                starts_at=now, ends_at=now + timedelta(days=30),
                created_by=owner.id,
            )
            # A manual entitlement is an explicit administrator override and
            # must not be overwritten by plan provisioning.
            manual_finance = TenantEntitlement(
                organization_id=org.id, entitlement_key="finance",
                enabled=False, source="manual", reason="Manually suspended",
                created_by_user_id=owner.id,
            )
            db.add_all([subscription, manual_finance])
            db.commit()

            first = provision_organization(db, org.id, owner.id)
            db.flush()
            first_branch_id = first["default_branch"]["id"]
            branch_count = db.query(Branch).filter_by(organization_id=org.id).count()
            permission_count = db.query(OrganizationRolePermission).filter_by(organization_id=org.id).count()
            entitlement_count = db.query(TenantEntitlement).filter_by(organization_id=org.id).count()
            marker_count = db.query(Record).filter_by(
                organization_id=org.id, record_type="organization_provisioning"
            ).count()
            db.commit()

            second = provision_organization(db, org.id, owner.id)
            db.flush()
            assert second["default_branch"]["id"] == first_branch_id
            assert db.query(Branch).filter_by(organization_id=org.id).count() == branch_count == 1
            assert db.query(Membership).filter_by(
                organization_id=org.id, user_id=owner.id, role="org_admin"
            ).count() == 1
            assert db.query(OrganizationRolePermission).filter_by(
                organization_id=org.id
            ).count() == permission_count
            assert db.query(TenantEntitlement).filter_by(
                organization_id=org.id
            ).count() == entitlement_count
            assert db.query(Record).filter_by(
                organization_id=org.id, record_type="organization_provisioning"
            ).count() == marker_count == 1
            assert db.query(TenantEntitlement).filter_by(
                organization_id=org.id, entitlement_key="finance"
            ).one().enabled is False
            assert db.query(TenantEntitlement).filter_by(
                organization_id=org.id, entitlement_key="billing"
            ).one().source == "plan"
            assert second["completed"] is True
    finally:
        engine.dispose()


def test_provisioning_rejects_wrong_owner_or_missing_active_subscription():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, Membership.__table__, Branch.__table__,
        OrganizationRolePermission.__table__, Record.__table__, AuditEvent.__table__,
        TenantEntitlement.__table__, SubscriptionPlan.__table__,
        OrganizationSubscription.__table__,
    ])
    try:
        with Session(engine) as db:
            owner = User(email="owner@invalid.test", full_name="Owner", password_hash="hash")
            other = User(email="other@invalid.test", full_name="Other", password_hash="hash")
            org = Organization(name="Invalid Tenant", slug="invalid-tenant")
            db.add_all([owner, other, org])
            db.flush()
            org.owner_user_id = owner.id
            db.commit()
            import pytest
            with pytest.raises(ValueError, match="owner"):
                provision_organization(db, org.id, other.id)
            with pytest.raises(ValueError, match="active subscription"):
                provision_organization(db, org.id, owner.id)
            assert db.query(Branch).filter_by(organization_id=org.id).count() == 0
    finally:
        engine.dispose()


def test_plan_entitlements_extend_on_renewal_and_removed_grants_are_disabled():
    from app.services.organization_provisioning import sync_subscription_entitlements

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, TenantEntitlement.__table__,
        SubscriptionPlan.__table__, OrganizationSubscription.__table__,
    ])
    try:
        with Session(engine) as db:
            owner = User(email="renewal@provisioning.test", full_name="Owner", password_hash="hash")
            org = Organization(name="Renewal Tenant", slug="renewal-tenant")
            db.add_all([owner, org]); db.flush()
            plan = SubscriptionPlan(
                code="renewed-plan", name="Renewed Plan", amount=Decimal("2500"),
                currency="KES", interval="monthly",
                entitlements={"modules": ["finance"], "solution_categories": ["finance-accounting"]},
                is_active=True,
            )
            db.add(plan); db.flush()
            now = datetime.now(timezone.utc)
            new_end = now + timedelta(days=60)
            subscription = OrganizationSubscription(
                organization_id=org.id, plan_id=plan.id, status="active",
                amount=Decimal("2500"), currency="KES", billing_interval="monthly",
                commercial_snapshot={"capability_keys": ["finance"], "solution_categories": ["finance-accounting"]},
                starts_at=now, ends_at=new_end, created_by=owner.id,
            )
            db.add_all([
                subscription,
                TenantEntitlement(
                    organization_id=org.id, entitlement_key="finance", enabled=True,
                    source="plan", reason="Old term", starts_at=now - timedelta(days=30),
                    expires_at=now - timedelta(days=1), created_by_user_id=owner.id,
                ),
                TenantEntitlement(
                    organization_id=org.id, entitlement_key="old-module", enabled=True,
                    source="plan", reason="Removed capability", expires_at=new_end,
                    created_by_user_id=owner.id,
                ),
                TenantEntitlement(
                    organization_id=org.id, entitlement_key="manual-feature", enabled=False,
                    source="manual", reason="Administrator override", created_by_user_id=owner.id,
                ),
            ])
            db.flush()
            keys = sync_subscription_entitlements(db, subscription, plan, owner.id)
            db.flush()
            finance = db.query(TenantEntitlement).filter_by(
                organization_id=org.id, entitlement_key="finance"
            ).one()
            removed = db.query(TenantEntitlement).filter_by(
                organization_id=org.id, entitlement_key="old-module"
            ).one()
            manual = db.query(TenantEntitlement).filter_by(
                organization_id=org.id, entitlement_key="manual-feature"
            ).one()
            assert keys == ["finance", "finance-accounting"]
            assert finance.expires_at == new_end and finance.enabled is True
            assert removed.enabled is False
            assert manual.enabled is False and manual.source == "manual"
    finally:
        engine.dispose()
