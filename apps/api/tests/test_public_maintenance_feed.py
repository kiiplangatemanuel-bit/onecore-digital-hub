from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api.platform_admin import (
    MaintenanceNoticeAcknowledgementIn,
    acknowledge_public_maintenance_notice,
    list_my_maintenance_notice_acknowledgements,
    list_public_maintenance_notices,
    delete_platform_maintenance_window,
)
from app.core.database import Base
from app.core.models import AuditEvent, User
from app.core.platform_operations_models import PlatformMaintenanceWindow


def test_public_maintenance_feed_shows_published_notices_immediately_until_expiry():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[User.__table__, PlatformMaintenanceWindow.__table__])
    try:
        with Session(engine) as db:
            actor = User(email="maintenance-publisher@example.test", full_name="Publisher", password_hash="x")
            db.add(actor)
            db.flush()
            now = datetime.now(timezone.utc)
            scheduled_started = PlatformMaintenanceWindow(
                title="Started scheduled maintenance", description="A short planned interruption.",
                mode="announcement_only", status="scheduled", scope={"services": ["Portal", "API"]},
                timezone="Africa/Nairobi", starts_at=now - timedelta(minutes=5),
                ends_at=now + timedelta(hours=2), requires_approval=False,
                created_by_user_id=actor.id, reason="Planned release window",
            )
            active = PlatformMaintenanceWindow(
                title="Maintenance in progress", description="Database maintenance is underway.",
                mode="database_maintenance", status="active", scope={"services": ["Database"]},
                timezone="Africa/Nairobi", starts_at=now - timedelta(minutes=10),
                ends_at=now + timedelta(minutes=30), requires_approval=False,
                approved_by_user_id=None, created_by_user_id=actor.id, reason="Direct Superadmin maintenance",
            )
            active_future = PlatformMaintenanceWindow(
                title="Published immediately", description="An active notice published ahead of its window.",
                mode="announcement_only", status="active", scope={"services": ["Portal"]},
                timezone="Africa/Nairobi", starts_at=now + timedelta(hours=1),
                ends_at=now + timedelta(hours=2), requires_approval=False,
                created_by_user_id=actor.id, reason="Direct Superadmin publication",
            )
            pending = PlatformMaintenanceWindow(
                title="Pending approval", description="Not yet published.", mode="full_restriction",
                status="pending_approval", scope={}, timezone="Africa/Nairobi",
                starts_at=now + timedelta(hours=3), ends_at=now + timedelta(hours=4),
                requires_approval=True, created_by_user_id=actor.id, reason="Awaiting second approver",
            )
            future_scheduled = PlatformMaintenanceWindow(
                title="Future scheduled restriction", description="Not yet at its start time.",
                mode="partial_restriction", status="scheduled", scope={"services": ["Portal"]},
                timezone="Africa/Nairobi", starts_at=now + timedelta(hours=2),
                ends_at=now + timedelta(hours=3), requires_approval=False,
                created_by_user_id=actor.id, reason="Direct Superadmin action",
            )
            draft = PlatformMaintenanceWindow(
                title="Draft notice", description="Not yet published.", mode="announcement_only",
                status="draft", scope={}, timezone="Africa/Nairobi",
                starts_at=now - timedelta(minutes=1), ends_at=now + timedelta(hours=1),
                requires_approval=False, created_by_user_id=actor.id, reason="Draft",
            )
            cancelled = PlatformMaintenanceWindow(
                title="Cancelled notice", description="No longer published.", mode="announcement_only",
                status="cancelled", scope={}, timezone="Africa/Nairobi",
                starts_at=now - timedelta(minutes=1), ends_at=now + timedelta(hours=1),
                requires_approval=False, created_by_user_id=actor.id, reason="Cancelled",
            )
            expired = PlatformMaintenanceWindow(
                title="Expired window", description="Already finished.", mode="announcement_only",
                status="completed", scope={}, timezone="Africa/Nairobi",
                starts_at=now - timedelta(hours=3), ends_at=now - timedelta(hours=2),
                requires_approval=False, created_by_user_id=actor.id, reason="Finished",
            )
            db.add_all([scheduled_started, active, active_future, pending, future_scheduled, draft, cancelled, expired])
            db.commit()

            notices = list_public_maintenance_notices(db=db)
            assert {item["title"] for item in notices} == {
                "Started scheduled maintenance",
                "Maintenance in progress",
                "Published immediately",
                "Future scheduled restriction",
            }
            assert all(item["status"] == "active" for item in notices)
            # A future scheduled window is visible as soon as Superadmin publishes it.
            future_notice = next(item for item in notices if item["title"] == "Future scheduled restriction")
            assert datetime.fromisoformat(future_notice["starts_at"]) > now
            assert all(set(item) == {
                "id", "title", "description", "mode", "status", "services",
                "timezone", "starts_at", "ends_at", "version", "updated_at",
            } for item in notices)
            assert all(item["ends_at"] for item in notices)
            assert all(item["updated_at"] for item in notices)
            assert any(item["services"] == ["Portal", "API"] for item in notices)
    finally:
        engine.dispose()


