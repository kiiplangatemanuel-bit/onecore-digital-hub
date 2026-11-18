from datetime import datetime, timezone, timedelta
import hashlib

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.database import Base
from app.core.security import create_access_token, current_user
from app.core.models import AuditEvent, Branch, Membership, Organization, OrganizationInvitation, PortalWorkflowRecord, User, CustomDomain
from app.api.platform_routes import (AcceptInvitationIn, accept_invitation, revoke_invitation, DomainIn, request_domain, remove_domain, OrganizationMemberUpdateIn, update_organization_member)
from app.api.portal_workflows import (
    PortalRecordCreate, PortalRecordUpdate, create_portal_record,
    list_portal_records, list_public_portal_content, read_portal_record,
    update_portal_record, PortalPublicContentCreate, publish_public_portal_content,
    create_partner_team_invitation, partner_workspace,
)


def _db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, Membership.__table__,
        OrganizationInvitation.__table__, AuditEvent.__table__, PortalWorkflowRecord.__table__, CustomDomain.__table__, Branch.__table__,
    ])
    return engine


def _identity(db, email, org, role="staff"):
    user = User(email=email, full_name=email.split("@")[0], password_hash="unused")
    db.add(user)
    db.flush()
    membership = Membership(user_id=user.id, organization_id=org.id, role=role, is_active=True)
    db.add(membership)
    db.flush()
    return user



def test_member_branch_scope_accepts_only_unique_active_branches_in_same_tenant():
    engine = _db()
    with Session(engine) as db:
        org = Organization(name="Branch Scope Org", slug="branch-scope-org")
        other_org = Organization(name="Other Branch Org", slug="other-branch-org")
        admin = User(email="branch-admin@example.com", full_name="Branch Admin", password_hash="unused")
        staff = User(email="branch-staff@example.com", full_name="Branch Staff", password_hash="unused")
        db.add_all([org, other_org, admin, staff])
        db.flush()
        admin_membership = Membership(user_id=admin.id, organization_id=org.id, role="org_admin", is_active=True)
        staff_membership = Membership(user_id=staff.id, organization_id=org.id, role="staff", branch_scope="*", is_active=True)
        active_branch = Branch(id="branch-active", organization_id=org.id, code="ACTIVE", name="Active Branch", is_active=True)
        inactive_branch = Branch(id="branch-inactive", organization_id=org.id, code="INACTIVE", name="Inactive Branch", is_active=False)
        foreign_branch = Branch(id="branch-foreign", organization_id=other_org.id, code="FOREIGN", name="Foreign Branch", is_active=True)
        db.add_all([admin_membership, staff_membership, active_branch, inactive_branch, foreign_branch])
        db.commit()

        result = update_organization_member(
            staff_membership.id,
            OrganizationMemberUpdateIn(role="staff", branch_scope="branch-active", is_active=True),
            admin_membership, admin, db,
        )
        assert result["branch_scope"] == "branch-active"

        for invalid_scope in (
            "branch-inactive", "branch-foreign", "branch-active,branch-active", "bad branch id!", ""
        ):
            with pytest.raises(HTTPException) as denied:
                update_organization_member(
                    staff_membership.id,
                    OrganizationMemberUpdateIn(role="staff", branch_scope=invalid_scope, is_active=True),
                    admin_membership, admin, db,
                )
            assert denied.value.status_code == 422
            db.rollback()
            assert db.get(Membership, staff_membership.id).branch_scope == "branch-active"

        all_branches = update_organization_member(
            staff_membership.id,
            OrganizationMemberUpdateIn(role="staff", branch_scope="*", is_active=True),
            admin_membership, admin, db,
        )
        assert all_branches["branch_scope"] == "*"
    engine.dispose()


