"""Regression coverage for the single canonical platform organization profile route."""
import pytest
from pydantic import ValidationError

from app.api.platform_admin import PlatformOrganizationProfileUpdateIn, router


def test_platform_organization_profile_patch_route_is_registered_once():
    matches = [
        route for route in router.routes
        if getattr(route, "path", None) == "/api/v1/admin/platform/organizations/{organization_id}"
        and "PATCH" in (getattr(route, "methods", set()) or set())
    ]
    assert len(matches) == 1


def test_platform_organization_profile_requires_a_real_change_and_reason():
    with pytest.raises(ValidationError):
        PlatformOrganizationProfileUpdateIn(reason="Reviewed profile")

    with pytest.raises(ValidationError):
        PlatformOrganizationProfileUpdateIn(name="   ", reason="Reviewed profile")

    with pytest.raises(ValidationError):
        PlatformOrganizationProfileUpdateIn(name="New name", reason="  ")


def test_platform_organization_profile_validates_timezone_and_normalizes_values():
    with pytest.raises(ValidationError):
        PlatformOrganizationProfileUpdateIn(
            timezone="Not/A_Timezone", reason="Correct timezone"
        )

    payload = PlatformOrganizationProfileUpdateIn(
        name="  Example Organization  ",
        country="KE",
        reason="  Approved profile correction  ",
    )
    assert payload.name == "Example Organization"
    assert payload.reason == "Approved profile correction"
