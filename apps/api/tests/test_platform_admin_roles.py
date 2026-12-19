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
        "recruitment_admin", "product_developer", "client_delivery_manager",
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
        "product_developer", "client_delivery_manager", "ceo",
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
    assert "internal_deliveries.assigned.read" in grants["product_developer"]
    assert "internal_clients.read" not in grants["product_developer"]
    assert "internal_clients.manage" in grants["client_delivery_manager"]
    assert "security.manage" not in grants["client_delivery_manager"]
    assert "legal_documents.manage" in grants["ceo"]
    assert "notices.publish" in grants["ceo"]
    assert "security.manage" not in grants["ceo"]
    assert {"internal_clients.read", "internal_clients.manage", "identity.users.read"}.issubset(grants["client_delivery_manager"])
    assert "security.manage" not in grants["client_delivery_manager"]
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
            with pytest.raises(HTTPException) as revoked_publish:
                require_platform_permission("notices.publish")(user=cms, db=db)
            assert revoked_publish.value.status_code == 403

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



def test_catalogue_create_edit_publish_and_approval_are_separate_role_permissions():
    from app.core.security import PLATFORM_PERMISSION_CATALOG, platform_permissions_for_role

    platform_admin = platform_permissions_for_role("platform_admin")
    release_manager = platform_permissions_for_role("release_manager")
    root = platform_permissions_for_role("root_superadmin")

    for kind in ("products", "modules"):
        assert {f"{kind}.create", f"{kind}.edit", f"{kind}.publish"} <= platform_admin
        assert f"{kind}.approve" not in platform_admin
        assert f"{kind}.approve" in release_manager
        assert f"{kind}.create" not in release_manager
        assert f"{kind}.edit" not in release_manager
        assert f"{kind}.publish" not in release_manager
        assert f"{kind}.approve" in PLATFORM_PERMISSION_CATALOG
        assert "*" in root


def test_catalogue_publication_approval_and_rejection_routes_are_registered():
    from app.api.platform_admin import router

    routes = {(route.path, method) for route in router.routes for method in (route.methods or set())}
    expected = {
        ("/api/v1/admin/platform/products/{product_id}/publish-request", "POST"),
        ("/api/v1/admin/platform/products/{product_id}/publish-approval", "POST"),
        ("/api/v1/admin/platform/products/{product_id}/publish-rejection", "POST"),
        ("/api/v1/admin/platform/modules/{module_id}/publish-request", "POST"),
        ("/api/v1/admin/platform/modules/{module_id}/publish-approval", "POST"),
        ("/api/v1/admin/platform/modules/{module_id}/publish-rejection", "POST"),
        ("/api/v1/admin/platform/catalog-publication-approvals", "GET"),
    }
    assert expected <= routes


def test_superadmin_organization_profile_update_persists_and_audits_changes():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.api.platform_admin import PlatformOrganizationProfileUpdateIn, update_platform_organization
    from app.core.database import Base
    from app.core.models import AuditEvent, Organization, User

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[User.__table__, Organization.__table__, AuditEvent.__table__])
    try:
        with Session(engine) as db:
            root = User(email="profile-root@example.test", full_name="Root", password_hash="x", platform_role="root_superadmin")
            org = Organization(name="Old Name", slug="profile-test", industry="general", country="KE", currency="KES", timezone="Africa/Nairobi", is_active=True)
            db.add_all([root, org]); db.commit(); db.refresh(root); db.refresh(org)
            result = update_platform_organization(
                org.id,
                PlatformOrganizationProfileUpdateIn(name="Updated Tenant", industry="education", currency="USD", reason="Approved tenant profile correction"),
                user=root,
                db=db,
            )
            db.refresh(org)
            event = db.query(AuditEvent).filter_by(action="platform.organization_profile_updated").one()
            assert result["name"] == "Updated Tenant"
            assert org.industry == "education" and org.currency == "USD"
            assert org.country == "KE" and org.timezone == "Africa/Nairobi"
            assert event.organization_id == org.id and event.actor_user_id == root.id
            assert "Approved tenant profile correction" in event.detail
    finally:
        engine.dispose()


