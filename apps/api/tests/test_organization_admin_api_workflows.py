from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import hashlib

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.database import Base, get_db
from app.core.models import (
    AuditEvent, Branch, Membership, MembershipPermissionOverride,
    Organization, OrganizationInvitation, OrganizationRolePermission, Record, User,
)
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.main import app


@pytest.fixture
def admin_api(monkeypatch):
    """Exercise real FastAPI routes against an isolated SQLite database."""
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, Membership.__table__,
        Branch.__table__, OrganizationInvitation.__table__, AuditEvent.__table__,
        MembershipPermissionOverride.__table__, OrganizationRolePermission.__table__, Record.__table__,
    ])
    db = Session(engine)
    admin = User(email="admin@tenant-a.test", full_name="Tenant A Admin", password_hash="x")
    invited = User(email="invitee@tenant-a.test", full_name="Invitee", password_hash="x")
    wrong_email = User(email="wrong@tenant-a.test", full_name="Wrong Email", password_hash="x")
    org_a = Organization(name="Tenant A", slug="tenant-a-test", owner_user_id=1)
    org_b = Organization(name="Tenant B", slug="tenant-b-test", owner_user_id=2)
    db.add_all([admin, invited, wrong_email])
    db.flush()
    org_a.owner_user_id = admin.id
    org_b.owner_user_id = invited.id
    db.add_all([org_a, org_b])
    db.flush()
    admin_membership = Membership(user_id=admin.id, organization_id=org_a.id, role="org_admin", branch_scope="*", is_active=True)
    invited_membership = Membership(user_id=invited.id, organization_id=org_a.id, role="staff", branch_scope="*", is_active=True)
    other_tenant_membership = Membership(user_id=invited.id, organization_id=org_b.id, role="org_admin", branch_scope="*", is_active=True)
    db.add_all([admin_membership, invited_membership, other_tenant_membership])
    db.flush()
    branch_a = Branch(id="tenant-a-branch", organization_id=org_a.id, code="A1", name="A Branch", is_active=True)
    branch_b = Branch(id="tenant-b-branch", organization_id=org_b.id, code="B1", name="B Branch", is_active=True)
    db.add_all([branch_a, branch_b])
    db.commit()

    state = {"user": admin, "membership": admin_membership}
    def override_db():
        try:
            yield db
        finally:
            pass
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[current_user] = lambda: state["user"]
    app.dependency_overrides[active_membership] = lambda: state["membership"]
    queued_emails = []
    monkeypatch.setattr(
        "app.services.identity_email.queue_organization_invitation_email",
        lambda **kwargs: queued_emails.append(kwargs),
    )
    client = TestClient(app)
    yield SimpleNamespace(
        client=client, db=db, state=state, queued_emails=queued_emails, admin=admin, invited=invited,
        wrong_email=wrong_email, org_a=org_a, org_b=org_b,
        admin_membership=admin_membership, invited_membership=invited_membership,
        other_tenant_membership=other_tenant_membership,
        branch_a=branch_a, branch_b=branch_b,
    )
    app.dependency_overrides.clear()
    db.close()
    engine.dispose()


