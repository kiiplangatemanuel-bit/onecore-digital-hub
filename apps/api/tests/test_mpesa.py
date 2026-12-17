from base64 import b64decode
from datetime import date, datetime
from zoneinfo import ZoneInfo
from decimal import Decimal
import hashlib
from types import SimpleNamespace

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import pytest
from fastapi import HTTPException

from app.api.mpesa import normalize_phone, stk_password
from app.core.database import Base
from app.core.models import (AuditEvent, Organization, HealthcareResource, MpesaPaymentIntent, MpesaRefundIntent, POSPayment, POSSale, POSRefund, POSReturn)
from app.core.schemas import POSPaymentIn, POSRefundIn
from app.core.sacco_loan_models import (
    SaccoLoanApplication, SaccoLoanProduct, SaccoLoanDisbursement,
    SaccoLoanInstallment, SaccoLoanRepayment, SaccoLoanRepaymentAllocation,
    SaccoLoanRepaymentJournalLine,
)
from app.core.sacco_models import SaccoFinancialTransaction, SaccoLedgerEntry, SaccoMember
from app.main import app


def test_mpesa_phone_normalization_accepts_common_kenyan_formats():
    assert normalize_phone("0712345678") == "254712345678"
    assert normalize_phone("+254 712 345 678") == "254712345678"
    assert normalize_phone("112345678") == "254112345678"


@pytest.mark.parametrize("phone", ["123", "254012345678", "25471234567", "254812345678"])
def test_mpesa_phone_normalization_rejects_invalid_numbers(phone):
    with pytest.raises(ValueError):
        normalize_phone(phone)




def test_production_daraja_host_is_blocked_until_explicit_go_live(monkeypatch):
    from app.api import mpesa
    from app.services.organization_provider_runtime import OrganizationProviderRuntime

    runtime = OrganizationProviderRuntime(
        organization_id=1,
        provider_key="mpesa_daraja",
        status="ready",
        config={
            "base_url": "https://api.safaricom.co.ke",
            "callback_url": "https://onecore.co.ke/api/v1/integrations/mpesa/callbacks",
            "transaction_type": "CustomerPayBillOnline",
        },
        credentials={
            "consumer_key": "test-key",
            "consumer_secret": "test-secret",
            "shortcode": "123456",
            "passkey": "test-passkey",
        },
        missing_credentials=(),
    )
    monkeypatch.setattr(mpesa.settings, "integration_mpesa_enabled", True)
    monkeypatch.setattr(mpesa, "require_organization_provider", lambda db, organization_id, key: runtime)

    with pytest.raises(HTTPException) as exc:
        mpesa._enabled(object(), 1)
    assert exc.value.status_code == 503
    assert "Live company M-Pesa transactions remain disabled" in str(exc.value.detail)


def test_daraja_rejects_non_https_or_unapproved_hosts(monkeypatch):
    from app.api import mpesa
    from app.services.organization_provider_runtime import OrganizationProviderRuntime

    runtime = OrganizationProviderRuntime(
        organization_id=1,
        provider_key="mpesa_daraja",
        status="ready",
        config={
            "base_url": "http://api.safaricom.co.ke",
            "callback_url": "https://onecore.co.ke/api/v1/integrations/mpesa/callbacks",
            "transaction_type": "CustomerPayBillOnline",
        },
        credentials={
            "consumer_key": "test-key",
            "consumer_secret": "test-secret",
            "shortcode": "123456",
            "passkey": "test-passkey",
        },
        missing_credentials=(),
    )
    monkeypatch.setattr(mpesa.settings, "integration_mpesa_enabled", True)
    monkeypatch.setattr(mpesa, "require_organization_provider", lambda db, organization_id, key: runtime)

    with pytest.raises(HTTPException) as exc:
        mpesa._enabled(object(), 1)
    assert exc.value.status_code == 503
    assert "official HTTPS sandbox or production host" in str(exc.value.detail)

def test_stk_password_uses_shortcode_passkey_and_timestamp():
    expected = b"174379secretpasskey20260101120000"
    assert b64decode(stk_password("174379", "secretpasskey", "20260101120000")) == expected


def test_mpesa_intent_models_and_api_routes_are_registered():
    assert MpesaPaymentIntent.__tablename__ == "mpesa_payment_intents"
    assert MpesaRefundIntent.__tablename__ == "mpesa_refund_intents"
    paths = set(app.openapi()["paths"])
    assert "/api/v1/integrations/mpesa/healthcare/invoices/{invoice_id}/stk-push" in paths
    assert "/api/v1/integrations/mpesa/sacco/loan-applications/{application_id}/stk-push" in paths
    assert "/api/v1/integrations/mpesa/sacco/members/{member_id}/savings/stk-push" in paths
    assert "/api/v1/integrations/mpesa/pos/sales/{sale_id}/payments/{payment_id}/stk-push" in paths
    assert "/api/v1/integrations/mpesa/callbacks/stk/{token}" in paths
    assert "/api/v1/integrations/mpesa/pos/returns/{return_id}/refunds/{refund_id}/b2c" in paths
    assert "/api/v1/integrations/mpesa/callbacks/b2c/result/{token}" in paths
    assert "/api/v1/integrations/mpesa/callbacks/b2c/timeout/{token}" in paths
    assert "/api/v1/integrations/mpesa/verify-connection" in paths
    assert "/api/v1/integrations/mpesa/pos/sales/{sale_id}/payments" in paths
    assert "/api/v1/integrations/mpesa/pos/sales/{sale_id}/refunds" in paths


def test_pos_workspace_exposes_m_pesa_collection_and_refund_controls():
    from pathlib import Path
    html = Path(__file__).resolve().parents[1] / "app" / "web" / "pos.html"
    source = html.read_text(encoding="utf-8")
    assert 'value="mpesa"' in source or '<option>mpesa</option>' in source
    assert 'name="mpesa_phone"' in source
    assert 'name="refund_phone"' in source
    assert "/stk-push" in source
    assert "/b2c" in source
    assert "restore pending M-Pesa" not in source
    assert "/refunds" in source
    assert "Outcome is uncertain" in source



def test_pos_payment_and_refund_schemas_accept_mpesa_tender():
    payment = POSPaymentIn(method="mpesa", amount="125.00")
    refund = POSRefundIn(method="mpesa", amount="125.00")
    assert payment.method == "mpesa"
    assert refund.method == "mpesa"


def test_pos_workspace_keeps_safe_retry_for_mpesa_payout():
    from pathlib import Path
    html = Path(__file__).resolve().parents[1] / "app" / "web" / "pos.html"
    source = html.read_text(encoding="utf-8")
    assert "Retry the same refund; do not create another return." in source
    assert "Check / retry after Safaricom responds." in source



def _mpesa_test_session():
    engine = create_engine("sqlite://")
    tables = [
        AuditEvent.__table__, Organization.__table__, POSSale.__table__, POSPayment.__table__,
        MpesaPaymentIntent.__table__, HealthcareResource.__table__, POSReturn.__table__, POSRefund.__table__,
        MpesaRefundIntent.__table__,
        SaccoLoanProduct.__table__, SaccoLoanApplication.__table__,
        SaccoLoanDisbursement.__table__, SaccoLoanInstallment.__table__,
        SaccoLoanRepayment.__table__, SaccoLoanRepaymentAllocation.__table__,
        SaccoLoanRepaymentJournalLine.__table__,
        SaccoMember.__table__, SaccoFinancialTransaction.__table__,
        SaccoLedgerEntry.__table__,
    ]
    Base.metadata.create_all(engine, tables=tables)
    return sessionmaker(bind=engine)()


