from datetime import date, datetime, time, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import (
    AccountingCreditNote, AccountingInvoice, AccountingInvoicePayment,
    AccountingJournal, AccountingJournalLine, Organization,
)
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.core.authorization import require_permission, branch_scope_ids, can_access_branch
from app.services.accounting_reconciliation import evaluate_source_journal

router = APIRouter(prefix="/api/v1/accounting", tags=["accounting-source-reconciliation"])


@router.get("/source-reconciliation")
def accounting_source_reconciliation(
    start_date: date | None = None,
    end_date: date | None = None,
    membership=Depends(active_membership),
    db: Session = Depends(get_db),
):
    """Reconcile AR/AP invoices, settlements and credit notes to immutable posted journals."""
    require_permission(membership, "read")
    if start_date and end_date and end_date < start_date:
        raise HTTPException(422, "end_date must not precede start_date")
    organization_id = membership.organization_id
    currency = (db.query(Organization.currency).filter_by(id=organization_id).scalar() or "KES").upper()
    allowed = branch_scope_ids(membership)

    def visible(branch_id):
        return can_access_branch(membership, branch_id) and not (allowed is not None and branch_id is None)

    def in_period(column):
        query = True
        if start_date:
            query = query & (column >= datetime.combine(start_date, time.min, tzinfo=timezone.utc))
        if end_date:
            query = query & (column <= datetime.combine(end_date, time.max, tzinfo=timezone.utc))
        return query

    def reconcile(source_type, source_id, amount, journal_id, branch_id,
                  control_account_id=None, control_delta=None,
                  cash_account_id=None, cash_delta=None, source_currency=currency):
        if not visible(branch_id):
            return None
        if source_currency.upper() != currency:
            return {
                "source_type": source_type, "source_id": source_id, "journal_id": journal_id,
                "source_amount": str(amount), "source_currency": source_currency,
                "ledger_currency": currency, "status": "not_comparable",
                "exceptions": ["foreign_currency_requires_fx_adapter"],
            }
        journal = db.query(AccountingJournal).filter_by(
            id=journal_id, organization_id=organization_id
        ).first() if journal_id else None
        lines = db.query(AccountingJournalLine).filter_by(
            organization_id=organization_id, journal_id=journal.id
        ).all() if journal else []
        result = evaluate_source_journal(
            source_type=source_type, source_id=source_id, expected_amount=amount,
            journal=journal, journal_lines=lines, control_account_id=control_account_id,
            expected_control_movement=control_delta, cash_account_id=cash_account_id,
            expected_cash_movement=cash_delta, expected_branch_id=branch_id,
        )
        result["source_currency"] = source_currency
        result["ledger_currency"] = currency
        return result

    results = []
    invoices_query = db.query(AccountingInvoice).filter(
        AccountingInvoice.organization_id == organization_id,
        AccountingInvoice.status.in_(["posted", "partially_paid", "paid"]),
        in_period(AccountingInvoice.issue_date),
    )
    if allowed is not None:
        invoices_query = invoices_query.filter(AccountingInvoice.branch_id.in_(allowed)) if allowed else invoices_query.filter(False)
    invoices = invoices_query.order_by(AccountingInvoice.id).limit(10001).all()
    invoices_truncated = len(invoices) > 10000
    for invoice in invoices[:10000]:
        delta = Decimal(invoice.total) if invoice.invoice_type == "receivable" else -Decimal(invoice.total)
        row = reconcile(
            f"{invoice.invoice_type}_invoice", invoice.id, invoice.total,
            invoice.journal_id, invoice.branch_id,
            control_account_id=invoice.control_account_id, control_delta=delta,
            source_currency=invoice.currency,
        )
        if row:
            results.append(row)

    payments_query = db.query(AccountingInvoicePayment, AccountingInvoice).join(
        AccountingInvoice, AccountingInvoice.id == AccountingInvoicePayment.invoice_id
    ).filter(
        AccountingInvoicePayment.organization_id == organization_id,
        AccountingInvoice.organization_id == organization_id,
        in_period(AccountingInvoicePayment.payment_date),
    )
    if allowed is not None:
        payments_query = payments_query.filter(AccountingInvoice.branch_id.in_(allowed)) if allowed else payments_query.filter(False)
    payments = payments_query.order_by(AccountingInvoicePayment.id).limit(10001).all()
    payments_truncated = len(payments) > 10000
    for payment, invoice in payments[:10000]:
        incoming = invoice.invoice_type == "receivable"
        row = reconcile(
            "invoice_payment", payment.id, payment.amount, payment.journal_id,
            invoice.branch_id, control_account_id=invoice.control_account_id,
            control_delta=-Decimal(payment.amount) if incoming else Decimal(payment.amount),
            cash_account_id=payment.payment_account_id,
            cash_delta=Decimal(payment.amount) if incoming else -Decimal(payment.amount),
            source_currency=invoice.currency,
        )
        if row:
            results.append(row)

    credits_query = db.query(AccountingCreditNote, AccountingInvoice).join(
        AccountingInvoice, AccountingInvoice.id == AccountingCreditNote.invoice_id
    ).filter(
        AccountingCreditNote.organization_id == organization_id,
        AccountingCreditNote.status == "posted",
        AccountingInvoice.organization_id == organization_id,
        in_period(AccountingCreditNote.issue_date),
    )
    if allowed is not None:
        credits_query = credits_query.filter(AccountingCreditNote.branch_id.in_(allowed)) if allowed else credits_query.filter(False)
    credits = credits_query.order_by(AccountingCreditNote.id).limit(10001).all()
    credits_truncated = len(credits) > 10000
    for credit, invoice in credits[:10000]:
        delta = -Decimal(credit.total) if invoice.invoice_type == "receivable" else Decimal(credit.total)
        row = reconcile(
            "credit_note", credit.id, credit.total, credit.journal_id,
            credit.branch_id, control_account_id=invoice.control_account_id,
            control_delta=delta, source_currency=credit.currency,
        )
        if row:
            results.append(row)

    status_counts = {}
    totals = {}
    for row in results:
        status_counts[row["status"]] = status_counts.get(row["status"], 0) + 1
        if row["status"] in {"reconciled", "variance"}:
            bucket = totals.setdefault(row["source_currency"], {
                "source_total": Decimal("0.00"), "journal_debits": Decimal("0.00"),
                "journal_credits": Decimal("0.00"),
            })
            bucket["source_total"] += Decimal(row["source_amount"])
            bucket["journal_debits"] += Decimal(row["debits"])
            bucket["journal_credits"] += Decimal(row["credits"])

    truncated = {
        "invoices": invoices_truncated,
        "payments": payments_truncated,
        "credit_notes": credits_truncated,
    }
    return {
        "organization_id": organization_id,
        "period": {
            "start_date": start_date.isoformat() if start_date else None,
            "end_date": end_date.isoformat() if end_date else None,
        },
        "base_currency": currency,
        "summary": {
            "sources_checked": len(results), "status_counts": status_counts,
            "truncated_scans": [key for key, value in truncated.items() if value],
            "ready": not any(row["status"] != "reconciled" for row in results) and not any(truncated.values()),
            "totals_by_currency": {
                key: {name: str(value) for name, value in bucket.items()}
                for key, bucket in sorted(totals.items())
            },
        },
        "results": results,
        "limitations": [
            "Foreign-currency source rows are not comparable until an evidenced FX conversion adapter is available.",
            "This report covers accounting AR/AP invoices, their settlements and posted credit notes; payroll, inventory/COGS, POS, procurement receipts and the nine industry subledgers require separate adapters.",
            "A clean report is not a substitute for PostgreSQL RLS, concurrency, bank/provider settlement and operational acceptance tests.",
        ],
    }
