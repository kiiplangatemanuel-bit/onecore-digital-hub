from datetime import datetime, timezone
import base64
import hashlib
import hmac
from pathlib import Path
from contextlib import asynccontextmanager

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.config import settings
from app.core.identity_models import IdentityEmailDelivery
from app.core.models import User

from app.api.hr_payroll import _verify_resend_webhook_signature
from app.main import app


def test_resend_webhook_signature_accepts_valid_svix_signature_and_rejects_tampering():
    secret = "whsec_" + base64.b64encode(b"onecore-test-webhook-key").decode("ascii").rstrip("=")
    event_id = "evt_20261124_00000001"
    now = datetime(2026, 11, 24, 18, 0, 0, tzinfo=timezone.utc)
    timestamp = str(int(now.timestamp()))
    body = b'{"type":"email.delivered","data":{"email_id":"re_test_123"}}'
    signed = event_id.encode() + b"." + timestamp.encode() + b"." + body
    signature = base64.b64encode(hmac.new(
        base64.b64decode(secret.removeprefix("whsec_") + "=" * (-len(secret.removeprefix("whsec_")) % 4)),
        signed, hashlib.sha256,
    ).digest()).decode("ascii")
    assert _verify_resend_webhook_signature(
        secret, event_id, timestamp, ["v1," + signature], body, now
    )
    assert not _verify_resend_webhook_signature(
        secret, event_id, timestamp, ["v1," + signature], body + b" ", now
    )
    assert not _verify_resend_webhook_signature(
        secret, event_id, str(int(now.timestamp()) - 600), ["v1," + signature], body, now
    )


def test_stage18_payroll_reconciliation_and_resend_webhook_routes_are_registered():
    paths = set(app.openapi()["paths"])
    assert "/api/v1/payroll/runs/{run_id}/source-reconciliation" in paths
    assert "/api/v1/webhooks/resend/payslips" in paths


def test_payroll_snapshot_uses_paid_leave_ledger_and_offboarding_blocks_unsettled_balance():
    payroll_source = (Path(__file__).resolve().parents[1] / "app" / "api" / "hr_payroll.py").read_text()
    workforce_source = (Path(__file__).resolve().parents[1] / "app" / "api" / "hr_workforce.py").read_text()
    assert '"paid_leave_days"' in payroll_source
    assert '"leave_balance_opening"' in payroll_source
    assert '"leave_balance_closing"' in payroll_source
    assert 'source_type="leave_request"' in payroll_source
    assert "outstanding_leave_balances" in workforce_source
    assert "HRLeaveLedgerEntry.effective_date <= final_date" in workforce_source


def test_provider_acceptance_is_not_reported_as_inbox_delivery():
    worker_source = (Path(__file__).resolve().parents[1] / "app" / "workers" / "identity_email_delivery.py").read_text()
    payroll_source = (Path(__file__).resolve().parents[1] / "app" / "api" / "hr_payroll.py").read_text()
    assert 'row.provider_delivery_status = "accepted"' in worker_source
    assert 'delivery.delivered_at = delivery.updated_at' in payroll_source
    assert 'email.bounced' in payroll_source
    assert 'email.complained' in payroll_source


