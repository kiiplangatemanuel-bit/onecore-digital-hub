from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.api.platform_admin import PLATFORM_ROLE_CATALOG, PlatformRoleIn
from app.core.security import platform_role_requires_mfa, require_root_superadmin


def test_platform_role_catalog_contains_all_privileged_operations_roles():
    codes = {role["code"] for role in PLATFORM_ROLE_CATALOG}
    assert codes == {
        "root_superadmin", "platform_admin", "security_admin", "cms_admin",
        "support_admin", "developer_api_admin", "maintenance_admin",
        "incident_commander", "release_manager", "analytics_admin",
        "recruitment_admin",
    }
    assert all(role["name"] and role["scope"] for role in PLATFORM_ROLE_CATALOG)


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
    with pytest.raises(ValidationError):
        PlatformRoleIn(platform_role="support_admin", reason="x")
