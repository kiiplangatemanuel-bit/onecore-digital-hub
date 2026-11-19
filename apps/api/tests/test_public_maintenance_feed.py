from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api.platform_admin import (
    MaintenanceWindowIn,
    create_platform_maintenance_window,
    list_public_maintenance_notices,
)
from app.core.database import Base
from app.core.models import User
from app.core.platform_operations_models import PlatformMaintenanceWindow


def test_public_maintenance_feed_exposes_only_scheduled_and_active_windows():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[User.__table__, PlatformMaintenanceWindow.__table__])
    try:
        with Session(engine) as db:
            actor = User(email="maintenance-publisher@example.test", full_name="Publisher", password_hash="x")
            db.add(actor)
            db.flush()
            now = datetime.now(timezone.utc)
            scheduled = PlatformMaintenanceWindow(
                title="Planned maintenance", description="A short planned interruption.",
                mode="partial_restriction", status="scheduled", scope={"services": ["Portal", "API"]},
                timezone="Africa/Nairobi", starts_at=now + timedelta(hours=1),
                ends_at=now + timedelta(hours=2), requires_approval=False,
                created_by_user_id=actor.id, approved_by_user_id=actor.id, reason="Planned release window",
            )
            active = PlatformMaintenanceWindow(
                title="Maintenance in progress", description="Database maintenance is underway.",
                mode="database_maintenance", status="active", scope={"services": ["Database"]},
                timezone="Africa/Nairobi", starts_at=now - timedelta(minutes=10),
                ends_at=now + timedelta(minutes=30), requires_approval=True,
                approved_by_user_id=actor.id, created_by_user_id=actor.id, reason="Approved incident response",
            )
            pending = PlatformMaintenanceWindow(
                title="Pending approval", description="Not yet published.", mode="full_restriction",
                status="pending_approval", scope={}, timezone="Africa/Nairobi",
                starts_at=now + timedelta(hours=3), ends_at=now + timedelta(hours=4),
                requires_approval=True, created_by_user_id=actor.id, reason="Awaiting second approver",
            )
            expired = PlatformMaintenanceWindow(
                title="Expired window", description="Already finished.", mode="announcement_only",
                status="completed", scope={}, timezone="Africa/Nairobi",
                starts_at=now - timedelta(hours=3), ends_at=now - timedelta(hours=2),
                requires_approval=False, created_by_user_id=actor.id, reason="Finished",
            )
            db.add_all([scheduled, active, pending, expired])
            db.commit()

            notices = list_public_maintenance_notices(db=db)
            assert {item["title"] for item in notices} == {
                "Planned maintenance", "Maintenance in progress",
            }
            assert all(item["ends_at"] for item in notices)
            assert any(item["services"] == ["Portal", "API"] for item in notices)
    finally:
        engine.dispose()


def test_root_superadmin_announcement_is_published_but_restrictive_action_requires_second_approval(monkeypatch):
    # Exercise the route function with an isolated SQLite database; no production
    # database or authorization dependency is involved in this unit test.
    import app.api.platform_admin as platform_admin

    monkeypatch.setattr(platform_admin, "_audit", lambda *args, **kwargs: None)
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[User.__table__, PlatformMaintenanceWindow.__table__])
    try:
        with Session(engine) as db:
            actor = User(
                email="root-maintenance@example.test",
                full_name="Root Superadmin",
                password_hash="x",
                platform_role="root_superadmin",
            )
            db.add(actor)
            db.commit()
            now = datetime.now(timezone.utc)

            announcement = create_platform_maintenance_window(
                payload=MaintenanceWindowIn(
                    title="Service update", description="A public information notice.",
                    mode="announcement_only", scope={}, timezone="Africa/Nairobi",
                    starts_at=now + timedelta(minutes=5), ends_at=now + timedelta(hours=1),
                    reason="Inform customers",
                ),
                user=actor,
                db=db,
            )
            assert announcement["status"] == "scheduled"
            stored_announcement = db.query(PlatformMaintenanceWindow).filter_by(id=announcement["id"]).one()
            assert stored_announcement.requires_approval is False
            assert stored_announcement.approved_by_user_id is None

            restrictive = create_platform_maintenance_window(
                payload=MaintenanceWindowIn(
                    title="Scoped API maintenance", description="API access may be restricted.",
                    mode="api_maintenance", scope={"services": ["API"]},
                    timezone="Africa/Nairobi", starts_at=now + timedelta(hours=2),
                    ends_at=now + timedelta(hours=3), reason="Controlled API maintenance",
                ),
                user=actor,
                db=db,
            )
            assert restrictive["status"] == "pending_approval"
            stored_restrictive = db.query(PlatformMaintenanceWindow).filter_by(id=restrictive["id"]).one()
            assert stored_restrictive.requires_approval is True
            assert stored_restrictive.approved_by_user_id is None
    finally:
        engine.dispose()
