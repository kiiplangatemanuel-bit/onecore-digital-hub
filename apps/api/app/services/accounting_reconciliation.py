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
