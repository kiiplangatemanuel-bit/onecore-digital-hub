from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api.workspace_access import OrganizationProfileUpdateIn, get_organization_profile, update_organization_profile
from app.core.database import Base
from app.core.models import AuditEvent, Membership, Organization, User
from app.core.security import hash_password


def _engine():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, Membership.__table__, AuditEvent.__table__,
    ])
    return engine


def test_organization_admin_can_enable_and_disable_tenant_mfa_with_audit():
    engine = _engine()
    try:
        with Session(engine) as db:
            user = User(email="admin@example.com", full_name="Org Admin", password_hash=hash_password("password"))
            db.add(user)
            db.flush()
            organization = Organization(name="Tenant", slug="tenant", owner_user_id=user.id)
            db.add(organization)
            db.flush()
            membership = Membership(user_id=user.id, organization_id=organization.id, role="org_admin", is_active=True)
            db.add(membership)
            db.commit()

            assert get_organization_profile(membership, db)["mfa_required"] is False
            enabled = update_organization_profile(
                OrganizationProfileUpdateIn(mfa_required=True), membership, user, db
            )
            assert enabled["mfa_required"] is True
            assert db.query(AuditEvent).filter_by(
                organization_id=organization.id,
                action="workspace.organization_security_setting_updated",
            ).count() == 1

            disabled = update_organization_profile(
                OrganizationProfileUpdateIn(mfa_required=False), membership, user, db
            )
            assert disabled["mfa_required"] is False
            assert db.query(AuditEvent).filter_by(
                organization_id=organization.id,
                action="workspace.organization_security_setting_updated",
            ).count() == 2
    finally:
        engine.dispose()


def test_non_admin_cannot_change_organization_mfa_policy():
    engine = _engine()
    try:
        with Session(engine) as db:
            user = User(email="staff@example.com", full_name="Staff", password_hash=hash_password("password"))
            db.add(user)
            db.flush()
            organization = Organization(name="Tenant", slug="tenant-staff", owner_user_id=user.id)
            db.add(organization)
            db.flush()
            membership = Membership(user_id=user.id, organization_id=organization.id, role="staff", is_active=True)
            db.add(membership)
            db.commit()

            try:
                update_organization_profile(
                    OrganizationProfileUpdateIn(mfa_required=True), membership, user, db
                )
            except HTTPException as exc:
                assert exc.status_code == 403
            else:
                raise AssertionError("Non-admin member unexpectedly changed the organization MFA policy")
    finally:
        engine.dispose()

def test_organization_mfa_setting_is_scoped_to_the_active_tenant_membership():
    engine = _engine()
    try:
        with Session(engine) as db:
            user = User(email="multi-tenant-admin@example.com", full_name="Tenant Admin", password_hash=hash_password("password"))
            db.add(user)
            db.flush()
            first = Organization(name="First Tenant", slug="first-tenant", owner_user_id=user.id)
            second = Organization(name="Second Tenant", slug="second-tenant", owner_user_id=user.id)
            db.add_all([first, second])
            db.flush()
            first_membership = Membership(user_id=user.id, organization_id=first.id, role="org_admin", is_active=True)
            db.add(first_membership)
            db.add(Membership(user_id=user.id, organization_id=second.id, role="staff", is_active=True))
            db.commit()

            update_organization_profile(
                OrganizationProfileUpdateIn(mfa_required=True), first_membership, user, db
            )

            db.refresh(first)
            db.refresh(second)
            assert first.mfa_required is True
            assert second.mfa_required is False
    finally:
        engine.dispose()

def test_organization_mfa_ignores_inactive_memberships_and_inactive_organizations():
    from app.core.security import organization_requires_mfa

    engine = _engine()
    try:
        with Session(engine) as db:
            user = User(
                email="inactive-member@example.com",
                full_name="Inactive Member",
                password_hash=hash_password("password"),
            )
            db.add(user)
            db.flush()
            organization = Organization(
                name="Policy Tenant",
                slug="policy-tenant-inactive-check",
                owner_user_id=user.id,
                mfa_required=True,
                is_active=True,
            )
            db.add(organization)
            db.flush()
            membership = Membership(
                user_id=user.id,
                organization_id=organization.id,
                role="staff",
                is_active=False,
            )
            db.add(membership)
            db.commit()

            assert organization_requires_mfa(db, user.id) is False

            membership.is_active = True
            db.commit()
            assert organization_requires_mfa(db, user.id) is True

            organization.is_active = False
            db.commit()
            assert organization_requires_mfa(db, user.id) is False
    finally:
        engine.dispose()