def test_successful_stk_callback_settles_tender_and_posts_journal_once(monkeypatch):
    import app.api.accounting_pos as accounting_pos
    from app.api.mpesa import _stk_callback
    db = _mpesa_test_session()
    sale = POSSale(
        id=7, organization_id=1, branch_id="branch-1", shift_id=2,
        cashier_user_id=10, client_transaction_id="txn-00000007",
        request_hash="a" * 64, total_amount=Decimal("100.00"),
        currency="KES", status="posted",
    )
    payment = POSPayment(
        id=8, organization_id=1, sale_id=7, method="mpesa",
        amount=Decimal("100.00"), status="unsettled",
    )
    token = "callback-secret"
    intent = MpesaPaymentIntent(
        id=9, organization_id=1, branch_id="branch-1", payment_id=8,
        phone_number="254712345678", amount=Decimal("100.00"),
        checkout_request_id="ws_CO_123", callback_token_hash=hashlib.sha256(token.encode()).hexdigest(),
        status="pending",
    )
    db.add_all([sale, payment, intent])
    db.commit()
    posted = []
    monkeypatch.setattr(accounting_pos, "post_pos_source",
                        lambda *args, **kwargs: (posted.append((args, kwargs)) or SimpleNamespace(status="posted")))
    body = {"Body": {"stkCallback": {
        "CheckoutRequestID": "ws_CO_123", "ResultCode": 0, "ResultDesc": "Success",
        "CallbackMetadata": {"Item": [
            {"Name": "Amount", "Value": 100},
            {"Name": "MpesaReceiptNumber", "Value": "QAB123XYZ"},
            {"Name": "PhoneNumber", "Value": 254712345678},
        ]},
    }}}
    assert _stk_callback(db, token, body) is True
    db.refresh(payment)
    db.refresh(intent)
    assert payment.status == "recorded"
    assert payment.provider_reference == "QAB123XYZ"
    assert intent.status == "success"
    assert len(posted) == 1
    assert _stk_callback(db, token, body) is True
    assert len(posted) == 1
    db.close()


def test_successful_b2c_callback_records_refund_only_after_receipt(monkeypatch):
    import app.api.accounting_pos as accounting_pos
    from app.api.mpesa import _b2c_callback
    db = _mpesa_test_session()
    returned = POSReturn(
        id=21, organization_id=1, sale_id=7, branch_id="branch-1",
        client_return_id="return-000021", request_hash="b" * 64,
        reason="Customer return", refund_total=Decimal("50.00"), created_by=10,
    )
    refund = POSRefund(
        id=22, organization_id=1, return_id=21, method="mpesa",
        amount=Decimal("50.00"), status="pending",
    )
    token = "b2c-callback-secret"
    intent = MpesaRefundIntent(
        id=23, organization_id=1, branch_id="branch-1", refund_id=22,
        phone_number="254712345678", amount=Decimal("50.00"),
        conversation_id="AG_123", callback_token_hash=hashlib.sha256(token.encode()).hexdigest(),
        status="pending",
    )
    db.add_all([returned, refund, intent])
    db.commit()
    posted = []
    monkeypatch.setattr(accounting_pos, "post_pos_source",
                        lambda *args, **kwargs: (posted.append((args, kwargs)) or SimpleNamespace(status="posted")))
    body = {"Result": {
        "ConversationID": "AG_123", "ResultCode": 0, "ResultDesc": "Success",
        "ResultParameters": {"ResultParameter": [
            {"Key": "TransactionReceipt", "Value": "QAB123B2C"},
            {"Key": "TransactionAmount", "Value": 50},
        ]},
    }}
    assert _b2c_callback(db, token, body) is True
    db.refresh(refund)
    db.refresh(intent)
    assert refund.status == "recorded"
    assert refund.provider_reference == "QAB123B2C"
    assert intent.status == "success"
    assert len(posted) == 1
    db.close()



def test_b2c_unknown_and_timeout_outcomes_never_allow_automatic_retry():
    from app.api.mpesa import _b2c_retry_is_blocked
    for status in ("initiating", "pending", "success", "unknown", "timeout", "exception"):
        assert _b2c_retry_is_blocked(status)
    for status in ("failed", "cancelled"):
        assert not _b2c_retry_is_blocked(status)


def test_successful_stk_callback_requires_matching_phone_and_amount(monkeypatch):
    from app.api.mpesa import _stk_callback
    db = _mpesa_test_session()
    sale = POSSale(
        id=71, organization_id=1, branch_id="branch-1", shift_id=2,
        cashier_user_id=10, client_transaction_id="txn-00000071",
        request_hash="c" * 64, total_amount=Decimal("100.00"),
        currency="KES", status="posted",
    )
    payment = POSPayment(
        id=81, organization_id=1, sale_id=71, method="mpesa",
        amount=Decimal("100.00"), status="unsettled",
    )
    token = "strict-stk-callback"
    intent = MpesaPaymentIntent(
        id=91, organization_id=1, branch_id="branch-1", payment_id=81,
        phone_number="254712345678", amount=Decimal("100.00"),
        checkout_request_id="ws_CO_71",
        callback_token_hash=hashlib.sha256(token.encode()).hexdigest(),
        status="pending",
    )
    db.add_all([sale, payment, intent])
    db.commit()
    body = {"Body": {"stkCallback": {
        "CheckoutRequestID": "ws_CO_71", "ResultCode": 0, "ResultDesc": "Success",
        "CallbackMetadata": {"Item": [
            {"Name": "Amount", "Value": 100},
            {"Name": "MpesaReceiptNumber", "Value": "QAB71"},
        ]},
    }}}
    assert _stk_callback(db, token, body) is True
    db.refresh(intent)
    db.refresh(payment)
    assert intent.status == "exception"
    assert "phone number is missing" in intent.result_description
    assert payment.status == "unsettled"
    db.close()


def test_successful_b2c_callback_requires_transaction_amount():
    from app.api.mpesa import _b2c_callback
    db = _mpesa_test_session()
    returned = POSReturn(
        id=121, organization_id=1, sale_id=7, branch_id="branch-1",
        client_return_id="return-000121", request_hash="d" * 64,
        reason="Customer return", refund_total=Decimal("50.00"), created_by=10,
    )
    refund = POSRefund(
        id=122, organization_id=1, return_id=121, method="mpesa",
        amount=Decimal("50.00"), status="pending",
    )
    token = "strict-b2c-callback"
    intent = MpesaRefundIntent(
        id=123, organization_id=1, branch_id="branch-1", refund_id=122,
        phone_number="254712345678", amount=Decimal("50.00"),
        conversation_id="AG_121",
        callback_token_hash=hashlib.sha256(token.encode()).hexdigest(),
        status="pending",
    )
    db.add_all([returned, refund, intent])
    db.commit()
    body = {"Result": {
        "ConversationID": "AG_121", "ResultCode": 0, "ResultDesc": "Success",
        "ResultParameters": {"ResultParameter": [
            {"Key": "TransactionReceipt", "Value": "QAB121B2C"},
        ]},
    }}
    assert _b2c_callback(db, token, body) is True
    db.refresh(intent)
    db.refresh(refund)
    assert intent.status == "exception"
    assert "missing a valid transaction amount" in intent.result_description
    assert refund.status == "pending"
    db.close()



def test_pos_mpesa_tenders_are_unsettled_until_callback_and_receipt_shows_status():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    routes = (root / "app" / "api" / "routes.py").read_text(encoding="utf-8")
    accounting = (root / "app" / "api" / "accounting_pos.py").read_text(encoding="utf-8")
    workspace = (root / "app" / "web" / "pos.html").read_text(encoding="utf-8")
    assert 'status="unsettled" if payment.method in {"credit", "mpesa"} else "recorded"' in routes
    assert 'if payment.status == "unsettled" and payment.method != "credit":' in accounting
    assert "'/integrations/mpesa/pos/sales/'+saleId+'/payments'" in workspace
    assert "M-Pesa collection status" in workspace


