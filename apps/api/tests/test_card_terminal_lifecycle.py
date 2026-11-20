import hashlib
import hmac
import json
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.services import card_terminals
from app.api.card_terminal_routes import _apply_provider_result, _provider_result_matches, _refund_result_matches
from app.main import app


def _transaction():
    return {
        "provider_transaction_id": "acq-txn-001",
        "merchant_reference": "ONECORE-ORG-7-POS-11-terminal-key-001",
        "terminal_id": "TERM-001",
        "amount": "125.00",
        "currency": "KES",
        "status": "pending",
    }


def _provider_result(**overrides):
    result = {
        "transaction_id": "acq-txn-001",
        "merchant_reference": "ONECORE-ORG-7-POS-11-terminal-key-001",
        "terminal_id": "TERM-001",
        "amount": "125.00",
        "currency": "KES",
        "status": "pending",
        "message": "Awaiting cardholder",
    }
    result.update(overrides)
    return result


def test_terminal_provider_result_must_match_transaction_amount_currency_and_identity():
    txn = _transaction()
    assert _provider_result_matches(_provider_result(), txn)["status"] == "pending"
    for mismatch in (
        {"transaction_id": "different"},
        {"merchant_reference": "OTHER-REF"},
        {"terminal_id": "OTHER-TERM"},
        {"amount": "124.99"},
        {"currency": "USD"},
    ):
        with pytest.raises(HTTPException) as denied:
            _provider_result_matches(_provider_result(**mismatch), txn)
        assert denied.value.status_code == 409


def test_pending_terminal_response_does_not_settle_payment_or_post_ledger(monkeypatch):
    payment = SimpleNamespace(status="unsettled", provider_reference="")
    sale = SimpleNamespace(id=11, cashier_user_id=4, branch_id="branch-1")
    txn = _transaction()
    posted = []
    monkeypatch.setattr(
        "app.api.accounting_pos.post_pos_source",
        lambda *args, **kwargs: posted.append((args, kwargs)),
    )

    result = _apply_provider_result(
        SimpleNamespace(), payment, sale, txn, _provider_result(), user_id=9,
    )

    assert result["status"] == "pending"
    assert payment.status == "unsettled"
    assert posted == []


def test_approved_terminal_response_records_tender_and_posts_original_sale(monkeypatch):
    payment = SimpleNamespace(status="unsettled", provider_reference="", organization_id=7)
    sale = SimpleNamespace(id=11, cashier_user_id=4, branch_id="branch-1")
    txn = _transaction()
    posted = []
    link = SimpleNamespace(status="posted", journal_id=99)
    monkeypatch.setattr(
        "app.api.accounting_pos.post_pos_source",
        lambda *args, **kwargs: (posted.append((args, kwargs)) or link),
    )

    result = _apply_provider_result(
        SimpleNamespace(), payment, sale, txn, _provider_result(status="approved"), user_id=9,
    )

    assert result["status"] == "approved"
    assert result["accounting_status"] == "posted"
    assert result["accounting_journal_id"] == 99
    assert payment.status == "recorded"
    assert payment.provider_reference == "acq-txn-001"
    assert len(posted) == 1


def test_card_terminal_webhook_signature_is_bound_to_raw_body(monkeypatch):
    monkeypatch.setenv("ONECORE_CARD_TERMINAL_PROVIDERS", json.dumps({
        "acquirer-test": {
            "base_url": "https://gateway.example",
            "allowed_hosts": ["gateway.example"],
            "api_key": "test-key",
            "api_secret": "test-secret",
            "merchant_id": "merchant-1",
        },
    }))
    body = b'{"transaction_id":"acq-txn-001"}'
    signature = hmac.new(b"test-secret", body, hashlib.sha256).hexdigest()
    assert card_terminals.verify_webhook("acquirer-test", body, signature)
    assert not card_terminals.verify_webhook("acquirer-test", body + b" ", signature)


def test_card_terminal_routes_are_registered():
    paths = set(app.openapi()["paths"])
    assert "/api/v1/pos/card-terminals" in paths
    assert "/api/v1/pos/payments/{payment_id}/terminal/authorize" in paths
    assert "/api/v1/pos/payments/{payment_id}/terminal/status" in paths
    assert "/api/v1/pos/payments/{payment_id}/terminal/cancel" in paths
    assert "/api/v1/pos/card-terminals/webhook/{provider}" in paths


@pytest.mark.parametrize("provider_status", ["declined", "cancelled", "failed", "pending", "unknown"])
def test_non_approved_terminal_outcomes_never_settle_or_post_ledger(monkeypatch, provider_status):
    payment = SimpleNamespace(status="unsettled", provider_reference="", organization_id=7)
    sale = SimpleNamespace(id=11, cashier_user_id=4, branch_id="branch-1")
    posted = []
    monkeypatch.setattr(
        "app.api.accounting_pos.post_pos_source",
        lambda *args, **kwargs: posted.append((args, kwargs)),
    )
    result = _apply_provider_result(
        SimpleNamespace(), payment, sale, _transaction(),
        _provider_result(status=provider_status), user_id=9,
    )
    assert result["status"] == provider_status
    assert payment.status == "unsettled"
    assert payment.provider_reference == ""
    assert posted == []


def test_card_terminal_refund_result_must_match_reference_terminal_amount_and_currency():
    txn = {
        "merchant_reference": "ONECORE-ORG-7-REFUND-19-refund-key-001",
        "terminal_id": "TERM-001",
        "amount": "125.00",
        "currency": "KES",
        "status": "pending",
    }
    result = {
        "transaction_id": "acq-refund-001",
        "merchant_reference": txn["merchant_reference"],
        "terminal_id": "TERM-001",
        "amount": "125.00",
        "currency": "KES",
        "status": "approved",
        "message": "Refund approved",
    }
    assert _refund_result_matches(result, txn)["status"] == "approved"
    for mismatch in (
        {"merchant_reference": "OTHER-REF"},
        {"terminal_id": "OTHER-TERM"},
        {"amount": "124.99"},
        {"currency": "USD"},
    ):
        with pytest.raises(HTTPException) as denied:
            _refund_result_matches({**result, **mismatch}, txn)
        assert denied.value.status_code == 409


def test_signed_card_terminal_webhook_supports_refund_transaction_references():
    from pathlib import Path

    source = (Path(__file__).parents[1] / "app" / "api" / "card_terminal_routes.py").read_text(encoding="utf-8")
    assert 'ONECORE-ORG-(\\d+)-REFUND-(\\d+)' in source
    assert 'record_type="card_terminal_refund_transaction"' in source
    assert "_apply_provider_refund_result(" in source
