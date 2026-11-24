"""Allocation validation shared by bank reconciliation workflows."""
from decimal import Decimal, InvalidOperation

CENT = Decimal("0.01")


def validate_bank_allocation(*, amount, statement_amount, statement_allocated,
                             journal_movement, journal_allocated):
    values = [amount, statement_amount, statement_allocated, journal_movement, journal_allocated]
    try:
        amount, statement_amount, statement_allocated, journal_movement, journal_allocated = [
            Decimal(str(value)).quantize(CENT) for value in values
        ]
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError("allocation_amount_invalid") from exc
    if amount == 0 or amount * statement_amount <= 0 or amount * journal_movement <= 0:
        raise ValueError("allocation_sign_mismatch")
    statement_remaining = statement_amount - statement_allocated
    journal_remaining = journal_movement - journal_allocated
    if statement_remaining == 0 or amount * statement_remaining <= 0 or abs(amount) > abs(statement_remaining):
        raise ValueError("statement_line_overallocated")
    if journal_remaining == 0 or amount * journal_remaining <= 0 or abs(amount) > abs(journal_remaining):
        raise ValueError("journal_line_overallocated")
    return {
        "statement_line_allocated": statement_allocated + amount,
        "statement_line_remaining": statement_remaining - amount,
        "journal_line_allocated": journal_allocated + amount,
        "journal_line_remaining": journal_remaining - amount,
    }
