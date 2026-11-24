"""Shared tenant-safe journal reconciliation primitives.

These checks validate a source-to-ledger journal after a domain workflow has
resolved its immutable source-to-journal link. They deliberately do not create
or mutate accounting entries.
"""
from decimal import Decimal

from app.core.models import AccountingAccount, AccountingJournal, AccountingJournalLine


def reconcile_posted_journal(
    db,
    *,
    organization_id: int,
    journal_id: int,
    branch_id=None,
    expected_total=None,
    expected_accounts=None,
):
    """Return a structured result for a tenant-owned, balanced posted journal."""
    journal = db.query(AccountingJournal).filter_by(
        id=journal_id, organization_id=organization_id,
    ).first()
    if not journal:
        return {"matched": False, "journal_id": journal_id, "debit": Decimal("0.00"),
                "credit": Decimal("0.00"), "status": "journal_missing"}
    if journal.status != "posted":
        return {"matched": False, "journal_id": journal.id, "debit": Decimal("0.00"),
                "credit": Decimal("0.00"), "status": "journal_not_posted"}
    if branch_id is not None and journal.branch_id != branch_id:
        return {"matched": False, "journal_id": journal.id, "debit": Decimal("0.00"),
                "credit": Decimal("0.00"), "status": "branch_mismatch"}

    lines = db.query(AccountingJournalLine).filter_by(
        organization_id=organization_id, journal_id=journal.id,
    ).all()
    if any(line.branch_id is not None and line.branch_id != journal.branch_id for line in lines):
        return {
            "matched": False, "journal_id": journal.id,
            "debit": Decimal("0.00"), "credit": Decimal("0.00"),
            "status": "line_branch_mismatch",
        }
    account_ids = {line.account_id for line in lines}
    valid_accounts = {row.id for row in db.query(AccountingAccount).filter(
        AccountingAccount.organization_id == organization_id,
        AccountingAccount.id.in_(list(account_ids) or [-1]),
    ).all()}
    debit = sum((Decimal(line.debit or 0) for line in lines), Decimal("0.00"))
    credit = sum((Decimal(line.credit or 0) for line in lines), Decimal("0.00"))
    balanced = bool(lines) and valid_accounts == account_ids and debit == credit
    if expected_total is not None:
        total = Decimal(str(expected_total)).quantize(Decimal("0.01"))
        balanced = balanced and debit == credit == total
    if expected_accounts is not None:
        balanced = balanced and account_ids == set(expected_accounts)
    return {
        "matched": bool(balanced), "journal_id": journal.id,
        "debit": debit, "credit": credit,
        "status": "matched" if balanced else "mismatch",
    }


