from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from pydantic import ValidationError
import pytest

from app.core.database import Base
from app.core.models import Branch, Membership, Organization, SupportAttachment, SupportMessage, SupportTicket, SupportTicketVerification, SupportTicketEvent, SupportNotification, SupportEmailOutbox, User, AuditEvent
from app.core.schemas import SupportMessageIn, SupportTicketCreateIn
from app.api.support import _create_ticket, _guest_ticket, _user_ticket


def test_support_tables_and_indexes_are_registered():
    assert SupportTicket.__tablename__ == "support_tickets"
    assert SupportMessage.__tablename__ == "support_messages"
    assert SupportAttachment.__tablename__ == "support_attachments"
    assert SupportTicketVerification.__tablename__ == "support_ticket_verifications"
    assert SupportTicketEvent.__tablename__ == "support_ticket_events"
    assert SupportNotification.__tablename__ == "support_notifications"
    assert SupportEmailOutbox.__tablename__ == "support_email_outbox"
    assert "ix_support_tickets_ticket_number" in {i.name for i in SupportTicket.__table__.indexes}
    assert "ix_support_message_ticket_created" in {i.name for i in SupportMessage.__table__.indexes}


def test_support_schemas_validate_email_and_message_lengths():
    ticket = SupportTicketCreateIn(
        subject="Cannot access workspace", category="technical",
        message="I cannot access my organization workspace after signing in.",
        contact_name="Jane Doe", contact_email="jane@example.com",
    )
    assert ticket.category == "technical"
    assert SupportMessageIn(body="Additional diagnostic details").body.startswith("Additional")
    with pytest.raises(ValidationError):
        SupportTicketCreateIn(
            subject="No", message="Short", contact_name="Jane",
            contact_email="not-an-email",
        )


def test_public_ticket_persists_hashed_guest_token_and_rejects_wrong_token():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, SupportTicket.__table__,
        SupportMessage.__table__, SupportAttachment.__table__, AuditEvent.__table__,
    ])
    with Session(engine) as db:
        payload = SupportTicketCreateIn(
            subject="Cannot sign in", category="account",
            message="I cannot sign in to my OneCore account.",
            contact_name="Guest User", contact_email="guest@example.com",
        )
        import hashlib
        raw_token = "a" * 48
        ticket = _create_ticket(payload, db, guest_token_hash=hashlib.sha256(raw_token.encode()).hexdigest())
        assert ticket.ticket_number.startswith("OCS-")
        assert ticket.guest_token_hash != raw_token
        from app.api.support import _ticket_out
        assert _ticket_out(ticket, db)["source"] == "public"
        assert _guest_ticket(db, ticket.ticket_number, raw_token).id == ticket.id
        from fastapi import HTTPException
        with pytest.raises(HTTPException) as denied:
            _guest_ticket(db, ticket.ticket_number, "b" * 48)
        assert denied.value.status_code == 404
    engine.dispose()


def test_support_routes_are_registered():
    from app.main import app
    paths = set(app.openapi()["paths"])
    assert "/api/v1/support/public/tickets" in paths
    assert "/api/v1/support/public/tickets/verify" in paths
    assert "/api/v1/support/public/tickets/verification/resend" in paths
    assert "/api/v1/support/public/tickets/{ticket_number}/attachments" in paths
    assert "/api/v1/support/public/tickets/{ticket_number}/attachments/{attachment_id}/complete" in paths
    assert "/api/v1/support/public/tickets/{ticket_number}/attachments/{attachment_id}/download" in paths
    assert "/api/v1/support/admin/sla/summary" in paths
    assert "/api/v1/support/admin/reports/summary" in paths
    assert "/api/v1/support/admin/email-outbox" in paths
    assert "/api/v1/support/admin/email-outbox/{delivery_id}/retry" in paths
    assert "/api/v1/support/admin/notifications" in paths
    assert "/api/v1/support/tickets/notifications" in paths
    assert "/api/v1/support/tickets/notifications/{notification_id}/read" in paths
    assert "/api/v1/support/admin/notifications/{notification_id}/read" in paths
    assert "/api/v1/support/admin/tickets/{ticket_number}/events" in paths
    assert "/api/v1/support/public/tickets/{ticket_number}/reopen" in paths
    assert "/api/v1/support/public/tickets/{ticket_number}/feedback" in paths
    assert "/api/v1/support/tickets/{ticket_number}/reopen" in paths
    assert "/api/v1/support/tickets/{ticket_number}/feedback" in paths
    assert "/api/v1/support/tickets" in paths
    assert "/api/v1/support/admin/tickets" in paths
    ticket_list = app.openapi()["paths"]["/api/v1/support/admin/tickets"]["get"]
    assert any(parameter["name"] == "source" for parameter in ticket_list["parameters"])
    assert "/api/v1/support/tickets/{ticket_number}/attachments" in paths
    assert "/api/v1/support/tickets/{ticket_number}/attachments/{attachment_id}/complete" in paths
    assert "/api/v1/support/tickets/{ticket_number}/attachments/{attachment_id}/download" in paths
    assert "/api/v1/support/admin/tickets/{ticket_number}/attachments/{attachment_id}/scan" in paths
    scan_path = "/api/v1/support/admin/tickets/{ticket_number}/attachments/{attachment_id}/scan"
    assert "post" in app.openapi()["paths"][scan_path]



def test_authenticated_organization_ticket_creation_requires_active_membership():
    from fastapi import HTTPException

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, Membership.__table__,
        SupportTicket.__table__, SupportMessage.__table__, SupportNotification.__table__,
        AuditEvent.__table__,
    ])
    with Session(engine) as db:
        org = Organization(name="Tenant A", slug="tenant-a")
        other_org = Organization(name="Tenant B", slug="tenant-b")
        user = User(email="org-admin@example.com", full_name="Organization Admin", password_hash="unused")
        db.add_all([org, other_org, user])
        db.flush()
        db.add(Membership(user_id=user.id, organization_id=org.id, role="org_admin", is_active=True))
        db.commit()

        payload = SupportTicketCreateIn(
            subject="Organization cannot process payments",
            category="technical",
            priority="high",
            message="The organization payment workflow fails after confirmation.",
            contact_name="Organization Admin",
            contact_email=user.email,
            organization_id=org.id,
        )
        ticket = _create_ticket(payload, db, user=user)
        assert ticket.organization_id == org.id
        assert ticket.created_by_user_id == user.id
        assert ticket.priority == "high"
        assert ticket.status == "open"

        unauthorized_payload = payload.model_copy(update={"organization_id": other_org.id})
        with pytest.raises(HTTPException) as denied:
            _create_ticket(unauthorized_payload, db, user=user)
        assert denied.value.status_code == 403
    engine.dispose()

