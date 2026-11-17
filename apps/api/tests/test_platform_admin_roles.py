from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.api.platform_admin import PLATFORM_ROLE_CATALOG, PlatformRoleIn
from app.core.security import platform_role_requires_mfa, require_root_superadmin, require_platform_roles, platform_permissions_for_role, require_platform_permission


def test_platform_role_catalog_contains_all_privileged_operations_roles():
    codes = {role["code"] for role in PLATFORM_ROLE_CATALOG}
    assert codes == {
        "root_superadmin", "platform_admin", "security_admin", "cms_admin",
        "support_admin", "developer_api_admin", "maintenance_admin",
        "incident_commander", "release_manager", "analytics_admin",
        "recruitment_admin",
    }
    assert all(role["name"] and role["scope"] for role in PLATFORM_ROLE_CATALOG)
    assignable = {role["code"] for role in PLATFORM_ROLE_CATALOG if role["assignable"]}
    assert assignable == {role["code"] for role in PLATFORM_ROLE_CATALOG if role["code"] != "root_superadmin"}


def test_every_platform_operations_role_requires_mfa():
    for role in PLATFORM_ROLE_CATALOG:
        assert platform_role_requires_mfa(role["code"]) is True


def test_root_superadmin_guard_accepts_only_root_role():
    root = SimpleNamespace(platform_role="root_superadmin")
    assert require_root_superadmin(root) is root
    with pytest.raises(HTTPException) as denied:
        require_root_superadmin(SimpleNamespace(platform_role="platform_admin"))
    assert denied.value.status_code == 403


def test_role_assignment_payload_rejects_root_role_and_requires_reason():
    assert PlatformRoleIn(
        platform_role="security_admin", reason="Approved access change"
    ).platform_role == "security_admin"
    with pytest.raises(ValidationError):
        PlatformRoleIn(platform_role="root_superadmin", reason="Not assignable")
    assert PlatformRoleIn(platform_role="support_admin", reason="Support workflow access approved").platform_role == "support_admin"
    with pytest.raises(ValidationError):
        PlatformRoleIn(platform_role="support_admin", reason="x")


def test_scoped_platform_guards_allow_only_their_operations_role():
    support_guard = require_platform_roles("support_admin")
    cms_guard = require_platform_roles("cms_admin")
    analytics_guard = require_platform_roles("analytics_admin")

    for role in ("root_superadmin", "platform_admin", "support_admin"):
        user = SimpleNamespace(platform_role=role)
        assert support_guard(user) is user
    for role in ("root_superadmin", "platform_admin", "cms_admin"):
        user = SimpleNamespace(platform_role=role)
        assert cms_guard(user) is user
    for role in ("root_superadmin", "platform_admin", "analytics_admin"):
        user = SimpleNamespace(platform_role=role)
        assert analytics_guard(user) is user

    with pytest.raises(HTTPException) as denied:
        support_guard(SimpleNamespace(platform_role="cms_admin"))
    assert denied.value.status_code == 403


def test_root_role_change_is_audited_and_invalidates_existing_tokens():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.api.platform_admin import set_platform_user_role
    from app.core.database import Base
    from app.core.models import AuditEvent, User
    from app.core.identity_models import PlatformPermissionOverride

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, AuditEvent.__table__, PlatformPermissionOverride.__table__,
    ])
    try:
        with Session(engine) as db:
            root = User(
                email="root-role-test@example.com", full_name="Root Admin",
                password_hash="unused", platform_role="root_superadmin",
            )
            target = User(
                email="support-role-test@example.com", full_name="Support Operator",
                password_hash="unused", platform_role="customer", auth_version=7,
            )
            db.add_all([root, target])
            db.commit()
            db.refresh(root)
            db.refresh(target)
            db.add(PlatformPermissionOverride(
                user_id=target.id, permission="integrations.manage", effect="grant",
                reason="Temporary integration access", granted_by_user_id=root.id,
            ))
            db.commit()

            result = set_platform_user_role(
                target.id,
                PlatformRoleIn(platform_role="recruitment_admin", reason="Approved recruitment assignment"),
                user=root,
                db=db,
            )

            db.refresh(target)
            event = db.query(AuditEvent).filter_by(action="platform.user_role_changed").one()
            assert result["platform_role"] == "recruitment_admin"
            assert target.auth_version == 8
            assert event.actor_user_id == root.id
            assert event.resource_id == str(target.id)
            assert "Approved recruitment assignment" in event.detail
            assert "cleared_permission_overrides=1" in event.detail
            assert db.query(PlatformPermissionOverride).filter_by(user_id=target.id).count() == 0
    finally:
        engine.dispose()