def test_idempotent_return_response_includes_original_refund_ids():
    from pathlib import Path
    routes = (Path(__file__).resolve().parents[1] / "app" / "api" / "routes.py").read_text(
        encoding="utf-8"
    )
    assert 'existing_refunds = db.query(POSRefund)' in routes
    assert '"refunds": [{"id": item.id, "method": item.method' in routes


def test_b2c_success_callback_requires_amount_receipt_and_matching_conversation(monkeypatch):
    from app.api.mpesa import _b2c_callback
    db = _mpesa_test_session()
    returned = POSReturn(
        id=31, organization_id=1, sale_id=7, branch_id="branch-1",
        client_return_id="return-000031", request_hash="c" * 64,
        reason="Customer return", refund_total=Decimal("25.00"), created_by=10,
    )
    refund = POSRefund(
        id=32, organization_id=1, return_id=31, method="mpesa",
        amount=Decimal("25.00"), status="pending",
    )
    token = "strict-b2c-callback"
    intent = MpesaRefundIntent(
        id=33, organization_id=1, branch_id="branch-1", refund_id=32,
        phone_number="254712345678", amount=Decimal("25.00"),
        conversation_id="AG_331", originator_conversation_id="OR_331",
        callback_token_hash=hashlib.sha256(token.encode()).hexdigest(),
        status="pending",
    )
    db.add_all([returned, refund, intent])
    db.commit()
    # A callback for another provider conversation must not mutate the refund.
    assert _b2c_callback(db, token, {"Result": {"ConversationID": "AG_WRONG", "ResultCode": 0}}) is False
    # Success without the transaction amount is not proof of the requested payout.
    body = {"Result": {
        "ConversationID": "AG_331", "ResultCode": 0, "ResultDesc": "Success",
        "ResultParameters": {"ResultParameter": [
            {"Key": "TransactionReceipt", "Value": "QAB331B2C"},
        ]},
    }}
    assert _b2c_callback(db, token, body) is True
    db.refresh(refund)
    db.refresh(intent)
    assert refund.status == "pending"
    assert refund.provider_reference == ""
    assert intent.status == "exception"
    assert "missing a valid transaction amount" in intent.result_description
    db.close()


def test_successful_stk_callback_rejects_duplicate_provider_receipt(monkeypatch):
    from app.api.mpesa import _stk_callback
    db = _mpesa_test_session()
    sale = POSSale(
        id=41, organization_id=1, branch_id="branch-1", shift_id=2,
        cashier_user_id=10, client_transaction_id="txn-00000041",
        request_hash="d" * 64, total_amount=Decimal("100.00"),
        currency="KES", status="posted",
    )
    payment = POSPayment(
        id=42, organization_id=1, sale_id=41, method="mpesa",
        amount=Decimal("100.00"), status="unsettled",
    )
    duplicate = POSPayment(
        id=43, organization_id=1, sale_id=41, method="mpesa",
        amount=Decimal("100.00"), status="recorded", provider_reference="QABDUPLICATE",
    )
    token = "duplicate-stk-receipt"
    intent = MpesaPaymentIntent(
        id=44, organization_id=1, branch_id="branch-1", payment_id=42,
        phone_number="254712345678", amount=Decimal("100.00"),
        checkout_request_id="ws_CO_441",
        callback_token_hash=hashlib.sha256(token.encode()).hexdigest(), status="pending",
    )
    db.add_all([sale, payment, duplicate, intent])
    db.commit()
    body = {"Body": {"stkCallback": {
        "CheckoutRequestID": "ws_CO_441", "ResultCode": 0, "ResultDesc": "Success",
        "CallbackMetadata": {"Item": [
            {"Name": "Amount", "Value": 100},
            {"Name": "MpesaReceiptNumber", "Value": "QABDUPLICATE"},
            {"Name": "PhoneNumber", "Value": 254712345678},
        ]},
    }}}
    assert _stk_callback(db, token, body) is True
    db.refresh(payment)
    db.refresh(intent)
    assert payment.status == "unsettled"
    assert intent.status == "exception"
    db.close()



def test_stk_callback_can_reconcile_provider_acceptance_when_initiation_response_was_lost(monkeypatch):
    import app.api.accounting_pos as accounting_pos
    from app.api.mpesa import _stk_callback
    db = _mpesa_test_session()
    sale = POSSale(
        id=51, organization_id=1, branch_id="branch-1", shift_id=2,
        cashier_user_id=10, client_transaction_id="txn-00000051",
        request_hash="e" * 64, total_amount=Decimal("75.00"),
        currency="KES", status="posted",
    )
    payment = POSPayment(
        id=52, organization_id=1, sale_id=51, method="mpesa",
        amount=Decimal("75.00"), status="unsettled",
    )
    token = "lost-stk-response"
    intent = MpesaPaymentIntent(
        id=53, organization_id=1, branch_id="branch-1", payment_id=52,
        phone_number="254712345678", amount=Decimal("75.00"),
        callback_token_hash=hashlib.sha256(token.encode()).hexdigest(), status="unknown",
    )
    db.add_all([sale, payment, intent])
    db.commit()
    monkeypatch.setattr(accounting_pos, "post_pos_source",
                        lambda *args, **kwargs: SimpleNamespace(status="posted"))
    body = {"Body": {"stkCallback": {
        "CheckoutRequestID": "ws_CO_RECOVERED", "MerchantRequestID": "merchant-recovered",
        "ResultCode": 0, "ResultDesc": "Success",
        "CallbackMetadata": {"Item": [
            {"Name": "Amount", "Value": 75},
            {"Name": "MpesaReceiptNumber", "Value": "QABRECOVERED"},
            {"Name": "PhoneNumber", "Value": 254712345678},
        ]},
    }}}
    assert _stk_callback(db, token, body) is True
    db.refresh(payment)
    db.refresh(intent)
    assert payment.status == "recorded"
    assert intent.checkout_request_id == "ws_CO_RECOVERED"
    assert intent.status == "success"
    db.close()


def test_b2c_callback_can_complete_before_initiation_response_is_saved(monkeypatch):
    import app.api.accounting_pos as accounting_pos
    from app.api.mpesa import _b2c_callback
    db = _mpesa_test_session()
    returned = POSReturn(
        id=61, organization_id=1, sale_id=7, branch_id="branch-1",
        client_return_id="return-000061", request_hash="f" * 64,
        reason="Customer return", refund_total=Decimal("30.00"), created_by=10,
    )
    refund = POSRefund(
        id=62, organization_id=1, return_id=61, method="mpesa",
        amount=Decimal("30.00"), status="pending",
    )
    token = "early-b2c-callback"
    intent = MpesaRefundIntent(
        id=63, organization_id=1, branch_id="branch-1", refund_id=62,
        phone_number="254712345678", amount=Decimal("30.00"),
        callback_token_hash=hashlib.sha256(token.encode()).hexdigest(), status="initiating",
    )
    db.add_all([returned, refund, intent])
    db.commit()
    monkeypatch.setattr(accounting_pos, "post_pos_source",
                        lambda *args, **kwargs: SimpleNamespace(status="posted"))
    body = {"Result": {
        "ConversationID": "AG_EARLY", "OriginatorConversationID": "OR_EARLY",
        "ResultCode": 0, "ResultDesc": "Success",
        "ResultParameters": {"ResultParameter": [
            {"Key": "TransactionReceipt", "Value": "QABEARLY"},
            {"Key": "TransactionAmount", "Value": 30},
        ]},
    }}
    assert _b2c_callback(db, token, body) is True
    db.refresh(refund)
    db.refresh(intent)
    assert refund.status == "recorded"
    assert intent.status == "success"
    assert intent.conversation_id == "AG_EARLY"
    db.close()