def test_superadmin_organization_profile_rejects_unknown_timezone():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from pydantic import ValidationError
    from app.api.platform_admin import PlatformOrganizationProfileUpdateIn, update_platform_organization
    from app.core.database import Base
    from app.core.models import AuditEvent, Organization, User

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[User.__table__, Organization.__table__, AuditEvent.__table__])
    try:
        with Session(engine) as db:
            root = User(email="profile-root-2@example.test", full_name="Root", password_hash="x", platform_role="root_superadmin")
            org = Organization(name="Tenant", slug="profile-test-2", industry="general", country="KE", currency="KES", timezone="Africa/Nairobi", is_active=True)
            db.add_all([root, org]); db.commit(); db.refresh(root); db.refresh(org)
            with pytest.raises(ValidationError):
                PlatformOrganizationProfileUpdateIn(timezone="Mars/Olympus", reason="Invalid timezone test")
            db.refresh(org)
            assert org.timezone == "Africa/Nairobi"
            assert db.query(AuditEvent).filter_by(action="platform.organization_profile_updated").count() == 0
    finally:
        engine.dispose()


def test_superadmin_organization_profile_rejects_blank_fields_and_reason():
    from pydantic import ValidationError
    from app.api.platform_admin import PlatformOrganizationProfileUpdateIn
    with pytest.raises(ValidationError):
        PlatformOrganizationProfileUpdateIn(name="   ", reason="Approved profile correction")
    with pytest.raises(ValidationError):
        PlatformOrganizationProfileUpdateIn(name="Valid Name", reason="   ")
    with pytest.raises(ValidationError):
        PlatformOrganizationProfileUpdateIn(reason="Approved profile correction")


@pytest.mark.parametrize("initial_status", ["active", "trialing"])
def test_superadmin_subscription_cancellation_persists_reason_and_audit_without_deleting_subscription(initial_status):
    from decimal import Decimal
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.api.platform_admin import PlatformSubscriptionCancelIn, cancel_platform_subscription
    from app.core.database import Base
    from app.core.models import AuditEvent, Organization, User
    from app.core.platform_commerce_models import OrganizationSubscription, SubscriptionPlan

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, AuditEvent.__table__,
        SubscriptionPlan.__table__, OrganizationSubscription.__table__,
    ])
    try:
        with Session(engine) as db:
            root = User(email="billing-root@example.test", full_name="Root", password_hash="x", platform_role="root_superadmin")
            org = Organization(name="Billing Tenant", slug="billing-tenant", industry="general", country="KE", currency="KES", timezone="Africa/Nairobi", is_active=True)
            plan = SubscriptionPlan(code="billing-test", name="Billing Test", amount=Decimal("100"), currency="KES", interval="monthly", entitlements={"finance": True}, is_active=True)
            db.add_all([root, org, plan]); db.commit(); db.refresh(root); db.refresh(org); db.refresh(plan)
            subscription = OrganizationSubscription(
                organization_id=org.id, plan_id=plan.id, status=initial_status,
                amount=Decimal("100"), currency="KES", billing_interval="monthly",
                auto_renew=True, created_by=root.id,
            )
            db.add(subscription); db.commit(); db.refresh(subscription)
            result = cancel_platform_subscription(
                subscription.id,
                PlatformSubscriptionCancelIn(reason="Customer contract termination approved"),
                user=root, db=db,
            )
            db.refresh(subscription)
            event = db.query(AuditEvent).filter_by(
                action="platform.subscription_canceled", resource_id=str(subscription.id),
            ).one()
            assert result["status"] == "canceled"
            assert subscription.status == "canceled" and subscription.auto_renew is False
            assert db.get(OrganizationSubscription, subscription.id) is not None
            assert event.organization_id == org.id and event.actor_user_id == root.id
            assert "Customer contract termination approved" in event.detail
            with pytest.raises(HTTPException) as repeated:
                cancel_platform_subscription(
                    subscription.id,
                    PlatformSubscriptionCancelIn(reason="Repeat cancellation"),
                    user=root, db=db,
                )
            assert repeated.value.status_code == 409
    finally:
        engine.dispose()


def test_superadmin_subscription_cancellation_rejects_blank_reason():
    from app.api.platform_admin import PlatformSubscriptionCancelIn
    with pytest.raises(ValidationError):
        PlatformSubscriptionCancelIn(reason="   ")


