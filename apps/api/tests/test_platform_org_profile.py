from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.database import Base
from app.core.models import AuditEvent, Branch, Membership, Organization, User
from app.core.platform_catalog_models import PlatformModule, PlatformProduct, TenantEntitlement
from app.core.platform_commerce_models import OrganizationSubscription, SubscriptionPayment, SubscriptionPlan
from app.api.platform_admin import get_platform_organization


def test_superadmin_read_only_organization_profile_is_scoped_to_requested_tenant():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, Membership.__table__, Branch.__table__,
        AuditEvent.__table__, SubscriptionPlan.__table__, OrganizationSubscription.__table__,
        SubscriptionPayment.__table__, PlatformProduct.__table__, PlatformModule.__table__,
        TenantEntitlement.__table__,
    ])
    try:
        with Session(engine) as db:
            root = User(email="root-profile@example.test", full_name="Root", password_hash="x",
                        platform_role="root_superadmin")
            owner_a = User(email="owner-a@example.test", full_name="Owner A", password_hash="x")
            admin_a = User(email="admin-a@example.test", full_name="Admin A", password_hash="x")
            member_b = User(email="member-b@example.test", full_name="Member B", password_hash="x")
            db.add_all([root, owner_a, admin_a, member_b])
            db.flush()
            org_a = Organization(name="Tenant A", slug="tenant-a-profile", owner_user_id=owner_a.id)
            org_b = Organization(name="Tenant B", slug="tenant-b-profile", owner_user_id=member_b.id)
            db.add_all([org_a, org_b])
            db.flush()
            db.add_all([
                Membership(user_id=owner_a.id, organization_id=org_a.id, role="org_admin", is_active=True),
                Membership(user_id=admin_a.id, organization_id=org_a.id, role="org_admin", is_active=True),
                Membership(user_id=member_b.id, organization_id=org_b.id, role="org_admin", is_active=True),
                Branch(id="branch-a-profile", organization_id=org_a.id, code="HQ", name="A HQ"),
                Branch(id="branch-b-profile", organization_id=org_b.id, code="HQ", name="B HQ"),
                AuditEvent(actor_user_id=admin_a.id, organization_id=org_a.id, action="tenant.a.event",
                           resource_type="test", resource_id="a"),
                AuditEvent(actor_user_id=member_b.id, organization_id=org_b.id, action="tenant.b.secret",
                           resource_type="test", resource_id="b"),
            ])
            db.commit()
            profile = get_platform_organization(org_a.id, user=root, db=db)
            assert profile["name"] == "Tenant A"
            assert profile["owner"]["email"] == "owner-a@example.test"
            assert {item["email"] for item in profile["members"]} == {
                "owner-a@example.test", "admin-a@example.test"
            }
            assert [item["name"] for item in profile["branches"]] == ["A HQ"]
            assert [item["action"] for item in profile["activity"]] == ["tenant.a.event"]
            assert "tenant.b.secret" not in {item["action"] for item in profile["activity"]}
            assert "member-b@example.test" not in {item["email"] for item in profile["members"]}
            assert not hasattr(profile, "update")
    finally:
        engine.dispose()