def test_stk_failed_callback_is_terminal_and_cannot_be_replayed_as_success():
    from app.api.mpesa import _stk_callback
    db = _mpesa_test_session()
    sale = POSSale(
        id=801, organization_id=1, branch_id="branch-1", shift_id=2,
        cashier_user_id=10, client_transaction_id="txn-00000801",
        request_hash="8" * 64, total_amount=Decimal("100.00"),
        currency="KES", status="posted",
    )
    payment = POSPayment(
        id=802, organization_id=1, sale_id=801, method="mpesa",
        amount=Decimal("100.00"), status="unsettled",
    )
    token = "terminal-stk-failure"
    intent = MpesaPaymentIntent(
        id=803, organization_id=1, branch_id="branch-1", payment_id=802,
        phone_number="254712345678", amount=Decimal("100.00"),
        checkout_request_id="ws_CO_TERMINAL",
        callback_token_hash=hashlib.sha256(token.encode()).hexdigest(),
        status="pending",
    )
    db.add_all([sale, payment, intent])
    db.commit()
    failed = {"Body": {"stkCallback": {
        "CheckoutRequestID": "ws_CO_TERMINAL", "ResultCode": 1032,
        "ResultDesc": "Request cancelled by user",
    }}}
    successful_replay = {"Body": {"stkCallback": {
        "CheckoutRequestID": "ws_CO_TERMINAL", "ResultCode": 0, "ResultDesc": "Success",
        "CallbackMetadata": {"Item": [
            {"Name": "Amount", "Value": 100},
            {"Name": "MpesaReceiptNumber", "Value": "QABTERMINAL"},
            {"Name": "PhoneNumber", "Value": 254712345678},
        ]},
    }}}
    assert _stk_callback(db, token, failed) is True
    assert _stk_callback(db, token, successful_replay) is True
    db.refresh(intent)
    db.refresh(payment)
    assert intent.status == "failed"
    assert payment.status == "unsettled"
    assert payment.provider_reference in (None, "")
    db.close()


def test_b2c_failed_callback_is_terminal_and_cannot_be_replayed_as_success():
    from app.api.mpesa import _b2c_callback
    db = _mpesa_test_session()
    returned = POSReturn(
        id=811, organization_id=1, sale_id=7, branch_id="branch-1",
        client_return_id="return-000811", request_hash="9" * 64,
        reason="Customer return", refund_total=Decimal("50.00"), created_by=10,
    )
    refund = POSRefund(
        id=812, organization_id=1, return_id=811, method="mpesa",
        amount=Decimal("50.00"), status="pending",
    )
    token = "terminal-b2c-failure"
    intent = MpesaRefundIntent(
        id=813, organization_id=1, branch_id="branch-1", refund_id=812,
        phone_number="254712345678", amount=Decimal("50.00"),
        conversation_id="AG_TERMINAL",
        callback_token_hash=hashlib.sha256(token.encode()).hexdigest(),
        status="pending",
    )
    db.add_all([returned, refund, intent])
    db.commit()
    failed = {"Result": {
        "ConversationID": "AG_TERMINAL", "ResultCode": 2001,
        "ResultDesc": "Insufficient balance",
    }}
    successful_replay = {"Result": {
        "ConversationID": "AG_TERMINAL", "ResultCode": 0, "ResultDesc": "Success",
        "ResultParameters": {"ResultParameter": [
            {"Key": "TransactionReceipt", "Value": "QABTERMINALB2C"},
            {"Key": "TransactionAmount", "Value": 50},
        ]},
    }}
    assert _b2c_callback(db, token, failed) is True
    assert _b2c_callback(db, token, successful_replay) is True
    db.refresh(intent)
    db.refresh(refund)
    assert intent.status == "failed"
    assert refund.status == "pending"
    assert refund.provider_reference in (None, "")
    db.close()


def test_healthcare_invoice_stk_callback_posts_partial_payment_once(monkeypatch):
    import app.api.healthcare_hospital as hospital
    import app.services.healthcare_accounting as healthcare_accounting
    from app.api.mpesa import _stk_callback
    db = _mpesa_test_session()
    invoice = HealthcareResource(
        id=200, organization_id=1, branch_id="branch-1", patient_id=44,
        resource_type="invoice", amount=Decimal("1000.00"), currency="KES",
        encrypted_payload="encrypted", created_by=10, updated_by=10,
    )
    token = "hospital-invoice-callback"
    intent = MpesaPaymentIntent(
        id=201, organization_id=1, branch_id="branch-1", payment_id=None,
        healthcare_invoice_id=200, phone_number="254712345678",
        amount=Decimal("400.00"), checkout_request_id="ws_HOSP_200",
        callback_token_hash=hashlib.sha256(token.encode()).hexdigest(), status="pending",
    )
    db.add_all([invoice, intent])
    db.commit()
    monkeypatch.setattr(hospital, "_payload", lambda row: {"paid_amount": "0.00", "balance": "1000.00"})
    encrypted_payloads = []
    monkeypatch.setattr(hospital, "encrypt", lambda value: (encrypted_payloads.append(value.copy()) or "updated-encrypted"))
    posted = []
    monkeypatch.setattr(healthcare_accounting, "post_healthcare_general_ledger",
                        lambda *args, **kwargs: posted.append(kwargs.get("amount")))
    body = {"Body": {"stkCallback": {
        "CheckoutRequestID": "ws_HOSP_200", "ResultCode": 0, "ResultDesc": "Success",
        "CallbackMetadata": {"Item": [
            {"Name": "Amount", "Value": 400},
            {"Name": "MpesaReceiptNumber", "Value": "HOSP400ABC"},
            {"Name": "PhoneNumber", "Value": 254712345678},
        ]},
    }}}
    assert _stk_callback(db, token, body) is True
    db.refresh(invoice)
    db.refresh(intent)
    payments = db.query(HealthcareResource).filter_by(
        organization_id=1, resource_type="invoice_payment", parent_id=invoice.id
    ).all()
    assert intent.status == "success"
    assert invoice.status == "partially_paid"
    assert invoice.encrypted_payload == "updated-encrypted"
    assert encrypted_payloads[0]["paid_amount"] == "400.00"
    assert encrypted_payloads[0]["balance"] == "600.00"
    assert len(payments) == 1 and payments[0].amount == Decimal("400.00")
    assert posted == [Decimal("400.00")]
    assert _stk_callback(db, token, body) is True
    assert db.query(HealthcareResource).filter_by(
        organization_id=1, resource_type="invoice_payment", parent_id=invoice.id
    ).count() == 1
    assert posted == [Decimal("400.00")]
    db.close()


@pytest.mark.parametrize("amount,phone", [(100, 254712345679), (500, 254712345678)])
def test_healthcare_invoice_stk_callback_rejects_mismatched_amount_or_payer(monkeypatch, amount, phone):
    import app.api.healthcare_hospital as hospital
    from app.api.mpesa import _stk_callback
    db = _mpesa_test_session()
    invoice = HealthcareResource(
        id=210, organization_id=1, branch_id="branch-1", patient_id=45,
        resource_type="invoice", amount=Decimal("500.00"), currency="KES",
        encrypted_payload="encrypted", created_by=10, updated_by=10,
    )
    token = "hospital-invoice-invalid-callback"
    intent = MpesaPaymentIntent(
        id=211, organization_id=1, branch_id="branch-1", payment_id=None,
        healthcare_invoice_id=210, phone_number="254712345678",
        amount=Decimal("400.00"), checkout_request_id="ws_HOSP_210",
        callback_token_hash=hashlib.sha256(token.encode()).hexdigest(), status="pending",
    )
    db.add_all([invoice, intent])
    db.commit()
    monkeypatch.setattr(hospital, "_payload", lambda row: {"paid_amount": "0.00", "balance": "500.00"})
    body = {"Body": {"stkCallback": {
        "CheckoutRequestID": "ws_HOSP_210", "ResultCode": 0, "ResultDesc": "Success",
        "CallbackMetadata": {"Item": [
            {"Name": "Amount", "Value": amount},
            {"Name": "MpesaReceiptNumber", "Value": "HOSP-INVALID"},
            {"Name": "PhoneNumber", "Value": phone},
        ]},
    }}}
    assert _stk_callback(db, token, body) is True
    db.refresh(intent)
    assert intent.status == "exception"
    assert db.query(HealthcareResource).filter_by(
        organization_id=1, resource_type="invoice_payment", parent_id=invoice.id
    ).count() == 0
    db.close()


