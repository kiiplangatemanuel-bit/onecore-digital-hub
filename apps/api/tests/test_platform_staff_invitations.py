import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.database import Base
from app.core.models import AuditEvent, EmailVerification, User
from app.core.identity_models import PlatformPermissionOverride
from app.api import platform_admin, auth_workflows


def test_root_can_invite_platform_staff_with_selected_responsibilities_and_staff_verifies(monkeypatch):
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, AuditEvent.__table__, EmailVerification.__table__,
        PlatformPermissionOverride.__table__,
    ])
    token = "onecore-staff-invite-token-12345678901234567890"
    monkeypatch.setattr(platform_admin.secrets, "token_urlsafe", lambda _size: token)
    queued = []
    monkeypatch.setattr(
        "app.services.identity_email.queue_platform_staff_invitation_email",
        lambda *args, **kwargs: queued.append(kwargs),
    )
    try:
        with Session(engine) as db:
            root = User(
                email="root-staff-invite@example.test", full_name="Root",
                password_hash="unused", platform_role="root_superadmin",
            )
            db.add(root)
            db.commit()
            db.refresh(root)

            created = platform_admin.create_platform_staff_invitation(
                platform_admin.PlatformStaffInvitationIn(
                    email="new.support@example.test",
                    full_name="New Support Officer",
                    platform_role="support_admin",
                    responsibilities=["support.read", "support.manage"],
                    reason="Appointed to manage OneCore customer support.",
                ),
                user=root,
                db=db,
            )
            staff = db.query(User).filter_by(email="new.support@example.test").one()
            assert created["delivery"] == "queued"
            assert queued[0]["delivery_owner_user_id"] == root.id
            assert staff.is_active is False
            assert staff.platform_role == "support_admin"
            assert platform_admin.platform_permissions_for_user(staff, db) == {
                "support.read", "support.manage"
            }
            assert db.query(AuditEvent).filter_by(
                action="platform.staff_invitation.created", resource_id=str(staff.id)
            ).count() == 1

            completed = auth_workflows.complete_platform_staff_invitation(
                auth_workflows.CompletePlatformStaffInvitationIn(
                    token=token,
                    full_name="New Support Officer",
                    password="SupportPassword2026",
                ),
                db=db,
            )
            db.refresh(staff)
            assert completed["status"] == "verified"
            assert completed["staff_login_url"] == "/staffs/login"
            assert staff.is_active is True
            assert staff.platform_role == "support_admin"
            assert db.query(EmailVerification).filter_by(
                user_id=staff.id, consumed_at=None
            ).count() == 0
            assert db.query(AuditEvent).filter_by(
                action="platform.staff_invitation.accepted", resource_id=str(staff.id)
            ).count() == 1

            with pytest.raises(HTTPException) as replay:
                auth_workflows.complete_platform_staff_invitation(
                    auth_workflows.CompletePlatformStaffInvitationIn(
                        token=token,
                        full_name="New Support Officer",
                        password="SupportPassword2026",
                    ),
                    db=db,
                )
            assert replay.value.status_code == 400
    finally:
        engine.dispose()
