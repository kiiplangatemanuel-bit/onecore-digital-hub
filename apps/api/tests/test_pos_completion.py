import pytest

from app.main import app
from app.core.pos_completion_models import POSDevice, POSOfflineConflict, POSCustomer, POSLoyaltyEntry, POSPeripheralCommand, POSCustomerSale

def test_pos_completion_models_registered():
    assert POSDevice.__tablename__ == "pos_devices"
    from app.core.models import POSShift
    assert "device_id" in POSShift.__table__.columns
    assert POSOfflineConflict.__tablename__ == "pos_offline_conflicts"
    assert POSCustomer.__tablename__ == "pos_customers"
    assert POSLoyaltyEntry.__tablename__ == "pos_loyalty_entries"
    assert POSPeripheralCommand.__tablename__ == "pos_peripheral_commands"
    assert POSCustomerSale.__tablename__ == "pos_customer_sales"

def test_pos_completion_routes_registered():
    paths=set(app.openapi()["paths"])
    expected={
        "/api/v1/pos/devices/register",
        "/api/v1/pos/devices/{device_id}/approve",
        "/api/v1/pos/devices/{device_id}/bind-shift",
        "/api/v1/pos/devices/{device_id}/revoke",
        "/api/v1/pos/devices/{device_id}/conflicts",
        "/api/v1/pos/conflicts",
        "/api/v1/pos/conflicts/{conflict_id}/resolve",
        "/api/v1/pos/sync/monitor",
        "/api/v1/pos/customers",
        "/api/v1/pos/customers/{customer_id}/history",
        "/api/v1/pos/customers/{customer_id}/rewards/redeem",
        "/api/v1/pos/peripherals/commands",
        "/api/v1/pos/devices/{device_id}/peripherals/commands",
        "/api/v1/pos/devices/{device_id}/peripherals/commands/{command_id}/ack",
        "/api/v1/pos/payments",
        "/api/v1/pos/refunds",
        "/api/v1/pos/refunds/{refund_id}/verify-settlement",
        "/api/v1/pos/refunds/{refund_id}/terminal/execute",
        "/api/v1/pos/refunds/{refund_id}/terminal/status",
        "/api/v1/pos/refunds/{refund_id}/verify-cash-disbursement",
        "/api/v1/pos/card-terminals",
        "/api/v1/pos/card-terminals/{terminal_id}",
        "/api/v1/pos/payments/{payment_id}/terminal/authorize",
        "/api/v1/pos/payments/{payment_id}/terminal/status",
        "/api/v1/pos/payments/{payment_id}/terminal/cancel",
        "/api/v1/pos/card-terminals/webhook/{provider}",
        "/api/v1/pos/payments/{payment_id}/verify-settlement",
        "/api/v1/pos/refunds/{refund_id}/confirm-execution",
        "/api/v1/pos/operations/report",
    }
    assert expected <= paths
    assert "get" in app.openapi()["paths"]["/api/v1/pos/peripherals/commands"]
    assert "post" in app.openapi()["paths"]["/api/v1/pos/peripherals/commands"]


def test_pos_device_credentials_are_not_stored_as_plaintext():
    import inspect
    from app.api.pos_completion import _hash
    token="test-device-secret-token"
    assert _hash(token) != token
    assert len(_hash(token)) == 64

def test_pos_device_headers_are_allowed_by_cors():
    from app.main import app
    cors = next(m for m in app.user_middleware if m.cls.__name__ == "CORSMiddleware")
    allowed = {header.lower() for header in cors.kwargs["allow_headers"]}
    assert "x-organization-id" in allowed
    assert "x-pos-device-token" in allowed


def test_pos_service_worker_uses_safe_background_sync():
    from pathlib import Path
    worker = (Path(__file__).parents[1] / "app" / "web" / "pos-sw.js").read_text(encoding="utf-8")
    assert 'event.tag === "onecore-pos-sync"' in worker
    assert '"/api/v1/pos/sync"' in worker
    assert 'response.status === 409' in worker
    assert "Preserve FIFO order until a supervisor resolves this transaction" in worker
    assert 'payment.method === "mpesa"' in worker