def test_root_role_assignment_cannot_change_self_or_another_root():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.api.platform_admin import set_platform_user_role
    from app.core.database import Base
    from app.core.models import AuditEvent, User

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[User.__table__, AuditEvent.__table__])
    try:
        with Session(engine) as db:
            root = User(email="root@example.test", full_name="Root", password_hash="x", platform_role="root_superadmin")
            second_root = User(email="root2@example.test", full_name="Root 2", password_hash="x", platform_role="root_superadmin")
            db.add_all([root, second_root])
            db.commit()
            with pytest.raises(HTTPException) as self_change:
                set_platform_user_role(root.id, PlatformRoleIn(platform_role="platform_admin", reason="Change self"), user=root, db=db)
            assert self_change.value.status_code == 409
            with pytest.raises(HTTPException) as root_change:
                set_platform_user_role(second_root.id, PlatformRoleIn(platform_role="platform_admin", reason="Change root"), user=root, db=db)
            assert root_change.value.status_code == 409
    finally:
        engine.dispose()


def test_platform_role_permissions_are_explicit_and_least_privilege():
    grants = {role: platform_permissions_for_role(role) for role in (
        "root_superadmin", "platform_admin", "security_admin", "cms_admin",
        "support_admin", "developer_api_admin", "maintenance_admin",
        "incident_commander", "release_manager", "analytics_admin", "recruitment_admin",
    )}
    assert grants["root_superadmin"] == {"*"}
    assert "identity.roles.manage" not in grants["security_admin"]
    assert "notices.publish" in grants["cms_admin"]
    assert "support.manage" in grants["support_admin"]
    assert "integrations.manage" in grants["developer_api_admin"]
    assert "maintenance.manage" in grants["maintenance_admin"]
    assert "incidents.manage" in grants["incident_commander"]
    assert "releases.manage" in grants["release_manager"]
    assert "analytics.read" in grants["analytics_admin"]
    assert "careers.manage" in grants["recruitment_admin"]
    assert platform_permissions_for_role("unknown_role") == set()

def test_platform_permission_guard_denies_ungranted_roles_and_allows_explicit_grants():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.core.database import Base
    from app.core.identity_models import PlatformPermissionOverride

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[PlatformPermissionOverride.__table__])
    try:
        with Session(engine) as db:
            read_audit = require_platform_permission("audit.read")
            root = SimpleNamespace(id=1, platform_role="root_superadmin")
            security = SimpleNamespace(id=2, platform_role="security_admin")
            cms = SimpleNamespace(id=3, platform_role="cms_admin")
            customer = SimpleNamespace(id=4, platform_role="customer")
            assert read_audit(user=root, db=db) is root
            assert read_audit(user=security, db=db) is security
            with pytest.raises(HTTPException) as denied:
                read_audit(user=cms, db=db)
            assert denied.value.status_code == 403
            with pytest.raises(HTTPException) as customer_denied:
                read_audit(user=customer, db=db)
            assert customer_denied.value.status_code == 403
    finally:
        engine.dispose()


def test_platform_permission_guard_does_not_treat_platform_admin_as_root():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.core.database import Base
    from app.core.identity_models import PlatformPermissionOverride

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[PlatformPermissionOverride.__table__])
    try:
        with Session(engine) as db:
            manage_roles = require_platform_permission("identity.roles.manage")
            platform_admin = SimpleNamespace(id=1, platform_role="platform_admin")
            with pytest.raises(HTTPException) as denied:
                manage_roles(user=platform_admin, db=db)
            assert denied.value.status_code == 403
    finally:
        engine.dispose()



