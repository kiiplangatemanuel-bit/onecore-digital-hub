import pytest
from fastapi import HTTPException
from types import SimpleNamespace

from app.core.authorization import ROLE_MODULES, require_permission, module_for_request_path


@pytest.mark.parametrize(
    ("role", "allowed", "denied"),
    [
        ("healthcare_receptionist", {"hospital", "billing"}, {"pharmacy", "laboratory", "finance"}),
        ("clinician", {"hospital", "laboratory"}, {"pharmacy", "finance", "billing"}),
        ("pharmacist", {"pharmacy", "inventory"}, {"hospital", "laboratory", "finance"}),
        ("lab_technician", {"laboratory", "hospital"}, {"pharmacy", "finance"}),
        ("healthcare_finance", {"hospital", "billing", "finance", "reports"}, {"pharmacy", "laboratory"}),
        ("hotel_front_desk", {"hotel", "property", "billing"}, {"finance", "hospital"}),
        ("housekeeping", {"hotel", "property"}, {"billing", "finance", "hospital"}),
        ("property_manager", {"property", "billing", "inventory", "workflows"}, {"hospital", "pharmacy"}),
        ("hotel_manager", {"hotel", "property", "restaurant", "billing", "inventory", "workflows"}, {"hospital", "pharmacy"}),
    ],
)
def test_industry_role_templates_grant_only_expected_solution_capabilities(role, allowed, denied):
    assert allowed.issubset(ROLE_MODULES[role])
    assert ROLE_MODULES[role].isdisjoint(denied)


@pytest.mark.parametrize(
    "role",
    [
        "healthcare_receptionist", "clinician", "pharmacist", "lab_technician",
        "healthcare_finance", "hotel_front_desk", "housekeeping",
        "property_manager", "hotel_manager",
    ],
)
def test_industry_roles_cannot_delete_or_manage(role):
    member = SimpleNamespace(role=role)
    for action in ("delete", "manage"):
        with pytest.raises(HTTPException) as error:
            require_permission(member, action)
        assert error.value.status_code == 403


def test_healthcare_and_hospitality_routes_resolve_to_the_expected_permission_domains():
    assert module_for_request_path("/api/v1/hospital/patients") == "hospital"
    assert module_for_request_path("/api/v1/pharmacy/dispenses") == "pharmacy"
    assert module_for_request_path("/api/v1/laboratory/orders") == "laboratory"
    assert module_for_request_path("/api/v1/hotel/reservations") == "hotel"
    assert module_for_request_path("/api/v1/property/leases") == "property"
    assert module_for_request_path("/api/v1/restaurant/orders") == "restaurant"