def test_pos_workspace_supports_mobile_reflow_and_touch_accessibility():
    from pathlib import Path

    page = (Path(__file__).parents[1] / "app" / "web" / "pos.html").read_text(encoding="utf-8")
    assert '<meta name="viewport" content="width=device-width,initial-scale=1">' in page
    assert "display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap" in page
    assert "min-height:44px" in page
    assert "#receiptOutput{max-width:100%;overflow-x:auto" in page
    assert "#receiptOutput table{width:100%;min-width:720px;border-collapse:collapse}" in page
    assert "@media(max-width:480px)" in page
    assert "button:focus-visible,input:focus-visible,select:focus-visible" in page

def test_pos_database_guards_prevent_duplicate_open_device_and_customer_phone():
    from app.core.models import POSShift
    from app.core.pos_completion_models import POSCustomer
    shift_indexes = {index.name for index in POSShift.__table__.indexes}
    customer_indexes = {index.name for index in POSCustomer.__table__.indexes}
    assert "uq_pos_shift_open_device" in shift_indexes
    assert "uq_pos_customer_phone" in customer_indexes

def test_pos_workspace_renders_all_operational_dashboards():
    from pathlib import Path
    page = (Path(__file__).parents[1] / "app" / "web" / "pos.html").read_text(encoding="utf-8")
    for element_id in (
        "refreshSyncMonitor", "syncMonitorSummary", "syncMonitorList",
        "refreshConflicts", "conflictSummary", "conflictList",
        "refreshOperationsReport", "operationsSummary", "branchReport", "terminalReport",
    ):
        assert f'id="{element_id}"' in page



def test_pos_loyalty_policy_model_and_routes():
    from app.core.pos_completion_models import POSLoyaltyRewardPolicy

    assert POSLoyaltyRewardPolicy.__tablename__ == "pos_loyalty_reward_policies"
    paths = set(app.openapi()["paths"])
    assert "/api/v1/pos/loyalty/reward-policy" in paths
    assert "get" in app.openapi()["paths"]["/api/v1/pos/loyalty/reward-policy"]
    assert "put" in app.openapi()["paths"]["/api/v1/pos/loyalty/reward-policy"]


def test_pos_loyalty_policy_schema_bounds():
    from app.api.pos_completion import LoyaltyRewardPolicyIn
    from pydantic import ValidationError

    valid = LoyaltyRewardPolicyIn(
        earn_points_per_100_units=1, points_per_currency_unit=100,
        max_redemption_percent="50.00", is_active=True,
    )
    assert valid.points_per_currency_unit == 100
    with pytest.raises(ValidationError):
        LoyaltyRewardPolicyIn(
            earn_points_per_100_units=-1, points_per_currency_unit=100,
            max_redemption_percent="50.00",
        )
    with pytest.raises(ValidationError):
        LoyaltyRewardPolicyIn(
            earn_points_per_100_units=1, points_per_currency_unit=0,
            max_redemption_percent="50.00",
        )
    with pytest.raises(ValidationError):
        LoyaltyRewardPolicyIn(
            earn_points_per_100_units=1, points_per_currency_unit=100,
            max_redemption_percent="100.01",
        )

def test_pos_hardware_agent_poll_and_ack_do_not_require_human_jwt():
    import inspect
    from app.api.pos_completion import poll_peripheral, acknowledge_peripheral
    assert "membership" not in inspect.signature(poll_peripheral).parameters
    assert "membership" not in inspect.signature(acknowledge_peripheral).parameters
    assert "x_pos_device_token" in inspect.signature(poll_peripheral).parameters
    assert "x_pos_device_token" in inspect.signature(acknowledge_peripheral).parameters