def test_support_organization_ticket_owner_loses_access_when_membership_is_revoked():
    from fastapi import HTTPException

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, Membership.__table__,
        SupportTicket.__table__, SupportMessage.__table__, AuditEvent.__table__,
    ])
    with Session(engine) as db:
        org = Organization(name="Tenant A", slug="tenant-a")
        db.add(org)
        db.flush()
        owner = User(email="owner@example.com", full_name="Owner", password_hash="unused")
        admin = User(email="admin@example.com", full_name="Admin", password_hash="unused")
        db.add_all([owner, admin])
        db.flush()
        owner_membership = Membership(user_id=owner.id, organization_id=org.id, role="staff", is_active=True)
        admin_membership = Membership(user_id=admin.id, organization_id=org.id, role="org_admin", is_active=True)
        db.add_all([owner_membership, admin_membership])
        ticket = SupportTicket(
            ticket_number="OCS-TENANT0001", subject="Tenant issue", category="technical",
            contact_name="Owner", contact_email="owner@example.com", organization_id=org.id,
            created_by_user_id=owner.id,
        )
        db.add(ticket)
        db.commit()
        assert _user_ticket(db, ticket.ticket_number, owner).id == ticket.id
        assert _user_ticket(db, ticket.ticket_number, admin).id == ticket.id
        owner_membership.is_active = False
        db.commit()
        with pytest.raises(HTTPException) as denied:
            _user_ticket(db, ticket.ticket_number, owner)
        assert denied.value.status_code == 404
        assert _user_ticket(db, ticket.ticket_number, admin).id == ticket.id
    engine.dispose()


def test_support_rls_migration_is_part_of_the_alembic_chain():
    from pathlib import Path

    migration = Path(__file__).parents[1] / "migrations" / "versions" / "0054_support_row_level_security.py"
    source = migration.read_text()
    assert 'revision = "0054_support_row_level_security"' in source
    assert 'down_revision = "0053_user_mfa"' in source
    assert "support_ticket_select" in source
    assert "support_message_insert" in source
    assert "ENABLE ROW LEVEL SECURITY" in source


def test_support_attachment_metadata_constraints_and_safe_filename():
    from pydantic import ValidationError
    from app.api.support import SupportAttachmentIntent, _safe_attachment_name

    valid = SupportAttachmentIntent(
        file_name="evidence.pdf", content_type="application/pdf", size_bytes=1024,
    )
    assert valid.file_name == "evidence.pdf"
    assert _safe_attachment_name("../../evidence.pdf") == "evidence.pdf"
    assert _safe_attachment_name('evil";x.pdf') == "evil__x.pdf"
    with pytest.raises(ValidationError):
        SupportAttachmentIntent(
            file_name="large.pdf", content_type="application/pdf", size_bytes=11 * 1024 * 1024,
        )
    with pytest.raises(Exception):
        _safe_attachment_name("../")


def test_support_attachment_migration_follows_support_rls_and_quarantines_metadata():
    from pathlib import Path

    migration = Path(__file__).parents[1] / "migrations" / "versions" / "0055_support_attachments.py"
    source = migration.read_text()
    assert 'revision = "0055_support_attachments"' in source
    assert 'down_revision = "0054_support_row_level_security"' in source
    assert "support_attachment_select" in source
    assert "support_attachment_insert" in source
    assert "support_attachment_update" in source


def test_support_attachments_remain_quarantined_until_security_review():
    from fastapi import HTTPException
    from app.api.support import _attachment_download

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, SupportTicket.__table__,
        SupportMessage.__table__, SupportAttachment.__table__, AuditEvent.__table__,
    ])
    with Session(engine) as db:
        ticket = SupportTicket(
            ticket_number="OCS-QUARANTINE1", subject="Attachment review", category="technical",
            contact_name="Owner", contact_email="owner@example.com",
        )
        db.add(ticket)
        db.flush()
        pending = SupportAttachment(
            ticket_id=ticket.id, file_name="evidence.pdf", object_key="support/test/object",
            content_type="application/pdf", size_bytes=128, status="pending_scan",
        )
        db.add(pending)
        db.commit()
        with pytest.raises(HTTPException) as denied:
            _attachment_download(pending)
        assert denied.value.status_code == 409
        assert "security review" in denied.value.detail
    engine.dispose()


def test_clamav_scan_response_parser_requires_explicit_verdict():
    from app.api.support import _parse_clamav_response
    assert _parse_clamav_response('stream: OK' + chr(0)) == ('clean', None)
    assert _parse_clamav_response('stream: Eicar-Test-Signature FOUND' + chr(0)) == ('infected', 'Eicar-Test-Signature')
    with pytest.raises(RuntimeError):
        _parse_clamav_response('stream: ERROR' + chr(0))


def test_support_attachment_scan_evidence_migration_follows_webhooks():
    from pathlib import Path
    migration = Path(__file__).parents[1] / 'migrations' / 'versions' / '0058_support_attachment_scan_evidence.py'
    source = migration.read_text()
    assert 'revision = "0058_support_attachment_scan_evidence"' in source
    assert 'down_revision = "0057_developer_webhooks"' in source
    for column in ('scan_engine', 'scan_result', 'scan_signature', 'scanned_at'):
        assert column in source


def test_clamav_configuration_requires_a_private_scanner_host():
    from pydantic import ValidationError
    from app.core.config import Settings

    configured = Settings(_env_file=None, support_attachment_scanning_enabled=True,
                          clamav_host="clamav.internal")
    assert configured.clamav_host == "clamav.internal"
    private_ip = Settings(_env_file=None, support_attachment_scanning_enabled=True,
                          clamav_host="10.20.0.15")
    assert private_ip.clamav_host == "10.20.0.15"
    for unsafe_host in ("", "8.8.8.8", "clamav.example.com"):
        with pytest.raises(ValidationError):
            Settings(_env_file=None, support_attachment_scanning_enabled=True,
                     clamav_host=unsafe_host)


def test_production_object_storage_requires_automated_attachment_scanning():
    from pydantic import ValidationError
    from app.core.config import Settings

    with pytest.raises(ValidationError, match="SUPPORT_ATTACHMENT_SCANNING_ENABLED"):
        Settings(
            _env_file=None, app_env="production", debug=False,
            secret_key="a" * 48, supabase_db_url="", database_url="postgresql://user:pass@db.project.supabase.co/app",
            cors_origins="https://app.example.com", trusted_hosts="api.example.com",
            force_https=True, portal_redirect_origins="https://support.example.com",
            integration_object_storage_enabled=True,
            support_attachment_scanning_enabled=False,
        )


