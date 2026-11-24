"""Shared, fail-closed source-to-general-ledger reconciliation primitives.

Domain adapters load independently evidenced source balances and their immutable
journal links. This module deliberately does not infer a source balance from the
journal being checked; that would make the reconciliation circular.
"""
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Iterable, Mapping

CENT = Decimal("0.01")
ZERO = Decimal("0.00")


def _amount(value) -> Decimal:
    try:
        amount = Decimal(str(value)).quantize(CENT)
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError("Reconciliation amounts must be finite decimal values") from exc
    if not amount.is_finite():
        raise ValueError("Reconciliation amounts must be finite decimal values")
    return amount


@dataclass(frozen=True)
class SourceEvidence:
    source_type: str
    source_id: int | str
    source_reference: str
    amount: Decimal
    currency: str
    branch_id: int | str | None = None
    evidence_reference: str = ""

    def __post_init__(self):
        if not self.source_type or not str(self.source_id) or not self.source_reference:
            raise ValueError("Source type, ID and reference are required")
        if len(self.currency) != 3 or not self.currency.isalpha() or self.currency != self.currency.upper():
            raise ValueError("Source currency must be a three-letter uppercase code")
        object.__setattr__(self, "amount", _amount(self.amount))


@dataclass(frozen=True)
class LedgerEvidence:
    journal_id: int
    status: str
    debit: Decimal
    credit: Decimal
    currency: str
    branch_id: int | str | None = None
    account_ids: frozenset[int] = field(default_factory=frozenset)

    def __post_init__(self):
        object.__setattr__(self, "debit", _amount(self.debit))
        object.__setattr__(self, "credit", _amount(self.credit))


@dataclass(frozen=True)
class ReconciliationResult:
    source_type: str
    source_id: int | str
    source_reference: str
    journal_id: int | None
    source_amount: Decimal
    ledger_debit: Decimal
    ledger_credit: Decimal
    currency: str
    status: str
    differences: tuple[str, ...] = ()

    @property
    def matched(self) -> bool:
        return self.status == "matched"


def reconcile_source_evidence(
    source: SourceEvidence,
    ledger: LedgerEvidence | None,
    *,
    expected_accounts: Iterable[int] | None = None,
) -> ReconciliationResult:
    """Compare an independently loaded source snapshot with its posted journal."""
    differences = []
    if ledger is None:
        differences.append("journal_missing")
        journal_id = None
        debit = credit = ZERO
    else:
        journal_id = ledger.journal_id
        debit, credit = ledger.debit, ledger.credit
        if ledger.status != "posted":
            differences.append("journal_not_posted")
        if debit != credit:
            differences.append("journal_unbalanced")
        if ledger.currency != source.currency:
            differences.append("currency_mismatch")
        if ledger.branch_id != source.branch_id:
            differences.append("branch_mismatch")
        if debit != source.amount or credit != source.amount:
            differences.append("source_ledger_amount_mismatch")
        if expected_accounts is not None and ledger.account_ids != frozenset(expected_accounts):
            differences.append("account_mapping_mismatch")
    return ReconciliationResult(
        source_type=source.source_type, source_id=source.source_id,
        source_reference=source.source_reference, journal_id=journal_id,
        source_amount=source.amount, ledger_debit=debit, ledger_credit=credit,
        currency=source.currency, status="matched" if not differences else "mismatch",
        differences=tuple(differences),
    )


def build_reconciliation_report(
    results: Iterable[ReconciliationResult],
    *,
    organization_id: int,
    period_start: str,
    period_end: str,
    adapter_status: Mapping[str, str] | None = None,
) -> dict:
    """Build a deterministic report; monetary totals are never mixed across currencies."""
    rows = sorted(results, key=lambda row: (row.source_type, str(row.source_id)))
    statuses = dict(adapter_status or {})
    counts = {"matched": 0, "mismatch": 0}
    totals = {}
    for row in rows:
        counts[row.status] = counts.get(row.status, 0) + 1
        bucket = totals.setdefault(row.currency, {
            "source_total": ZERO, "ledger_debit": ZERO, "ledger_credit": ZERO,
        })
        bucket["source_total"] += row.source_amount
        bucket["ledger_debit"] += row.ledger_debit
        bucket["ledger_credit"] += row.ledger_credit
    for status in statuses.values():
        if status != "implemented":
            counts["unimplemented_adapters"] = counts.get("unimplemented_adapters", 0) + 1
    return {
        "organization_id": organization_id,
        "period": {"start": period_start, "end": period_end},
        "summary": {
            **counts,
            "sources_checked": len(rows),
            "totals_by_currency": {
                currency: {key: str(value) for key, value in values.items()}
                for currency, values in sorted(totals.items())
            },
            "matched": counts.get("mismatch", 0) == 0
                and counts.get("unimplemented_adapters", 0) == 0,
        },
        "adapters": {key: statuses[key] for key in sorted(statuses)},
        "results": [
            {
                "source_type": row.source_type, "source_id": str(row.source_id),
                "source_reference": row.source_reference, "journal_id": row.journal_id,
                "source_amount": str(row.source_amount), "ledger_debit": str(row.ledger_debit),
                "ledger_credit": str(row.ledger_credit), "currency": row.currency,
                "status": row.status, "differences": list(row.differences),
            }
            for row in rows
        ],
    }
