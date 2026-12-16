from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.api.education_finance import (
    FeeStructureLineIn, FeeStructureCreate, FeeStructureDecision,
    StudentBillIn, FeePaymentCreate, FeePaymentVerify, FeePaymentPost, StudentFeeSTKPaymentCreate,
)
from app.api.routes import _require_accounting_invoice_approval_permission
from app.core.authorization import module_for_request_path
from app.core.education_finance_models import (
    EducationFeeStructure, EducationFeeStructureLine, EducationFeePayment,
)
from app.core.models import AccountingInvoice, MpesaPaymentIntent
from app.main import app


def test_education_finance_models_are_tenant_owned_and_link_to_shared_ledger():
    models = [EducationFeeStructure, EducationFeeStructureLine, EducationFeePayment]
    assert len({model.__tablename__ for model in models}) == len(models)
    for model in models:
        assert "organization_id" in model.__table__.c
    assert "education_student_id" in AccountingInvoice.__table__.c
    assert "education_fee_structure_id" in AccountingInvoice.__table__.c
    assert "education_fee_payment_id" in MpesaPaymentIntent.__table__.c
    assert "accounting_invoice_payment_id" in EducationFeePayment.__table__.c
    assert "mpesa_settlement_line_id" in EducationFeePayment.__table__.c
    assert "journal_id" in EducationFeePayment.__table__.c


def test_fee_structure_validation_rejects_duplicate_lines_and_bad_amounts():
    line = FeeStructureLineIn(code="TUITION", description="Tuition fee", amount="10000.00", revenue_account_id=1)
    with pytest.raises(ValidationError):
        FeeStructureCreate(
            programme_id=1, academic_year_id=1, code="BSCIT-2027", name="BSc IT 2027",
            lines=[line, line],
        )
    with pytest.raises(ValidationError):
        FeeStructureLineIn(code="HOSTEL", description="Accommodation", amount="0", revenue_account_id=2)


def test_student_billing_and_payment_payloads_validate_dates_and_methods():
    with pytest.raises(ValidationError):
        StudentFeeSTKPaymentCreate(invoice_id=1, amount="0", idempotency_key="student-payment-1")
    with pytest.raises(ValidationError):
        StudentBillIn(fee_structure_id=1, control_account_id=2,
                      issue_date=date(2027, 2, 2), due_date=date(2027, 2, 1))
    with pytest.raises(ValidationError):
        FeePaymentCreate(invoice_id=1, amount="100.00", method="crypto",
                         reference="PAY-001", idempotency_key="unique-key-1",
                         payment_account_id=2, payment_date=date(2027, 2, 1))
    with pytest.raises(ValidationError):
        FeePaymentVerify(payment_date=date(2027, 2, 1), note="x")
    with pytest.raises(ValidationError):
        FeeStructureDecision(decision="approve", note="x")
    with pytest.raises(ValidationError):
        FeePaymentPost()


def test_education_finance_routes_are_registered():
    assert module_for_request_path("/api/v1/education/finance/fee-structures") == "finance"
    assert module_for_request_path("/api/v1/education/finance/billing/students/7/bill") == "finance"
    assert module_for_request_path("/api/v1/education/finance/students/7/statement") == "school"
    assert module_for_request_path("/api/v1/education/finance/students/me/statement") == "school"
    assert module_for_request_path("/api/v1/education/finance/students/me/payments/5/mpesa-stk-push") == "school"
    paths = app.openapi()["paths"]
    expected = {
        "/api/v1/education/finance/fee-structures",
        "/api/v1/education/finance/fee-structures/{structure_id}/submit",
        "/api/v1/education/finance/fee-structures/{structure_id}/decision",
        "/api/v1/education/finance/billing/students/{student_id}/bill",
        "/api/v1/education/finance/invoices",
        "/api/v1/education/finance/students/me/statement",
        "/api/v1/education/finance/students/me/payments",
        "/api/v1/education/finance/students/me/payments/{payment_id}/mpesa-stk-push",
        "/api/v1/education/finance/students/me/payments/{payment_id}/receipt",
        "/api/v1/education/finance/students/{student_id}/statement",
        "/api/v1/education/finance/students/{student_id}/payments",
        "/api/v1/education/finance/students/{student_id}/payments/{payment_id}/receipt",
        "/api/v1/education/finance/payments",
        "/api/v1/education/finance/payments/{payment_id}/mpesa-stk-push",
        "/api/v1/education/finance/payments/{payment_id}/verify",
        "/api/v1/education/finance/payments/{payment_id}/post",
        "/api/v1/education/finance/payments/{payment_id}/receipt",
        "/api/v1/education/finance/reports/summary",
    }
    assert expected.issubset(paths)


def test_education_finance_migration_is_reversible_and_enforces_rls():
    path = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0168_education_finance_management.py"
    source = path.read_text(encoding="utf-8")
    assert 'revision = "0168_education_finance_management"' in source
    assert 'down_revision = "0167_education_academic_management"' in source
    assert "ENABLE ROW LEVEL SECURITY" in source
    assert "FORCE ROW LEVEL SECURITY" in source
    assert "app.organization_id" in source
    assert "app.branch_scope" in source
    assert "education_fee_payment_id" in source
    assert "def downgrade()" in source


def test_student_invoice_approval_uses_dedicated_finance_approver_role():
    invoice = SimpleNamespace(education_student_id=1)
    approver = SimpleNamespace(role="education_finance_approver")
    _require_accounting_invoice_approval_permission(approver, invoice)
    with pytest.raises(HTTPException):
        _require_accounting_invoice_approval_permission(SimpleNamespace(role="education_finance"), invoice)
    with pytest.raises(HTTPException):
        _require_accounting_invoice_approval_permission(SimpleNamespace(role="education_finance_approver"), SimpleNamespace(education_student_id=None))