def test_healthcare_invoice_callback_cannot_cross_branch_boundary(monkeypatch):
    import app.api.healthcare_hospital as hospital
    from app.api.mpesa import _stk_callback
    db = _mpesa_test_session()
    invoice = HealthcareResource(
        id=220, organization_id=1, branch_id="branch-2", patient_id=46,
        resource_type="invoice", amount=Decimal("500.00"), currency="KES",
        encrypted_payload="encrypted", created_by=10, updated_by=10,
    )
    token = "hospital-cross-branch-token"
    intent = MpesaPaymentIntent(
        id=221, organization_id=1, branch_id="branch-1", payment_id=None,
        healthcare_invoice_id=220, phone_number="254712345678",
        amount=Decimal("100.00"), checkout_request_id="ws_HOSP_220",
        callback_token_hash=hashlib.sha256(token.encode()).hexdigest(), status="pending",
    )
    db.add_all([invoice, intent])
    db.commit()
    monkeypatch.setattr(hospital, "_payload", lambda row: {"paid_amount": "0.00", "balance": "500.00"})
    body = {"Body": {"stkCallback": {
        "CheckoutRequestID": "ws_HOSP_220", "ResultCode": 0, "ResultDesc": "Success",
        "CallbackMetadata": {"Item": [
            {"Name": "Amount", "Value": 100},
            {"Name": "MpesaReceiptNumber", "Value": "HOSPBRANCH"},
            {"Name": "PhoneNumber", "Value": 254712345678},
        ]},
    }}}
    assert _stk_callback(db, token, body) is True
    db.refresh(intent)
    assert intent.status == "exception"
    assert "tenant/branch" in intent.result_description
    assert db.query(HealthcareResource).filter_by(
        organization_id=1, resource_type="invoice_payment"
    ).count() == 0
    db.close()


def test_healthcare_invoice_callback_rejects_receipt_replay(monkeypatch):
    import app.api.healthcare_hospital as hospital
    from app.api.mpesa import _stk_callback
    db = _mpesa_test_session()
    invoice = HealthcareResource(
        id=230, organization_id=1, branch_id="branch-1", patient_id=47,
        resource_type="invoice", amount=Decimal("500.00"), currency="KES",
        encrypted_payload="encrypted", created_by=10, updated_by=10,
    )
    prior = MpesaPaymentIntent(
        id=231, organization_id=1, branch_id="branch-1", payment_id=None,
        phone_number="254712345678", amount=Decimal("100.00"),
        callback_token_hash=hashlib.sha256(b"prior-receipt-token").hexdigest(),
        status="success", mpesa_receipt_number="REPLAY123",
    )
    token = "hospital-replay-token"
    intent = MpesaPaymentIntent(
        id=232, organization_id=1, branch_id="branch-1", payment_id=None,
        healthcare_invoice_id=230, phone_number="254712345678",
        amount=Decimal("100.00"), checkout_request_id="ws_HOSP_230",
        callback_token_hash=hashlib.sha256(token.encode()).hexdigest(), status="pending",
    )
    db.add_all([invoice, prior, intent])
    db.commit()
    monkeypatch.setattr(hospital, "_payload", lambda row: {"paid_amount": "0.00", "balance": "500.00"})
    body = {"Body": {"stkCallback": {
        "CheckoutRequestID": "ws_HOSP_230", "ResultCode": 0, "ResultDesc": "Success",
        "CallbackMetadata": {"Item": [
            {"Name": "Amount", "Value": 100},
            {"Name": "MpesaReceiptNumber", "Value": "REPLAY123"},
            {"Name": "PhoneNumber", "Value": 254712345678},
        ]},
    }}}
    assert _stk_callback(db, token, body) is True
    db.refresh(intent)
    assert intent.status == "exception"
    assert "already been applied" in intent.result_description
    assert db.query(HealthcareResource).filter_by(
        organization_id=1, resource_type="invoice_payment"
    ).count() == 0
    db.close()



def test_healthcare_invoice_terminal_callback_cannot_be_replayed_as_success(monkeypatch):
    import app.api.healthcare_hospital as hospital
    from app.api.mpesa import _stk_callback
    db = _mpesa_test_session()
    invoice = HealthcareResource(
        id=240, organization_id=1, branch_id="branch-1", patient_id=48,
        resource_type="invoice", amount=Decimal("500.00"), currency="KES",
        encrypted_payload="encrypted", created_by=10, updated_by=10,
    )
    token = "hospital-terminal-callback"
    intent = MpesaPaymentIntent(
        id=241, organization_id=1, branch_id="branch-1", payment_id=None,
        healthcare_invoice_id=240, phone_number="254712345678",
        amount=Decimal("100.00"), checkout_request_id="ws_HOSP_240",
        callback_token_hash=hashlib.sha256(token.encode()).hexdigest(),
        status="exception", result_description="Prior callback quarantined",
    )
    db.add_all([invoice, intent])
    db.commit()
    monkeypatch.setattr(hospital, "_payload", lambda row: {
        "paid_amount": "0.00", "balance": "500.00"
    })
    monkeypatch.setattr(hospital, "encrypt", lambda value: "must-not-be-written")
    body = {"Body": {"stkCallback": {
        "CheckoutRequestID": "ws_HOSP_240", "ResultCode": 0, "ResultDesc": "Success",
        "CallbackMetadata": {"Item": [
            {"Name": "Amount", "Value": 100},
            {"Name": "MpesaReceiptNumber", "Value": "HOSP-TERMINAL-REPLAY"},
            {"Name": "PhoneNumber", "Value": 254712345678},
        ]},
    }}}
    assert _stk_callback(db, token, body) is True
    db.refresh(intent)
    db.refresh(invoice)
    assert intent.status == "exception"
    assert intent.result_description == "Prior callback quarantined"
    assert invoice.status == "issued"
    assert db.query(HealthcareResource).filter_by(
        organization_id=1, resource_type="invoice_payment", parent_id=invoice.id
    ).count() == 0
    db.close()