def test_superadmin_organization_member_update_is_tenant_scoped_validated_and_audited():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.api.platform_admin import PlatformOrganizationMemberUpdateIn, update_platform_organization_member
    from app.core.database import Base
    from app.core.models import AuditEvent, Branch, Membership, Organization, User

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, Membership.__table__, Branch.__table__, AuditEvent.__table__,
    ])
    try:
        with Session(engine) as db:
            root = User(email="member-root@example.test", full_name="Root", password_hash="x", platform_role="root_superadmin")
            owner = User(email="owner@example.test", full_name="Owner", password_hash="x")
            staff = User(email="staff@example.test", full_name="Staff", password_hash="x")
            foreign = User(email="foreign@example.test", full_name="Foreign", password_hash="x")
            org = Organization(name="Member Tenant", slug="member-tenant", industry="general", country="KE", currency="KES", timezone="Africa/Nairobi", is_active=True)
            other_org = Organization(name="Other Tenant", slug="other-tenant", industry="general", country="KE", currency="KES", timezone="Africa/Nairobi", is_active=True)
            db.add_all([root, owner, staff, foreign, org, other_org]); db.flush()
            admin_member = Membership(user_id=owner.id, organization_id=org.id, role="org_admin", branch_scope="*", is_active=True)
            staff_member = Membership(user_id=staff.id, organization_id=org.id, role="staff", branch_scope="*", is_active=True)
            foreign_member = Membership(user_id=foreign.id, organization_id=other_org.id, role="staff", branch_scope="*", is_active=True)
            branch_a = Branch(id="tenant-a-1", organization_id=org.id, code="A1", name="A1", is_active=True)
            branch_b = Branch(id="tenant-a-2", organization_id=org.id, code="A2", name="A2", is_active=True)
            foreign_branch = Branch(id="tenant-b-1", organization_id=other_org.id, code="B1", name="B1", is_active=True)
            db.add_all([admin_member, staff_member, foreign_member, branch_a, branch_b, foreign_branch]); db.commit()

            result = update_platform_organization_member(
                org.id, staff_member.id,
                PlatformOrganizationMemberUpdateIn(
                    role="payroll_approver", branch_scope="tenant-a-1,tenant-a-2",
                    is_active=True, reason="Approved payroll access assignment",
                ), user=root, db=db,
            )
            db.refresh(staff_member)
            assert result["role"] == "payroll_approver"
            assert staff_member.branch_scope == "tenant-a-1,tenant-a-2"
            event = db.query(AuditEvent).filter_by(
                action="platform.organization_member_access_updated", resource_id=str(staff_member.id),
            ).one()
            assert event.organization_id == org.id and event.actor_user_id == root.id
            assert "Approved payroll access assignment" in event.detail

            with pytest.raises(HTTPException) as cross_tenant:
                update_platform_organization_member(
                    org.id, foreign_member.id,
                    PlatformOrganizationMemberUpdateIn(role="staff", branch_scope="*", is_active=True, reason="Cross tenant attempt"),
                    user=root, db=db,
                )
            assert cross_tenant.value.status_code == 404

            with pytest.raises(HTTPException) as foreign_branch_scope:
                update_platform_organization_member(
                    org.id, staff_member.id,
                    PlatformOrganizationMemberUpdateIn(role="staff", branch_scope="tenant-b-1", is_active=True, reason="Invalid branch scope"),
                    user=root, db=db,
                )
            assert foreign_branch_scope.value.status_code == 422

            with pytest.raises(HTTPException) as last_admin:
                update_platform_organization_member(
                    org.id, admin_member.id,
                    PlatformOrganizationMemberUpdateIn(role="staff", branch_scope="*", is_active=True, reason="Remove last administrator"),
                    user=root, db=db,
                )
            assert last_admin.value.status_code == 409
    finally:
        engine.dispose()


def test_superadmin_organization_member_update_rejects_blank_reason():
    from app.api.platform_admin import PlatformOrganizationMemberUpdateIn
    with pytest.raises(ValidationError):
        PlatformOrganizationMemberUpdateIn(role="staff", branch_scope="*", is_active=True, reason="   ")


