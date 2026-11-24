from decimal import Decimal

import pytest
from fastapi import HTTPException

from app.api.pharmacy_lab import _critical_result, _decimal
from app.core.models import HealthcareResource, HealthcareEvent
from app.main import app


def test_pharmacy_and_laboratory_routes_are_registered():
    paths = set(app.openapi()["paths"])
    expected = {
        "/api/v1/pharmacy/medicines",
        "/api/v1/pharmacy/medicines/{medicine_id}/batches",
        "/api/v1/pharmacy/batches",
        "/api/v1/pharmacy/batches/{batch_id}/quarantine",
        "/api/v1/pharmacy/batches/{batch_id}/recall",
        "/api/v1/pharmacy/batches/expire",
        "/api/v1/pharmacy/batches/{batch_id}/adjust",
        "/api/v1/pharmacy/prescriptions",
        "/api/v1/pharmacy/prescriptions/{prescription_id}/dispense",
        "/api/v1/pharmacy/prescriptions/{prescription_id}/refill",
        "/api/v1/pharmacy/prescriptions/{prescription_id}/cancel",
        "/api/v1/pharmacy/dispenses/{dispense_id}/return",
        "/api/v1/pharmacy/returns/{return_id}/disposition",
        "/api/v1/pharmacy/dispenses/{dispense_id}/reverse",
        "/api/v1/pharmacy/replenishment",
        "/api/v1/lab/tests",
        "/api/v1/lab/tests/{test_id}",
        "/api/v1/lab/tests/{test_id}/deactivate",
        "/api/v1/lab/panels",
        "/api/v1/lab/orders",
        "/api/v1/lab/orders/{order_id}/start-processing",
        "/api/v1/lab/orders/{order_id}/samples",
        "/api/v1/lab/samples/{sample_id}/custody",
        "/api/v1/lab/samples/{sample_id}/decision",
        "/api/v1/lab/orders/{order_id}/results",
        "/api/v1/lab/orders/{order_id}/validate",
        "/api/v1/lab/instruments",
        "/api/v1/lab/instruments/{instrument_id}/rotate-key",
        "/api/v1/lab/instruments/{instrument_id}/revoke",
        "/api/v1/lab/instruments/{instrument_id}/qc",
        "/api/v1/lab/instruments/{instrument_id}/calibration",
        "/api/v1/lab/instruments/{instrument_id}/results",
        "/api/v1/lab/critical-alerts",
        "/api/v1/lab/orders/{order_id}/deliver",
        "/api/v1/lab/public-deliveries/{delivery_id}",
        "/api/v1/pharmacy-lab/billing",
        "/api/v1/pharmacy-lab/claims/{claim_id}/decision",
        "/api/v1/pharmacy-lab/claims/{claim_id}/settle",
        "/api/v1/pharmacy/reports/stock",
        "/api/v1/pharmacy/reports/stock-reconciliation",
        "/api/v1/lab/reports/billing-reconciliation",
        "/api/v1/lab/reports/operations",
        "/api/v1/pharmacy-lab/traceability",
    }
    assert expected.issubset(paths)
    assert HealthcareResource.__tablename__ == "healthcare_resources"
    assert HealthcareEvent.__tablename__ == "healthcare_events"


def test_decimal_validation_rejects_invalid_precision_and_non_finite_values():
    assert _decimal("12.345", "quantity", positive=True) == Decimal("12.345")
    with pytest.raises(HTTPException):
        _decimal("0", "quantity", positive=True)
    with pytest.raises(HTTPException):
        _decimal("1.2345", "quantity", places=3)
    with pytest.raises(HTTPException):
        _decimal("NaN", "quantity")


def test_lab_critical_result_thresholds():
    line = {"critical_low": "2.0", "critical_high": "10.0"}
    assert _critical_result(line, "1.9")
    assert _critical_result(line, "10.0")
    assert not _critical_result(line, "5.0")
    assert not _critical_result(line, "not numeric")
    assert _critical_result({}, "normal", requested=True)


