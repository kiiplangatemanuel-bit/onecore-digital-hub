from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.database import Base
from app.core.models import AuditEvent, Organization, Record, User
import app.api.services_billing as billing_api


def _schedule_db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return engine


def _seed_schedule(db):
    org = Organization(name="Billing tenant", slug="billing-tenant")
    user = User(email="billing-admin@example.test", full_name="Billing Admin", password_hash="unused")
    db.add_all([org, user])
    db.flush()
    schedule = Record(
        organization_id=org.id,
        module_key="industry_operations",
        record_type="services.recurring_billing",
        data={
            "status": "active",
            "contract_id": 91,
            "next_invoice_date": "2026-11-01",
            "amount": "100.00",
            "frequency_months": 1,
            "due_days": 14,
            "contact_id": 7,
            "control_account_id": 10,
            "revenue_account_id": 20,
            "retry_attempts": 0,
        },
        created_by=user.id,
    )
    db.add(schedule)
    db.commit()
    return org, user, schedule


def test_recurring_billing_does_not_convert_deterministic_conflicts_into_successful_retries(monkeypatch):
    engine = _schedule_db()
    monkeypatch.setattr(billing_api, "require_permission", lambda *_args: None)

    def deterministic_conflict(*_args, **_kwargs):
        raise HTTPException(status_code=409, detail="Recurring billing schedule must be active")

    monkeypatch.setattr(billing_api, "generate_service_recurring_invoice", deterministic_conflict)
    with Session(engine) as db:
        org, user, schedule = _seed_schedule(db)
        membership = SimpleNamespace(organization_id=org.id, role="org_admin", branch_scope="*")
        with pytest.raises(HTTPException) as error:
            billing_api.retry_service_recurring_invoice(
                schedule.id, membership=membership, user=user, db=db,
            )
        assert error.value.status_code == 409
        db.refresh(schedule)
        assert schedule.data["retry_attempts"] == 0
        assert "next_retry_at" not in schedule.data
        assert db.query(AuditEvent).filter_by(
            organization_id=org.id, action="services.recurring_billing.retry_failed",
        ).count() == 0
    engine.dispose()


def test_recurring_billing_retries_transient_server_failures_with_audited_backoff(monkeypatch):
    engine = _schedule_db()
    monkeypatch.setattr(billing_api, "require_permission", lambda *_args: None)

    def transient_failure(*_args, **_kwargs):
        raise HTTPException(status_code=503, detail="Accounting database temporarily unavailable")

    monkeypatch.setattr(billing_api, "generate_service_recurring_invoice", transient_failure)
    with Session(engine) as db:
        org, user, schedule = _seed_schedule(db)
        membership = SimpleNamespace(organization_id=org.id, role="org_admin", branch_scope="*")
        result = billing_api.retry_service_recurring_invoice(
            schedule.id, membership=membership, user=user, db=db,
        )
        db.refresh(schedule)
        assert result["status"] == "retry_scheduled"
        assert result["attempts"] == 1
        assert schedule.data["retry_attempts"] == 1
        assert schedule.data["next_retry_at"]
        assert "temporarily unavailable" in schedule.data["last_error"]
        assert db.query(AuditEvent).filter_by(
            organization_id=org.id, action="services.recurring_billing.retry_failed",
        ).count() == 1
    engine.dispose()