def test_healthcare_invoice_failed_callback_is_terminal_on_success_replay(monkeypatch):
    import app.api.healthcare_hospital as hospital
    from app.api.mpesa import _stk_callback
    db = _mpesa_test_session()
    invoice = HealthcareResource(
        id=250, organization_id=1, branch_id="branch-1", patient_id=49,
        resource_type="invoice", amount=Decimal("500.00"), currency="KES",
        encrypted_payload="encrypted", created_by=10, updated_by=10,
    )
    token = "hospital-failed-callback-replay"
    intent = MpesaPaymentIntent(
        id=251, organization_id=1, branch_id="branch-1", payment_id=None,
        healthcare_invoice_id=250, phone_number="254712345678",
        amount=Decimal("100.00"), checkout_request_id="ws_HOSP_250",
        callback_token_hash=hashlib.sha256(token.encode()).hexdigest(), status="pending",
    )
    db.add_all([invoice, intent])
    db.commit()
    monkeypatch.setattr(hospital, "_payload", lambda row: {
        "paid_amount": "0.00", "balance": "500.00"
    })
    failed = {"Body": {"stkCallback": {
        "CheckoutRequestID": "ws_HOSP_250", "ResultCode": 1032,
        "ResultDesc": "Request cancelled by customer",
    }}}
    success_replay = {"Body": {"stkCallback": {
        "CheckoutRequestID": "ws_HOSP_250", "ResultCode": 0, "ResultDesc": "Success",
        "CallbackMetadata": {"Item": [
            {"Name": "Amount", "Value": 100},
            {"Name": "MpesaReceiptNumber", "Value": "HOSP-FAILED-REPLAY"},
            {"Name": "PhoneNumber", "Value": 254712345678},
        ]},
    }}}
    assert _stk_callback(db, token, failed) is True
    assert _stk_callback(db, token, success_replay) is True
    db.refresh(intent)
    db.refresh(invoice)
    assert intent.status == "failed"
    assert intent.result_code == "1032"
    assert invoice.status == "issued"
    assert db.query(HealthcareResource).filter_by(
        organization_id=1, resource_type="invoice_payment", parent_id=invoice.id
    ).count() == 0
    db.close()


def test_healthcare_invoice_callback_rejects_unmatched_checkout_request(monkeypatch):
    import app.api.healthcare_hospital as hospital
    from app.api.mpesa import _stk_callback
    db = _mpesa_test_session()
    invoice = HealthcareResource(
        id=260, organization_id=1, branch_id="branch-1", patient_id=50,
        resource_type="invoice", amount=Decimal("500.00"), currency="KES",
        encrypted_payload="encrypted", created_by=10, updated_by=10,
    )
    token = "hospital-wrong-checkout"
    intent = MpesaPaymentIntent(
        id=261, organization_id=1, branch_id="branch-1", payment_id=None,
        healthcare_invoice_id=260, phone_number="254712345678",
        amount=Decimal("100.00"), checkout_request_id="ws_HOSP_EXPECTED",
        callback_token_hash=hashlib.sha256(token.encode()).hexdigest(), status="pending",
    )
    db.add_all([invoice, intent])
    db.commit()
    monkeypatch.setattr(hospital, "_payload", lambda row: {
        "paid_amount": "0.00", "balance": "500.00"
    })
    wrong_checkout = {"Body": {"stkCallback": {
        "CheckoutRequestID": "ws_HOSP_ATTACKER", "ResultCode": 0, "ResultDesc": "Success",
        "CallbackMetadata": {"Item": [
            {"Name": "Amount", "Value": 100},
            {"Name": "MpesaReceiptNumber", "Value": "HOSP-WRONG-CHECKOUT"},
            {"Name": "PhoneNumber", "Value": 254712345678},
        ]},
    }}}
    assert _stk_callback(db, token, wrong_checkout) is False
    db.refresh(intent)
    assert intent.status == "pending"
    assert intent.checkout_request_id == "ws_HOSP_EXPECTED"
    assert db.query(HealthcareResource).filter_by(
        organization_id=1, resource_type="invoice_payment", parent_id=invoice.id
    ).count() == 0
    db.close()



def _seed_sacco_savings_mpesa_callback(db, *, amount=Decimal("300.00"), branch_id="branch-1"):
    member = SaccoMember(
        id=700, organization_id=1, branch_id=branch_id, member_number="MEM-700",
        full_name="Test Savings Member", phone="254712345678",
        identity_fingerprint="c" * 64, identity_ciphertext="encrypted-test-kyc",
        status="active", created_by=11, idempotency_key="member-700",
        request_fingerprint="d" * 64,
    )
    transaction = SaccoFinancialTransaction(
        id=701, organization_id=1, member_id=700, branch_id=branch_id,
        account_type="savings", transaction_type="deposit", amount=amount,
        currency="KES", reference="Awaiting provider confirmation",
        status="pending_approval", idempotency_key="mpesa-savings-701",
        request_fingerprint="e" * 64, created_by=11,
    )
    token = "sacco-savings-stk-token"
    intent = MpesaPaymentIntent(
        id=702, organization_id=1, branch_id=branch_id,
        payment_id=None, healthcare_invoice_id=None,
        sacco_loan_application_id=None, sacco_financial_transaction_id=701,
        requested_by=11, phone_number="254712345678", amount=amount,
        checkout_request_id="ws_SACCO_SAVINGS_701",
        callback_token_hash=hashlib.sha256(token.encode()).hexdigest(),
        status="pending",
    )
    db.add_all([member, transaction, intent])
    db.commit()
    return token, intent, transaction


def test_sacco_savings_stk_callback_posts_member_ledger_once():
    from app.api.mpesa import _stk_callback
    db = _mpesa_test_session()
    token, intent, transaction = _seed_sacco_savings_mpesa_callback(db)
    body = {"Body": {"stkCallback": {
        "CheckoutRequestID": "ws_SACCO_SAVINGS_701", "ResultCode": 0,
        "ResultDesc": "Success", "CallbackMetadata": {"Item": [
            {"Name": "Amount", "Value": 300},
            {"Name": "MpesaReceiptNumber", "Value": "SACCO-SAVE-701"},
            {"Name": "PhoneNumber", "Value": 254712345678},
        ]},
    }}}
    assert _stk_callback(db, token, body) is True
    db.refresh(intent)
    db.refresh(transaction)
    ledger = db.query(SaccoLedgerEntry).filter_by(transaction_id=transaction.id).all()
    assert intent.status == "success"
    assert intent.mpesa_receipt_number == "SACCO-SAVE-701"
    assert transaction.status == "posted"
    assert transaction.reference == "SACCO-SAVE-701"
    assert len(ledger) == 1
    assert ledger[0].signed_amount == Decimal("300.00")
    assert ledger[0].account_type == "savings"
    assert _stk_callback(db, token, body) is True
    assert db.query(SaccoLedgerEntry).filter_by(transaction_id=transaction.id).count() == 1
    db.close()


def test_sacco_savings_stk_callback_quarantines_amount_mismatch():
    from app.api.mpesa import _stk_callback
    db = _mpesa_test_session()
    token, intent, transaction = _seed_sacco_savings_mpesa_callback(db)
    body = {"Body": {"stkCallback": {
        "CheckoutRequestID": "ws_SACCO_SAVINGS_701", "ResultCode": 0,
        "ResultDesc": "Success", "CallbackMetadata": {"Item": [
            {"Name": "Amount", "Value": 250},
            {"Name": "MpesaReceiptNumber", "Value": "SACCO-SAVE-BAD"},
            {"Name": "PhoneNumber", "Value": 254712345678},
        ]},
    }}}
    assert _stk_callback(db, token, body) is True
    db.refresh(intent)
    db.refresh(transaction)
    assert intent.status == "exception"
    assert "Callback amount does not match" in intent.result_description
    assert transaction.status == "pending_approval"
    assert db.query(SaccoLedgerEntry).filter_by(transaction_id=transaction.id).count() == 0
    db.close()