def test_invitation_api_create_exact_email_accept_expiry_and_revoke(admin_api):
    api = admin_api
    created = api.client.post("/api/v1/invitations", json={
        "email": "new.member@tenant-a.test", "role": "staff",
        "branch_scope": api.branch_a.id,
    })
    assert created.status_code == 201, created.text
    invitation = api.db.query(OrganizationInvitation).filter_by(id=created.json()["id"]).one()
    assert invitation.email == "new.member@tenant-a.test"
    assert invitation.branch_scope == api.branch_a.id
    assert invitation.token_hash != api.queued_emails[0]["token"]
    assert created.json()["delivery"] == "queued"

    # The token is passed to the encrypted mail queue, never returned by the API.
    token = api.queued_emails[0]["token"]
    assert hashlib.sha256(token.encode()).hexdigest() == invitation.token_hash
    api.state["user"] = api.wrong_email
    wrong = api.client.post("/api/v1/invitations/accept", json={"token": token})
    assert wrong.status_code == 403

    api.state["user"] = User(email="new.member@tenant-a.test", full_name="New Member", password_hash="x")
    api.db.add(api.state["user"]); api.db.commit(); api.db.refresh(api.state["user"])
    accepted = api.client.post("/api/v1/invitations/accept", json={"token": token})
    assert accepted.status_code == 200, accepted.text
    member = api.db.query(Membership).filter_by(
        user_id=api.state["user"].id, organization_id=api.org_a.id,
    ).one()
    assert member.role == "staff" and member.branch_scope == api.branch_a.id
    api.db.refresh(invitation)
    assert invitation.accepted_at is not None
    assert api.client.delete(f"/api/v1/invitations/{invitation.id}").status_code == 409

    expired_token = "expired-invitation-token-" + ("y" * 20)
    expired = OrganizationInvitation(
        organization_id=api.org_a.id, email="expired@tenant-a.test", role="staff",
        branch_scope="*", token_hash=hashlib.sha256(expired_token.encode()).hexdigest(),
        expires_at=datetime.now(timezone.utc) - timedelta(minutes=1), created_by=api.admin.id,
    )
    api.db.add(expired); api.db.commit()
    api.state["user"] = User(email="expired@tenant-a.test", full_name="Expired", password_hash="x")
    api.db.add(api.state["user"]); api.db.commit()
    response = api.client.post("/api/v1/invitations/accept", json={"token": expired_token})
    assert response.status_code == 410

    revoke = api.client.post("/api/v1/invitations", json={
        "email": "revoke@tenant-a.test", "role": "viewer", "branch_scope": "*",
    })
    assert revoke.status_code == 201
    revoke_id = revoke.json()["id"]
    assert api.client.delete(f"/api/v1/invitations/{revoke_id}").status_code == 204
    revoked = api.db.get(OrganizationInvitation, revoke_id)
    assert revoked.revoked_at is not None


def test_invitation_branch_scope_rejects_another_tenants_branch(admin_api):
    response = admin_api.client.post("/api/v1/invitations", json={
        "email": "foreign-branch@tenant-a.test", "role": "staff",
        "branch_scope": admin_api.branch_b.id,
    })
    assert response.status_code == 422
    assert admin_api.db.query(OrganizationInvitation).filter_by(
        organization_id=admin_api.org_a.id, email="foreign-branch@tenant-a.test"
    ).count() == 0


def test_member_api_role_branch_scope_last_admin_and_tenant_isolation(admin_api):
    api = admin_api
    # A branch owned by tenant B cannot be assigned to tenant A's member.
    foreign = api.client.patch(f"/api/v1/members/{api.invited_membership.id}", json={
        "role": "manager", "branch_scope": api.branch_b.id, "is_active": True,
    })
    assert foreign.status_code == 422

    changed = api.client.patch(f"/api/v1/members/{api.invited_membership.id}", json={
        "role": "manager", "branch_scope": api.branch_a.id, "is_active": True,
    })
    assert changed.status_code == 200, changed.text
    assert changed.json()["role"] == "manager"
    assert changed.json()["branch_scope"] == api.branch_a.id

    # Tenant B's membership ID is not addressable through tenant A's admin context.
    hidden = api.client.patch(f"/api/v1/members/{api.other_tenant_membership.id}", json={
        "role": "viewer", "branch_scope": "*", "is_active": True,
    })
    assert hidden.status_code == 404

    last_admin = api.client.patch(f"/api/v1/members/{api.admin_membership.id}", json={
        "role": "manager", "branch_scope": "*", "is_active": True,
    })
    assert last_admin.status_code == 409


def test_member_branch_scope_rejects_inactive_duplicate_and_malformed_ids_without_mutation(admin_api):
    api = admin_api
    inactive = Branch(
        id="tenant-a-inactive", organization_id=api.org_a.id,
        code="A2", name="Inactive Branch", is_active=False,
    )
    api.db.add(inactive)
    api.db.commit()
    original_role = api.invited_membership.role
    original_scope = api.invited_membership.branch_scope

    for invalid_scope in (
        inactive.id,
        f"{api.branch_a.id},{api.branch_a.id}",
        f"{api.branch_a.id},bad;scope",
        "",
    ):
        response = api.client.patch(
            f"/api/v1/members/{api.invited_membership.id}",
            json={"role": "manager", "branch_scope": invalid_scope, "is_active": True},
        )
        assert response.status_code == 422, (invalid_scope, response.text)
        api.db.refresh(api.invited_membership)
        assert api.invited_membership.role == original_role
        assert api.invited_membership.branch_scope == original_scope