def test_clamav_response_parser_accepts_clean_and_detects_infected_results():
    from app.services.support_scanner import parse_clamav_response
    assert parse_clamav_response(b"stream: OK" + bytes([0])) is False
    assert parse_clamav_response(b"stream: Eicar-Test-Signature FOUND" + bytes([0])) is True


def test_clamav_response_parser_fails_closed_on_errors():
    from app.services.support_scanner import parse_clamav_response
    with pytest.raises(ValueError):
        parse_clamav_response(b"stream: ERROR" + bytes([0]))
    with pytest.raises(ValueError):
        parse_clamav_response(b"unexpected response")


def test_authenticated_ticket_submission_is_bound_to_active_tenant_membership():
    from fastapi import HTTPException
    from app.api.support import create_authenticated_ticket

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, Membership.__table__,
        SupportTicket.__table__, SupportMessage.__table__, SupportAttachment.__table__, AuditEvent.__table__,
    ])
    try:
        with Session(engine) as db:
            org = Organization(name="Support Tenant", slug="support-tenant")
            other = Organization(name="Other Support Tenant", slug="other-support-tenant")
            user = User(email="support-user@example.test", full_name="Support User", password_hash="unused")
            db.add_all([org, other, user])
            db.flush()
            membership = Membership(user_id=user.id, organization_id=org.id, role="staff", is_active=True)
            db.add(membership)
            db.commit()

            payload = SupportTicketCreateIn(
                subject="Workspace access issue", category="technical",
                message="The authenticated workspace does not load after sign in.",
                contact_name=user.full_name, contact_email=user.email,
                organization_id=org.id,
            )
            created = create_authenticated_ticket(payload, user=user, db=db)
            assert created["organization_id"] == org.id
            assert created["created_by_user_id"] == user.id

            foreign_payload = SupportTicketCreateIn(
                subject="Foreign tenant issue", category="account",
                message="This request must not be attached to another organization.",
                contact_name=user.full_name, contact_email=user.email,
                organization_id=other.id,
            )
            with pytest.raises(HTTPException) as denied:
                create_authenticated_ticket(foreign_payload, user=user, db=db)
            assert denied.value.status_code == 403

            membership.is_active = False
            db.commit()
            with pytest.raises(HTTPException) as revoked:
                create_authenticated_ticket(payload, user=user, db=db)
            assert revoked.value.status_code == 403
    finally:
        engine.dispose()


def test_authenticated_support_ticket_list_is_scoped_to_selected_organization():
    from fastapi import HTTPException
    from app.api.support import list_my_tickets

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, Membership.__table__,
        SupportTicket.__table__, SupportMessage.__table__, SupportAttachment.__table__, AuditEvent.__table__,
    ])
    try:
        with Session(engine) as db:
            org_a = Organization(name="Tenant A", slug="tenant-a")
            org_b = Organization(name="Tenant B", slug="tenant-b")
            staff = User(email="staff@a.test", full_name="Staff", password_hash="unused")
            colleague = User(email="colleague@a.test", full_name="Colleague", password_hash="unused")
            admin = User(email="admin@a.test", full_name="Admin", password_hash="unused")
            db.add_all([org_a, org_b, staff, colleague, admin])
            db.flush()
            db.add_all([
                Membership(user_id=staff.id, organization_id=org_a.id, role="staff", is_active=True),
                Membership(user_id=colleague.id, organization_id=org_a.id, role="staff", is_active=True),
                Membership(user_id=admin.id, organization_id=org_a.id, role="org_admin", is_active=True),
                Membership(user_id=staff.id, organization_id=org_b.id, role="staff", is_active=True),
            ])
            db.flush()
            own_a = SupportTicket(
                ticket_number="OCS-OWNTENANTA", subject="My Tenant A issue", category="technical",
                contact_name="Staff", contact_email=staff.email, organization_id=org_a.id,
                created_by_user_id=staff.id,
            )
            colleague_a = SupportTicket(
                ticket_number="OCS-COLLEAGUEA", subject="Colleague Tenant A issue", category="technical",
                contact_name="Colleague", contact_email=colleague.email, organization_id=org_a.id,
                created_by_user_id=colleague.id,
            )
            own_b = SupportTicket(
                ticket_number="OCS-OWNTENANTB", subject="My Tenant B issue", category="technical",
                contact_name="Staff", contact_email=staff.email, organization_id=org_b.id,
                created_by_user_id=staff.id,
            )
            db.add_all([own_a, colleague_a, own_b])
            db.commit()

            staff_a = list_my_tickets(x_organization_id=org_a.id, user=staff, db=db)
            assert [item["ticket_number"] for item in staff_a] == [own_a.ticket_number]
            admin_a = list_my_tickets(x_organization_id=org_a.id, user=admin, db=db)
            assert {item["ticket_number"] for item in admin_a} == {
                own_a.ticket_number, colleague_a.ticket_number,
            }
            staff_b = list_my_tickets(x_organization_id=org_b.id, user=staff, db=db)
            assert [item["ticket_number"] for item in staff_b] == [own_b.ticket_number]
            personal = list_my_tickets(x_organization_id=None, user=staff, db=db)
            assert personal == []
            with pytest.raises(HTTPException) as denied:
                list_my_tickets(x_organization_id=99999, user=staff, db=db)
            assert denied.value.status_code == 403
    finally:
        engine.dispose()


def test_internal_support_notes_are_visible_only_to_platform_support():
    from app.api.support import _ticket_out
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, SupportTicket.__table__,
        SupportMessage.__table__, SupportAttachment.__table__, AuditEvent.__table__,
    ])
    with Session(engine) as db:
        ticket = SupportTicket(
            ticket_number="OCS-INTERNAL001", subject="Private investigation", category="security",
            contact_name="Requester", contact_email="requester@example.com",
        )
        db.add(ticket)
        db.flush()
        db.add_all([
            SupportMessage(ticket_id=ticket.id, author_name="Support", body="Public update", is_staff=True),
            SupportMessage(ticket_id=ticket.id, author_name="Support", body="Internal escalation detail", is_staff=True, is_internal=True),
        ])
        db.commit()
        public_view = _ticket_out(ticket, db, include_messages=True)
        staff_view = _ticket_out(ticket, db, include_messages=True, include_internal_messages=True)
        assert [item["body"] for item in public_view["messages"]] == ["Public update"]
        assert [item["body"] for item in staff_view["messages"]] == ["Public update", "Internal escalation detail"]
    engine.dispose()