def evaluate_source_journal(
    *,
    source_type: str,
    source_id: int,
    expected_amount: Decimal,
    journal,
    journal_lines,
    control_account_id: int | None = None,
    expected_control_movement: Decimal | None = None,
    cash_account_id: int | None = None,
    expected_cash_movement: Decimal | None = None,
    expected_branch_id: str | None | object = _UNSET_BRANCH,
    expected_journal_total: Decimal | None = None,
) -> dict:
    """Compare an immutable source amount and account movements with its linked posted journal."""
    cent = Decimal("0.01")
    expected = Decimal(expected_amount).quantize(cent)
    expected_total = Decimal(expected_journal_total if expected_journal_total is not None else expected_amount).quantize(cent)
    row = {
        "source_type": source_type, "source_id": source_id,
        "source_amount": str(expected), "journal_id": getattr(journal, "id", None),
        "journal_status": getattr(journal, "status", None),
        "debits": "0.00", "credits": "0.00",
        "journal_amount_expected": str(expected_total),
        "journal_amount_variance": str(-expected_total),
        "control_account_id": control_account_id, "control_movement": None,
        "control_variance": None, "cash_account_id": cash_account_id,
        "cash_movement": None, "cash_variance": None,
        "status": "missing_journal", "exceptions": [],
    }
    if journal is None:
        row["exceptions"].append("linked_journal_missing")
        return row
    if journal.status != "posted":
        row["status"] = "journal_not_posted"
        row["exceptions"].append("linked_journal_not_posted")
        return row
    if expected_branch_id is not _UNSET_BRANCH and journal.branch_id != expected_branch_id:
        row["status"] = "variance"
        row["exceptions"].append("journal_branch_mismatch")
        return row

    debits = sum((Decimal(line.debit or 0) for line in journal_lines), Decimal("0.00")).quantize(cent)
    credits = sum((Decimal(line.credit or 0) for line in journal_lines), Decimal("0.00")).quantize(cent)
    row["debits"], row["credits"] = str(debits), str(credits)
    row["journal_amount_variance"] = str(debits - expected_total)
    if debits != credits:
        row["exceptions"].append("journal_unbalanced")
    if debits != expected_total:
        row["exceptions"].append("source_amount_does_not_match_journal")

    movements = {}
    for line in journal_lines:
        movements[line.account_id] = movements.get(line.account_id, Decimal("0.00")) + Decimal(line.debit or 0) - Decimal(line.credit or 0)
    if control_account_id is not None and expected_control_movement is not None:
        actual = movements.get(control_account_id, Decimal("0.00")).quantize(cent)
        target = Decimal(expected_control_movement).quantize(cent)
        row["control_movement"], row["control_variance"] = str(actual), str(actual - target)
        if actual != target:
            row["exceptions"].append("control_account_movement_mismatch")
    if cash_account_id is not None and expected_cash_movement is not None:
        actual = movements.get(cash_account_id, Decimal("0.00")).quantize(cent)
        target = Decimal(expected_cash_movement).quantize(cent)
        row["cash_movement"], row["cash_variance"] = str(actual), str(actual - target)
        if actual != target:
            row["exceptions"].append("cash_account_movement_mismatch")
    row["status"] = "reconciled" if not row["exceptions"] else "variance"
    return row


def validate_bank_allocation(
    *,
    amount: Decimal,
    statement_amount: Decimal,
    statement_allocated: Decimal,
    journal_movement: Decimal,
    journal_allocated: Decimal,
) -> dict:
    """Validate signed allocation and return remaining capacities for both sides."""
    amount = Decimal(amount).quantize(Decimal("0.01"))
    statement_amount = Decimal(statement_amount).quantize(Decimal("0.01"))
    statement_allocated = Decimal(statement_allocated).quantize(Decimal("0.01"))
    journal_movement = Decimal(journal_movement).quantize(Decimal("0.01"))
    journal_allocated = Decimal(journal_allocated).quantize(Decimal("0.01"))
    if amount == 0 or amount * statement_amount <= 0 or amount * journal_movement <= 0:
        raise ValueError("allocation_sign_mismatch")
    statement_remaining = statement_amount - statement_allocated
    journal_remaining = journal_movement - journal_allocated
    if abs(amount) > abs(statement_remaining):
        raise ValueError("statement_line_overallocated")
    if abs(amount) > abs(journal_remaining):
        raise ValueError("journal_line_overallocated")
    return {
        "statement_line_allocated": statement_allocated + amount,
        "statement_line_remaining": statement_remaining - amount,
        "journal_line_allocated": journal_allocated + amount,
        "journal_line_remaining": journal_remaining - amount,
    }


def test_source_journal_rejects_wrong_branch_even_for_unassigned_source():
    result = evaluate_source_journal(
        source_type="receivable_invoice", source_id=14,
        expected_amount=Decimal("10.00"),
        journal=SimpleNamespace(id=92, status="posted", branch_id="branch-2"),
        journal_lines=[line(1100, "10.00"), line(4000, credit="10.00")],
        expected_branch_id=None,
    )
    assert result["status"] == "variance"
    assert "journal_branch_mismatch" in result["exceptions"]


def test_source_payment_journal_can_cover_multiple_payment_sources():
    result = evaluate_source_journal(
        source_type="invoice_payment", source_id=23,
        expected_amount=Decimal("40.00"), expected_journal_total=Decimal("100.00"),
        journal=journal(), journal_lines=[line(1000, "100.00"), line(1100, credit="100.00")],
        control_account_id=1100, expected_control_movement=Decimal("-100.00"),
        cash_account_id=1000, expected_cash_movement=Decimal("100.00"),
    )
    assert result["source_amount"] == "40.00"
    assert result["journal_amount_expected"] == "100.00"
    assert result["journal_amount_variance"] == "0.00"
    assert result["status"] == "reconciled"
