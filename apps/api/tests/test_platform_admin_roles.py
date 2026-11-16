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

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[User.__table__, AuditEvent.__table__])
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
    read_audit = require_platform_permission("audit.read")
    root = SimpleNamespace(platform_role="root_superadmin")
    security = SimpleNamespace(platform_role="security_admin")
    cms = SimpleNamespace(platform_role="cms_admin")
    customer = SimpleNamespace(platform_role="customer")
    assert read_audit(user=root) is root
    assert read_audit(user=security) is security
    with pytest.raises(HTTPException) as denied:
        read_audit(user=cms)
    assert denied.value.status_code == 403
    with pytest.raises(HTTPException) as customer_denied:
        read_audit(user=customer)
    assert customer_denied.value.status_code == 403


def test_platform_permission_guard_does_not_treat_platform_admin_as_root():
    manage_roles = require_platform_permission("identity.roles.manage")
    platform_admin = SimpleNamespace(platform_role="platform_admin")
    with pytest.raises(HTTPException) as denied:
        manage_roles(user=platform_admin)
    assert denied.value.status_code == 403