def test_accepting_organization_invitation_persists_audit_with_membership_and_consumption():
    engine = _db()
    with Session(engine) as db:
        org = Organization(name="Invited Org", slug="invited-org")
        inviter = User(email="inviter@example.com", full_name="Inviter", password_hash="unused")
        invited = User(email="new.member@example.com", full_name="New Member", password_hash="unused")
        db.add_all([org, inviter, invited])
        db.flush()
        token = "invitation-secret"
        invitation = OrganizationInvitation(
            organization_id=org.id, email=invited.email, role="staff", branch_scope="*",
            token_hash=hashlib.sha256(token.encode()).hexdigest(),
            expires_at=datetime.now(timezone.utc) + timedelta(days=1), created_by=inviter.id,
        )
        db.add(invitation)
        db.commit()

        result = accept_invitation(AcceptInvitationIn(token=token), invited, db)

        assert result["organization_id"] == org.id
        assert invitation.accepted_at is not None
        membership = db.query(Membership).filter_by(
            user_id=invited.id, organization_id=org.id, is_active=True,
        ).one()
        assert membership.role == "staff"
        audit = db.query(AuditEvent).filter_by(
            action="invitation.accepted", resource_id=str(invitation.id),
        ).one()
        assert audit.actor_user_id == invited.id
        assert audit.organization_id == org.id
    engine.dispose()


def test_revoking_organization_invitation_persists_audit_atomically():
    engine = _db()
    with Session(engine) as db:
        org = Organization(name="Revocation Org", slug="revocation-org")
        admin = User(email="admin@example.com", full_name="Admin", password_hash="unused")
        db.add_all([org, admin])
        db.flush()
        membership = Membership(
            user_id=admin.id, organization_id=org.id, role="org_admin", is_active=True,
        )
        invitation = OrganizationInvitation(
            organization_id=org.id, email="staff@example.com", role="staff", branch_scope="*",
            token_hash="a" * 64,
            expires_at=datetime.now(timezone.utc) + timedelta(days=1), created_by=admin.id,
        )
        db.add_all([membership, invitation])
        db.commit()

        revoke_invitation(invitation.id, membership, admin, db)

        assert invitation.revoked_at is not None
        audit = db.query(AuditEvent).filter_by(
            action="invitation.revoked", resource_id=str(invitation.id),
        ).one()
        assert audit.actor_user_id == admin.id
        assert audit.organization_id == org.id
    engine.dispose()



def test_custom_domain_create_and_remove_commit_with_audit_records():
    engine = _db()
    with Session(engine) as db:
        org = Organization(name="Domain Org", slug="domain-org")
        admin = User(email="domain-admin@example.com", full_name="Domain Admin", password_hash="unused")
        db.add_all([org, admin])
        db.flush()
        membership = Membership(
            user_id=admin.id, organization_id=org.id, role="org_admin", is_active=True,
        )
        db.add(membership)
        db.commit()

        created = request_domain(DomainIn(hostname="tenant.example.com"), membership, admin, db)
        domain = db.query(CustomDomain).filter_by(id=created["id"]).one()
        created_audit = db.query(AuditEvent).filter_by(
            action="domain.requested", resource_id=str(domain.id),
        ).one()
        assert created_audit.organization_id == org.id

        remove_domain(domain.id, membership, admin, db)
        assert db.query(CustomDomain).filter_by(id=domain.id).first() is None
        removed_audit = db.query(AuditEvent).filter_by(
            action="domain.removed", resource_id=str(domain.id),
        ).one()
        assert removed_audit.organization_id == org.id
    engine.dispose()



def test_custom_domain_mutation_rolls_back_when_audit_write_fails(monkeypatch):
    engine = _db()
    with Session(engine) as db:
        org = Organization(name="Atomic Domain Org", slug="atomic-domain-org")
        admin = User(email="atomic-admin@example.com", full_name="Atomic Admin", password_hash="unused")
        db.add_all([org, admin])
        db.flush()
        membership = Membership(
            user_id=admin.id, organization_id=org.id, role="org_admin", is_active=True,
        )
        db.add(membership)
        db.commit()

        def fail_audit(*_args, **_kwargs):
            raise RuntimeError("simulated audit storage failure")

        monkeypatch.setattr("app.api.platform_routes._audit", fail_audit)
        with pytest.raises(RuntimeError, match="simulated audit storage failure"):
            request_domain(DomainIn(hostname="create.example.com"), membership, admin, db)
        db.rollback()
        assert db.query(CustomDomain).filter_by(
            organization_id=org.id, hostname="create.example.com",
        ).first() is None

        existing = CustomDomain(
            organization_id=org.id, hostname="delete.example.com", verification_token="test-token",
        )
        db.add(existing)
        db.commit()
        with pytest.raises(RuntimeError, match="simulated audit storage failure"):
            remove_domain(existing.id, membership, admin, db)
        db.rollback()
        assert db.query(CustomDomain).filter_by(id=existing.id).first() is not None
    engine.dispose()


