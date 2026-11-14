from datetime import datetime, timedelta, timezone

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import Base
from app.core.identity_models import IdentityEmailDelivery
from app.services.identity_email import decrypt_identity_email_payload, queue_workflow_email
from app.workers.workflow_escalation_scheduler import _due


def _configure(monkeypatch):
    monkeypatch.setattr(settings, "identity_email_encryption_key", Fernet.generate_key().decode())
    monkeypatch.setattr(settings, "integration_email_enabled", True)
    monkeypatch.setattr(settings, "email_host", "smtp.example.test")
    monkeypatch.setattr(settings, "email_from", "no-reply@example.test")
    monkeypatch.setattr(settings, "email_use_starttls", True)
    monkeypatch.setattr(settings, "public_site_url", "https://onecore.example.test")
    monkeypatch.setattr(settings, "app_env", "development")


def test_workflow_assignment_and_escalation_emails_are_encrypted_and_idempotent(monkeypatch, tmp_path):
    _configure(monkeypatch)
    engine = create_engine(f"sqlite:///{tmp_path / 'workflow-emails.db'}")
    Base.metadata.create_all(engine, tables=[IdentityEmailDelivery.__table__])
    due_at = (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat()

    with Session(engine) as db:
        assignment = queue_workflow_email(
            db, user_id=21, email="approver@example.test", full_name="Approver",
            workflow_id=90, workflow_title="Supplier payment", step_name="Finance approval",
            step_index=0, kind="workflow_assignment", due_at=due_at,
        )
        db.commit()
        assert assignment.purpose == "workflow_assignment"
        assert "approver@example.test" not in assignment.payload_ciphertext
        payload = decrypt_identity_email_payload(assignment)
        assert payload["recipient_email"] == "approver@example.test"
        assert "Supplier payment" in payload["body"]
        assert "/app/workflows" in payload["body"]

        with pytest.raises(IntegrityError):
            queue_workflow_email(
                db, user_id=21, email="approver@example.test", full_name="Approver",
                workflow_id=90, workflow_title="Supplier payment", step_name="Finance approval",
                step_index=0, kind="workflow_assignment", due_at=due_at,
            )
            db.flush()
        db.rollback()

        escalation = queue_workflow_email(
            db, user_id=22, email="manager@example.test", full_name="Manager",
            workflow_id=90, workflow_title="Supplier payment", step_name="Finance approval",
            step_index=0, kind="workflow_escalation", due_at=due_at,
        )
        db.commit()
        assert escalation.purpose == "workflow_escalation"
        assert "overdue" in decrypt_identity_email_payload(escalation)["body"].lower()

    engine.dispose()


def test_workflow_escalation_scheduler_only_selects_overdue_pending_items():
    now = datetime.now(timezone.utc)
    assert _due({"status": "pending", "due_at": (now - timedelta(seconds=1)).isoformat()}, now)
    assert not _due({"status": "pending", "due_at": (now + timedelta(hours=1)).isoformat()}, now)
    assert not _due({"status": "approved", "due_at": (now - timedelta(hours=1)).isoformat()}, now)
    assert not _due({"status": "pending", "due_at": "invalid"}, now)


def test_workflow_escalation_due_check_normalizes_offset_timestamps():
    now = datetime.fromisoformat("2026-11-14T12:00:00+00:00")
    overdue = {"status": "pending", "due_at": "2026-11-14T14:30:00+03:00"}
    not_due = {"status": "pending", "due_at": "2026-11-14T15:30:00+03:00"}
    assert _due(overdue, now)
    assert not _due(not_due, now)
