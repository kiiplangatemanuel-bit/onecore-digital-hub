from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api.platform_admin import list_public_maintenance_notices
from app.core.database import Base
from app.core.models import User
from app.core.platform_operations_models import PlatformMaintenanceWindow


def test_public_maintenance_feed_exposes_scheduled_and_active_windows_without_approval():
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
                mode="announcement_only", status="scheduled", scope={"services": ["Portal", "API"]},
                timezone="Africa/Nairobi", starts_at=now + timedelta(hours=1),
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
            pending = PlatformMaintenanceWindow(
                title="Pending approval", description="Not yet published.", mode="full_restriction",
                status="pending_approval", scope={}, timezone="Africa/Nairobi",
                starts_at=now + timedelta(hours=3), ends_at=now + timedelta(hours=4),
                requires_approval=True, created_by_user_id=actor.id, reason="Awaiting second approver",
            )
            legacy_unapproved = PlatformMaintenanceWindow(
                title="Scheduled restriction without approver", description="Scheduled directly by Superadmin.",
                mode="partial_restriction", status="scheduled", scope={"services": ["Portal"]},
                timezone="Africa/Nairobi", starts_at=now + timedelta(hours=2),
                ends_at=now + timedelta(hours=3), requires_approval=False,
                created_by_user_id=actor.id, reason="Direct Superadmin action",
            )
            expired = PlatformMaintenanceWindow(
                title="Expired window", description="Already finished.", mode="announcement_only",
                status="completed", scope={}, timezone="Africa/Nairobi",
                starts_at=now - timedelta(hours=3), ends_at=now - timedelta(hours=2),
                requires_approval=False, created_by_user_id=actor.id, reason="Finished",
            )
            db.add_all([scheduled, active, pending, legacy_unapproved, expired])
            db.commit()

            notices = list_public_maintenance_notices(db=db)
            assert {item["title"] for item in notices} == {
                "Planned maintenance", "Maintenance in progress", "Scheduled restriction without approver",
            }
            assert all(item["ends_at"] for item in notices)
            assert all(item["updated_at"] for item in notices)
            assert any(item["services"] == ["Portal", "API"] for item in notices)
    finally:
        engine.dispose()