def test_portal_records_are_tenant_scoped_and_private_records_are_owner_only():
    engine = _db()
    with Session(engine) as db:
        org_a = Organization(name="A", slug="org-a")
        org_b = Organization(name="B", slug="org-b")
        db.add_all([org_a, org_b])
        db.flush()
        owner = _identity(db, "owner@example.com", org_a, "org_admin")
        colleague = _identity(db, "colleague@example.com", org_a, "staff")
        other_tenant = _identity(db, "other@example.com", org_b, "org_admin")
        db.commit()

        private = create_portal_record(
            "community", "post",
            PortalRecordCreate(organization_id=org_a.id, visibility="private",
                               payload={"title": "Private", "body": "Owner only"}),
            owner, db,
        )
        shared = create_portal_record(
            "community", "post",
            PortalRecordCreate(organization_id=org_a.id, visibility="organization",
                               payload={"title": "Shared", "body": "Org members"}),
            owner, db,
        )
        assert [row["id"] for row in list_portal_records(
            "community", "post", org_a.id, 50, colleague, db
        )] == [shared["id"]]
        assert list_portal_records("community", "post", org_b.id, 50, other_tenant, db) == []
        with pytest.raises(HTTPException) as cross_tenant:
            read_portal_record("community", shared["id"], other_tenant, db)
        assert cross_tenant.value.status_code == 404
        with pytest.raises(HTTPException) as private_denied:
            read_portal_record("community", private["id"], colleague, db)
        assert private_denied.value.status_code == 404
        assert read_portal_record("community", private["id"], owner, db)["id"] == private["id"]
    engine.dispose()


def test_confidential_trust_and_careers_records_are_personal_and_not_org_scoped():
    engine = _db()
    with Session(engine) as db:
        org = Organization(name="A", slug="org-a")
        db.add(org)
        db.flush()
        owner = _identity(db, "owner@example.com", org, "org_admin")
        colleague = _identity(db, "colleague@example.com", org, "org_admin")
        db.commit()

        with pytest.raises(HTTPException) as invalid_visibility:
            create_portal_record(
                "trust", "security_report",
                PortalRecordCreate(visibility="organization",
                                   payload={"title": "Disclosure", "description": "Details", "severity": "high"}),
                owner, db,
            )
        assert invalid_visibility.value.status_code == 422

        report = create_portal_record(
            "trust", "security_report",
            PortalRecordCreate(payload={"title": "Disclosure", "description": "Details", "severity": "high"}),
            owner, db,
        )
        assert report["status"] == "submitted"
        assert list_portal_records("trust", "security_report", None, 50, colleague, db) == []
        with pytest.raises(HTTPException) as denied:
            read_portal_record("trust", report["id"], colleague, db)
        assert denied.value.status_code == 404
    engine.dispose()