def test_internal_support_note_endpoint_is_registered():
    from app.main import app
    assert "/api/v1/support/admin/tickets/{ticket_number}/notes" in app.openapi()["paths"]


def test_internal_note_migration_is_chained_after_current_head():
    from pathlib import Path
    migration = Path(__file__).parents[1] / "migrations" / "versions" / "0112_support_internal_notes.py"
    source = migration.read_text()
    assert 'revision = "0112_support_internal_notes"' in source
    assert 'down_revision = "0105_pos_peripheral_delivery_retry_lease"' in source
    assert '"is_internal"' in source


def test_support_verification_tokens_are_hashed_and_single_use_fields_are_persistent():
    from datetime import datetime, timedelta, timezone
    from app.api.support import _hash_token
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, SupportTicket.__table__,
        SupportTicketVerification.__table__, SupportTicketEvent.__table__,
    ])
    with Session(engine) as db:
        ticket = SupportTicket(ticket_number="OCS-VERIFY0001", subject="Verify owner",
            category="general", status="pending_verification", contact_name="Guest",
            contact_email="guest@example.test")
        db.add(ticket); db.flush()
        raw = "secret-verification-token-value-that-is-long-enough"
        row = SupportTicketVerification(ticket_id=ticket.id, ticket_number=ticket.ticket_number, guest_token_hash=ticket.guest_token_hash,
            email=ticket.contact_email, token_hash=_hash_token(raw), expires_at=datetime.now(timezone.utc)+timedelta(minutes=30))
        db.add(row); db.commit()
        assert row.token_hash != raw
        assert row.token_hash == _hash_token(raw)
        assert row.consumed_at is None and row.attempts == 0
    engine.dispose()


def test_support_status_payload_supports_all_controlled_states_and_reasons():
    from app.core.schemas import SupportStatusIn
    from fastapi import HTTPException
    assert SupportStatusIn(status="escalated", reason="Customer impact is severe").status == "escalated"
    with pytest.raises(ValidationError):
        SupportStatusIn(status="invented_status")
    assert SupportStatusIn(status="closed", reason="Issue resolved and confirmed").reason.startswith("Issue")


def test_support_feedback_requires_valid_rating_and_reopen_reason():
    from app.core.schemas import SupportFeedbackIn, SupportReopenIn
    assert SupportFeedbackIn(rating=5,comment="Resolved quickly").rating==5
    with pytest.raises(ValidationError):
        SupportFeedbackIn(rating=6)
    with pytest.raises(ValidationError):
        SupportReopenIn(reason="No")
    assert SupportReopenIn(reason="The issue is still occurring").reason.startswith("The issue")


def test_support_reopen_window_and_feedback_are_persisted():
    from datetime import datetime, timedelta, timezone
    from fastapi import HTTPException
    from app.api.support import _reopen_support_ticket, _record_support_feedback
    from app.core.schemas import SupportFeedbackIn
    engine=create_engine("sqlite://")
    Base.metadata.create_all(engine, tables=[
        User.__table__,Organization.__table__,SupportTicket.__table__,SupportMessage.__table__,SupportAttachment.__table__,
        SupportTicketEvent.__table__,SupportNotification.__table__,AuditEvent.__table__,
    ])
    try:
        with Session(engine) as db:
            ticket=SupportTicket(ticket_number="OCS-REOPEN001",subject="Resolved issue",category="technical",
                status="resolved",contact_name="Guest",contact_email="guest@example.test",
                resolved_at=datetime.now(timezone.utc)-timedelta(days=1))
            db.add(ticket);db.commit()
            feedback=_record_support_feedback(ticket,SupportFeedbackIn(rating=4,comment="Helpful support"),None,db)
            assert feedback["feedback_rating"]==4
            reopened=_reopen_support_ticket(ticket,"The error returned after resolution",None,db)
            assert reopened["status"]=="reopened"
            assert reopened["feedback_rating"]==4
            assert ticket.resolved_at is None and ticket.sla_due_at is not None
            expired=SupportTicket(ticket_number="OCS-REOPEN002",subject="Old issue",category="technical",
                status="closed",contact_name="Guest",contact_email="guest@example.test",
                closed_at=datetime.now(timezone.utc)-timedelta(days=30))
            db.add(expired);db.commit()
            with pytest.raises(HTTPException) as denied:
                _reopen_support_ticket(expired,"Please reopen this old issue",None,db)
            assert denied.value.status_code==409
    finally:
        engine.dispose()


def test_support_notifications_are_recipient_scoped_and_mark_read():
    from app.api.support import _queue_support_notifications, list_my_support_notifications, mark_my_support_notification_read
    engine=create_engine("sqlite://")
    Base.metadata.create_all(engine, tables=[
        User.__table__,Organization.__table__,SupportTicket.__table__,SupportNotification.__table__,AuditEvent.__table__,
    ])
    try:
        with Session(engine) as db:
            owner=User(email="ticket-owner@example.test",password_hash="unused")
            admin=User(email="support-admin@example.test",password_hash="unused",platform_role="platform_admin")
            db.add_all([owner,admin]);db.flush()
            ticket=SupportTicket(ticket_number="OCS-NOTIFY001",subject="Notification test",category="general",
                contact_name="Owner",contact_email=owner.email,created_by_user_id=owner.id)
            db.add(ticket);db.flush()
            _queue_support_notifications(db,ticket,"staff_reply","Support replied","A response is available",requester=True)
            db.commit()
            owner_rows=list_my_support_notifications(False,50,owner,db)
            admin_rows=list_my_support_notifications(False,50,admin,db)
            assert owner_rows["unread_count"]==1
            assert admin_rows["unread_count"]==1
            marked=mark_my_support_notification_read(owner_rows["items"][0]["id"],owner,db)
            assert marked["is_read"] is True
            assert list_my_support_notifications(True,50,owner,db)["unread_count"]==0
            assert list_my_support_notifications(True,50,admin,db)["unread_count"]==1
    finally:
        engine.dispose()