def test_card_terminal_provider_normalisation_and_signature():
    import hashlib
    import hmac
    from app.services.card_terminals import _normalise, verify_webhook

    result = _normalise({
        "transaction_id": "txn-123", "status": "approved", "amount": "125.50",
        "currency": "KES", "merchant_reference": "OC-123", "terminal_id": "TERM-1",
    })
    assert result["amount"] == "125.50"
    assert result["status"] == "approved"
    raw = b'{"transaction_id":"txn-123"}'
    signature = hmac.new(b"test-secret", raw, hashlib.sha256).hexdigest()
    monkeypatch = __import__("pytest").MonkeyPatch()
    monkeypatch.setenv("ONECORE_CARD_TERMINAL_PROVIDERS", '{"test":{"base_url":"https://gateway.example","allowed_hosts":["gateway.example"],"api_key":"key","api_secret":"test-secret","merchant_id":"merchant"}}')
    try:
        assert verify_webhook("test", raw, signature)
        assert not verify_webhook("test", raw, "bad-signature")
    finally:
        monkeypatch.undo()


def test_card_terminal_provider_rejects_host_not_in_allowlist(monkeypatch):
    import pytest
    from app.services.card_terminals import CardTerminalNotConfigured, provider_config
    monkeypatch.setenv("ONECORE_CARD_TERMINAL_PROVIDERS", '{"test":{"base_url":"https://evil.example","allowed_hosts":["gateway.example"],"api_key":"key","api_secret":"secret","merchant_id":"merchant"}}')
    with pytest.raises(CardTerminalNotConfigured):
        provider_config("test")

def test_pos_sync_queues_a_receipt_for_a_device_bound_shift():
    from pathlib import Path
    source = (Path(__file__).parents[1] / "app" / "api" / "routes.py").read_text(encoding="utf-8")
    assert "POSPeripheralCommand(" in source
    assert 'command="print_receipt"' in source
    assert 'command="open_drawer"' in source
    assert '"expires_at":' in source


def test_card_terminal_confirmation_and_manual_settlement_reconcile_accounting():
    from pathlib import Path
    api_dir = Path(__file__).parents[1] / "app" / "api"
    card_source = (api_dir / "card_terminal_routes.py").read_text(encoding="utf-8")
    pos_source = (api_dir / "pos_completion.py").read_text(encoding="utf-8")
    assert "post_pos_source(" in card_source
    assert "post_pos_source(" in pos_source
    assert 'status="unsettled" if payment.method in {"credit", "mpesa", "card", "bank"}' in (api_dir / "routes.py").read_text(encoding="utf-8")

def test_card_terminal_authorize_auto_selects_single_terminal_and_generates_idempotency():
    from pathlib import Path
    source = (Path(__file__).parents[1] / "app" / "api" / "card_terminal_routes.py").read_text(encoding="utf-8")
    start = source.index("def authorize_card_terminal")
    section = source[start:start + 5000]
    assert "secrets.token_urlsafe(18)" in section
    assert "len(active_terminals) > 1" in section
    assert "terminal_config_id" in section

def test_pos_card_and_bank_refunds_wait_for_external_settlement():
    from pathlib import Path
    source = (Path(__file__).parents[1] / "app" / "api" / "routes.py").read_text(encoding="utf-8")
    assert 'status="pending"' in source
    assert '"refunds_executed": False' in source
    pos_source = (Path(__file__).parents[1] / "app" / "api" / "pos_completion.py").read_text(encoding="utf-8")
    assert 'if refund.method != "bank":' in pos_source
    assert 'post_pos_source(' in pos_source

def test_refund_settlement_reference_has_partial_unique_database_index():
    from pathlib import Path
    migration = Path(__file__).parents[1] / "migrations" / "versions" / "0096_pos_refund_provider_reference_unique.py"
    source = migration.read_text(encoding="utf-8")
    assert "CREATE UNIQUE INDEX" in source
    assert "organization_id, provider_reference" in source
    assert "provider_reference IS NOT NULL" in source