def test_public_portal_content_returns_only_published_public_global_records():
    engine = _db()
    with Session(engine) as db:
        admin = User(email="admin@example.com", full_name="Admin", password_hash="unused",
                     platform_role="platform_admin")
        db.add(admin)
        db.flush()
        db.add_all([
            PortalWorkflowRecord(portal_key="events", record_type="event", owner_user_id=admin.id,
                                 organization_id=None, visibility="public", status="published",
                                 payload={"title": "Public webinar"}),
            PortalWorkflowRecord(portal_key="events", record_type="event", owner_user_id=admin.id,
                                 organization_id=None, visibility="public", status="draft",
                                 payload={"title": "Draft webinar"}),
            PortalWorkflowRecord(portal_key="events", record_type="event", owner_user_id=admin.id,
                                 organization_id=None, visibility="organization", status="published",
                                 payload={"title": "Private event"}),
        ])
        db.commit()
        result = list_public_portal_content("events", "event", 50, db)
        assert [row["payload"]["title"] for row in result] == ["Public webinar"]
        with pytest.raises(HTTPException):
            list_public_portal_content("events", "security_report", 50, db)
    engine.dispose()


def test_owner_cannot_change_confidential_case_status():
    engine = _db()
    with Session(engine) as db:
        owner = User(email="owner@example.com", full_name="Owner", password_hash="unused")
        db.add(owner)
        db.commit()
        report = create_portal_record(
            "trust", "security_report",
            PortalRecordCreate(payload={"title": "Disclosure", "description": "Details", "severity": "high"}),
            owner, db,
        )
        with pytest.raises(HTTPException) as denied:
            update_portal_record("trust", report["id"], PortalRecordUpdate(status="resolved"), owner, db)
        assert denied.value.status_code == 403
    engine.dispose()


def test_portal_workflow_routes_are_registered():
    from app.main import app
    paths = set(app.openapi()["paths"])
    assert "/api/v1/portals/{portal}/public/{record_type}" in paths
    assert "/api/v1/portals/{portal}/records/{record_type}" in paths
    assert "/api/v1/portals/admin/{portal}/public/{record_type}" in paths


def test_public_content_publication_requires_platform_admin():
    engine = _db()
    with Session(engine) as db:
        customer = User(email="customer@example.com", full_name="Customer", password_hash="unused")
        admin = User(email="admin@example.com", full_name="Admin", password_hash="unused",
                     platform_role="platform_admin")
        db.add_all([customer, admin])
        db.commit()
        payload = PortalPublicContentCreate(payload={
            "title": "Service incident", "service": "API", "severity": "minor",
            "summary": "A short public update",
        })
        with pytest.raises(HTTPException) as denied:
            publish_public_portal_content("status", "incident", payload, customer, db)
        assert denied.value.status_code == 403
        published = publish_public_portal_content("status", "incident", payload, admin, db)
        assert published["visibility"] == "public"
        assert published["status"] == "published"
        assert len(list_public_portal_content("status", "incident", 50, db)) == 1
    engine.dispose()



def test_only_designated_security_reviewers_can_access_confidential_reports():
    engine = _db()
    with Session(engine) as db:
        owner = User(email="owner@example.com", full_name="Owner", password_hash="unused")
        reviewer = User(email="security@example.com", full_name="Security", password_hash="unused",
                        platform_role="security_admin")
        unrelated = User(email="unrelated@example.com", full_name="Unrelated", password_hash="unused",
                         platform_role="platform_admin")
        db.add_all([owner, reviewer, unrelated])
        db.commit()
        report = create_portal_record(
            "trust", "security_report",
            PortalRecordCreate(payload={"title": "Disclosure", "description": "Private details", "severity": "high"}),
            owner, db,
        )
        assert len(list_portal_records("trust", "security_report", None, 50, reviewer, db)) == 1
        assert read_portal_record("trust", report["id"], reviewer, db)["id"] == report["id"]
        assert list_portal_records("trust", "security_report", None, 50, unrelated, db) == []
        with pytest.raises(HTTPException):
            read_portal_record("trust", report["id"], unrelated, db)
    engine.dispose()