def test_member_override_api_and_unauthorized_role_denial(admin_api):
    api = admin_api
    membership_id = api.invited_membership.id
    set_deny = api.client.put(
        f"/api/v1/workspace/permissions/memberships/{membership_id}/overrides/finance.read",
        json={"allowed": False, "reason": "Finance access not approved"},
    )
    assert set_deny.status_code == 200, set_deny.text
    row = api.db.query(MembershipPermissionOverride).filter_by(
        organization_id=api.org_a.id, membership_id=membership_id,
        permission_key="finance.read",
    ).one()
    assert row.allowed is False
    assert row.updated_by == api.admin.id

    api.state["user"] = api.invited
    api.state["membership"] = api.invited_membership
    forbidden = api.client.put(
        f"/api/v1/workspace/permissions/memberships/{membership_id}/overrides/finance.read",
        json={"allowed": True, "reason": "Attempted privilege escalation"},
    )
    assert forbidden.status_code == 403
    forbidden_member_list = api.client.get("/api/v1/members")
    assert forbidden_member_list.status_code == 403


def test_invitation_list_and_profile_are_scoped_to_active_tenant_admin(admin_api):
    api = admin_api
    assert api.client.get("/api/v1/invitations").status_code == 200
    api.state["membership"] = api.other_tenant_membership
    api.state["user"] = api.invited
    # Tenant B admin sees only tenant B records, not tenant A's invitation/member data.
    members = api.client.get("/api/v1/members")
    assert members.status_code == 200
    assert all(item["user_id"] != api.admin.id for item in members.json())
    invitations = api.client.get("/api/v1/invitations")
    assert invitations.status_code == 200
    assert all(item["email"] != "new.member@tenant-a.test" for item in invitations.json())



def test_profile_api_is_tenant_scoped_and_non_admin_requests_are_denied(admin_api):
    api = admin_api
    updated = api.client.put("/api/v1/workspace/organization", json={
        "name": "Tenant A Updated", "industry": "retail", "country": "KE",
        "currency": "KES", "timezone": "Africa/Nairobi",
    })
    assert updated.status_code == 200, updated.text
    api.db.refresh(api.org_a); api.db.refresh(api.org_b)
    assert api.org_a.name == "Tenant A Updated"
    assert api.org_b.name == "Tenant B"

    api.state["user"] = api.invited
    api.state["membership"] = api.invited_membership
    denied = api.client.put("/api/v1/workspace/organization", json={"name": "Hijack"})
    assert denied.status_code == 403
    api.db.refresh(api.org_a)
    assert api.org_a.name == "Tenant A Updated"


def test_non_admin_cannot_create_or_revoke_invitations_or_change_member_roles(admin_api):
    api = admin_api
    api.state["user"] = api.invited
    api.state["membership"] = api.invited_membership
    create = api.client.post("/api/v1/invitations", json={
        "email": "unauthorized@tenant-a.test", "role": "staff", "branch_scope": "*",
    })
    assert create.status_code == 403
    change = api.client.patch(f"/api/v1/members/{api.admin_membership.id}", json={
        "role": "manager", "branch_scope": "*", "is_active": True,
    })
    assert change.status_code == 403
    assert api.db.query(OrganizationInvitation).filter_by(
        organization_id=api.org_a.id, email="unauthorized@tenant-a.test"
    ).count() == 0
    api.state["user"] = api.admin
    api.state["membership"] = api.admin_membership
    created = api.client.post("/api/v1/invitations", json={
        "email": "revokable@tenant-a.test", "role": "staff", "branch_scope": "*",
    })
    assert created.status_code == 201
    api.state["user"] = api.invited
    api.state["membership"] = api.invited_membership
    denied_revoke = api.client.delete(f"/api/v1/invitations/{created.json()['id']}")
    assert denied_revoke.status_code == 403


def test_member_override_cannot_target_another_organizations_membership(admin_api):
    api = admin_api
    response = api.client.put(
        f"/api/v1/workspace/permissions/memberships/{api.other_tenant_membership.id}/overrides/finance.read",
        json={"allowed": True, "reason": "Cross tenant escalation"},
    )
    assert response.status_code == 404
    assert api.db.query(MembershipPermissionOverride).filter_by(
        organization_id=api.org_a.id, membership_id=api.other_tenant_membership.id,
    ).count() == 0


