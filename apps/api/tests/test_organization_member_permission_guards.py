from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api.platform_routes import _require_org_admin_permission


def test_organization_member_listing_requires_effective_read_permission():
    _require_org_admin_permission(
        SimpleNamespace(role="org_admin", _effective_permissions={"read"}), "read"
    )
    with pytest.raises(HTTPException) as error:
        _require_org_admin_permission(
            SimpleNamespace(role="org_admin", _effective_permissions=set()), "read"
        )
    assert error.value.status_code == 403


def test_organization_member_updates_require_effective_manage_permission():
    _require_org_admin_permission(
        SimpleNamespace(role="org_admin", _effective_permissions={"read", "manage"}), "manage"
    )
    with pytest.raises(HTTPException) as error:
        _require_org_admin_permission(
            SimpleNamespace(role="org_admin", _effective_permissions={"read"}), "manage"
        )
    assert error.value.status_code == 403


def test_non_admin_cannot_manage_members_even_with_effective_manage_permission():
    with pytest.raises(HTTPException) as error:
        _require_org_admin_permission(
            SimpleNamespace(role="manager", _effective_permissions={"read", "manage"}), "manage"
        )
    assert error.value.status_code == 403