def test_comments_and_applications_cannot_reference_other_tenant_or_unpublished_records():
    engine = _db()
    with Session(engine) as db:
        org_a = Organization(name="A", slug="org-a")
        org_b = Organization(name="B", slug="org-b")
        db.add_all([org_a, org_b])
        db.flush()
        author = _identity(db, "author@example.com", org_a, "staff")
        outsider = _identity(db, "outsider@example.com", org_b, "staff")
        db.commit()
        post = create_portal_record(
            "community", "post",
            PortalRecordCreate(organization_id=org_a.id, visibility="organization",
                               payload={"title": "Tenant A post", "body": "Content"}),
            author, db,
        )
        with pytest.raises(HTTPException) as cross_tenant:
            create_portal_record(
                "community", "comment",
                PortalRecordCreate(organization_id=org_b.id, visibility="organization",
                                   payload={"post_id": post["id"], "body": "Cross-tenant comment"}),
                outsider, db,
            )
        assert cross_tenant.value.status_code == 404
        with pytest.raises(HTTPException) as missing_vacancy:
            create_portal_record(
                "careers", "application",
                PortalRecordCreate(payload={"vacancy_id": 9999, "cover_letter": "I am interested"}),
                outsider, db,
            )
        assert missing_vacancy.value.status_code == 404
    engine.dispose()


def test_portal_records_reject_nested_credential_material():
    engine = _db()
    with Session(engine) as db:
        org = Organization(name="A", slug="org-a")
        db.add(org)
        db.flush()
        user = _identity(db, "dev@example.com", org, "developer")
        db.commit()
        with pytest.raises(HTTPException) as denied:
            create_portal_record(
                "developers", "webhook",
                PortalRecordCreate(
                    organization_id=org.id, visibility="organization",
                    payload={"name": "Deploy hook", "endpoint_url": "https://example.com/hook",
                             "events": ["deployment"], "config": {"signing_secret": "do-not-store"}},
                ), user, db,
            )
        assert denied.value.status_code == 422
        assert db.query(PortalWorkflowRecord).count() == 0
    engine.dispose()


def test_confidential_case_status_requires_valid_reviewer_transition_order():
    engine = _db()
    with Session(engine) as db:
        owner = User(email="owner@example.com", full_name="Owner", password_hash="unused")
        reviewer = User(email="security@example.com", full_name="Security", password_hash="unused",
                        platform_role="security_admin")
        db.add_all([owner, reviewer])
        db.commit()
        report = create_portal_record(
            "trust", "security_report",
            PortalRecordCreate(payload={"title": "Disclosure", "description": "Details", "severity": "high"}),
            owner, db,
        )
        report = update_portal_record("trust", report["id"], PortalRecordUpdate(status="acknowledged"), reviewer, db)
        assert report["status"] == "acknowledged"
        with pytest.raises(HTTPException) as skipped:
            update_portal_record("trust", report["id"], PortalRecordUpdate(status="resolved"), reviewer, db)
        assert skipped.value.status_code == 422
        report = update_portal_record("trust", report["id"], PortalRecordUpdate(status="investigating"), reviewer, db)
        assert report["status"] == "investigating"
    engine.dispose()


def test_revoked_organization_membership_removes_owner_access_to_tenant_records():
    engine = _db()
    with Session(engine) as db:
        org = Organization(name="A", slug="org-a")
        db.add(org)
        db.flush()
        owner = _identity(db, "owner@example.com", org, "org_admin")
        db.commit()
        record = create_portal_record(
            "community", "post",
            PortalRecordCreate(organization_id=org.id, visibility="private",
                               payload={"title": "Private tenant post", "body": "Only while a member"}),
            owner, db,
        )
        membership = db.query(Membership).filter_by(user_id=owner.id, organization_id=org.id).one()
        membership.is_active = False
        db.commit()
        with pytest.raises(HTTPException) as denied:
            read_portal_record("community", record["id"], owner, db)
        assert denied.value.status_code == 404
        with pytest.raises(HTTPException) as denied_update:
            update_portal_record("community", record["id"], PortalRecordUpdate(payload={"body": "changed"}), owner, db)
        assert denied_update.value.status_code == 404
    engine.dispose()



def test_verified_identity_is_bound_to_database_session_for_rls():
    engine = _db()
    with Session(engine) as db:
        user = User(email="identity@example.com", full_name="Identity", password_hash="unused")
        db.add(user)
        db.commit()
        token = create_access_token(user.id, user.auth_version)
        authenticated = current_user(token, db)
        assert authenticated.id == user.id
        assert db.info["onecore_user_id"] == user.id
    engine.dispose()



