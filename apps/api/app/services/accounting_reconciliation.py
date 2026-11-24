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


def evaluate_source_journal(*, source_type, source_id, expected_amount, journal,
                            journal_lines, control_account_id=None,
                            expected_control_movement=None, cash_account_id=None,
                            expected_cash_movement=None, expected_branch_id=None):
    """Compare an immutable source amount and control movements with its linked posted journal."""
    cent = Decimal("0.01")
    expected = Decimal(str(expected_amount)).quantize(cent)
    row = {
        "source_type": source_type, "source_id": source_id,
        "source_amount": str(expected), "journal_id": getattr(journal, "id", None),
        "journal_status": getattr(journal, "status", None),
        "debits": "0.00", "credits": "0.00", "journal_amount_variance": str(-expected),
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
    if journal.branch_id != expected_branch_id:
        row["status"] = "variance"
        row["exceptions"].append("journal_branch_mismatch")
        return row
    if any(line.branch_id is not None and line.branch_id != journal.branch_id for line in journal_lines):
        row["status"] = "variance"
        row["exceptions"].append("journal_line_branch_mismatch")
        return row
    debits = sum((Decimal(line.debit or 0) for line in journal_lines), Decimal("0.00")).quantize(cent)
    credits = sum((Decimal(line.credit or 0) for line in journal_lines), Decimal("0.00")).quantize(cent)
    row["debits"], row["credits"] = str(debits), str(credits)
    row["journal_amount_variance"] = str(debits - expected)
    if debits != credits:
        row["exceptions"].append("journal_unbalanced")
    if debits != expected:
        row["exceptions"].append("source_amount_does_not_match_journal")
    movements = {}
    for line in journal_lines:
        movements[line.account_id] = movements.get(line.account_id, Decimal("0.00")) + Decimal(line.debit or 0) - Decimal(line.credit or 0)
    if control_account_id is not None and expected_control_movement is not None:
        actual = movements.get(control_account_id, Decimal("0.00")).quantize(cent)
        target = Decimal(str(expected_control_movement)).quantize(cent)
        row["control_movement"], row["control_variance"] = str(actual), str(actual - target)
        if actual != target:
            row["exceptions"].append("control_account_movement_mismatch")
    if cash_account_id is not None and expected_cash_movement is not None:
        actual = movements.get(cash_account_id, Decimal("0.00")).quantize(cent)
        target = Decimal(str(expected_cash_movement)).quantize(cent)
        row["cash_movement"], row["cash_variance"] = str(actual), str(actual - target)
        if actual != target:
            row["exceptions"].append("cash_account_movement_mismatch")
    row["status"] = "reconciled" if not row["exceptions"] else "variance"
    return row

def evaluate_inventory_cost_journal(
    *,
    source_type,
    source_id,
    expected_quantity,
    allocations,
    journal,
    journal_lines,
    expected_branch_id,
    inventory_asset_account_id,
    cogs_expense_account_id,
):
    """Validate immutable batch-cost allocations against a posted sale/return COGS journal."""
    cent = Decimal("0.01")
    quantity_unit = Decimal("0.001")
    expected_qty = Decimal(str(expected_quantity)).quantize(quantity_unit)
    exceptions = []
    row = {
        "source_type": source_type,
        "source_id": source_id,
        "journal_id": getattr(journal, "id", None),
        "expected_quantity": str(expected_qty),
        "allocated_quantity": "0.000",
        "allocation_cost": "0.00",
        "debits": "0.00",
        "credits": "0.00",
        "status": "missing_journal",
        "exceptions": exceptions,
    }
    if source_type not in {"sale", "return"}:
        exceptions.append("unsupported_inventory_cost_source_type")
    if (
        inventory_asset_account_id is None
        or cogs_expense_account_id is None
        or inventory_asset_account_id == cogs_expense_account_id
    ):
        exceptions.append("inventory_asset_and_cogs_accounts_invalid")
    if not allocations:
        exceptions.append("inventory_cost_allocations_missing")
    allocated_qty = sum((Decimal(str(x.quantity)) for x in allocations), Decimal("0.000")).quantize(quantity_unit)
    allocation_cost = sum((Decimal(str(x.cost_amount)) for x in allocations), Decimal("0.00")).quantize(cent)
    row["allocated_quantity"] = str(allocated_qty)
    row["allocation_cost"] = str(allocation_cost)
    if allocated_qty != expected_qty:
        exceptions.append("inventory_cost_allocation_quantity_mismatch")
    if any(Decimal(str(x.quantity)) <= 0 or Decimal(str(x.unit_cost)) < 0 for x in allocations):
        exceptions.append("inventory_cost_allocation_has_invalid_quantity_or_cost")
    if any(
        Decimal(str(x.cost_amount)).quantize(cent)
        != (Decimal(str(x.quantity)) * Decimal(str(x.unit_cost))).quantize(cent)
        for x in allocations
    ):
        exceptions.append("inventory_cost_allocation_amount_mismatch")
    if any(x.journal_id != getattr(journal, "id", None) for x in allocations):
        exceptions.append("inventory_cost_allocation_journal_link_mismatch")
    if any(x.branch_id != expected_branch_id for x in allocations):
        exceptions.append("inventory_cost_allocation_branch_mismatch")
    if journal is None:
        exceptions.append("inventory_cost_journal_missing")
    elif journal.status != "posted":
        exceptions.append("inventory_cost_journal_not_posted")
    elif journal.branch_id != expected_branch_id:
        exceptions.append("inventory_cost_journal_branch_mismatch")
    if any(line.branch_id is not None and line.branch_id != expected_branch_id for line in journal_lines):
        exceptions.append("inventory_cost_journal_line_branch_mismatch")
    debits = sum((Decimal(str(line.debit or 0)) for line in journal_lines), Decimal("0.00")).quantize(cent)
    credits = sum((Decimal(str(line.credit or 0)) for line in journal_lines), Decimal("0.00")).quantize(cent)
    row["debits"], row["credits"] = str(debits), str(credits)
    if debits != credits:
        exceptions.append("inventory_cost_journal_unbalanced")
    if debits != allocation_cost or credits != allocation_cost:
        exceptions.append("inventory_cost_journal_total_differs_from_allocations")
    movements = {}
    for line in journal_lines:
        movements[line.account_id] = movements.get(line.account_id, Decimal("0.00")) + Decimal(str(line.debit or 0)) - Decimal(str(line.credit or 0))
    if source_type == "sale":
        expected = {
            cogs_expense_account_id: allocation_cost,
            inventory_asset_account_id: -allocation_cost,
        }
    else:
        expected = {
            inventory_asset_account_id: allocation_cost,
            cogs_expense_account_id: -allocation_cost,
        }
    for account_id, amount in expected.items():
        if account_id is None or movements.get(account_id, Decimal("0.00")).quantize(cent) != amount.quantize(cent):
            exceptions.append("inventory_cost_account_movement_mismatch:" + str(account_id))
    if set(movements) != set(expected):
        exceptions.append("inventory_cost_journal_has_unexpected_accounts")
    row["status"] = "reconciled" if not exceptions else ("missing_journal" if journal is None else "variance")
    return row