def test_support_sla_uses_working_hours_weekends_holidays_and_priority(monkeypatch):
    from datetime import datetime, timezone
    from zoneinfo import ZoneInfo
    from app.api.support import _support_sla_deadline
    from app.core.config import settings
    monkeypatch.setattr(settings,"support_sla_use_business_hours",True)
    monkeypatch.setattr(settings,"support_sla_timezone","Africa/Nairobi")
    monkeypatch.setattr(settings,"support_sla_business_start_hour",8)
    monkeypatch.setattr(settings,"support_sla_business_end_hour",17)
    monkeypatch.setattr(settings,"support_sla_holidays","")
    start=datetime(2026,11,20,16,0,tzinfo=ZoneInfo("Africa/Nairobi")) # Friday
    standard=_support_sla_deadline(start,120,"normal")
    urgent=_support_sla_deadline(start,120,"urgent")
    assert standard.astimezone(ZoneInfo("Africa/Nairobi"))==datetime(2026,11,23,9,0,tzinfo=ZoneInfo("Africa/Nairobi"))
    assert urgent.astimezone(ZoneInfo("Africa/Nairobi"))==datetime(2026,11,20,17,0,tzinfo=ZoneInfo("Africa/Nairobi"))
    monkeypatch.setattr(settings,"support_sla_holidays","2026-11-23")
    holiday=_support_sla_deadline(start,120,"normal")
    assert holiday.astimezone(ZoneInfo("Africa/Nairobi"))==datetime(2026,11,24,9,0,tzinfo=ZoneInfo("Africa/Nairobi"))


def test_support_module_and_branch_payload_fields_are_optional_and_validated():
    payload=SupportTicketCreateIn(subject="Payment issue",category="billing",
        message="The payment screen fails after confirmation.",contact_name="Tenant Admin",
        contact_email="tenant@example.test",organization_id=12,branch_id="branch-001",module_key="payments")
    assert payload.module_key=="payments" and payload.branch_id=="branch-001"
    with pytest.raises(ValidationError):
        SupportTicketCreateIn(subject="Payment issue",category="billing",
            message="The payment screen fails after confirmation.",contact_name="Tenant Admin",
            contact_email="tenant@example.test",module_key="Payments With Spaces")


def test_support_branch_and_module_migration_is_chained():
    from pathlib import Path
    migration=Path(__file__).parents[1]/"migrations"/"versions"/"0116_support_module_branch_scope.py"
    source=migration.read_text()
    assert 'revision = "0116_support_module_branch_scope"' in source
    assert 'down_revision = "0115_support_feedback_reopen"' in source
    assert "onecore_branch_scope_restrictive" in source


def test_public_email_verification_grants_ticket_scoped_access_once(monkeypatch):
    from fastapi import HTTPException
    from datetime import datetime, timedelta, timezone
    from starlette.requests import Request
    from app.api import support as support_api
    from app.core.schemas import PublicSupportVerificationIn
    engine=create_engine("sqlite://")
    Base.metadata.create_all(engine, tables=[
        User.__table__,Organization.__table__,SupportTicket.__table__,
        SupportTicketVerification.__table__,SupportTicketEvent.__table__,
    ])
    request=Request({"type":"http","method":"POST","path":"/api/v1/support/public/tickets/verify",
        "headers":[],"query_string":b"","client":("127.0.0.1",1234),"server":("test",80),"scheme":"http"})
    monkeypatch.setattr(support_api,"enforce_public_write_limit",lambda request,key:None)
    try:
        with Session(engine) as db:
            original_execute=db.execute
            def execute_with_rls_context(statement,params=None,*args,**kwargs):
                if "set_config" in str(statement):
                    return None
                return original_execute(statement,params,*args,**kwargs)
            monkeypatch.setattr(db,"execute",execute_with_rls_context)
            raw="high-entropy-one-time-verification-token-0123456789"
            ticket=SupportTicket(ticket_number="OCS-PUBLICVERIFY1",subject="Public access",
                category="general",status="pending_verification",contact_name="Guest",
                contact_email="guest@example.test",guest_token_hash=support_api._hash_token("discarded-provisional-token"))
            db.add(ticket);db.flush()
            verification=SupportTicketVerification(ticket_id=ticket.id,ticket_number=ticket.ticket_number,guest_token_hash=ticket.guest_token_hash,
                email=ticket.contact_email,token_hash=support_api._hash_token(raw),expires_at=datetime.now(timezone.utc)+timedelta(minutes=30))
            db.add(verification);db.commit()
            result=support_api.verify_public_ticket(
                PublicSupportVerificationIn(ticket_number=ticket.ticket_number,token=raw),request,db)
            assert result["status"]=="open"
            assert result["access_token"]
            assert ticket.guest_token_hash==support_api._hash_token(result["access_token"])
            assert verification.consumed_at is not None
            accessible=support_api._guest_ticket(db,ticket.ticket_number,result["access_token"])
            assert accessible.id==ticket.id
            with pytest.raises(HTTPException) as reused:
                support_api.verify_public_ticket(
                    PublicSupportVerificationIn(ticket_number=ticket.ticket_number,token=raw),request,db)
            assert reused.value.status_code==410
    finally:
        engine.dispose()


def test_public_email_verification_rejects_expired_and_mismatched_tokens(monkeypatch):
    from fastapi import HTTPException
    from datetime import datetime, timedelta, timezone
    from starlette.requests import Request
    from app.api import support as support_api
    from app.core.schemas import PublicSupportVerificationIn
    engine=create_engine("sqlite://")
    Base.metadata.create_all(engine, tables=[
        User.__table__,Organization.__table__,SupportTicket.__table__,
        SupportTicketVerification.__table__,SupportTicketEvent.__table__,
    ])
    request=Request({"type":"http","method":"POST","path":"/api/v1/support/public/tickets/verify",
        "headers":[],"query_string":b"","client":("127.0.0.1",1234),"server":("test",80),"scheme":"http"})
    monkeypatch.setattr(support_api,"enforce_public_write_limit",lambda request,key:None)
    try:
        with Session(engine) as db:
            original_execute=db.execute
            monkeypatch.setattr(db,"execute",lambda statement,params=None,*a,**kw: None if "set_config" in str(statement) else original_execute(statement,params,*a,**kw))
            ticket=SupportTicket(ticket_number="OCS-PUBLICEXPIRE1",subject="Expired token",
                category="general",status="pending_verification",contact_name="Guest",
                contact_email="guest@example.test",guest_token_hash=support_api._hash_token("provisional"))
            db.add(ticket);db.flush()
            expired=SupportTicketVerification(ticket_id=ticket.id,ticket_number=ticket.ticket_number,guest_token_hash=ticket.guest_token_hash,
                email=ticket.contact_email,token_hash=support_api._hash_token("expired-token-012345678901234567890123456789"),
                expires_at=datetime.now(timezone.utc)-timedelta(minutes=1))
            db.add(expired);db.commit()
            with pytest.raises(HTTPException) as expired_error:
                support_api.verify_public_ticket(PublicSupportVerificationIn(
                    ticket_number=ticket.ticket_number,token="expired-token-012345678901234567890123456789"),request,db)
            assert expired_error.value.status_code==410
            fresh="valid-token-012345678901234567890123456789"
            row=SupportTicketVerification(ticket_id=ticket.id,ticket_number=ticket.ticket_number,guest_token_hash=ticket.guest_token_hash,
                email=ticket.contact_email,token_hash=support_api._hash_token(fresh),expires_at=datetime.now(timezone.utc)+timedelta(minutes=30))
            db.add(row);db.commit()
            with pytest.raises(HTTPException) as mismatch:
                support_api.verify_public_ticket(PublicSupportVerificationIn(
                    ticket_number="OCS-WRONGREFERENCE1",token=fresh),request,db)
            assert mismatch.value.status_code==404
            assert row.attempts==1
    finally:
        engine.dispose()