def test_branch_list_returns_all_active_authorized_branches_not_only_selected_branch(admin_api):
    api = admin_api
    second_branch = Branch(
        id="tenant-a-branch-two", organization_id=api.org_a.id,
        code="A2", name="Second A Branch", is_active=True,
    )
    api.db.add(second_branch)
    api.db.commit()

    # Simulate the user working inside branch A1. Organization administration
    # must still be able to assign A2, while never exposing tenant B's branch.
    api.admin_membership._active_branch_id = api.branch_a.id
    response = api.client.get("/api/v1/branches")
    assert response.status_code == 200, response.text
    ids = {item["id"] for item in response.json()}
    assert ids == {api.branch_a.id, second_branch.id}
    assert api.branch_b.id not in ids


def test_organization_admin_branch_lifecycle_is_tenant_scoped_and_audited(admin_api):
    api = admin_api
    listed = api.client.get("/api/v1/branches/admin")
    assert listed.status_code == 200, listed.text
    assert {row["id"] for row in listed.json()} == {api.branch_a.id}

    foreign = api.client.patch(f"/api/v1/branches/{api.branch_b.id}/status", json={
        "is_active": False, "reason": "Attempt cross-tenant branch update",
    })
    assert foreign.status_code == 404
    assert api.branch_b.is_active is True

    deactivate = api.client.patch(f"/api/v1/branches/{api.branch_a.id}/status", json={
        "is_active": False, "reason": "Branch temporarily closed",
    })
    assert deactivate.status_code == 200, deactivate.text
    assert deactivate.json()["is_active"] is False
    api.db.refresh(api.branch_a)
    assert api.branch_a.is_active is False

    # Inactive branches remain visible to tenant administrators so they can be reactivated.
    assert api.client.get("/api/v1/branches/admin").json()[0]["is_active"] is False
    reactivate = api.client.patch(f"/api/v1/branches/{api.branch_a.id}/status", json={
        "is_active": True, "reason": "Approved branch reopening",
    })
    assert reactivate.status_code == 200
    api.db.refresh(api.branch_a)
    assert api.branch_a.is_active is True
    events = api.db.query(AuditEvent).filter_by(
        organization_id=api.org_a.id, action="organization.branch_status_updated",
    ).order_by(AuditEvent.id).all()
    assert len(events) == 2
    assert all(event.actor_user_id == api.admin.id for event in events)


def test_organization_audit_history_is_tenant_scoped_read_only_and_paginated(admin_api):
    api = admin_api
    api.db.add_all([
        AuditEvent(organization_id=api.org_a.id, actor_user_id=api.admin.id,
                   action="tenant-a.newest", resource_type="invoice", resource_id="a-2", detail="newest event"),
        AuditEvent(organization_id=api.org_a.id, actor_user_id=api.admin.id,
                   action="tenant-a.older", resource_type="member", resource_id="m-1", detail="older event"),
        AuditEvent(organization_id=api.org_b.id, actor_user_id=api.invited.id,
                   action="tenant-b.private", resource_type="payroll", resource_id="p-9", detail="must not leak"),
    ])
    api.db.commit()

    first = api.client.get("/api/v1/audit-history", params={"limit": 1})
    assert first.status_code == 200, first.text
    body = first.json()
    assert len(body["items"]) == 1
    assert body["items"][0]["action"] == "tenant-a.newest"
    assert body["items"][0]["actor_email"] == api.admin.email
    assert body["has_more"] is True
    assert body["next_before_id"] == body["items"][0]["id"]

    second = api.client.get("/api/v1/audit-history", params={
        "limit": 10, "before_id": body["next_before_id"],
    })
    assert second.status_code == 200, second.text
    actions = {item["action"] for item in second.json()["items"]}
    assert "tenant-a.older" in actions
    assert "tenant-b.private" not in actions

    api.state["membership"] = api.invited_membership
    denied = api.client.get("/api/v1/audit-history")
    assert denied.status_code == 403

    # The endpoint is strictly read-only: neither pagination nor retrieval mutates audit rows.
    assert api.db.query(AuditEvent).filter_by(organization_id=api.org_a.id).count() == 2


