from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.database import Base
from app.core.models import AuditEvent, Membership, Organization, User
from app.api.workspace_access import (
    OrganizationProfileUpdateIn,
    get_organization_profile,
    update_organization_profile,
    get_organization_audit,
)


def _database():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, Membership.__table__, AuditEvent.__table__,
    ])
    return engine


def test_organization_admin_can_read_and_update_profile_with_audit():
    engine = _database()
    try:
        with Session(engine) as db:
            user = User(email="org-admin@example.test", full_name="Org Admin", password_hash="x")
            other = User(email="other@example.test", full_name="Other", password_hash="x")
            db.add_all([user, other])
            db.flush()
            org = Organization(name="Old Name", slug="profile-edit-test", owner_user_id=user.id)
            other_org = Organization(name="Other Tenant", slug="other-profile-edit-test", owner_user_id=other.id)
            db.add_all([org, other_org])
            db.flush()
            membership = Membership(user_id=user.id, organization_id=org.id, role="org_admin", is_active=True)
            db.add(membership)
            db.commit()

            scope = SimpleNamespace(organization_id=org.id, role="org_admin")
            profile = get_organization_profile(membership=scope, db=db)
            assert profile["name"] == "Old Name"
            updated = update_organization_profile(
                OrganizationProfileUpdateIn(name="New Name", industry="education",
                                             country="KE", currency="KES",
                                             timezone="Africa/Nairobi"),
                membership=scope, user=user, db=db,
            )
            assert updated["name"] == "New Name"
            assert updated["industry"] == "education"
            assert updated["updated"] is True
            assert db.get(Organization, other_org.id).name == "Other Tenant"
            event = db.query(AuditEvent).filter_by(
                organization_id=org.id, action="workspace.organization_profile_updated"
            ).one()
            assert event.actor_user_id == user.id
            assert "Old Name" in event.detail and "New Name" in event.detail
    finally:
        engine.dispose()


def test_non_admin_cannot_update_organization_profile():
    engine = _database()
    try:
        with Session(engine) as db:
            user = User(email="staff@example.test", full_name="Staff", password_hash="x")
            db.add(user)
            db.flush()
            org = Organization(name="Tenant", slug="profile-nonadmin-test", owner_user_id=user.id)
            db.add(org)
            db.flush()
            scope = SimpleNamespace(organization_id=org.id, role="staff")
            with pytest.raises(HTTPException) as denied:
                update_organization_profile(
                    OrganizationProfileUpdateIn(name="Unauthorized Change"),
                    membership=scope, user=user, db=db,
                )
            assert denied.value.status_code == 403
            assert db.get(Organization, org.id).name == "Tenant"
    finally:
        engine.dispose()


def test_organization_profile_rejects_invalid_timezone_and_blank_fields():
    with pytest.raises(ValueError):
        OrganizationProfileUpdateIn(timezone="Not/A_Real_Zone")
    with pytest.raises(ValueError):
        OrganizationProfileUpdateIn(name="   ")

    engine = _database()
    try:
        with Session(engine) as db:
            user = User(email="admin-empty@example.test", full_name="Admin", password_hash="x")
            db.add(user)
            db.flush()
            org = Organization(name="Tenant", slug="profile-empty-test", owner_user_id=user.id)
            db.add(org)
            db.flush()
            scope = SimpleNamespace(organization_id=org.id, role="org_admin")
            with pytest.raises(HTTPException) as rejected:
                update_organization_profile(
                    OrganizationProfileUpdateIn(), membership=scope, user=user, db=db,
                )
            assert rejected.value.status_code == 422
    finally:
        engine.dispose()

def test_organization_admin_audit_history_is_read_only_and_tenant_scoped():
    engine = _database()
    try:
        with Session(engine) as db:
            user = User(email="audit-admin@example.test", full_name="Audit Admin", password_hash="x")
            other = User(email="audit-other@example.test", full_name="Other", password_hash="x")
            db.add_all([user, other]); db.flush()
            org = Organization(name="Audit Tenant", slug="audit-tenant", owner_user_id=user.id)
            other_org = Organization(name="Other Audit Tenant", slug="other-audit-tenant", owner_user_id=other.id)
            db.add_all([org, other_org]); db.flush()
            membership = Membership(user_id=user.id, organization_id=org.id, role="org_admin", is_active=True)
            db.add(membership)
            db.add_all([
                AuditEvent(actor_user_id=user.id, organization_id=org.id, action="member.updated",
                           resource_type="membership", resource_id="1", detail="Role updated"),
                AuditEvent(actor_user_id=user.id, organization_id=org.id, action="branch.created",
                           resource_type="branch", resource_id="branch-a", detail="Branch created"),
                AuditEvent(actor_user_id=other.id, organization_id=other_org.id, action="secret.changed",
                           resource_type="organization", resource_id=str(other_org.id), detail="Other tenant event"),
            ])
            db.commit()
            scope = SimpleNamespace(organization_id=org.id, role="org_admin")
            rows = get_organization_audit(
                limit=100, offset=0, action=None, resource_type=None, membership=scope, db=db,
            )
            assert {row["action"] for row in rows} == {"member.updated", "branch.created"}
            filtered = get_organization_audit(
                limit=100, offset=0, action="branch.created", resource_type="branch",
                membership=scope, db=db,
            )
            assert len(filtered) == 1 and filtered[0]["resource_id"] == "branch-a"
            with pytest.raises(HTTPException) as denied:
                get_organization_audit(
                    limit=100, offset=0, action=None, resource_type=None,
                    membership=SimpleNamespace(organization_id=org.id, role="branch_admin"), db=db,
                )
            assert denied.value.status_code == 403
    finally:
        engine.dispose()