def test_recruitment_admin_can_review_only_careers_applications():
    engine = _db()
    with Session(engine) as db:
        applicant = User(email="candidate@example.com", full_name="Candidate", password_hash="unused")
        recruiter = User(email="recruiter@example.com", full_name="Recruiter", password_hash="unused",
                         platform_role="recruitment_admin")
        security = User(email="security@example.com", full_name="Security", password_hash="unused",
                        platform_role="security_admin")
        db.add_all([applicant, recruiter, security])
        db.commit()
        vacancy = PortalWorkflowRecord(
            portal_key="careers", record_type="vacancy", owner_user_id=recruiter.id,
            organization_id=None, visibility="public", status="published",
            payload={"title": "Platform engineer"},
        )
        db.add(vacancy)
        db.commit()
        db.refresh(vacancy)

        application = create_portal_record(
            "careers", "application",
            PortalRecordCreate(payload={"vacancy_id": vacancy.id, "cover_letter": "I would like to apply."}),
            applicant, db,
        )
        assert application["status"] == "submitted"
        assert len(list_portal_records("careers", "application", None, 50, recruiter, db)) == 1
        assert list_portal_records("careers", "application", None, 50, security, db) == []

        reviewed = update_portal_record(
            "careers", application["id"], PortalRecordUpdate(status="screening"), recruiter, db
        )
        assert reviewed["status"] == "screening"

        with pytest.raises(HTTPException) as denied:
            update_portal_record(
                "careers", application["id"], PortalRecordUpdate(status="interview"), security, db
            )
        assert denied.value.status_code == 404
    engine.dispose()


def test_applicant_can_apply_to_public_vacancy_once_and_application_is_private():
    engine = _db()
    with Session(engine) as db:
        recruiter = User(email="recruiter@example.com", full_name="Recruiter", password_hash="unused",
                         platform_role="recruitment_admin")
        applicant = User(email="candidate@example.com", full_name="Candidate", password_hash="unused")
        another = User(email="other@example.com", full_name="Other", password_hash="unused")
        db.add_all([recruiter, applicant, another])
        db.flush()
        vacancy = PortalWorkflowRecord(
            portal_key="careers", record_type="vacancy", owner_user_id=recruiter.id,
            organization_id=None, visibility="public", status="published",
            payload={"title":"Backend Engineer","description":"Build APIs","location":"Kenya"},
        )
        db.add(vacancy)
        db.commit()
        payload = PortalRecordCreate(payload={"vacancy_id":vacancy.id,"cover_letter":"I have relevant experience building secure production APIs."})
        application = create_portal_record("careers","application",payload,applicant,db)
        assert application["status"] == "submitted"
        assert list_portal_records("careers","application",None,50,applicant,db)[0]["id"] == application["id"]
        assert list_portal_records("careers","application",None,50,another,db) == []
        with pytest.raises(HTTPException) as duplicate:
            create_portal_record("careers","application",payload,applicant,db)
        assert duplicate.value.status_code == 409
    engine.dispose()