def test_support_sla_worker_emits_warning_and_breach_once():
    from datetime import datetime, timedelta, timezone
    from app.workers.support_sla_alerts import process_due_support_sla_alerts
    engine=create_engine("sqlite://")
    Base.metadata.create_all(engine, tables=[
        User.__table__,Organization.__table__,SupportTicket.__table__,
        SupportTicketEvent.__table__,SupportNotification.__table__,
    ])
    try:
        with Session(engine) as db:
            admin=User(email="sla-admin@example.test",password_hash="unused",platform_role="platform_admin")
            db.add(admin);db.flush()
            now=datetime(2026,11,19,12,0,tzinfo=timezone.utc)
            ticket=SupportTicket(ticket_number="OCS-SLA000001",subject="SLA test",category="technical",
                status="open",contact_name="Guest",contact_email="guest@example.test",
                response_due_at=now+timedelta(minutes=10),sla_due_at=now+timedelta(minutes=50))
            db.add(ticket);db.commit()
            assert process_due_support_sla_alerts(db,now)==1
            assert ticket.response_sla_warning_at is not None
            assert db.query(SupportNotification).filter_by(ticket_id=ticket.id).count()==1
            assert process_due_support_sla_alerts(db,now)==0
            ticket.response_due_at=now-timedelta(minutes=1)
            db.commit()
            assert process_due_support_sla_alerts(db,now)==1
            assert ticket.response_sla_breached_at is not None
            assert ticket.status == "escalated"
            assert db.query(SupportTicketEvent).filter_by(ticket_id=ticket.id,event_type="sla_breach").count()==1
    finally:
        engine.dispose()


def test_support_email_outbox_encrypts_payload_and_retries_until_provider_accepts(monkeypatch):
    from datetime import datetime, timedelta, timezone
    from cryptography.fernet import Fernet
    from app.api.support import _queue_support_email
    from app.workers import support_email_outbox
    from app.core.config import settings
    engine=create_engine("sqlite://")
    Base.metadata.create_all(engine, tables=[
        User.__table__,Organization.__table__,SupportTicket.__table__,
        SupportTicketVerification.__table__,SupportTicketEvent.__table__,SupportEmailOutbox.__table__,
    ])
    monkeypatch.setattr(settings,"identity_email_encryption_key",Fernet.generate_key().decode())
    monkeypatch.setattr(settings,"integration_email_enabled",True)
    monkeypatch.setattr(settings,"resend_api_key","re_test_support")
    monkeypatch.setattr(settings,"email_from","support@example.test")
    monkeypatch.setattr(settings,"public_site_url","https://onecore.example.test")
    now=datetime(2026,11,19,12,0,tzinfo=timezone.utc)
    try:
        with Session(engine) as db:
            ticket=SupportTicket(ticket_number="OCS-OUTBOX0001",subject="Outbox test",category="general",
                status="open",contact_name="Guest",contact_email="guest@example.test")
            db.add(ticket);db.commit()
            assert _queue_support_email(db,ticket,"OneCore reply","Your ticket has an update.","outbox-test-001")
            db.commit()
            row=db.query(SupportEmailOutbox).one()
            assert "Your ticket has an update" not in row.encrypted_payload
            class FailedResponse:
                is_error=True
                status_code=503
                def json(self): return {}
            monkeypatch.setattr(support_email_outbox.httpx,"post",lambda *a,**k:FailedResponse())
            assert support_email_outbox.process_due_support_email_outbox(db,now)==1
            assert row.status=="queued" and row.attempts==1
            assert row.next_attempt_at is not None
            class AcceptedResponse:
                is_error=False
                status_code=200
                def json(self): return {"id":"resend-message-001"}
            monkeypatch.setattr(support_email_outbox.httpx,"post",lambda *a,**k:AcceptedResponse())
            assert support_email_outbox.process_due_support_email_outbox(db,now+timedelta(minutes=2))==1
            assert row.status=="sent" and row.provider_message_id=="resend-message-001"
            assert db.query(SupportTicketEvent).filter_by(ticket_id=ticket.id,event_type="email_delivery").count()==2
    finally:
        engine.dispose()


def test_support_notification_targets_include_assignee_and_requester():
    from types import SimpleNamespace
    from app.api import support as support_api
    ticket = SimpleNamespace(id=71, assigned_to_user_id=12, created_by_user_id=34)
    added = []
    class FakeQuery:
        def filter(self, *args): return self
        def all(self): return [(56,)]
    class FakeDB:
        def add(self, row): added.append(row)
        def query(self, model): return FakeQuery()
    support_api._queue_support_notifications(
        FakeDB(), ticket, "ticket_status_changed", "Status changed", "Updated",
        requester=True,
    )
    assert {row.recipient_user_id for row in added} == {12, 34, 56}


def test_support_verification_email_uses_readable_multiline_body(monkeypatch):
    from datetime import datetime, timezone
    from types import SimpleNamespace
    from app.api import support as support_api
    captured = {}
    monkeypatch.setattr(support_api.settings, "public_site_url", "https://onecore.co.ke")
    monkeypatch.setattr(support_api, "_queue_support_email",
        lambda db, ticket, subject, body, event_key, verification_id=None:
            captured.update(body=body, subject=subject, event_key=event_key) or True)
    ticket = SimpleNamespace(contact_name="Jane", ticket_number="OCS-123456789ABC")
    verification = SimpleNamespace(id=7, last_error="")
    assert support_api._queue_support_verification_email(ticket, "a"*54, verification, object())
    assert "\\n" not in captured["body"]
    assert "\n\n" in captured["body"]
    assert "https://onecore.co.ke/support/verify#ticket=OCS-123456789ABC&token=" in captured["body"]


