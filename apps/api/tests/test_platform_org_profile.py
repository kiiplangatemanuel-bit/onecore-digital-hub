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
            from app.main import app
            profile_path = app.openapi()["paths"]["/api/v1/admin/platform/organizations/{organization_id}"]
            assert set(profile_path) == {"get"}  # Viewing a profile does not expose profile mutation.
    finally:
        engine.dispose()


def test_public_maintenance_feed_exposes_approved_scheduled_and_active_windows_only():
    from datetime import datetime, timedelta, timezone
    from app.api.platform_admin import list_public_maintenance_notices
    from app.core.platform_operations_models import PlatformMaintenanceWindow

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[User.__table__, PlatformMaintenanceWindow.__table__])
    try:
        with Session(engine) as db:
            actor = User(email="maintenance-author@example.test", full_name="Author", password_hash="x")
            db.add(actor)
            db.flush()
            now = datetime.now(timezone.utc)
            db.add_all([
                PlatformMaintenanceWindow(title="Scheduled notice", description="Planned work",
                    mode="announcement_only", status="scheduled", scope={"services":["workspace"]},
                    timezone="Africa/Nairobi", starts_at=now+timedelta(hours=2),
                    ends_at=now+timedelta(hours=3), created_by_user_id=actor.id, reason="Planned"),
                PlatformMaintenanceWindow(title="Active notice", description="In progress",
                    mode="read_only", status="active", scope={}, timezone="Africa/Nairobi",
                    starts_at=now-timedelta(minutes=5), ends_at=now+timedelta(minutes=30),
                    created_by_user_id=actor.id, reason="Approved"),
                PlatformMaintenanceWindow(title="Unapproved", description="Awaiting approval",
                    mode="read_only", status="pending_approval", scope={}, timezone="Africa/Nairobi",
                    starts_at=now, ends_at=now+timedelta(hours=1),
                    created_by_user_id=actor.id, reason="Pending"),
                PlatformMaintenanceWindow(title="Finished", description="Ended",
                    mode="announcement_only", status="completed", scope={}, timezone="Africa/Nairobi",
                    starts_at=now-timedelta(hours=3), ends_at=now-timedelta(hours=2),
                    created_by_user_id=actor.id, reason="Done"),
            ])
            db.commit()
            result = list_public_maintenance_notices(db=db)
            assert {row["title"] for row in result} == {"Scheduled notice", "Active notice"}
    finally:
        engine.dispose()


def test_authenticated_ticket_creation_binds_account_and_tenant_membership():
    from fastapi import HTTPException
    import pytest
    from app.api.support import create_authenticated_ticket
    from app.core.models import SupportAttachment, SupportMessage, SupportTicket
    from app.core.schemas import SupportTicketCreateIn

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, Membership.__table__,
        SupportTicket.__table__, SupportMessage.__table__, SupportAttachment.__table__, AuditEvent.__table__,
    ])
    try:
        with Session(engine) as db:
            user = User(email="support-owner@example.test", full_name="Support Owner", password_hash="x")
            other = User(email="other-support@example.test", full_name="Other", password_hash="x")
            org = Organization(name="Support Tenant", slug="support-tenant-test")
            db.add_all([user, other, org])
            db.flush()
            db.add(Membership(user_id=user.id, organization_id=org.id, role="staff", is_active=True))
            db.commit()
            payload = SupportTicketCreateIn(
                subject="Workspace cannot load", category="technical",
                message="The organization workspace fails to load after login.",
                contact_name=user.full_name, contact_email=user.email, organization_id=org.id,
            )
            result = create_authenticated_ticket(payload, user=user, db=db)
            assert result["created_by_user_id"] == user.id
            assert result["organization_id"] == org.id
            assert result["messages"][0]["body"] == payload.message
            wrong_email = payload.model_copy(update={"contact_email": other.email})
            with pytest.raises(HTTPException) as denied:
                create_authenticated_ticket(wrong_email, user=user, db=db)
            assert denied.value.status_code == 422
            wrong_tenant = payload.model_copy(update={"organization_id": 99999})
            with pytest.raises(HTTPException) as tenant_denied:
                create_authenticated_ticket(wrong_tenant, user=user, db=db)
            assert tenant_denied.value.status_code == 403
    finally:
        engine.dispose()