def test_resend_webhook_uses_verified_rls_context_for_delivery_receipts():
    source = (Path(__file__).resolve().parents[1] / "app" / "api" / "hr_payroll.py").read_text()
    migration = (Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0192_client_invitation_delivery_tracking.py").read_text()
    assert "app.identity_email_provider_callback_verified" in source
    assert "client_project_invitation" in source
    assert "identity_email_provider_callback_select" in migration
    assert "identity_email_provider_callback_update" in migration
    assert "current_setting('app.identity_email_provider_callback_verified', true) = 'true'" in migration


def test_manual_statutory_or_bank_status_cannot_claim_provider_confirmation():
    workforce_source = (Path(__file__).resolve().parents[1] / "app" / "api" / "hr_workforce.py").read_text()
    assert "only be set by a verified KRA/NSSF/SHA provider receipt callback" in workforce_source
    assert "Payment confirmation requires provider-authenticated bank evidence" in workforce_source


def test_resend_receipt_migration_adds_provider_id_and_status_constraints():
    migration = (Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0152_identity_email_provider_receipts.py").read_text()
    assert 'down_revision = "0151_hr_leave_entitlement_ledger"' in migration
    assert '"provider_message_id"' in migration
    assert '"provider_delivery_status"' in migration
    assert "ck_identity_email_provider_delivery_status" in migration


def test_statutory_remittance_requires_imported_bank_statement_line():
    source = (Path(__file__).resolve().parents[1] / "app" / "api" / "finance_payroll_ops.py").read_text()
    assert "bank_statement_line_id: int = Field(gt=0)" in source
    assert "bank_line.matched_journal_line_id is not None" in source
    assert "money(bank_line.amount) != -grand_total" in source
    assert "bank_line.reference.strip().upper()" in source
    assert "bank_line.matched_journal_line_id=bank_journal_line.id" in source


def test_statutory_statement_provenance_migration_is_chained_after_email_receipts():
    migration = (Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0153_payroll_statutory_bank_evidence.py").read_text()
    assert 'down_revision = "0152_identity_email_provider_receipts"' in migration
    assert '"bank_statement_line_id"' in migration
    assert "uq_payroll_statutory_bank_statement_line" in migration


def test_payroll_reconciliation_checks_statutory_bank_evidence_and_provider_receipts():
    source = (Path(__file__).resolve().parents[1] / "app" / "api" / "hr_payroll.py").read_text()
    assert "bank_statement_confirmed_remittances" in source
    assert "provider_receipt_signature_verified" in source
    assert "bank_line.matched_journal_line_id" in source


def test_payroll_gl_reconciliation_checks_each_mapped_account_not_only_balanced_total():
    source = (Path(__file__).resolve().parents[1] / "app" / "api" / "hr_payroll.py").read_text()
    assert "expected_debits = {}" in source
    assert "expected_credits = {}" in source
    assert "actual_debits == expected_debits and actual_credits == expected_credits" in source
    assert "account_ownership_valid" in source


def test_offboarding_requires_the_exact_final_run_bank_statement_and_settlement_journal():
    source = (Path(__file__).resolve().parents[1] / "app" / "api" / "hr_workforce.py").read_text()
    assert "payment_item.amount == run.net_total" in source
    assert "payment_statement.reference == payment_item.payment_reference" in source
    assert "payment_journal.reference == f\"PAYROLL-BATCH-{payment_item.batch_id}-RUN-{run.id}\"" in source
    assert "payment_accounts_valid" in source
    assert '"final_leave_balances": final_leave_balances' in source


def test_payroll_snapshot_serializes_employee_leave_and_attendance_sources():
    source = (Path(__file__).resolve().parents[1] / "app" / "api" / "hr_payroll.py").read_text()
    assert "employees=q.order_by(HREmployee.employee_number).with_for_update().all()" in source
    assert "HRAttendanceRecord.id).with_for_update().all()" in source
    assert "HRLeaveRequest.id).with_for_update().all()" in source


def test_offboarding_binds_final_payment_to_configured_bank_account():
    source = (Path(__file__).resolve().parents[1] / "app" / "api" / "hr_workforce.py").read_text()
    assert "payment_statement.bank_account_id == payment_mapping.bank_account_id" in source


def test_offboarding_final_settlement_accounts_are_tenant_owned_and_typed():
    source = (Path(__file__).resolve().parents[1] / "app" / "api" / "hr_workforce.py").read_text()
    assert "AccountingAccount.organization_id == membership.organization_id" in source
    assert 'account_type == "liability"' in source
    assert 'account_type == "asset"' in source


def test_resend_signed_delivery_bounce_and_complaint_callbacks_persist_to_database(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    db = TestingSession()
    user = User(email="payslip-webhook@example.test", full_name="Payslip Recipient", password_hash="x")
    db.add(user)
    db.flush()
    delivery = IdentityEmailDelivery(
        user_id=user.id, purpose="payroll_payslip", event_key="payroll-run-88-employee-91",
        payload_ciphertext="encrypted-test-payload", status="delivered", attempts=1,
        next_attempt_at=datetime.now(timezone.utc),
        expires_at=datetime(2027, 1, 1, tzinfo=timezone.utc),
        provider_message_id="re_test_payslip_88", provider_delivery_status="accepted",
    )
    db.add(delivery)
    db.commit()
    delivery_id = delivery.id
    db.close()

    secret = "whsec_" + base64.b64encode(b"onecore-resend-webhook-integration-key").decode("ascii").rstrip("=")
    monkeypatch.setattr(settings, "resend_webhook_secret", secret)

    def override_db():
        session = TestingSession()
        try:
            yield session
        finally:
            session.close()

    previous_overrides = dict(app.dependency_overrides)
    original_lifespan = app.router.lifespan_context

    @asynccontextmanager
    async def test_lifespan(_app):
        yield

    app.dependency_overrides[get_db] = override_db
    app.router.lifespan_context = test_lifespan

    def signed_headers(event_id, body):
        timestamp = str(int(datetime.now(timezone.utc).timestamp()))
        signed = event_id.encode() + b"." + timestamp.encode() + b"." + body
        signing_key = base64.b64decode(
            secret.removeprefix("whsec_") + "=" * (-len(secret.removeprefix("whsec_")) % 4)
        )
        signature = base64.b64encode(
            hmac.new(signing_key, signed, hashlib.sha256).digest()
        ).decode("ascii")
        return {
            "svix-id": event_id, "svix-timestamp": timestamp,
            "svix-signature": "v1," + signature,
        }

    try:
        with TestClient(app) as client:
            events = (
                ("email.delivered", "delivered"),
                ("email.delivery_delayed", "delayed"),
                ("email.failed", "failed"),
                ("email.delivery_delayed", "failed"),
                ("email.bounced", "bounced"),
                ("email.complained", "complained"),
                ("email.complained", "complained"),
            )
            for index, (event_type, expected) in enumerate(events, start=1):
                body = (
                    '{"type":"' + event_type + '","data":{"email_id":"re_test_payslip_88"}}'
                ).encode()
                response = client.post(
                    "/api/v1/webhooks/resend/payslips",
                    content=body, headers=signed_headers(f"evt-payslip-{index}", body),
                )
                assert response.status_code == 200, response.text
                with TestingSession() as check_db:
                    persisted = check_db.query(IdentityEmailDelivery).filter_by(id=delivery_id).one()
                    assert persisted.provider_delivery_status == expected
                    if expected == "delivered":
                        assert persisted.delivered_at is not None
                    if expected in {"bounced", "complained"}:
                        assert persisted.last_error == expected
    finally:
        app.router.lifespan_context = original_lifespan
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_leave_mutation_lock_order_is_employee_before_request_and_policy():
    payroll = (Path(__file__).resolve().parents[1] / "app" / "api" / "hr_payroll.py").read_text()
    leave = (Path(__file__).resolve().parents[1] / "app" / "api" / "hr_leave_completion.py").read_text()
    decision = payroll[payroll.index('def decide_leave('):payroll.index('@router.post("/hr/attendance")')]
    assert decision.index("employee = db.query(HREmployee)") < decision.index("row = db.query(HRLeaveRequest)")
    consume = leave[leave.index('def consume_approved_leave('):leave.index('@router.post("/ledger/{entry_id}/reverse")')]
    assert consume.index("employee = db.query(HREmployee)") < consume.index("request = db.query(HRLeaveRequest)")
    policy_approval = leave[leave.index("def approve_leave_policy("):leave.index("@router.get(\"/policies\")")]
    assert policy_approval.index("Organization.id") < policy_approval.index("HRLeavePolicy")
    accrual = leave[leave.index('def post_leave_accruals('):leave.index('class LeaveRolloverIn')]
    assert ").with_for_update().all()" not in accrual.split("if not policies:")[0]


def test_signed_resend_webhook_updates_client_invitation_delivery_receipts(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    with TestingSession() as db:
        user = User(email="client-invite-webhook@example.test", full_name="Client Invitee", password_hash="x")
        db.add(user)
        db.flush()
        delivery = IdentityEmailDelivery(
            user_id=user.id, purpose="client_project_invitation",
            event_key="client-project-71-contact-92",
            payload_ciphertext="encrypted-test-payload", status="delivered", attempts=1,
            next_attempt_at=datetime.now(timezone.utc),
            expires_at=datetime(2027, 1, 1, tzinfo=timezone.utc),
            provider_message_id="re_test_client_invitation_71",
            provider_delivery_status="accepted",
        )
        db.add(delivery)
        db.commit()
        delivery_id = delivery.id

    secret = "whsec_" + base64.b64encode(b"onecore-client-invitation-webhook-key").decode("ascii").rstrip("=")
    monkeypatch.setattr(settings, "resend_webhook_secret", secret)

    def override_db():
        session = TestingSession()
        try:
            yield session
        finally:
            session.close()

    previous_overrides = dict(app.dependency_overrides)
    original_lifespan = app.router.lifespan_context

    @asynccontextmanager
    async def test_lifespan(_app):
        yield

    app.dependency_overrides[get_db] = override_db
    app.router.lifespan_context = test_lifespan

    def signed_headers(event_id, body):
        timestamp = str(int(datetime.now(timezone.utc).timestamp()))
        signed = event_id.encode() + b"." + timestamp.encode() + b"." + body
        signing_key = base64.b64decode(
            secret.removeprefix("whsec_") + "=" * (-len(secret.removeprefix("whsec_")) % 4)
        )
        signature = base64.b64encode(
            hmac.new(signing_key, signed, hashlib.sha256).digest()
        ).decode("ascii")
        return {
            "svix-id": event_id, "svix-timestamp": timestamp,
            "svix-signature": "v1," + signature,
        }

    try:
        with TestClient(app) as client:
            for index, (event_type, expected) in enumerate((
                ("email.delivered", "delivered"),
                ("email.bounced", "bounced"),
            ), start=1):
                body = (
                    '{"type":"' + event_type
                    + '","data":{"email_id":"re_test_client_invitation_71"}}'
                ).encode()
                response = client.post(
                    "/api/v1/webhooks/resend/payslips",
                    content=body, headers=signed_headers(f"evt-client-invitation-{index}", body),
                )
                assert response.status_code == 200, response.text
                with TestingSession() as check_db:
                    persisted = check_db.query(IdentityEmailDelivery).filter_by(id=delivery_id).one()
                    assert persisted.purpose == "client_project_invitation"
                    assert persisted.provider_delivery_status == expected
                    if expected == "delivered":
                        assert persisted.delivered_at is not None
                    if expected == "bounced":
                        assert persisted.last_error == "bounced"
    finally:
        app.router.lifespan_context = original_lifespan
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)
        Base.metadata.drop_all(engine)
        engine.dispose()