def test_staff_invitation_supports_specialist_roles_and_multiple_tenant_branches(admin_api):
    api = admin_api
    second = Branch(
        id="tenant-a-second-branch", organization_id=api.org_a.id,
        code="A2", name="A Second Branch", is_active=True,
    )
    api.db.add(second)
    api.db.commit()

    response = api.client.post("/api/v1/invitations", json={
        "email": "payroll.approver@tenant-a.test",
        "role": "payroll_approver",
        "branch_scope": f"{api.branch_a.id},{second.id}",
    })
    assert response.status_code == 201, response.text
    invitation = api.db.query(OrganizationInvitation).filter_by(id=response.json()["id"]).one()
    assert invitation.role == "payroll_approver"
    assert set(invitation.branch_scope.split(",")) == {api.branch_a.id, second.id}


def test_organization_admin_notification_inbox_is_recipient_scoped_and_marks_read(admin_api):
    api = admin_api
    from app.api.workflow_engine import _queue_notification

    _queue_notification(
        api.db, organization_id=api.org_a.id, branch_id=api.branch_a.id,
        created_by=api.admin.id, notification_type="workflow_assignment",
        title="Approval assigned", message="Review the purchase request",
        recipient_user_ids=[api.admin.id], module_key="procurement",
    )
    _queue_notification(
        api.db, organization_id=api.org_b.id, branch_id=api.branch_b.id,
        created_by=api.invited.id, notification_type="workflow_assignment",
        title="Private tenant notification", message="Must not be exposed",
        recipient_user_ids=[api.admin.id], module_key="payroll",
    )
    api.db.commit()

    inbox = api.client.get("/api/v1/workflows/notifications")
    assert inbox.status_code == 200, inbox.text
    items = inbox.json()
    assert len(items) == 1
    assert items[0]["title"] == "Approval assigned"
    assert items[0]["is_read"] is False

    marked = api.client.post(f"/api/v1/workflows/notifications/{items[0]['id']}/read")
    assert marked.status_code == 200, marked.text
    assert marked.json()["is_read"] is True
    again = api.client.get("/api/v1/workflows/notifications")
    assert again.json()[0]["is_read"] is True


def test_invitation_rejects_inactive_duplicate_and_malformed_branch_scopes(admin_api):
    api = admin_api
    inactive = Branch(
        id="tenant-a-inactive-invite-branch", organization_id=api.org_a.id,
        code="A3", name="Inactive Invite Branch", is_active=False,
    )
    api.db.add(inactive)
    api.db.commit()
    invalid_scopes = [
        inactive.id,
        f"{api.branch_a.id},{api.branch_a.id}",
        "../foreign",
        f"{api.branch_a.id},",
    ]
    for scope in invalid_scopes:
        response = api.client.post("/api/v1/invitations", json={
            "email": "invalid.scope@tenant-a.test", "role": "staff", "branch_scope": scope,
        })
        assert response.status_code == 422, (scope, response.text)
    assert api.db.query(OrganizationInvitation).filter_by(
        organization_id=api.org_a.id, email="invalid.scope@tenant-a.test",
    ).count() == 0

def test_member_update_rejects_inactive_duplicate_and_malformed_branch_scopes(admin_api):
    api = admin_api
    inactive = Branch(
        id="tenant-a-inactive-member-branch", organization_id=api.org_a.id,
        code="A4", name="Inactive Member Branch", is_active=False,
    )
    api.db.add(inactive)
    api.db.commit()

    invalid_scopes = [
        inactive.id,
        f"{api.branch_a.id},{api.branch_a.id}",
        "tenant-a-branch,../foreign",
    ]
    for scope in invalid_scopes:
        response = api.client.patch(f"/api/v1/members/{api.invited_membership.id}", json={
            "role": "manager", "branch_scope": scope, "is_active": True,
        })
        assert response.status_code == 422, (scope, response.text)

    api.db.refresh(api.invited_membership)
    assert api.invited_membership.role == "staff"
    assert api.invited_membership.branch_scope == "*"