def test_partner_application_is_private_and_only_platform_admin_can_review_status():
    engine = _db()
    with Session(engine) as db:
        partner = User(email="partner@example.com", full_name="Partner", password_hash="unused")
        admin = User(email="root@example.com", full_name="Root", password_hash="unused",
                     platform_role="root_superadmin")
        other = User(email="other@example.com", full_name="Other", password_hash="unused")
        db.add_all([partner, admin, other])
        db.commit()

        application = create_portal_record(
            "partners", "partner_profile",
            PortalRecordCreate(
                visibility="private",
                payload={"organization_name": "Partner Ltd", "contact_name": "Partner"},
            ),
            partner, db,
        )
        assert application["status"] == "draft" or application["status"] == "submitted"
        assert [row["id"] for row in list_portal_records(
            "partners", "partner_profile", None, 50, partner, db
        )] == [application["id"]]
        assert list_portal_records("partners", "partner_profile", None, 50, other, db) == []
        with pytest.raises(HTTPException) as owner_status:
            update_portal_record(
                "partners", application["id"], PortalRecordUpdate(status="under_review"),
                partner, db,
            )
        assert owner_status.value.status_code == 404

        reviewed = update_portal_record(
            "partners", application["id"], PortalRecordUpdate(status="under_review"),
            admin, db,
        )
        assert reviewed["status"] == "under_review"
        approved = update_portal_record(
            "partners", application["id"], PortalRecordUpdate(status="approved"),
            admin, db,
        )
        assert approved["status"] == "approved"
        with pytest.raises(HTTPException) as unrelated_user:
            read_portal_record("partners", application["id"], other, db)
        assert unrelated_user.value.status_code == 404
    engine.dispose()


def test_partner_registration_route_is_registered():
    from app.main import app
    assert "/api/v1/auth/register-partner" in set(app.openapi()["paths"])

def test_partner_approval_provisions_isolated_tenant_and_commission_payout_lifecycle():
    engine = _db()
    with Session(engine) as db:
        partner = User(email="approved-partner@example.com", full_name="Partner", password_hash="unused")
        admin = User(email="platform@example.com", full_name="Platform", password_hash="unused",
                     platform_role="platform_admin")
        outsider = User(email="outsider@example.com", full_name="Outsider", password_hash="unused")
        db.add_all([partner, admin, outsider])
        db.commit()

        application = create_portal_record(
            "partners", "partner_profile",
            PortalRecordCreate(payload={"organization_name": "Approved Partner Ltd"}),
            partner, db,
        )
        update_portal_record(
            "partners", application["id"],
            PortalRecordUpdate(payload={"commission_rate_bps": 1000}), admin, db,
        )
        update_portal_record(
            "partners", application["id"], PortalRecordUpdate(status="under_review"), admin, db,
        )
        approved = update_portal_record(
            "partners", application["id"], PortalRecordUpdate(status="approved"), admin, db,
        )
        assert approved["status"] == "approved"
        workspace = partner_workspace(partner, db)
        org_id = workspace["organization"]["id"]
        membership = db.query(Membership).filter_by(user_id=partner.id, organization_id=org_id).first()
        assert membership and membership.role == "partner_manager" and membership.is_active

        lead = create_portal_record(
            "partners", "lead",
            PortalRecordCreate(
                organization_id=org_id, visibility="organization",
                payload={"company_name": "Customer Ltd", "contact_email": "buyer@example.com",
                         "deal_value_minor": 100000},
            ),
            partner, db,
        )
        update_portal_record("partners", lead["id"], PortalRecordUpdate(status="qualified"), partner, db)
        update_portal_record("partners", lead["id"], PortalRecordUpdate(status="contacted"), partner, db)
        update_portal_record("partners", lead["id"], PortalRecordUpdate(status="converted"), partner, db)
        commissions = list_portal_records("partners", "commission", org_id, 50, partner, db)
        assert len(commissions) == 1
        assert commissions[0]["payload"]["commission_amount_minor"] == 10000
        assert commissions[0]["status"] == "pending_approval"

        update_portal_record(
            "partners", commissions[0]["id"], PortalRecordUpdate(status="approved"), admin, db,
        )
        payout = create_portal_record(
            "partners", "payout",
            PortalRecordCreate(
                organization_id=org_id, visibility="organization",
                payload={"amount_minor": 10000, "currency": "KES",
                         "bank_account_reference": "verified-destination-ref"},
            ),
            partner, db,
        )
        assert payout["status"] == "submitted"
        update_portal_record("partners", payout["id"], PortalRecordUpdate(status="under_review"), admin, db)
        update_portal_record("partners", payout["id"], PortalRecordUpdate(status="approved"), admin, db)
        update_portal_record("partners", payout["id"], PortalRecordUpdate(status="paid"), admin, db)
        assert list_portal_records("partners", "commission", org_id, 50, partner, db)[0]["status"] == "paid"
        assert list_portal_records("partners", "lead", org_id, 50, outsider, db) == []
        with pytest.raises(HTTPException) as outsider_workspace:
            partner_workspace(outsider, db)
        assert outsider_workspace.value.status_code == 404
    engine.dispose()


