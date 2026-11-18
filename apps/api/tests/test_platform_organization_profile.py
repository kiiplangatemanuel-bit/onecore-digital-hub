from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api.platform_admin import get_platform_organization
from app.core.database import Base
from app.core.models import AuditEvent, Branch, Membership, Organization, User
from app.core.platform_catalog_models import PlatformModule, PlatformProduct, TenantEntitlement
from app.core.platform_commerce_models import OrganizationSubscription, SubscriptionPayment, SubscriptionPlan


def test_superadmin_organization_profile_is_read_only_and_scoped_to_requested_tenant():
    engine = create_engine("sqlite:///:memory:")
    tables = [
        User.__table__, Organization.__table__, Membership.__table__, Branch.__table__,
        AuditEvent.__table__, PlatformProduct.__table__, PlatformModule.__table__,
        TenantEntitlement.__table__, SubscriptionPlan.__table__,
        OrganizationSubscription.__table__, SubscriptionPayment.__table__,
    ]
    Base.metadata.create_all(engine, tables=tables)
    try:
        with Session(engine) as db:
            root = User(email="profile-root@example.test", full_name="Root", password_hash="x",
                        platform_role="root_superadmin")
            owner = User(email="tenant-owner@example.test", full_name="Tenant Owner", password_hash="x")
            other_owner = User(email="other-owner@example.test", full_name="Other Owner", password_hash="x")
            db.add_all([root, owner, other_owner])
            db.flush()
            org = Organization(name="Profile Tenant", slug="profile-tenant", owner_user_id=owner.id)
            other = Organization(name="Other Tenant", slug="other-tenant", owner_user_id=other_owner.id)
            db.add_all([org, other])
            db.flush()
            db.add_all([
                Membership(user_id=owner.id, organization_id=org.id, role="org_admin", is_active=True),
                Membership(user_id=other_owner.id, organization_id=other.id, role="org_admin", is_active=True),
                Branch(id="profile-branch", organization_id=org.id, code="HQ", name="Head Office",
                       address="Nairobi", is_active=True),
            ])
            product = PlatformProduct(product_key="profile-suite", name="Profile Suite", status="active")
            db.add(product)
            db.flush()
            db.add(PlatformModule(product_id=product.id, module_key="profile.records",
                                  name="Records", status="active"))
            db.add(TenantEntitlement(organization_id=org.id, entitlement_key="profile.records",
                                     enabled=True, source="manual", reason="Profile test", created_by_user_id=root.id))
            db.add(AuditEvent(organization_id=org.id, actor_user_id=owner.id,
                              action="profile.test", resource_type="organization",
                              resource_id=str(org.id), detail="Tenant-scoped event"))
            db.commit()

            result = get_platform_organization(org.id, user=root, db=db)
            assert result["name"] == "Profile Tenant"
            assert result["owner"]["email"] == "tenant-owner@example.test"
            assert result["member_count"] == 1
            assert result["branches"][0]["code"] == "HQ"
            assert result["administrators"][0]["email"] == "tenant-owner@example.test"
            assert result["modules"][0]["enabled"] is True
            assert result["effective_entitlements"][0]["key"] == "profile.records"
            assert result["activity"][0]["action"] == "profile.test"
            assert all(event["resource_id"] != str(other.id) for event in result["activity"])
            assert "is_active" in result and "created_at" in result
            # The profile handler exposes no mutation operation or write payload.
            assert not any(key in result for key in ("settings", "update", "delete", "write_permissions"))
    finally:
        engine.dispose()