def test_dispense_verifier_uses_verifiers_own_branch_membership(monkeypatch):
    from types import SimpleNamespace
    import app.api.healthcare_hospital as hospital
    import app.api.pharmacy_lab as pharmacy_lab

    verifier_membership = SimpleNamespace(organization_id=7, branch_scope="branch-b")
    target = SimpleNamespace(id=22)
    observed = {}

    monkeypatch.setattr(pharmacy_lab, "can_access_branch", lambda membership, branch_id: (
        membership is verifier_membership and branch_id == "branch-b"
    ))

    def roles(db, membership, user, branch_id):
        observed.update(membership=membership, user=user, branch_id=branch_id)
        return {"pharmacist"}

    monkeypatch.setattr(hospital, "_roles", roles)
    assert pharmacy_lab._verifier_roles(object(), verifier_membership, target, "branch-b") == {"pharmacist"}
    assert observed == {"membership": verifier_membership, "user": target, "branch_id": "branch-b"}


def test_dispense_verifier_cannot_verify_outside_own_branch_scope(monkeypatch):
    from types import SimpleNamespace
    import app.api.pharmacy_lab as pharmacy_lab

    verifier_membership = SimpleNamespace(organization_id=7, branch_scope="branch-a")
    monkeypatch.setattr(pharmacy_lab, "can_access_branch", lambda membership, branch_id: False)
    with pytest.raises(HTTPException) as denied:
        pharmacy_lab._verifier_roles(object(), verifier_membership, SimpleNamespace(id=22), "branch-b")
    assert denied.value.status_code == 403



def test_recipient_roles_use_recipient_own_membership_and_branch_scope(monkeypatch):
    from types import SimpleNamespace
    import app.api.pharmacy_lab as pharmacy_lab
    from app.core.models import User, Membership

    actor_membership = SimpleNamespace(user_id=1, organization_id=7, branch_scope="branch-a")
    recipient_membership = SimpleNamespace(user_id=2, organization_id=7, branch_scope="branch-b")
    recipient = SimpleNamespace(id=2, is_active=True)

    class Query:
        def __init__(self, model):
            self.model = model

        def filter_by(self, **kwargs):
            self.kwargs = kwargs
            return self

        def first(self):
            if self.model is User:
                return recipient if self.kwargs == {"id": 2, "is_active": True} else None
            if self.model is Membership:
                expected = {"organization_id": 7, "user_id": 2, "is_active": True}
                return recipient_membership if self.kwargs == expected else None
            return None

    class DB:
        def query(self, model):
            return Query(model)

    observed = {}
    def resolve_roles(db, membership, user, branch_id):
        observed.update(membership=membership, user=user, branch_id=branch_id)
        return {"lab_technician"}

    monkeypatch.setattr(pharmacy_lab, "_verifier_roles", resolve_roles)
    target, membership, roles = pharmacy_lab._organization_member_roles(
        DB(), 7, 2, "branch-b"
    )
    assert target is recipient
    assert membership is recipient_membership
    assert roles == {"lab_technician"}
    assert observed == {
        "membership": recipient_membership,
        "user": recipient,
        "branch_id": "branch-b",
    }
    assert actor_membership is not recipient_membership


def test_recipient_roles_reject_inactive_or_nonmember_user():
    from fastapi import HTTPException
    import app.api.pharmacy_lab as pharmacy_lab
    from app.core.models import User

    class Query:
        def filter_by(self, **kwargs):
            return self
        def first(self):
            return None

    class DB:
        def query(self, model):
            return Query()

    with pytest.raises(HTTPException) as denied:
        pharmacy_lab._organization_member_roles(DB(), 7, 999, "branch-b")
    assert denied.value.status_code == 403



def test_sample_acceptance_is_scoped_to_the_current_order():
    from types import SimpleNamespace
    from app.api.pharmacy_lab import _order_has_accepted_sample

    samples = [
        SimpleNamespace(id=1, parent_id=100, status="accepted"),
        SimpleNamespace(id=2, parent_id=200, status="accepted"),
        SimpleNamespace(id=3, parent_id=100, status="rejected"),
    ]
    assert _order_has_accepted_sample(samples, 100, exclude_sample_id=3)
    assert not _order_has_accepted_sample(samples, 200, exclude_sample_id=2)


def test_specimen_custody_requires_a_valid_handoff_before_receipt():
    from fastapi import HTTPException
    from app.api.pharmacy_lab import _custody_next_status

    assert _custody_next_status("collected", "handoff") == "in_transit"
    assert _custody_next_status("in_transit", "received") == "received"
    with pytest.raises(HTTPException) as denied:
        _custody_next_status("collected", "received")
    assert denied.value.status_code == 409
    with pytest.raises(HTTPException):
        _custody_next_status("in_transit", "handoff")
