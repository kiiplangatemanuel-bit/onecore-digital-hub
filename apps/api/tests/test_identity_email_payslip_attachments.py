from cryptography.fernet import Fernet
from app.workers.identity_email_delivery import _send_email

from app.core.config import settings
from app.services.identity_email import (
    decrypt_identity_email_payload,
    payroll_payslip_event_key,
    queue_payroll_payslip_email,
)


class _Db:
    def __init__(self):
        self.rows = []

    def add(self, row):
        self.rows.append(row)


def test_payroll_payslip_email_encrypts_individual_pdf_attachment(monkeypatch):
    monkeypatch.setattr(settings, "identity_email_encryption_key", Fernet.generate_key().decode("ascii"))
    monkeypatch.setattr(settings, "integration_email_enabled", True)
    monkeypatch.setattr(settings, "resend_api_key", "test-resend-key")
    monkeypatch.setattr(settings, "email_from", "payroll@example.test")
    monkeypatch.setattr(settings, "public_site_url", "https://onecore.example.test")
    monkeypatch.setattr(settings, "app_env", "test")
    db = _Db()

    row = queue_payroll_payslip_email(
        db, user_id=42, email="employee@example.test", employee_name="Employee One",
        organization_name="Example Org", period_start="2026-11-01", period_end="2026-11-30",
        organization_id=7, run_id=99, payslip_id=123, pdf_base64="JVBERi0xLjQK",
    )
    payload = decrypt_identity_email_payload(row)

    assert row.user_id == 42
    assert row.purpose == "payroll_payslip"
    assert payload["recipient_email"] == "employee@example.test"
    assert payload["attachments"] == [{
        "filename": "payslip-2026-11-123.pdf",
        "content": "JVBERi0xLjQK",
    }]
    assert "CONFIDENTIAL" not in payload["body"]  # no salary data in email body


def test_payroll_payslip_email_event_key_is_stable_per_employee_and_attempt():
    first = payroll_payslip_event_key(7, 99, 123, 0)
    same = payroll_payslip_event_key(7, 99, 123, 0)
    retry = payroll_payslip_event_key(7, 99, 123, 1)
    other_employee = payroll_payslip_event_key(7, 99, 124, 0)

    assert first == same
    assert first != retry
    assert first != other_employee
    assert len(first.split(":", 1)[1]) == 64


def test_email_worker_passes_pdf_attachment_to_resend(monkeypatch):
    monkeypatch.setattr(settings, "integration_email_enabled", True)
    monkeypatch.setattr(settings, "resend_api_key", "test-resend-key")
    monkeypatch.setattr(settings, "email_from", "payroll@example.test")
    captured = {}

    class _Response:
        is_error = False

        @staticmethod
        def json():
            return {"id": "resend-message-123"}

    def fake_post(url, *, headers, json, timeout):
        captured.update({"url": url, "headers": headers, "json": json, "timeout": timeout})
        return _Response()

    monkeypatch.setattr("app.workers.identity_email_delivery.httpx.post", fake_post)
    _send_email({
        "recipient_email": "employee@example.test",
        "subject": "Payslip",
        "body": "Your payslip is attached.",
        "attachments": [{"filename": "payslip-2026-11-123.pdf", "content": "JVBERi0xLjQK"}],
    }, 77)

    assert captured["json"]["attachments"] == [{
        "filename": "payslip-2026-11-123.pdf",
        "content": "JVBERi0xLjQK",
    }]
    assert captured["headers"]["Idempotency-Key"] == "onecore-identity-email-77"