def _seed_sacco_mpesa_callback(db, *, intent_status="pending", branch_id="branch-1"):
    today = datetime.now(ZoneInfo("Africa/Nairobi")).date()
    product = SaccoLoanProduct(
        id=300, organization_id=1, branch_id=branch_id, code="TEST-LOAN",
        name="Test loan", currency="KES", minimum_principal=Decimal("100.00"),
        maximum_principal=Decimal("5000.00"), annual_interest_rate_bps=1200,
        minimum_term_months=1, maximum_term_months=12, created_by=10,
    )
    application = SaccoLoanApplication(
        id=301, organization_id=1, product_id=300, member_id=400,
        branch_id=branch_id, principal=Decimal("1000.00"), term_months=1,
        purpose="Working capital", monthly_net_income=Decimal("5000.00"),
        monthly_existing_debt=Decimal("0.00"), first_repayment_date=today,
        assessment_status="eligible", status="active", created_by=10,
        idempotency_key="sacco-app-301", request_fingerprint="a" * 64,
    )
    disbursement = SaccoLoanDisbursement(
        id=302, organization_id=1, application_id=301,
        amount=Decimal("1000.00"), currency="KES", channel="bank_transfer",
        external_reference="DISB-302", value_date=today,
        status="verified", request_note="Verified disbursement",
        requested_by=10, reviewed_by=12, idempotency_key="disb-302",
        request_fingerprint="b" * 64,
    )
    installment = SaccoLoanInstallment(
        id=303, organization_id=1, application_id=301, installment_number=1,
        due_date=today, principal_due=Decimal("1000.00"),
        interest_due=Decimal("0.00"), total_due=Decimal("1000.00"),
        currency="KES", status="due", principal_paid=Decimal("0.00"),
        interest_paid=Decimal("0.00"),
    )
    token = "sacco-stk-callback-token"
    intent = MpesaPaymentIntent(
        id=304, organization_id=1, branch_id=branch_id,
        payment_id=None, healthcare_invoice_id=None,
        sacco_loan_application_id=301, requested_by=11,
        phone_number="254712345678", amount=Decimal("300.00"),
        checkout_request_id="ws_SACCO_301",
        callback_token_hash=hashlib.sha256(token.encode()).hexdigest(),
        status=intent_status,
    )
    db.add_all([product, application, disbursement, installment, intent])
    db.commit()
    return token, intent


def test_sacco_stk_callback_creates_pending_provider_confirmed_repayment_once():
    from app.api.mpesa import _stk_callback
    db = _mpesa_test_session()
    token, intent = _seed_sacco_mpesa_callback(db)
    body = {"Body": {"stkCallback": {
        "CheckoutRequestID": "ws_SACCO_301", "ResultCode": 0, "ResultDesc": "Success",
        "CallbackMetadata": {"Item": [
            {"Name": "Amount", "Value": 300},
            {"Name": "MpesaReceiptNumber", "Value": "SACCO300ABC"},
            {"Name": "PhoneNumber", "Value": 254712345678},
        ]},
    }}}
    assert _stk_callback(db, token, body) is True
    db.refresh(intent)
    repayments = db.query(SaccoLoanRepayment).filter_by(
        organization_id=1, application_id=301,
    ).all()
    assert intent.status == "success"
    assert intent.mpesa_receipt_number == "SACCO300ABC"
    assert len(repayments) == 1
    repayment = repayments[0]
    assert repayment.amount == Decimal("300.00")
    assert repayment.currency == "KES"
    assert repayment.channel == "mpesa"
    assert repayment.external_reference == "SACCO300ABC"
    assert repayment.status == "pending_verification"
    assert repayment.requested_by == 11
    assert repayment.idempotency_key == f"mpesa-intent-{intent.id}"
    assert db.query(SaccoLoanRepaymentAllocation).filter_by(repayment_id=repayment.id).count() == 0
    assert db.query(SaccoLoanRepaymentJournalLine).filter_by(repayment_id=repayment.id).count() == 0
    assert _stk_callback(db, token, body) is True
    assert db.query(SaccoLoanRepayment).filter_by(
        organization_id=1, application_id=301,
    ).count() == 1
    db.close()


def test_sacco_stk_callback_quarantines_amount_above_due_installments():
    from app.api.mpesa import _stk_callback
    db = _mpesa_test_session()
    token, intent = _seed_sacco_mpesa_callback(db)
    intent.amount = Decimal("1200.00")
    db.commit()
    body = {"Body": {"stkCallback": {
        "CheckoutRequestID": "ws_SACCO_301", "ResultCode": 0, "ResultDesc": "Success",
        "CallbackMetadata": {"Item": [
            {"Name": "Amount", "Value": 1200},
            {"Name": "MpesaReceiptNumber", "Value": "SACCO1200ABC"},
            {"Name": "PhoneNumber", "Value": 254712345678},
        ]},
    }}}
    assert _stk_callback(db, token, body) is True
    db.refresh(intent)
    assert intent.status == "exception"
    assert "exceeds the SACCO loan installments" in intent.result_description
    assert db.query(SaccoLoanRepayment).filter_by(
        organization_id=1, application_id=301,
    ).count() == 0
    db.close()


def test_sacco_stk_callback_rejects_cross_branch_loan_link():
    from app.api.mpesa import _stk_callback
    db = _mpesa_test_session()
    token, intent = _seed_sacco_mpesa_callback(db, branch_id="branch-2")
    intent.branch_id = "branch-1"
    db.commit()
    body = {"Body": {"stkCallback": {
        "CheckoutRequestID": "ws_SACCO_301", "ResultCode": 0, "ResultDesc": "Success",
        "CallbackMetadata": {"Item": [
            {"Name": "Amount", "Value": 300},
            {"Name": "MpesaReceiptNumber", "Value": "SACCOBRANCH"},
            {"Name": "PhoneNumber", "Value": 254712345678},
        ]},
    }}}
    assert _stk_callback(db, token, body) is True
    db.refresh(intent)
    assert intent.status == "exception"
    assert "outside the intent branch" in intent.result_description
    assert db.query(SaccoLoanRepayment).count() == 0
    db.close()


@pytest.mark.parametrize(
    ("metadata", "expected_message"),
    [
        (
            [
                {"Name": "Amount", "Value": 299},
                {"Name": "MpesaReceiptNumber", "Value": "SACCOAMT001"},
                {"Name": "PhoneNumber", "Value": 254712345678},
            ],
            "Callback amount does not match requested tender",
        ),
        (
            [
                {"Name": "Amount", "Value": 300.005},
                {"Name": "MpesaReceiptNumber", "Value": "SACCOFRACT1"},
                {"Name": "PhoneNumber", "Value": 254712345678},
            ],
            "Successful callback contained an invalid or missing amount",
        ),
        (
            [
                {"Name": "Amount", "Value": 300},
                {"Name": "MpesaReceiptNumber", "Value": "SACCOPHONE1"},
                {"Name": "PhoneNumber", "Value": 254711111111},
            ],
            "Callback phone number is missing or does not match the requested payer",
        ),
    ],
)
def test_sacco_stk_callback_quarantines_tender_and_payer_mismatches(metadata, expected_message):
    from app.api.mpesa import _stk_callback

    db = _mpesa_test_session()
    token, intent = _seed_sacco_mpesa_callback(db)
    body = {"Body": {"stkCallback": {
        "CheckoutRequestID": "ws_SACCO_301", "ResultCode": 0, "ResultDesc": "Success",
        "CallbackMetadata": {"Item": metadata},
    }}}
    assert _stk_callback(db, token, body) is True
    db.refresh(intent)
    assert intent.status == "exception"
    assert expected_message in intent.result_description
    assert db.query(SaccoLoanRepayment).filter_by(
        organization_id=1, application_id=301,
    ).count() == 0
    db.close()


