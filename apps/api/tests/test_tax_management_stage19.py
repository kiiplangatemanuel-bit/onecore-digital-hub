from decimal import Decimal
from datetime import datetime, timezone
from types import SimpleNamespace
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.tax_models import (
    TaxRegistration, TaxBranchRegistration, TaxCode, TaxInvoiceSnapshot,
    TaxTransmission, TaxTransmissionAttempt, TaxCreditDebitNote, TaxPeriod,
)
from app.services.tax_calculation import calculate_tax_line
from app.services.etims_outbox import normalize_oscu_sales_response
from app.services.etims_oscu import build_oscu_sales_request
from app.api.tax_management import TaxCodeIn, TaxRegistrationIn, TaxSourceInvoiceIn
from app.main import app


def test_stage19_models_are_registered_and_tenant_owned():
    expected = {
        "tax_registrations", "tax_branch_registrations", "tax_codes",
        "tax_invoice_snapshots", "tax_transmissions", "tax_transmission_attempts",
        "tax_credit_debit_notes", "tax_periods", "tax_item_mappings",
    }
    from app.core.database import Base
    assert expected.issubset(Base.metadata.tables)
    for table_name in expected:
        assert "organization_id" in Base.metadata.tables[table_name].c


def test_tax_calculation_exclusive_and_inclusive_rounding():
    exclusive = calculate_tax_line(
        quantity="1", unit_price="1000.00", discount="0",
        rate="16", calculation_mode="exclusive",
    )
    assert exclusive == {
        "gross": "1000.00", "discount": "0.00",
        "taxable_amount": "1000.00", "tax": "160.00", "total": "1160.00",
    }
    inclusive = calculate_tax_line(
        quantity="1", unit_price="1160.00", discount="0",
        rate="16", calculation_mode="inclusive",
    )
    assert inclusive["taxable_amount"] == "1000.00"
    assert inclusive["tax"] == "160.00"
    assert inclusive["total"] == "1160.00"


def test_tax_calculation_rejects_invalid_discount_and_mode():
    with pytest.raises(ValueError):
        calculate_tax_line(quantity="1", unit_price="10", discount="11", rate="16")
    with pytest.raises(ValueError):
        calculate_tax_line(quantity="1", unit_price="10", discount="0", rate="16", calculation_mode="other")


def test_tax_code_requires_coherent_treatment_and_exemption_reason():
    with pytest.raises(ValidationError):
        TaxCodeIn(
            code="EXEMPT", name="Exempt", kra_tax_category="EXEMPT", kra_tax_type="D",
            treatment="exempt", rate="0", effective_from="2026-01-01T00:00:00Z",
        )
    with pytest.raises(ValidationError):
        TaxCodeIn(
            code="STD", name="Standard", kra_tax_category="STANDARD", kra_tax_type="A",
            treatment="standard_rated", rate="0", output_tax_account_id=1, input_tax_account_id=2, effective_from="2026-01-01T00:00:00Z",
        )
    valid = TaxCodeIn(
        code="STD16", name="Standard rated", kra_tax_category="STANDARD", kra_tax_type="A",
        treatment="standard_rated", rate="16", output_tax_account_id=1, input_tax_account_id=2, effective_from="2026-01-01T00:00:00Z",
    )
    assert valid.rate == Decimal("16")


def test_taxpayer_pin_and_source_payload_validation():
    valid = TaxRegistrationIn(
        kra_pin="A123456789Z", legal_name="Example Limited", trade_name="Example",
        effective_from="2026-01-01T00:00:00Z",
    )
    assert valid.kra_pin == "A123456789Z"
    with pytest.raises(ValidationError):
        TaxRegistrationIn(
            kra_pin="not-a-pin", legal_name="Example Limited", trade_name="Example",
            effective_from="2026-01-01T00:00:00Z",
        )
    with pytest.raises(ValidationError):
        TaxSourceInvoiceIn(source_type="arbitrary", source_id=1)


def test_tax_api_routes_are_registered():
    paths = {route.path for route in app.routes}
    assert "/api/v1/tax/registration" in paths
    assert "/api/v1/tax/branches/{registration_id}/initialize" in paths
    assert "/api/v1/tax/codes" in paths
    assert "/api/v1/tax/items/mappings" in paths
    assert "/api/v1/tax/invoices/from-source" in paths
    assert "/api/v1/tax/transmissions/{transmission_id}/dispatch" in paths
    assert "/api/v1/tax/reports/vat" in paths
    assert "/api/v1/tax/reconciliation" in paths
    assert "/api/v1/tax/transmissions/{transmission_id}/attempts" in paths
    assert "/api/v1/tax/credit-debit-notes/{note_id}/approve" in paths


def test_tax_transmission_has_database_unique_constraints():
    constraints = {constraint.name for constraint in TaxTransmission.__table__.constraints}
    assert "uq_tax_transmission_idempotency" in constraints
    assert "uq_tax_transmission_invoice" in constraints
    snapshot_constraints = {constraint.name for constraint in TaxInvoiceSnapshot.__table__.constraints}
    assert "uq_tax_invoice_source_revision" in snapshot_constraints