def test_device_polling_sets_tenant_and_branch_rls_context():
    from pathlib import Path
    source = (Path(__file__).parents[1] / "app" / "api" / "pos_completion.py").read_text(encoding="utf-8")
    assert "set_verified_organization_context(db, tenant_id)" in source
    assert "set_verified_branch_scope(db, row.branch_id)" in source

def test_pos_refund_rls_policy_enforces_parent_return_branch_scope():
    from pathlib import Path
    migration = Path(__file__).parents[1] / "migrations" / "versions" / "0097_pos_refund_branch_scope.py"
    source = migration.read_text(encoding="utf-8")
    assert "CREATE POLICY onecore_pos_refund_branch_scope" in source
    assert "ON public.pos_refunds AS RESTRICTIVE" in source
    assert "r.branch_id::text = ANY" in source
    assert "SELECT rolname FROM pg_roles" in source
    assert 'if "onecore_api" not in roles' in source
    assert "FOR ALL TO {policy_roles}" in source


def test_peripheral_commands_have_delivery_lease_and_attempt_columns():
    columns = POSPeripheralCommand.__table__.columns
    assert "delivered_at" in columns
    assert "delivery_attempts" in columns
    assert "ix_pos_peripheral_commands_delivery_poll" in {
        index.name for index in POSPeripheralCommand.__table__.indexes
    }


def test_peripheral_poll_reclaims_expired_delivery_and_dead_letters_after_five_attempts():
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.core.pos_completion_models import POSPeripheralCommand
    from app.api.pos_completion import _claim_peripheral_commands

    engine = create_engine("sqlite:///:memory:")
    POSPeripheralCommand.__table__.create(engine)
    now = datetime(2026, 11, 18, 9, 0, tzinfo=timezone.utc)
    device = SimpleNamespace(id=7, organization_id=42, branch_id="branch-a")
    with Session(engine) as db:
        queued = POSPeripheralCommand(
            organization_id=42, branch_id="branch-a", device_id=7,
            peripheral_type="printer", command="print_receipt", payload={"receipt_id": 9},
            status="queued", delivery_attempts=0,
        )
        expired = POSPeripheralCommand(
            organization_id=42, branch_id="branch-a", device_id=7,
            peripheral_type="drawer", command="open_cash_drawer", payload={},
            status="delivered", delivered_at=now-timedelta(minutes=2), delivery_attempts=1,
        )
        fresh = POSPeripheralCommand(
            organization_id=42, branch_id="branch-a", device_id=7,
            peripheral_type="printer", command="print_receipt", payload={},
            status="delivered", delivered_at=now-timedelta(seconds=10), delivery_attempts=1,
        )
        exhausted = POSPeripheralCommand(
            organization_id=42, branch_id="branch-a", device_id=7,
            peripheral_type="printer", command="print_receipt", payload={},
            status="delivered", delivered_at=now-timedelta(minutes=2), delivery_attempts=5,
        )
        foreign = POSPeripheralCommand(
            organization_id=99, branch_id="branch-a", device_id=7,
            peripheral_type="printer", command="print_receipt", payload={},
            status="queued", delivery_attempts=0,
        )
        db.add_all([queued, expired, fresh, exhausted, foreign])
        db.flush()
        claimed = _claim_peripheral_commands(db, device, now)
        assert {row.id for row in claimed} == {queued.id, expired.id}
        assert queued.delivery_attempts == 1 and queued.delivered_at == now
        assert expired.delivery_attempts == 2 and expired.delivered_at == now
        assert fresh.status == "delivered" and fresh not in claimed
        assert exhausted.status == "failed"
        assert exhausted.result["error"] == "acknowledgement_timeout"
        assert exhausted.acknowledged_at == now
        assert foreign.status == "queued"
    engine.dispose()



