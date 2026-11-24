from contextlib import asynccontextmanager
from datetime import datetime, timezone
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.models import Organization, User, AuditEvent
from app.core.hr_payroll_models import HREmployee, HRLeaveRequest
from app.core.hr_leave_models import HRLeaveLedgerEntry
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.main import app


def test_leave_policy_accrual_approval_consumption_and_balance_api_end_to_end():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    db = Session()
    now = datetime(2026, 11, 24, 12, 0, tzinfo=timezone.utc)
    org = Organization(name="Leave Workflow Test", slug="leave-workflow-test", currency="KES")
    maker = User(email="leave-maker@example.test", full_name="Leave Maker", password_hash="x")
    approver = User(email="leave-approver@example.test", full_name="Leave Approver", password_hash="x")
    rollover_user = User(email="leave-rollover@example.test", full_name="Leave Rollover", password_hash="x")
    db.add_all([org, maker, approver, rollover_user]); db.flush()
    employee = HREmployee(
        organization_id=org.id, branch_id=None, employee_number="LV-001",
        first_name="Test", last_name="Employee", hire_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
        base_salary=Decimal("50000.00"), currency="KES", created_by=maker.id,
    )
    db.add(employee); db.flush()
    request = HRLeaveRequest(
        organization_id=org.id, branch_id=None, employee_id=employee.id,
        leave_type="annual", start_date=datetime(2026, 11, 30, tzinfo=timezone.utc),
        end_date=datetime(2026, 11, 30, tzinfo=timezone.utc), days=Decimal("1.00"),
        reason="Annual leave", status="pending", requested_by=maker.id,
    )
    db.add(request); db.commit()
    org_id, employee_id, request_id = org.id, employee.id, request.id
    actor = {"user": maker, "role": "org_admin"}

    def override_db():
        session = Session()
        try:
            yield session
        finally:
            session.close()

    def override_user():
        return actor["user"]

    def override_membership():
        return type("MembershipContext", (), {
            "organization_id": org_id, "role": actor["role"], "branch_scope": "*",
        })()

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[current_user] = override_user
    app.dependency_overrides[active_membership] = override_membership
    original_lifespan = app.router.lifespan_context

    @asynccontextmanager
    async def test_lifespan(_app):
        yield

    app.router.lifespan_context = test_lifespan
    try:
        with TestClient(app) as client:
            policy = client.post("/api/v1/hr/leave/policies", json={
                "branch_id": None, "leave_type": "annual", "annual_entitlement_days": "24",
                "carry_forward_limit_days": "6", "maximum_balance_days": None,
                "allow_negative_balance": False, "effective_from": "2026-01-01",
                "effective_to": None, "proration_basis": "calendar_days",
            })
            assert policy.status_code == 200, policy.text
            policy_id = policy.json()["id"]
            submitted = client.post(f"/api/v1/hr/leave/policies/{policy_id}/submit")
            assert submitted.status_code == 200 and submitted.json()["status"] == "submitted"

            actor.update(user=approver, role="org_admin")
            approved = client.post(f"/api/v1/hr/leave/policies/{policy_id}/approve")
            assert approved.status_code == 200 and approved.json()["status"] == "approved"

            accrual_payload = {
                "period_start": "2026-11-01", "period_end": "2026-11-30",
                "idempotency_key": "leave-workflow-2026-11",
            }
            accrual = client.post("/api/v1/hr/leave/accruals", json=accrual_payload)
            assert accrual.status_code == 200, accrual.text
            assert accrual.json()["created_entries"] == 1
            replay = client.post("/api/v1/hr/leave/accruals", json=accrual_payload)
            assert replay.status_code == 200 and replay.json()["created_entries"] == 0

            decision = client.post(f"/api/v1/hr/leave-requests/{request_id}/decision", json={
                "decision": "approved", "note": "Approved against available accrued balance",
            })
            assert decision.status_code == 200, decision.text
            ledger = Session()
            try:
                entry = ledger.query(HRLeaveLedgerEntry).filter_by(
                    organization_id=org_id, source_type="leave_request", source_id=str(request_id)
                ).one()
                assert entry.entry_type == "leave_debit"
                assert entry.days_delta == Decimal("-1.00")
            finally:
                ledger.close()

            balance = client.get("/api/v1/hr/leave/balances", params={"employee_id": employee_id})
            assert balance.status_code == 200, balance.text
            assert balance.json()[0]["leave_type"] == "annual"
            assert Decimal(balance.json()[0]["balance_days"]) > 0

            consumed = client.post(f"/api/v1/hr/leave/requests/{request_id}/consume")
            assert consumed.status_code == 200
            assert consumed.json()["status"] == "already_posted"

            adjustment_db = Session()
            try:
                adjustment_db.add(HRLeaveLedgerEntry(
                    organization_id=org_id, branch_id=None, employee_id=employee_id,
                    policy_id=policy_id, leave_type="annual", entry_type="adjustment",
                    days_delta=Decimal("10.00"), effective_date=datetime(2026, 12, 31, tzinfo=timezone.utc).date(),
                    source_type="test_rollover_adjustment", source_id="test-rollover-extra",
                    idempotency_key="test-rollover-extra-key", created_by=maker.id,
                    reason="Test additional accrued balance",
                ))
                adjustment_db.commit()
            finally:
                adjustment_db.close()
            actor.update(user=rollover_user, role="org_admin")
            rollover = client.post("/api/v1/hr/leave/rollovers", json={
                "year_end": "2026-12-31", "idempotency_key": "leave-rollover-2026",
            })
            assert rollover.status_code == 200, rollover.text
            assert rollover.json()["created_entries"] == 1
            assert Decimal(rollover.json()["expired_days"]) == Decimal("4.97")
            after_rollover = client.get("/api/v1/hr/leave/balances", params={"employee_id": employee_id})
            assert Decimal(after_rollover.json()[0]["balance_days"]) == Decimal("6.00")
            rollover_replay = client.post("/api/v1/hr/leave/rollovers", json={
                "year_end": "2026-12-31", "idempotency_key": "leave-rollover-2026",
            })
            assert rollover_replay.status_code == 200 and rollover_replay.json()["created_entries"] == 0
    finally:
        app.router.lifespan_context = original_lifespan
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(current_user, None)
        app.dependency_overrides.pop(active_membership, None)
        Base.metadata.drop_all(engine)
        engine.dispose()