def test_persisted_permission_overrides_are_enforced_and_audited():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.api.platform_admin import set_user_platform_permission_override, PlatformPermissionOverrideIn
    from app.core.database import Base
    from app.core.identity_models import PlatformPermissionOverride
    from app.core.models import AuditEvent, User
    from app.core.security import platform_permissions_for_user

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, AuditEvent.__table__, PlatformPermissionOverride.__table__,
    ])
    try:
        with Session(engine) as db:
            root = User(email="root-override@example.test", full_name="Root", password_hash="x", platform_role="root_superadmin")
            cms = User(email="cms-override@example.test", full_name="CMS", password_hash="x", platform_role="cms_admin", auth_version=2)
            db.add_all([root, cms])
            db.commit()
            db.refresh(root)
            db.refresh(cms)

            guard = require_platform_permission("audit.read")
            with pytest.raises(HTTPException) as denied:
                guard(user=cms, db=db)
            assert denied.value.status_code == 403

            grant = set_user_platform_permission_override(
                cms.id,
                PlatformPermissionOverrideIn(permission="audit.read", effect="grant", reason="Temporary audit investigation access"),
                user=root, db=db,
            )
            db.refresh(cms)
            assert "audit.read" in platform_permissions_for_user(cms, db)
            assert cms.auth_version == 3
            assert grant["effect"] == "grant"
            assert guard(user=cms, db=db) is cms

            set_user_platform_permission_override(
                cms.id,
                PlatformPermissionOverrideIn(permission="notices.publish", effect="revoke", reason="Separate publishing duties"),
                user=root, db=db,
            )
            db.refresh(cms)
            assert "notices.publish" not in platform_permissions_for_user(cms, db)

            set_user_platform_permission_override(
                cms.id,
                PlatformPermissionOverrideIn(permission="audit.read", effect="inherit", reason="Temporary access ended"),
                user=root, db=db,
            )
            db.refresh(cms)
            assert "audit.read" not in platform_permissions_for_user(cms, db)
            events = db.query(AuditEvent).filter_by(action="platform.user_permission_override_changed").all()
            assert len(events) == 3
            assert all(event.actor_user_id == root.id for event in events)
            assert all("reason=" in event.detail for event in events)
            assert db.query(PlatformPermissionOverride).filter_by(user_id=cms.id, permission="audit.read").count() == 0
    finally:
        engine.dispose()


def test_permission_override_rejects_unknown_permissions_and_root_targets():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.api.platform_admin import set_user_platform_permission_override, PlatformPermissionOverrideIn
    from app.core.database import Base
    from app.core.identity_models import PlatformPermissionOverride
    from app.core.models import AuditEvent, User

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, AuditEvent.__table__, PlatformPermissionOverride.__table__,
    ])
    try:
        with Session(engine) as db:
            root = User(email="root-guard@example.test", full_name="Root", password_hash="x", platform_role="root_superadmin")
            target = User(email="target-guard@example.test", full_name="Target", password_hash="x", platform_role="cms_admin")
            db.add_all([root, target])
            db.commit()
            with pytest.raises(HTTPException) as unknown:
                set_user_platform_permission_override(
                    target.id, PlatformPermissionOverrideIn(permission="*",
                    effect="grant", reason="Invalid wildcard"), user=root, db=db,
                )
            assert unknown.value.status_code == 422
            with pytest.raises(HTTPException) as self_override:
                set_user_platform_permission_override(
                    root.id, PlatformPermissionOverrideIn(permission="audit.read",
                    effect="revoke", reason="No self override"), user=root, db=db,
                )
            assert self_override.value.status_code == 409
    finally:
        engine.dispose()


def test_permission_override_migration_is_chained_to_current_merge_head():
    from pathlib import Path
    migration = (Path(__file__).parents[1] / "migrations" / "versions" / "0084_platform_permission_overrides.py").read_text()
    assert 'revision = "0084_platform_permission_overrides"' in migration
    assert 'down_revision = "0083_merge_workflow_sacco"' in migration
    assert "uq_platform_permission_override_user_permission" in migration
    assert "ck_platform_permission_override_effect" in migration



def test_permission_override_migration_enforces_root_only_postgres_rls():
    from pathlib import Path
    migration = (Path(__file__).parents[1] / "migrations" / "versions" / "0084_platform_permission_overrides.py").read_text()
    assert "ENABLE ROW LEVEL SECURITY" in migration
    assert "FORCE ROW LEVEL SECURITY" in migration
    assert "platform_permission_override_read" in migration
    assert "platform_permission_override_root_write" in migration
    assert "actor.platform_role = 'root_superadmin'" in migration
    assert "GRANT SELECT, INSERT, UPDATE, DELETE" in migration