def test_role_permission_matrix_http_replace_read_delete_and_tenant_isolation(admin_api):
    api = admin_api
    replacement = api.client.put(
        "/api/v1/workspace/permissions/roles/staff",
        json={"permissions": [
            {"permission_key": "finance.read", "allowed": True},
            {"permission_key": "crm.read", "allowed": False},
        ]},
    )
    assert replacement.status_code == 200, replacement.text
    assert replacement.json()["permissions"]["finance.read"] is True
    assert replacement.json()["permissions"]["crm.read"] is False

    rows = api.db.query(OrganizationRolePermission).filter_by(
        organization_id=api.org_a.id, role_code="staff",
    ).all()
    assert len(rows) > 0
    assert {row.permission_key: row.allowed for row in rows}["finance.read"] is True

    listed = api.client.get("/api/v1/workspace/permissions/roles")
    assert listed.status_code == 200, listed.text
    staff_matrix = next(item for item in listed.json() if item["role"] == "staff")
    assert staff_matrix["permissions"]["finance.read"] is True

    api.state["user"] = api.invited
    api.state["membership"] = api.invited_membership
    denied = api.client.put(
        "/api/v1/workspace/permissions/roles/staff",
        json={"permissions": [{"permission_key": "finance.read", "allowed": True}]},
    )
    assert denied.status_code == 403

    # The same user is an administrator in tenant B; tenant A's custom matrix must not leak.
    api.state["user"] = api.invited
    api.state["membership"] = api.other_tenant_membership
    tenant_b_matrix = api.client.get("/api/v1/workspace/permissions/roles")
    assert tenant_b_matrix.status_code == 200
    tenant_b_staff = next(item for item in tenant_b_matrix.json() if item["role"] == "staff")
    assert tenant_b_staff["permissions"]["finance.read"] is False
    assert api.db.query(OrganizationRolePermission).filter_by(
        organization_id=api.org_b.id, role_code="staff",
    ).count() == 0


def test_permission_override_http_create_list_delete_and_cross_tenant_denial(admin_api):
    api = admin_api
    membership_id = api.invited_membership.id
    created = api.client.put(
        f"/api/v1/workspace/permissions/memberships/{membership_id}/overrides/finance.read",
        json={"allowed": False, "reason": "Finance access requires separate approval"},
    )
    assert created.status_code == 200, created.text

    listed = api.client.get("/api/v1/workspace/permissions/overrides")
    assert listed.status_code == 200, listed.text
    assert any(item["membership_id"] == membership_id and item["permission_key"] == "finance.read" for item in listed.json())

    api.state["user"] = api.invited
    api.state["membership"] = api.other_tenant_membership
    foreign = api.client.put(
        f"/api/v1/workspace/permissions/memberships/{membership_id}/overrides/finance.read",
        json={"allowed": True, "reason": "Cross-tenant override attempt"},
    )
    assert foreign.status_code == 404

    api.state["user"] = api.admin
    api.state["membership"] = api.admin_membership
    removed = api.client.delete(
        f"/api/v1/workspace/permissions/memberships/{membership_id}/overrides/finance.read"
    )
    assert removed.status_code == 200, removed.text
    assert removed.json()["removed"] is True
    assert api.db.query(MembershipPermissionOverride).filter_by(
        organization_id=api.org_a.id, membership_id=membership_id,
        permission_key="finance.read",
    ).count() == 0


def test_branch_http_create_update_deactivate_and_permission_denial(admin_api):
    api = admin_api
    created = api.client.post("/api/v1/branches", json={
        "code": "A2", "name": "Second Tenant A Branch", "address": "Nairobi",
    })
    assert created.status_code == 201, created.text
    branch_id = created.json()["id"]
    assert api.db.query(Branch).filter_by(id=branch_id, organization_id=api.org_a.id).one()

    updated = api.client.put(f"/api/v1/branches/{branch_id}", json={
        "code": "A2-UPDATED", "name": "Updated Tenant A Branch", "address": "Nairobi CBD",
    })
    assert updated.status_code == 200, updated.text
    assert updated.json()["name"] == "Updated Tenant A Branch"

    # Branch identifiers owned by another tenant are not addressable.
    foreign_update = api.client.put(f"/api/v1/branches/{api.branch_b.id}", json={
        "code": "B1-HIJACK", "name": "Hijacked", "address": "",
    })
    assert foreign_update.status_code == 404
    assert api.branch_b.code == "B1"

    api.state["user"] = api.invited
    api.state["membership"] = api.invited_membership
    denied_create = api.client.post("/api/v1/branches", json={
        "code": "A3", "name": "Unauthorized Branch", "address": "",
    })
    assert denied_create.status_code == 403
    assert api.db.query(Branch).filter_by(organization_id=api.org_a.id, code="A3").count() == 0

    api.state["user"] = api.admin
    api.state["membership"] = api.admin_membership
    deactivated = api.client.patch(f"/api/v1/branches/{branch_id}/status", json={
        "is_active": False, "reason": "Branch closed after acceptance test",
    })
    assert deactivated.status_code == 200, deactivated.text
    api.db.refresh(api.db.query(Branch).filter_by(id=branch_id).one())
    assert api.db.query(Branch).filter_by(id=branch_id).one().is_active is False


