def test_platform_dashboard_includes_operational_metrics_only_for_authorized_roles(monkeypatch):
    from datetime import datetime, timezone, timedelta
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.api import platform_admin
    from app.core.database import Base
    from app.core.models import AuditEvent, Membership, Organization, User
    from app.core.platform_catalog_models import PlatformModule, PlatformProduct
    from app.core.platform_operations_models import PlatformIncident, PlatformMaintenanceWindow

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, Membership.__table__, AuditEvent.__table__,
        PlatformProduct.__table__, PlatformModule.__table__,
        PlatformIncident.__table__, PlatformMaintenanceWindow.__table__,
    ])
    now = datetime.now(timezone.utc)
    try:
        with Session(engine) as db:
            root = User(email="operations-root@example.test", full_name="Operations Root",
                        password_hash="unused", platform_role="root_superadmin", created_at=now)
            db.add(root)
            db.flush()
            db.add_all([
                PlatformIncident(incident_key="INC-OPS-001", title="Critical API issue", summary="API impact",
                    severity="SEV-1", status="investigating", created_by_user_id=root.id, opened_at=now),
                PlatformIncident(incident_key="INC-OPS-002", title="Resolved notice issue", summary="Resolved",
                    severity="SEV-3", status="resolved", created_by_user_id=root.id, opened_at=now),
                PlatformMaintenanceWindow(title="Awaiting approval", description="", mode="read_only",
                    status="pending_approval", starts_at=now + timedelta(days=1), ends_at=now + timedelta(days=1, hours=1),
                    created_by_user_id=root.id, reason="Approved test maintenance"),
                PlatformMaintenanceWindow(title="Scheduled maintenance", description="", mode="announcement_only",
                    status="scheduled", starts_at=now + timedelta(days=2), ends_at=now + timedelta(days=2, hours=1),
                    created_by_user_id=root.id, reason="Approved test maintenance"),
            ])
            db.commit()

            monkeypatch.setattr(platform_admin, "platform_permissions_for_user",
                lambda user, session: {"dashboard.read", "incidents.read", "maintenance.read"})
            result = platform_admin.platform_overview(user=root, db=db)
            assert result["open_incidents"] == 1
            assert result["critical_open_incidents"] == 1
            assert result["pending_maintenance_approvals"] == 1
            assert result["scheduled_maintenance_windows"] == 1

            monkeypatch.setattr(platform_admin, "platform_permissions_for_user",
                lambda user, session: {"dashboard.read", "incidents.read"})
            incident_only = platform_admin.platform_overview(user=root, db=db)
            assert incident_only["open_incidents"] == 1
            assert "pending_maintenance_approvals" not in incident_only
            assert "scheduled_maintenance_windows" not in incident_only

            monkeypatch.setattr(platform_admin, "platform_permissions_for_user",
                lambda user, session: {"dashboard.read", "maintenance.read"})
            maintenance_only = platform_admin.platform_overview(user=root, db=db)
            assert maintenance_only["pending_maintenance_approvals"] == 1
            assert "open_incidents" not in maintenance_only
            assert "critical_open_incidents" not in maintenance_only

            monkeypatch.setattr(platform_admin, "platform_permissions_for_user",
                lambda user, session: {"dashboard.read"})
            restricted = platform_admin.platform_overview(user=root, db=db)
            assert "open_incidents" not in restricted
            assert "critical_open_incidents" not in restricted
            assert "pending_maintenance_approvals" not in restricted
            assert "scheduled_maintenance_windows" not in restricted
    finally:
        engine.dispose()
