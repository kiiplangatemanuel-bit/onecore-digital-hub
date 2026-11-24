from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.core.models import AccountingBankMatchAllocation, AccountingBankStatementLine
from app.core.schemas import AccountingBankAllocationIn
from app.main import app


def test_bank_allocation_request_requires_stable_idempotency_key_and_cents():
    payload = AccountingBankAllocationIn(
        statement_line_id=10, journal_line_id=20,
        amount=Decimal("12.34"), idempotency_key="bank-allocation-001",
    )
    assert payload.amount == Decimal("12.34")
    with pytest.raises(ValidationError):
        AccountingBankAllocationIn(
            statement_line_id=10, journal_line_id=20,
            amount=Decimal("12.345"), idempotency_key="bank-allocation-002",
        )
    with pytest.raises(ValidationError):
        AccountingBankAllocationIn(
            statement_line_id=10, journal_line_id=20, amount=Decimal("1.00"),
        )


def test_allocation_model_and_routes_are_registered():
    assert AccountingBankMatchAllocation.__tablename__ == "accounting_bank_match_allocations"
    assert AccountingBankMatchAllocation.__table__.c.branch_id.nullable is True
    unique_names = {constraint.name for constraint in AccountingBankMatchAllocation.__table__.constraints
                    if constraint.__class__.__name__ == "UniqueConstraint"}
    assert "uq_accounting_bank_allocation_idempotency" in unique_names
    assert AccountingBankStatementLine.__tablename__ == "accounting_bank_statement_lines"
    paths = set(app.openapi()["paths"])
    assert "/api/v1/accounting/bank-statements/{statement_id}/allocations" in paths
    assert "/api/v1/accounting/source-reconciliation" in paths


def test_legacy_journal_match_pointer_is_no_longer_unique():
    indexes = {index.name: index for index in AccountingBankStatementLine.__table__.indexes}
    assert indexes["ix_accounting_bank_match_org_journal"].unique is False