def test_maintenance_acknowledgements_are_user_and_version_scoped():
    from fastapi import HTTPException
    import pytest

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, AuditEvent.__table__, PlatformMaintenanceWindow.__table__,
    ])
    try:
        with Session(engine) as db:
            publisher = User(
                email="maintenance-owner@example.test",
                full_name="Publisher",
                password_hash="x",
                platform_role="root_superadmin",
            )
            first_user = User(email="first-user@example.test", full_name="First", password_hash="x")
            second_user = User(email="second-user@example.test", full_name="Second", password_hash="x")
            db.add_all([publisher, first_user, second_user])
            db.flush()
            now = datetime.now(timezone.utc)
            notice = PlatformMaintenanceWindow(
                title="Maintenance notice",
                description="Scheduled platform maintenance.",
                mode="announcement_only",
                status="active",
                scope={"services": ["Portal"]},
                timezone="Africa/Nairobi",
                starts_at=now - timedelta(minutes=1),
                ends_at=now + timedelta(hours=1),
                requires_approval=False,
                created_by_user_id=publisher.id,
                reason="Planned service work",
            )
            db.add(notice)
            db.commit()
            published = list_public_maintenance_notices(db=db)[0]

            acknowledged = acknowledge_public_maintenance_notice(
                notice.id,
                MaintenanceNoticeAcknowledgementIn(version=published["version"]),
                user=first_user,
                db=db,
            )
            assert acknowledged == {
                "notice_id": notice.id,
                "version": published["version"],
                "acknowledged": True,
            }
            assert list_my_maintenance_notice_acknowledgements(user=first_user, db=db) == [
                {"notice_id": notice.id, "version": published["version"]},
            ]
            assert list_my_maintenance_notice_acknowledgements(user=second_user, db=db) == []
            assert [item["id"] for item in list_public_maintenance_notices(db=db)] == [notice.id]

            notice.title = "Updated maintenance notice"
            db.commit()
            updated = list_public_maintenance_notices(db=db)[0]
            assert updated["version"] != published["version"]
            with pytest.raises(HTTPException) as stale_ack:
                acknowledge_public_maintenance_notice(
                    notice.id,
                    MaintenanceNoticeAcknowledgementIn(version=published["version"]),
                    user=first_user,
                    db=db,
                )
            assert stale_ack.value.status_code == 409
            assert list_my_maintenance_notice_acknowledgements(user=first_user, db=db) == [
                {"notice_id": notice.id, "version": published["version"]},
            ]
    finally:
        engine.dispose()



def test_deleted_or_completed_maintenance_windows_disappear_from_public_feed():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[User.__table__, AuditEvent.__table__, PlatformMaintenanceWindow.__table__])
    try:
        with Session(engine) as db:
            actor = User(email="root-maintenance@example.test", full_name="Root", password_hash="x", platform_role="root_superadmin")
            db.add(actor)
            db.flush()
            now = datetime.now(timezone.utc)
            deleted = PlatformMaintenanceWindow(
                title="Delete me", description="Withdraw this notice", mode="announcement_only",
                status="active", scope={}, timezone="Africa/Nairobi", starts_at=now-timedelta(minutes=1),
                ends_at=now+timedelta(hours=1), requires_approval=False, created_by_user_id=actor.id, reason="Test",
            )
            completed = PlatformMaintenanceWindow(
                title="Complete me", description="Finish this notice", mode="announcement_only",
                status="active", scope={}, timezone="Africa/Nairobi", starts_at=now-timedelta(minutes=1),
                ends_at=now+timedelta(hours=1), requires_approval=False, created_by_user_id=actor.id, reason="Test",
            )
            db.add_all([deleted, completed])
            db.commit()
            deleted_id, completed_id = deleted.id, completed.id
            assert len(list_public_maintenance_notices(db=db)) == 2
            delete_platform_maintenance_window(deleted_id, "No longer required", user=actor, db=db)
            completed.status = "completed"
            db.commit()
            assert list_public_maintenance_notices(db=db) == []
            assert db.query(PlatformMaintenanceWindow).filter_by(id=deleted_id).one().status == "cancelled"
            assert db.query(PlatformMaintenanceWindow).filter_by(id=completed_id).one().status == "completed"
            assert db.query(AuditEvent).filter(AuditEvent.action == "platform.maintenance_window_deleted").count() == 1
    finally:
        engine.dispose()