def test_existing_identity_worker_runs_support_email_and_sla_maintenance(monkeypatch):
    from app.workers import identity_email_delivery
    from app.workers import support_email_outbox, support_sla_alerts

    calls = []
    monkeypatch.setattr(support_email_outbox, "run_support_email_outbox",
                        lambda: calls.append("email") or 3)
    monkeypatch.setattr(support_sla_alerts, "run_support_sla_alerts",
                        lambda: calls.append("sla") or 2)

    assert identity_email_delivery._run_support_maintenance() == (3, 2)
    assert calls == ["email", "sla"]


@pytest.mark.parametrize("status", ["resolved", "closed", "rejected"])
def test_public_support_attachments_are_rejected_after_ticket_closure(status):
    from types import SimpleNamespace
    from fastapi import HTTPException
    from app.api.support import _create_attachment_upload

    ticket = SimpleNamespace(status=status)
    payload = SimpleNamespace(content_type="application/pdf", file_name="evidence.pdf", size_bytes=100)
    with pytest.raises(HTTPException) as exc:
        _create_attachment_upload(ticket, payload, None, object())
    assert exc.value.status_code == 409


@pytest.fixture
def support_http_api(monkeypatch):
    """Exercise authenticated and public support HTTP routes against isolated SQLite."""
    from fastapi.testclient import TestClient
    from app.core.database import get_db
    from app.core.security import current_user
    from app.core.models import Branch, SystemNotice
    from app.main import app
    import app.api.support as support

    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    tables = [
        User.__table__, Organization.__table__, Membership.__table__, Branch.__table__,
        SupportTicket.__table__, SupportMessage.__table__, SupportTicketVerification.__table__,
        SupportTicketEvent.__table__, SupportNotification.__table__, SupportAttachment.__table__,
        AuditEvent.__table__, SystemNotice.__table__,
    ]
    Base.metadata.create_all(engine, tables=tables)
    db = Session(engine)

    owner = User(email="owner@tenant-a.test", full_name="Tenant A Owner", password_hash="x", is_active=True)
    branch_user = User(email="branch@tenant-a.test", full_name="Branch User", password_hash="x", is_active=True)
    foreign_user = User(email="foreign@tenant-b.test", full_name="Tenant B User", password_hash="x", is_active=True)
    db.add_all([owner, branch_user, foreign_user])
    db.flush()
    org_a = Organization(name="Tenant A", slug="support-tenant-a", owner_user_id=owner.id, is_active=True)
    org_b = Organization(name="Tenant B", slug="support-tenant-b", owner_user_id=foreign_user.id, is_active=True)
    db.add_all([org_a, org_b])
    db.flush()
    branch_a = Branch(id="support-a-branch", organization_id=org_a.id, code="A1", name="A1", is_active=True)
    branch_b = Branch(id="support-b-branch", organization_id=org_a.id, code="A2", name="A2", is_active=True)
    db.add_all([branch_a, branch_b])
    db.flush()
    owner_membership = Membership(user_id=owner.id, organization_id=org_a.id, role="org_admin", branch_scope="*", is_active=True)
    branch_membership = Membership(user_id=branch_user.id, organization_id=org_a.id, role="branch_admin", branch_scope=branch_b.id, is_active=True)
    foreign_membership = Membership(user_id=foreign_user.id, organization_id=org_b.id, role="org_admin", branch_scope="*", is_active=True)
    db.add_all([owner_membership, branch_membership, foreign_membership])
    db.commit()

    state = {"user": owner}
    def override_db():
        yield db
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[current_user] = lambda: state["user"]

    issued_tokens = []
    monkeypatch.setattr(support, "enforce_public_write_limit", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        support, "_queue_support_verification_email",
        lambda ticket, raw_token, verification, session: issued_tokens.append(raw_token) or True,
    )
    client = TestClient(app)
    yield type("SupportApiState", (), {
        "client": client, "db": db, "state": state, "issued_tokens": issued_tokens,
        "owner": owner, "branch_user": branch_user, "foreign_user": foreign_user,
        "org_a": org_a, "org_b": org_b, "branch_a": branch_a, "branch_b": branch_b,
    })()
    app.dependency_overrides.clear()
    db.close()
    engine.dispose()


def test_public_support_http_create_verify_reply_and_token_isolation(support_http_api):
    api = support_http_api
    created = api.client.post("/api/v1/support/public/tickets", json={
        "subject": "Cannot access my account",
        "category": "account",
        "message": "I cannot sign in to my OneCore account.",
        "contact_name": "Public Requester",
        "contact_email": "public.requester@example.test",
    })
    assert created.status_code == 201, created.text
    ticket_number = created.json()["ticket_number"]
    assert created.json()["status"] == "pending_verification"
    assert created.json()["verification_required"] is True
    assert len(api.issued_tokens) == 1

    raw_verification_token = api.issued_tokens[0]
    verified = api.client.post("/api/v1/support/public/tickets/verify", json={
        "ticket_number": ticket_number, "token": raw_verification_token,
    })
    assert verified.status_code == 200, verified.text
    access_token = verified.json()["access_token"]
    assert verified.json()["status"] == "open"

    reply = api.client.post(
        f"/api/v1/support/public/tickets/{ticket_number}/messages",
        headers={"X-Support-Access-Token": access_token},
        json={"body": "I have added more information about the login failure."},
    )
    assert reply.status_code == 201, reply.text
    assert any(
        message["body"] == "I have added more information about the login failure."
        for message in reply.json()["messages"]
    )

    denied = api.client.get(
        f"/api/v1/support/public/tickets/{ticket_number}",
        headers={"X-Support-Access-Token": "x" * 48},
    )
    assert denied.status_code == 404
    replay = api.client.post("/api/v1/support/public/tickets/verify", json={
        "ticket_number": ticket_number, "token": raw_verification_token,
    })
    assert replay.status_code == 410