def test_sacco_stk_callback_quarantines_receipt_already_used_by_another_intent():
    from app.api.mpesa import _stk_callback

    db = _mpesa_test_session()
    token, intent = _seed_sacco_mpesa_callback(db)
    other = MpesaPaymentIntent(
        id=305, organization_id=1, branch_id="branch-1",
        payment_id=999, healthcare_invoice_id=None,
        sacco_loan_application_id=None, requested_by=11,
        phone_number="254712345678", amount=Decimal("300.00"),
        callback_token_hash=hashlib.sha256(b"other-token").hexdigest(),
        status="success", mpesa_receipt_number="SACCO300ABC",
    )
    # The existing receipt may belong to a different payment source. It must
    # never be applied again to this SACCO repayment.
    db.add(other)
    db.commit()
    body = {"Body": {"stkCallback": {
        "CheckoutRequestID": "ws_SACCO_301", "ResultCode": 0, "ResultDesc": "Success",
        "CallbackMetadata": {"Item": [
            {"Name": "Amount", "Value": 300},
            {"Name": "MpesaReceiptNumber", "Value": "SACCO300ABC"},
            {"Name": "PhoneNumber", "Value": 254712345678},
        ]},
    }}}
    assert _stk_callback(db, token, body) is True
    db.refresh(intent)
    assert intent.status == "exception"
    assert "already been applied to another payment" in intent.result_description
    assert db.query(SaccoLoanRepayment).filter_by(
        organization_id=1, application_id=301,
    ).count() == 0
    db.close()


def test_sacco_stk_failed_callback_is_terminal_against_later_success_replay():
    from app.api.mpesa import _stk_callback

    db = _mpesa_test_session()
    token, intent = _seed_sacco_mpesa_callback(db)
    failed = {"Body": {"stkCallback": {
        "CheckoutRequestID": "ws_SACCO_301",
        "ResultCode": 1032,
        "ResultDesc": "Request cancelled by user",
    }}}
    success_replay = {"Body": {"stkCallback": {
        "CheckoutRequestID": "ws_SACCO_301",
        "ResultCode": 0,
        "ResultDesc": "Success",
        "CallbackMetadata": {"Item": [
            {"Name": "Amount", "Value": 300},
            {"Name": "MpesaReceiptNumber", "Value": "SACCO-FAILED-REPLAY"},
            {"Name": "PhoneNumber", "Value": 254712345678},
        ]},
    }}}

    assert _stk_callback(db, token, failed) is True
    db.refresh(intent)
    assert intent.status == "failed"
    original_description = intent.result_description

    assert _stk_callback(db, token, success_replay) is True
    db.refresh(intent)
    assert intent.status == "failed"
    assert intent.result_description == original_description
    assert db.query(SaccoLoanRepayment).filter_by(
        organization_id=1, application_id=301,
    ).count() == 0
    db.close()


def test_sacco_stk_callback_rejects_wrong_merchant_request_id():
    from app.api.mpesa import _stk_callback

    db = _mpesa_test_session()
    token, intent = _seed_sacco_mpesa_callback(db)
    intent.merchant_request_id = "merchant-sacco-expected"
    db.commit()
    body = {"Body": {"stkCallback": {
        "CheckoutRequestID": "ws_SACCO_301",
        "MerchantRequestID": "merchant-sacco-other",
        "ResultCode": 0,
        "ResultDesc": "Success",
        "CallbackMetadata": {"Item": [
            {"Name": "Amount", "Value": 300},
            {"Name": "MpesaReceiptNumber", "Value": "SACCO-WRONG-MERCHANT"},
            {"Name": "PhoneNumber", "Value": 254712345678},
        ]},
    }}}

    assert _stk_callback(db, token, body) is False
    db.refresh(intent)
    assert intent.status == "pending"
    assert db.query(SaccoLoanRepayment).filter_by(
        organization_id=1, application_id=301,
    ).count() == 0
    db.close()


def test_mpesa_receipts_are_unique_across_collection_and_refund_flows():
    from app.api.mpesa import _mpesa_receipt_already_used

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    try:
        with Session() as db:
            collection = MpesaPaymentIntent(
                organization_id=1, branch_id="branch-1", healthcare_invoice_id=10,
                phone_number="254712345678", amount=Decimal("100.00"),
                callback_token_hash="collection-token-hash", status="success",
                mpesa_receipt_number="QRS1234567",
            )
            refund = MpesaRefundIntent(
                organization_id=1, branch_id="branch-1", refund_id=20,
                phone_number="254712345678", amount=Decimal("100.00"),
                callback_token_hash="refund-token-hash", status="success",
            )
            db.add_all([collection, refund])
            db.commit()

            assert _mpesa_receipt_already_used(db, "QRS1234567")
            assert not _mpesa_receipt_already_used(
                db, "QRS1234567", exclude_payment_intent_id=collection.id,
            )
            refund.mpesa_receipt_number = "TUV7654321"
            db.commit()
            assert _mpesa_receipt_already_used(db, "TUV7654321")
            assert not _mpesa_receipt_already_used(
                db, "TUV7654321", exclude_refund_intent_id=refund.id,
            )
    finally:
        engine.dispose()


def test_sacco_savings_failed_provider_callback_rejects_without_fake_approval():
    from app.api.mpesa import _stk_callback
    db = _mpesa_test_session()
    token, intent, transaction = _seed_sacco_savings_mpesa_callback(db)
    body = {"Body": {"stkCallback": {
        "CheckoutRequestID": "ws_SACCO_SAVINGS_701",
        "ResultCode": 1032,
        "ResultDesc": "Request cancelled by user",
    }}}
    assert _stk_callback(db, token, body) is True
    db.refresh(intent)
    db.refresh(transaction)
    assert intent.status == "failed"
    assert transaction.status == "rejected"
    assert transaction.decided_by is None
    assert transaction.decided_at is None
    assert db.query(SaccoLedgerEntry).filter_by(transaction_id=transaction.id).count() == 0
    db.close()


def test_pos_stk_definitive_provider_failure_does_not_touch_sacco_transaction(monkeypatch):
    from app.api import mpesa
    db = _mpesa_test_session()
    db.add(Organization(id=1, name="Test Org", slug="test-org", currency="KES"))
    sale = POSSale(
        id=770, organization_id=1, branch_id="branch-1", shift_id=2,
        cashier_user_id=10, client_transaction_id="txn-00000770",
        request_hash="f" * 64, total_amount=Decimal("100.00"),
        currency="KES", status="posted",
    )
    payment = POSPayment(
        id=880, organization_id=1, sale_id=770, method="mpesa",
        amount=Decimal("100.00"), status="unsettled",
    )
    db.add_all([sale, payment])
    db.commit()
    from app.services.organization_provider_runtime import OrganizationProviderRuntime
    monkeypatch.setattr(mpesa, "require_permission", lambda *args: None)
    monkeypatch.setattr(
        mpesa,
        "_enabled",
        lambda db, organization_id: OrganizationProviderRuntime(
            organization_id=organization_id,
            provider_key="mpesa_daraja",
            status="ready",
            config={
                "base_url": "https://sandbox.safaricom.co.ke",
                "callback_url": "https://callbacks.example/api/v1/integrations/mpesa/callbacks",
                "transaction_type": "CustomerPayBillOnline",
            },
            credentials={
                "consumer_key": "k",
                "consumer_secret": "s",
                "shortcode": "174379",
                "passkey": "p",
            },
            missing_credentials=(),
        ),
    )
    monkeypatch.setattr(mpesa, "can_access_branch", lambda *args: True)
    def reject(*args, **kwargs):
        raise HTTPException(502, "Daraja rejected the request")
    monkeypatch.setattr(mpesa, "_post", reject)
    with pytest.raises(HTTPException) as exc:
        mpesa.initiate_stk_push(
            770, 880, mpesa.STKPushIn(phone_number="254712345678"),
            membership=SimpleNamespace(organization_id=1),
            user=SimpleNamespace(id=10), db=db,
        )
    assert exc.value.status_code == 502
    db.refresh(payment)
    intent = db.query(MpesaPaymentIntent).filter_by(payment_id=payment.id).one()
    assert intent.status == "failed"
    assert payment.status == "unsettled"
    assert db.query(SaccoFinancialTransaction).count() == 0
    db.close()