def test_superadmin_organization_member_directory_is_tenant_scoped_searchable_and_paginated():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.api.platform_admin import list_platform_organization_members
    from app.core.database import Base
    from app.core.models import Membership, Organization, User

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[User.__table__, Organization.__table__, Membership.__table__])
    try:
        with Session(engine) as db:
            root = User(email="member-list-root@example.test", full_name="Root", password_hash="x", platform_role="root_superadmin")
            alice = User(email="alice@tenant-a.test", full_name="Alice A", password_hash="x")
            bob = User(email="bob@tenant-a.test", full_name="Bob B", password_hash="x")
            foreign = User(email="alice@tenant-b.test", full_name="Alice Foreign", password_hash="x")
            org_a = Organization(name="Tenant A", slug="member-list-a", industry="general", country="KE", currency="KES", timezone="Africa/Nairobi", is_active=True)
            org_b = Organization(name="Tenant B", slug="member-list-b", industry="general", country="KE", currency="KES", timezone="Africa/Nairobi", is_active=True)
            db.add_all([root, alice, bob, foreign, org_a, org_b]); db.flush()
            db.add_all([
                Membership(user_id=alice.id, organization_id=org_a.id, role="staff", branch_scope="branch-a", is_active=True),
                Membership(user_id=bob.id, organization_id=org_a.id, role="accountant", branch_scope="*", is_active=False),
                Membership(user_id=foreign.id, organization_id=org_b.id, role="staff", branch_scope="*", is_active=True),
            ])
            db.commit()
            searched = list_platform_organization_members(org_a.id, limit=50, offset=0, search="Alice", role=None, is_active=None, user=root, db=db)
            assert searched["total"] == 1
            assert searched["items"][0]["email"] == "alice@tenant-a.test"
            assert searched["has_more"] is False
            inactive = list_platform_organization_members(org_a.id, limit=50, offset=0, search=None, role="accountant", is_active=False, user=root, db=db)
            assert inactive["total"] == 1
            assert inactive["items"][0]["email"] == "bob@tenant-a.test"
            page = list_platform_organization_members(org_a.id, limit=1, offset=1, search=None, role=None, is_active=None, user=root, db=db)
            assert page["total"] == 2
            assert page["offset"] == 1 and len(page["items"]) == 1
            assert page["has_more"] is False
            with pytest.raises(HTTPException) as missing:
                list_platform_organization_members(999999, limit=50, offset=0, user=root, db=db)
            assert missing.value.status_code == 404
    finally:
        engine.dispose()


def test_superadmin_org_admin_role_requires_organization_wide_branch_scope():
    from app.api.platform_admin import PlatformInvitationIn, PlatformOrganizationMemberUpdateIn

    with pytest.raises(ValidationError, match="organization-wide branch scope"):
        PlatformInvitationIn(
            email="new-admin@example.test", role="org_admin",
            branch_scope="branch-a", reason="Approved administrator invitation",
        )
    with pytest.raises(ValidationError, match="organization-wide branch scope"):
        PlatformOrganizationMemberUpdateIn(
            role="org_admin", branch_scope="branch-a", is_active=True,
            reason="Approved administrator role change",
        )
    assert PlatformInvitationIn(
        email="new-admin@example.test", role="org_admin", branch_scope="*",
        reason="Approved administrator invitation",
    ).branch_scope == "*"


def test_superadmin_organization_member_routes_are_registered():
    from app.main import app

    paths = app.openapi()["paths"]
    assert "get" in paths["/api/v1/admin/platform/organizations/{organization_id}/members"]
    assert "patch" in paths["/api/v1/admin/platform/organizations/{organization_id}/members/{membership_id}"]


def test_superadmin_organization_profile_patch_route_is_registered_once():
    from app.api import platform_admin

    routes = [
        route for route in platform_admin.router.routes
        if getattr(route, "path", None) == "/organizations/{organization_id}"
        and "PATCH" in getattr(route, "methods", set())
    ]
    assert len(routes) == 1
    assert routes[0].endpoint is platform_admin.update_platform_organization

def test_support_queue_permissions_are_limited_to_root_and_support_admin():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.core.database import Base
    from app.core.identity_models import PlatformPermissionOverride

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[PlatformPermissionOverride.__table__])
    try:
        with Session(engine) as db:
            read_queue = require_platform_permission("support.read")
            manage_queue = require_platform_permission("support.manage")
            root = SimpleNamespace(id=1, platform_role="root_superadmin")
            support = SimpleNamespace(id=2, platform_role="support_admin")
            platform = SimpleNamespace(id=3, platform_role="platform_admin")
            cms = SimpleNamespace(id=4, platform_role="cms_admin")
            customer = SimpleNamespace(id=5, platform_role="customer")
            assert read_queue(user=root, db=db) is root
            assert manage_queue(user=root, db=db) is root
            assert read_queue(user=support, db=db) is support
            assert manage_queue(user=support, db=db) is support
            for user in (platform, cms, customer):
                with pytest.raises(HTTPException) as read_denied:
                    read_queue(user=user, db=db)
                assert read_denied.value.status_code == 403
                with pytest.raises(HTTPException) as manage_denied:
                    manage_queue(user=user, db=db)
                assert manage_denied.value.status_code == 403
    finally:
        engine.dispose()