def test_public_reply_persists_when_notification_enqueue_fails(support_http_api, monkeypatch):
    import app.api.support as support

    api = support_http_api
    created = api.client.post("/api/v1/support/public/tickets", json={
        "subject": "Public reply notification test",
        "category": "technical",
        "message": "Please help with the public support form.",
        "contact_name": "Public Requester",
        "contact_email": "public.reply@example.test",
    })
    assert created.status_code == 201, created.text
    ticket_number = created.json()["ticket_number"]
    verified = api.client.post("/api/v1/support/public/tickets/verify", json={
        "ticket_number": ticket_number, "token": api.issued_tokens[0],
    })
    assert verified.status_code == 200, verified.text

    def fail_notifications(*args, **kwargs):
        raise RuntimeError("simulated notification RLS rejection")

    monkeypatch.setattr(support, "_queue_support_notifications", fail_notifications)
    response = api.client.post(
        f"/api/v1/support/public/tickets/{ticket_number}/messages",
        headers={"X-Support-Access-Token": verified.json()["access_token"]},
        json={"body": "Additional details for support."},
    )
    assert response.status_code == 201, response.text
    assert any(message["body"] == "Additional details for support." for message in response.json()["messages"])


def test_authenticated_support_http_create_read_reply_and_tenant_branch_isolation(support_http_api):
    api = support_http_api
    created = api.client.post("/api/v1/support/tickets", json={
        "subject": "Tenant A branch issue",
        "category": "technical",
        "message": "The branch cannot complete its daily reconciliation.",
        "contact_name": api.owner.full_name,
        "contact_email": api.owner.email,
        "organization_id": api.org_a.id,
        "branch_id": api.branch_a.id,
        "module_key": "finance",
    })
    assert created.status_code == 201, created.text
    ticket_number = created.json()["ticket_number"]

    listed = api.client.get(
        "/api/v1/support/tickets",
        headers={"X-Organization-ID": str(api.org_a.id)},
    )
    assert listed.status_code == 200, listed.text
    assert [item["ticket_number"] for item in listed.json()] == [ticket_number]

    reply = api.client.post(
        f"/api/v1/support/tickets/{ticket_number}/messages",
        json={"body": "The issue is still occurring after retrying."},
    )
    assert reply.status_code == 201, reply.text
    assert any(message["body"] == "The issue is still occurring after retrying." for message in reply.json()["messages"])

    # A user in another tenant cannot read this ticket even if they know its number.
    api.state["user"] = api.foreign_user
    foreign_read = api.client.get(f"/api/v1/support/tickets/{ticket_number}")
    assert foreign_read.status_code == 404

    # A member of the same tenant but assigned to another branch cannot read it either.
    api.state["user"] = api.branch_user
    branch_read = api.client.get(f"/api/v1/support/tickets/{ticket_number}")
    assert branch_read.status_code == 404

    # Tenant-header substitution is rejected before any tenant ticket list is returned.
    api.state["user"] = api.foreign_user
    foreign_list = api.client.get(
        "/api/v1/support/tickets",
        headers={"X-Organization-ID": str(api.org_a.id)},
    )
    assert foreign_list.status_code == 403



def test_organization_support_ticket_sets_verified_tenant_and_branch_rls_context(monkeypatch):
    from app.api import support

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, Membership.__table__, Branch.__table__,
        SupportTicket.__table__, SupportMessage.__table__, SupportNotification.__table__,
        AuditEvent.__table__,
    ])
    calls = []
    monkeypatch.setattr(support, "set_verified_organization_context",
                        lambda db, organization_id: calls.append(("organization", organization_id)))
    monkeypatch.setattr(support, "set_verified_branch_scope",
                        lambda db, branch_scope: calls.append(("branch_scope", branch_scope)))
    try:
        with Session(engine) as db:
            org = Organization(name="Support tenant", slug="support-tenant-rls")
            user = User(email="support-rls@example.test", full_name="Support RLS", password_hash="unused")
            db.add_all([org, user])
            db.flush()
            branch = Branch(id="branch-support-rls", organization_id=org.id, code="SUP", name="Support branch")
            membership = Membership(
                user_id=user.id, organization_id=org.id, role="org_admin",
                branch_scope=branch.id, is_active=True,
            )
            db.add_all([branch, membership])
            db.commit()
            payload = SupportTicketCreateIn(
                subject="Branch-scoped support request", category="technical",
                message="Verify branch context is bound before ticket insertion.",
                contact_name=user.full_name, contact_email=user.email,
                organization_id=org.id, branch_id=branch.id,
            )
            created = support.create_authenticated_ticket(payload, user=user, db=db)
            assert created["branch_id"] == branch.id
            assert calls == [("organization", org.id), ("branch_scope", branch.id)]
    finally:
        engine.dispose()


def test_support_notification_static_route_precedes_ticket_number_route():
    from app.main import app

    route_entries = [
        (index, route.path, getattr(route, "methods", set()))
        for index, route in enumerate(app.routes)
        if hasattr(route, "path")
    ]
    notifications = next(
        index for index, path, methods in route_entries
        if path == "/api/v1/support/tickets/notifications" and "GET" in methods
    )
    ticket_detail = next(
        index for index, path, methods in route_entries
        if path == "/api/v1/support/tickets/{ticket_number}" and "GET" in methods
    )
    assert notifications < ticket_detail



def test_public_and_organization_support_submissions_survive_notification_enqueue_failure(
    support_http_api, monkeypatch,
):
    """A notification failure must not roll back the ticket or its first message."""
    import app.api.support as support

    def fail_notifications(*args, **kwargs):
        raise RuntimeError("simulated notification RLS rejection")

    monkeypatch.setattr(support, "_queue_support_notifications", fail_notifications)
    api = support_http_api

    public = api.client.post("/api/v1/support/public/tickets", json={
        "subject": "Public support request",
        "category": "technical",
        "message": "Please help with the public support form.",
        "contact_name": "Public Requester",
        "contact_email": "public.failure@example.test",
    })
    assert public.status_code == 201, public.text
    public_number = public.json()["ticket_number"]
    public_ticket = api.db.query(SupportTicket).filter_by(ticket_number=public_number).one()
    assert public_ticket.guest_token_hash
    assert api.db.query(SupportMessage).filter_by(ticket_id=public_ticket.id).count() == 1
    assert len(api.issued_tokens) == 1

    organization = api.client.post("/api/v1/support/tickets", json={
        "subject": "Organization support request",
        "category": "technical",
        "message": "Please help with the organization support form.",
        "contact_name": api.owner.full_name,
        "contact_email": api.owner.email,
        "organization_id": api.org_a.id,
    })
    assert organization.status_code == 201, organization.text
    organization_number = organization.json()["ticket_number"]
    organization_ticket = api.db.query(SupportTicket).filter_by(
        ticket_number=organization_number
    ).one()
    assert organization_ticket.organization_id == api.org_a.id
    assert api.db.query(SupportMessage).filter_by(
        ticket_id=organization_ticket.id
    ).count() == 1