def test_peripheral_acknowledgement_result_is_bounded():
    from pydantic import ValidationError
    from app.api.pos_completion import PeripheralAckIn

    assert PeripheralAckIn(status="completed", delivery_attempt=1, result={"paper_cut": True}).status == "completed"
    with pytest.raises(ValidationError):
        PeripheralAckIn(status="completed", delivery_attempt=1, result={"diagnostic": "x" * 9000})


def test_peripheral_acknowledgement_requires_current_delivery_attempt():
    from pydantic import ValidationError
    from app.api.pos_completion import PeripheralAckIn

    with pytest.raises(ValidationError):
        PeripheralAckIn(status="completed", result={})
    assert PeripheralAckIn(status="completed", delivery_attempt=2, result={}).delivery_attempt == 2

def test_pos_operational_read_endpoints_require_read_permission_before_database_access():
    from types import SimpleNamespace
    from fastapi import HTTPException
    from app.api import pos_completion

    unauthorized = SimpleNamespace(role="guest", branch_scope="*", _active_branch_id=None)
    endpoints = (
        (pos_completion.list_devices, {}),
        (pos_completion.list_conflicts, {}),
        (pos_completion.sync_monitor, {}),
        (pos_completion.search_customers, {}),
        (pos_completion.customer_history, {"customer_id": 1}),
        (pos_completion.operations_report, {}),
    )
    for endpoint, params in endpoints:
        with pytest.raises(HTTPException) as error:
            endpoint(**params, membership=unauthorized, db=object())
        assert error.value.status_code == 403

def test_card_terminal_refund_adapter_uses_provider_configured_signed_contract(monkeypatch):
    from app.services import card_terminals

    captured = {}
    monkeypatch.setattr(card_terminals, "provider_config", lambda provider: {
        "merchant_id": "merchant-1",
        "refund_path": "/gateway/refunds",
        "refund_status_path": "/gateway/refunds/{transaction_id}",
    })

    def fake_request(config, method, path, payload=None, idempotency_key=None):
        captured.update(method=method, path=path, payload=payload, idempotency_key=idempotency_key)
        return {
            "transaction_id": "refund-123", "status": "approved", "amount": "25.00",
            "currency": "KES", "merchant_reference": "ONECORE-REFUND-123",
            "terminal_id": "TERM-1",
        }

    monkeypatch.setattr(card_terminals, "_signed_request", fake_request)
    result = card_terminals.refund_transaction(
        "test", terminal_id="TERM-1", original_transaction_id="sale-123",
        amount="25.00", currency="KES", merchant_reference="ONECORE-REFUND-123",
        idempotency_key="refund-idempotency-001",
    )
    assert result["status"] == "approved"
    assert captured["method"] == "POST"
    assert captured["path"] == "/gateway/refunds"
    assert captured["payload"]["original_transaction_id"] == "sale-123"
    assert captured["idempotency_key"] == "refund-idempotency-001"

def test_bank_payment_and_refund_settlement_require_imported_statement_lines():
    from pydantic import ValidationError
    from app.api.pos_completion import SettlementIn, POSRefundSettlementIn

    with pytest.raises(ValidationError):
        SettlementIn(provider_reference="BANK-REF-001", evidence_note="Checked against statement")
    payment = SettlementIn(
        provider_reference="BANK-REF-001", bank_statement_line_id=10,
        evidence_note="Matched imported bank statement line",
    )
    assert payment.bank_statement_line_id == 10
    with pytest.raises(ValidationError):
        POSRefundSettlementIn(provider_reference="BANK-REF-REFUND", evidence_note="Checked against statement")
    refund = POSRefundSettlementIn(
        provider_reference="BANK-REF-REFUND", bank_statement_line_id=11,
        evidence_note="Matched imported bank statement line",
    )
    assert refund.bank_statement_line_id == 11