def test_platform_admin_and_release_manager_have_feature_flag_permissions():
    from app.core.security import platform_permissions_for_role
    assert "feature_flags.read" in platform_permissions_for_role("platform_admin")
    assert "feature_flags.manage" in platform_permissions_for_role("platform_admin")
    assert "feature_flags.manage" in platform_permissions_for_role("release_manager")
    assert "feature_flags.manage" not in platform_permissions_for_role("support_admin")


def test_feature_flag_payload_requires_scope_and_valid_rollout_conditions():
    from app.api.platform_admin import PlatformFeatureFlagIn
    base = dict(flag_key="new.dashboard", name="New dashboard", reason="Approved staged release")
    assert PlatformFeatureFlagIn(**base).scope_type == "global"
    with pytest.raises(ValidationError):
        PlatformFeatureFlagIn(**base, scope_type="tenant")
    with pytest.raises(ValidationError):
        PlatformFeatureFlagIn(**base, conditions={"users": ["1"]})
    with pytest.raises(ValidationError):
        PlatformFeatureFlagIn(**base, rollout_percentage=101)
    assert PlatformFeatureFlagIn(**base, scope_type="tenant", scope_id="42").scope_id == "42"


def test_feature_flag_evaluator_uses_most_specific_override_and_stable_rollout():
    from datetime import datetime, timezone, timedelta
    from app.core.feature_flags import is_feature_enabled

    now = datetime.now(timezone.utc)
    flags = [
        SimpleNamespace(flag_key="beta.portal", scope_type="global", scope_id="", is_enabled=True,
                        rollout_percentage=100, conditions={}, starts_at=None, expires_at=None,
                        updated_at=now, created_at=now),
        SimpleNamespace(flag_key="beta.portal", scope_type="tenant", scope_id="42", is_enabled=False,
                        rollout_percentage=100, conditions={}, starts_at=None, expires_at=None,
                        updated_at=now, created_at=now),
    ]

    class Query:
        def filter_by(self, **kwargs):
            assert kwargs == {"flag_key": "beta.portal"}
            return self
        def all(self):
            return flags

    class DB:
        def query(self, model):
            return Query()

    assert is_feature_enabled(DB(), "beta.portal", tenant_id=7, user_id=9, now=now) is True
    assert is_feature_enabled(DB(), "beta.portal", tenant_id=42, user_id=9, now=now) is False

    flags[:] = [SimpleNamespace(flag_key="beta.portal", scope_type="global", scope_id="", is_enabled=True,
                                rollout_percentage=35, conditions={}, starts_at=None, expires_at=now + timedelta(days=1),
                                updated_at=now, created_at=now)]
    first = is_feature_enabled(DB(), "beta.portal", user_id=9, now=now)
    second = is_feature_enabled(DB(), "beta.portal", user_id=9, now=now)
    assert first is second


def test_feature_flag_migration_has_constraints_and_postgres_rls():
    from pathlib import Path
    migration = (Path(__file__).parents[1] / "migrations" / "versions" / "0085_platform_feature_flags.py").read_text()
    assert "uq_platform_flag_scope" in migration
    assert "ck_platform_flag_rollout" in migration
    assert "ENABLE ROW LEVEL SECURITY" in migration
    assert "FORCE ROW LEVEL SECURITY" in migration
    assert "platform_feature_flags_runtime_read" in migration
    assert "release_manager" in migration
    assert "platform_role IN ('root_superadmin', 'platform_admin', 'release_manager')" in migration



def test_platform_operations_roles_have_only_their_scoped_permissions():
    from app.core.security import platform_permissions_for_role
    maintenance = platform_permissions_for_role("maintenance_admin")
    incident = platform_permissions_for_role("incident_commander")
    assert {"maintenance.read", "maintenance.manage"} <= maintenance
    assert {"incidents.read", "incidents.manage"} <= incident
    assert "incidents.manage" not in maintenance
    assert "maintenance.manage" not in incident


def test_maintenance_window_requires_valid_range_and_explicit_restrictive_scope():
    from datetime import datetime, timezone, timedelta
    from app.api.platform_admin import MaintenanceWindowIn
    start = datetime.now(timezone.utc)
    base = dict(title="Planned maintenance", starts_at=start, ends_at=start + timedelta(hours=1),
                reason="Approved database maintenance")
    assert MaintenanceWindowIn(**base).mode == "announcement_only"
    with pytest.raises(ValidationError):
        MaintenanceWindowIn(**base, mode="database_maintenance")
    with pytest.raises(ValidationError):
        MaintenanceWindowIn(**{**base, "ends_at": start}, scope={"services": ["api"]})
    scoped = MaintenanceWindowIn(**base, mode="database_maintenance", scope={"services": ["database"]})
    assert scoped.scope["services"] == ["database"]


