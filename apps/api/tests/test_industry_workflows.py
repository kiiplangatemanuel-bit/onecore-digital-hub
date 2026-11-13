from fastapi import HTTPException

from app.api.industry_workflows import RESOURCE_TYPES, TRANSITIONS, _kind


def test_industry_domains_have_registered_operational_resources():
    assert {"properties", "leases", "rent_invoices", "maintenance"} <= RESOURCE_TYPES["property"]
    assert {"rooms", "reservations", "housekeeping", "folios"} <= RESOURCE_TYPES["hotel"]
    assert {"menu", "tables", "orders", "kitchen_tickets", "shifts", "waste"} <= RESOURCE_TYPES["restaurant"]
    assert {"work_orders", "assets", "quality_inspections", "field_activities"} <= RESOURCE_TYPES["industry"]


def test_every_registered_domain_resource_resolves():
    for domain, kinds in RESOURCE_TYPES.items():
        for kind in kinds:
            assert _kind(domain, kind) == kind


def test_unknown_industry_resource_is_not_exposed():
    try:
        _kind("property", "arbitrary_table")
    except HTTPException as exc:
        assert exc.status_code == 404
    else:
        raise AssertionError("Unknown industry resources must be rejected")


def test_lifecycle_transitions_are_explicit_and_nonempty():
    for kind, states in TRANSITIONS.items():
        assert states, kind
        for current, targets in states.items():
            assert targets, f"{kind}:{current} has no valid next state"
            assert current not in targets, f"{kind}:{current} cannot transition to itself"