def test_terminal_refund_contract_can_target_the_original_card_tender():
    from app.api.card_terminal_routes import TerminalRefundIn

    request = TerminalRefundIn(
        idempotency_key="refund-request-0001",
        original_payment_id=41,
    )
    assert request.original_payment_id == 41


def test_pos_device_and_conflict_monitor_reads_require_read_permission():
    from types import SimpleNamespace
    from fastapi import HTTPException
    from app.api import pos_completion

    unauthorized = SimpleNamespace(role="guest", branch_scope="*", _active_branch_id=None)
    for endpoint, parameters in (
        (pos_completion.list_devices, {}),
        (pos_completion.list_conflicts, {}),
        (pos_completion.sync_monitor, {}),
        (pos_completion.search_customers, {}),
        (pos_completion.customer_history, {"customer_id": 1}),
        (pos_completion.operations_report, {}),
    ):
        with pytest.raises(HTTPException) as error:
            endpoint(**parameters, membership=unauthorized, db=object())
        assert error.value.status_code == 403



def test_pos_checkout_shift_close_refund_and_ledger_lifecycle_routes_are_registered():
    paths = set(app.openapi()["paths"])
    expected = {
        "/api/v1/pos/catalog",
        "/api/v1/pos/shifts/open",
        "/api/v1/pos/shifts/current",
        "/api/v1/pos/shifts/{shift_id}/close",
        "/api/v1/pos/shifts/{shift_id}/review",
        "/api/v1/pos/shifts/{shift_id}/reconciliation",
        "/api/v1/pos/shifts/{shift_id}/cash-movements",
        "/api/v1/pos/sync",
        "/api/v1/pos/sales/{sale_id}",
        "/api/v1/pos/sales/{sale_id}/returns",
        "/api/v1/pos/refunds/{refund_id}/verify-cash-disbursement",
        "/api/v1/pos/refunds/{refund_id}/verify-settlement",
        "/api/v1/accounting/pos-mapping",
        "/api/v1/accounting/pos-integrations",
        "/api/v1/accounting/pos-integrations/post-pending",
        "/api/v1/accounting/pos-integrations/backfill",
    }
    assert expected <= paths


def test_pos_return_ledger_posting_requires_recorded_refund_evidence_and_original_sale_journal():
    from pathlib import Path
    source = Path(__file__).resolve().parents[1] / "app" / "api" / "accounting_pos.py"
    code = source.read_text(encoding="utf-8")
    return_section = code.split('if source_type == "return":', 1)[1].split('return None, None, "Unsupported POS source type"', 1)[0]
    assert 'original_link.status != "posted"' in return_section
    assert 'if refund.status != "recorded":' in return_section
    assert 'source_type not in {"sale", "return"}' in code or 'Unsupported POS source type' in code
    assert 'debit != credit' in code


def test_pos_refund_is_not_marked_recorded_before_cash_or_provider_confirmation():
    from pathlib import Path
    api_dir = Path(__file__).resolve().parents[1] / "app" / "api"
    code = (api_dir / "pos_completion.py").read_text(encoding="utf-8")
    assert 'def verify_pos_cash_refund_disbursement' in code
    terminal_code = (api_dir / "card_terminal_routes.py").read_text(encoding="utf-8")
    assert 'def execute_card_terminal_refund' in terminal_code
    assert '"/refunds/{refund_id}/terminal/execute"' in terminal_code
    assert 'status = "recorded"' in code
    assert 'cash_movement_id' in code


def test_generic_refund_confirmation_cannot_bypass_method_specific_evidence():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / "app" / "api" / "pos_completion.py").read_text(encoding="utf-8")
    section = source.split("def confirm_refund_execution(", 1)[1].split('@router.post("/devices/{device_id}/bind-shift")', 1)[0]
    assert "Generic refund confirmation is disabled" in section
    assert "cash movement" in section
    assert "imported bank statement" in section
    assert "card-terminal provider" in section
    assert "Daraja callback" in section
    assert "refund.status=\"recorded\"" not in section