def test_incident_payload_requires_summary_and_timeline_evidence():
    from app.api.platform_admin import IncidentCreateIn
    valid = IncidentCreateIn(title="API outage", summary="Authentication API unavailable",
                              severity="SEV-1", event_note="Alert acknowledged by on-call team")
    assert valid.severity == "SEV-1"
    with pytest.raises(ValidationError):
        IncidentCreateIn(title="API outage", summary="Authentication API unavailable",
                         severity="SEV-1", event_note="x")


def test_platform_operations_migration_has_state_constraints_and_rls():
    from pathlib import Path
    migration = (Path(__file__).parents[1] / "migrations" / "versions" / "0086_platform_operations.py").read_text()
    assert "ck_platform_maintenance_time_range" in migration
    assert "pending_approval" in migration
    assert "ck_platform_incident_severity" in migration
    assert "platform_maintenance_admin_access" in migration
    assert "platform_incident_admin_access" in migration
    assert "FORCE ROW LEVEL SECURITY" in migration



def test_platform_dashboard_overview_uses_persisted_database_records(monkeypatch):
    from datetime import datetime, timezone
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.api import platform_admin
    from app.core.database import Base
    from app.core.models import AuditEvent, Membership, Organization, User
    from app.core.platform_catalog_models import PlatformModule, PlatformProduct

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, Membership.__table__,
        AuditEvent.__table__, PlatformProduct.__table__, PlatformModule.__table__,
    ])
    now = datetime.now(timezone.utc)
    try:
        with Session(engine) as db:
            root = User(email="dashboard-root@example.test", full_name="Dashboard Root",
                        password_hash="unused", platform_role="root_superadmin", created_at=now)
            customer = User(email="dashboard-customer@example.test", full_name="Customer",
                            password_hash="unused", platform_role="customer", created_at=now)
            organization = Organization(name="Live Hospital", slug="live-hospital",
                industry="healthcare", country="KE", currency="KES", is_active=True, created_at=now)
            db.add_all([root, customer, organization])
            db.flush()
            db.add(Membership(user_id=customer.id, organization_id=organization.id,
                              role="org_admin", is_active=True))
            product = PlatformProduct(product_key="core", name="Core", status="active")
            db.add(product)
            db.flush()
            db.add(PlatformModule(product_id=product.id, module_key="finance",
                                  name="Finance", status="active"))
            db.add(AuditEvent(actor_user_id=root.id, organization_id=None,
                action="platform.dashboard.test", resource_type="test",
                resource_id="1", detail="Persisted test event", created_at=now))
            db.commit()

            monkeypatch.setattr(platform_admin, "platform_permissions_for_user",
                                lambda user, session: {"dashboard.read", "audit.read"})
            result = platform_admin.platform_overview(user=root, db=db)

            assert result["users"] == 2
            assert result["active_users"] == 2
            assert result["organizations"] == 1
            assert result["active_organizations"] == 1
            assert result["memberships"] == 1
            assert result["enabled_modules"] == 1
            assert result["total_products"] == 1
            assert result["organizations_by_industry"] == [{"industry": "healthcare", "count": 1}]
            assert result["recent_activity"][0]["action"] == "platform.dashboard.test"
            assert result["recent_activity"][0]["actor"] == "Dashboard Root"
            assert len(result["registration_trend"]) == 7
            assert result["registration_trend"][-1]["organizations"] == 1
            assert result["registration_trend"][-1]["users"] == 2
            assert {item["service"] for item in result["system_services"]} == {
                "OneCore API", "Connected database", "AI worker"
            }
            assert next(item for item in result["system_services"] if item["service"] == "AI worker")["status"] == "unknown"
            assert "active_subscriptions" not in result
            monkeypatch.setattr(platform_admin, "platform_permissions_for_user", lambda user, session: {"dashboard.read"})
            restricted = platform_admin.platform_overview(user=root, db=db)
            assert "recent_activity" not in restricted
            assert "recent_audit_events" not in restricted
    finally:
        engine.dispose()