def test_stage19_migration_enforces_tenant_branch_and_immutability_controls():
    migration = Path(__file__).parents[1] / "migrations" / "versions" / "0151_kra_etims_tax_management.py"
    source = migration.read_text(encoding="utf-8")
    assert "ENABLE ROW LEVEL SECURITY" in source
    assert "FORCE ROW LEVEL SECURITY" in source
    assert "onecore_tenant_scope" in source
    assert "onecore_branch_scope_restrictive" in source
    assert "trg_tax_invoice_snapshot_immutable" in source
    assert "trg_tax_transmission_attempt_immutable" in source

def test_etims_cmc_key_is_encrypted_at_rest(monkeypatch):
    from cryptography.fernet import Fernet
    from app.core.config import settings
    from app.services.etims_crypto import encrypt_cmc_key, decrypt_cmc_key

    monkeypatch.setattr(settings, "etims_encryption_key", Fernet.generate_key().decode("ascii"))
    ciphertext = encrypt_cmc_key("test-cmc-key-value")
    assert ciphertext != "test-cmc-key-value"
    assert decrypt_cmc_key(ciphertext) == "test-cmc-key-value"

def test_oscu_response_normalization_uses_actual_kra_receipt_evidence():
    response = {
        "resultCd": "000", "resultMsg": "accepted", "resultDt": "20261124123000",
        "data": {
            "curRcptNo": "17", "totRcptNo": "17",
            "intrlData": "A" * 26, "rcptSign": "B" * 16,
            "sdcDateTime": "20261124123000",
        },
    }
    normalized = normalize_oscu_sales_response(response, "SCU0000000000001")
    assert normalized["status"] == "accepted"
    assert normalized["current_receipt_number"] == "17"
    assert normalized["receipt_signature"] == "B" * 16
    assert normalized["scu_id"] == "SCU0000000000001"
    failed = normalize_oscu_sales_response(
        {"resultCd": "999", "resultMsg": "Provider response requires reconciliation", "resultDt": "20261124123000"},
        "SCU0000000000001",
    )
    assert failed["status"] == "unknown"
    assert "999" in failed["rejection_reason"]

def test_oscu_sales_payload_uses_tax_types_and_reconciled_item_mappings():
    taxpayer = SimpleNamespace(kra_pin="A123456789Z", legal_name="Example Limited", trade_name="Example")
    branch = SimpleNamespace(kra_branch_code="00", kra_scu_id="SCU0000000000001")
    invoice = SimpleNamespace(
        id=101, tax_direction="output", currency="KES", invoice_reference="INV-101",
        issue_date=datetime(2026, 11, 24, 10, 0, tzinfo=timezone.utc),
        customer_pin="", customer_name="Walk-in customer", payment_type_code="01",
        subtotal=Decimal("200.00"), tax_total=Decimal("32.00"), total=Decimal("232.00"),
        lines=[{
            "kra_tax_type": "A", "tax_rate": "16", "quantity": "2",
            "unit_price": "100", "subtotal": "200.00", "tax_amount": "32.00",
            "total": "232.00", "kra_item_code": "KE1NTXU0000001",
            "item_classification_code": "5022110801", "item_name": "Sample item",
            "product_type": "goods", "packaging_unit_code": "NT",
            "package_quantity": "1", "quantity_unit_code": "U", "country_code": "KE",
        }],
    )
    payload = build_oscu_sales_request(
        taxpayer=taxpayer, branch=branch, invoice=invoice, cmc_key="test-cmc-key",
    )
    assert payload["tin"] == taxpayer.kra_pin
    assert payload["bhfId"] == "00"
    assert payload["salesTyCd"] == "N"
    assert payload["rcptTyCd"] == "S"
    assert payload["salesSttsCd"] == "02"
    assert payload["totTaxblAmt"] == 200.0
    assert payload["taxAmtA"] == 32.0
    assert payload["itemList"][0]["itemCd"] == "KE1NTXU0000001"
    assert payload["itemList"][0]["taxTyCd"] == "A"
    assert payload["cmcKey"] == "test-cmc-key"


def test_oscu_sales_payload_rejects_unreconciled_or_non_kes_invoice():
    taxpayer = SimpleNamespace(kra_pin="A123456789Z", legal_name="Example Limited")
    branch = SimpleNamespace(kra_branch_code="00", kra_scu_id="SCU0000000000001")
    invoice = SimpleNamespace(
        id=1, tax_direction="output", currency="USD", invoice_reference="INV-1",
        issue_date=datetime(2026, 11, 24, tzinfo=timezone.utc), customer_pin="",
        customer_name="", payment_type_code="", subtotal=Decimal("10"),
        tax_total=Decimal("0"), total=Decimal("10"), lines=[],
    )
    with pytest.raises(ValueError):
        build_oscu_sales_request(taxpayer=taxpayer, branch=branch, invoice=invoice, cmc_key="key")