def test_partner_financial_records_cannot_be_forged_or_overdrawn():
    engine = _db()
    with Session(engine) as db:
        partner = User(email="partner@example.com", full_name="Partner", password_hash="unused")
        db.add(partner)
        db.flush()
        org = Organization(name="Partner", slug="partner-test", owner_user_id=partner.id,
                           industry="partner", currency="KES", is_active=True)
        db.add(org)
        db.flush()
        db.add(Membership(user_id=partner.id, organization_id=org.id, role="partner_manager",
                          branch_scope="*", is_active=True))
        db.commit()

        with pytest.raises(HTTPException) as forged:
            create_portal_record(
                "partners", "commission",
                PortalRecordCreate(organization_id=org.id, visibility="organization",
                                   payload={"commission_amount_minor": 999999, "currency": "KES"}),
                partner, db,
            )
        assert forged.value.status_code == 403
        with pytest.raises(HTTPException) as overdrawn:
            create_portal_record(
                "partners", "payout",
                PortalRecordCreate(organization_id=org.id, visibility="organization",
                                   payload={"amount_minor": 1, "currency": "KES",
                                            "bank_account_reference": "destination"}),
                partner, db,
            )
        assert overdrawn.value.status_code == 422
    engine.dispose()

def test_partner_manager_team_invitation_acceptance_and_staff_restrictions():
    engine = _db()
    with Session(engine) as db:
        owner = User(email="partner-owner@example.com", full_name="Partner Owner", password_hash="unused")
        admin = User(email="platform-admin@example.com", full_name="Platform Admin", password_hash="unused",
                     platform_role="root_superadmin")
        db.add_all([owner, admin])
        db.commit()
        application = create_portal_record(
            "partners", "partner_profile",
            PortalRecordCreate(payload={"organization_name": "Team Partner Ltd"}),
            owner, db,
        )
        update_portal_record("partners", application["id"],
                             PortalRecordUpdate(payload={"commission_rate_bps": 500}), admin, db)
        update_portal_record("partners", application["id"],
                             PortalRecordUpdate(status="under_review"), admin, db)
        update_portal_record("partners", application["id"],
                             PortalRecordUpdate(status="approved"), admin, db)
        org_id = partner_workspace(owner, db)["organization"]["id"]

        invitation = create_partner_team_invitation(
            {"email": "partner-staff@example.com", "role": "partner_staff"}, owner, db
        )
        invited = User(email="partner-staff@example.com", full_name="Partner Staff",
                       password_hash="unused", is_active=True)
        db.add(invited)
        db.commit()
        accepted = accept_invitation(
            AcceptInvitationIn(token=invitation["invitation_token"]), invited, db
        )
        assert accepted["organization_id"] == org_id
        assert accepted["role"] == "partner_staff"
        assert partner_workspace(invited, db)["organization"]["id"] == org_id

        lead = create_portal_record(
            "partners", "lead",
            PortalRecordCreate(organization_id=org_id, visibility="organization",
                               payload={"company_name": "Staff Lead Ltd", "contact_email": "lead@example.com"}),
            invited, db,
        )
        assert lead["status"] == "new"
        with pytest.raises(HTTPException) as staff_payout:
            create_portal_record(
                "partners", "payout",
                PortalRecordCreate(organization_id=org_id, visibility="organization",
                                   payload={"amount_minor": 500, "currency": "KES",
                                            "bank_account_reference": "destination"}),
                invited, db,
            )
        assert staff_payout.value.status_code == 403
        with pytest.raises(HTTPException) as staff_invite:
            create_partner_team_invitation(
                {"email": "another@example.com", "role": "partner_staff"}, invited, db
            )
        assert staff_invite.value.status_code == 403
    engine.dispose()