def test_workflow_definition_instance_approval_rejection_and_tenant_isolation(admin_api, monkeypatch):
    import app.api.workflow_engine as workflow_engine

    api = admin_api
    api.invited_membership.role = "manager"
    api.db.commit()
    monkeypatch.setattr(workflow_engine, "queue_workflow_notifications", lambda *args, **kwargs: None)
    monkeypatch.setattr(workflow_engine, "set_verified_user_context", lambda *args, **kwargs: None)

    definition = api.client.post("/api/v1/workflows/definitions", json={
        "name": "Finance maker-checker",
        "description": "Tenant A approval acceptance test",
        "module_keys": ["finance"],
        "maker_checker": True,
        "steps": [{
            "key": "finance-review",
            "name": "Finance review",
            "assignee_user_ids": [api.invited.id],
            "approval_mode": "any",
            "sla_hours": 24,
        }],
        "branch_id": api.branch_a.id,
    })
    assert definition.status_code == 201, definition.text
    definition_id = definition.json()["id"]

    started = api.client.post("/api/v1/workflows/instances", json={
        "definition_id": definition_id,
        "module_key": "finance",
        "resource_type": "journal",
        "resource_id": "journal-acceptance-1",
        "title": "Approve finance journal",
        "description": "Verify the journal approval route.",
        "branch_id": api.branch_a.id,
    })
    assert started.status_code == 201, started.text
    instance_id = started.json()["id"]
    assert started.json()["status"] == "pending"

    # Maker/checker prevents the submitting administrator from approving their own item.
    maker_decision = api.client.post(
        f"/api/v1/workflows/instances/{instance_id}/decision",
        json={"decision": "approve", "comment": "Self approval attempt"},
    )
    assert maker_decision.status_code == 403

    # A member in another tenant cannot discover or decide the workflow by ID.
    api.state["user"] = api.wrong_email
    api.state["membership"] = api.other_tenant_membership
    cross_tenant = api.client.post(
        f"/api/v1/workflows/instances/{instance_id}/decision",
        json={"decision": "approve", "comment": "Cross tenant attempt"},
    )
    assert cross_tenant.status_code == 404

    api.state["user"] = api.invited
    api.state["membership"] = api.invited_membership
    approved = api.client.post(
        f"/api/v1/workflows/instances/{instance_id}/decision",
        json={"decision": "approve", "comment": "Reviewed and approved"},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"

    # A second instance exercises the rejection transition and persisted history.
    api.state["user"] = api.admin
    api.state["membership"] = api.admin_membership
    second = api.client.post("/api/v1/workflows/instances", json={
        "definition_id": definition_id,
        "module_key": "finance",
        "resource_type": "journal",
        "resource_id": "journal-acceptance-2",
        "title": "Reject finance journal",
        "branch_id": api.branch_a.id,
    })
    assert second.status_code == 201, second.text

    api.state["user"] = api.invited
    api.state["membership"] = api.invited_membership
    rejected = api.client.post(
        f"/api/v1/workflows/instances/{second.json()['id']}/decision",
        json={"decision": "reject", "comment": "Supporting evidence is incomplete"},
    )
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["status"] == "rejected"
    assert any(item["decision"] == "reject" for item in rejected.json()["history"])


def test_workflow_branch_scope_rejects_foreign_branch_and_requires_branch_for_scoped_admin(admin_api):
    api = admin_api
    api.state["membership"] = api.other_tenant_membership
    api.state["user"] = api.invited
    foreign_branch = api.client.post("/api/v1/workflows/definitions", json={
        "name": "Foreign branch workflow",
        "steps": [{"name": "Review", "assignee_role": "org_admin"}],
        "branch_id": api.branch_a.id,
    })
    assert foreign_branch.status_code == 404

    api.state["membership"] = api.admin_membership
    api.state["user"] = api.admin
    api.admin_membership.branch_scope = api.branch_a.id
    api.db.commit()
    missing_branch = api.client.post("/api/v1/workflows/definitions", json={
        "name": "Branch scoped workflow",
        "steps": [{"name": "Review", "assignee_role": "org_admin"}],
    })
    assert missing_branch.status_code == 422
