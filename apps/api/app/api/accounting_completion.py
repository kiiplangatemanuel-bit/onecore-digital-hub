from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import (
    AccountingAccount, AccountingBankStatement, AccountingBankStatementLine, AccountingCreditNote, AccountingInvoice,
    AccountingInvoiceLine, AccountingInvoicePayment, AccountingJournal, AccountingJournalLine,
    AccountingProcurementLink, AccountingRefund, AccountingFiscalPeriod, AccountingInvoiceApproval,
    AuditEvent, Organization, ProcurementSupplierInvoice, ProcurementSupplierInvoiceLine,
    ProcurementPurchaseOrder, ProcurementPurchaseOrderLine,
)
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.core.authorization import require_permission, branch_scope_ids, can_access_branch
from app.core.models import ProcurementSupplier
from app.core.finance_ops_models import AccountingFxRate, AccountingFxPosting, AccountingFxRevaluation, AccountingFxSettlement

# The existing ledger helpers centralize period validation and balanced journal creation.
from app.api.routes import (_accounting_make_journal, _accounting_assert_period_open, _procurement_branch_check, _accounting_period_close_check)

router = APIRouter(prefix="/api/v1/accounting", tags=["accounting-completion"])
CENT = Decimal("0.01")

INDUSTRY_SOURCE_RECONCILIATION_FAMILIES = (
    "school_fees", "healthcare_encounters", "pharmacy_dispensing",
    "laboratory_orders", "sacco_loans", "property_rent",
    "hotel_folios", "restaurant_consumption", "service_work_orders",
)


def industry_source_reconciliation_status() -> dict:
    """Fail closed until every operational source has a verified ledger adapter."""
    return {
        family: {"status": "not_implemented", "checked": 0, "mismatches": []}
        for family in INDUSTRY_SOURCE_RECONCILIATION_FAMILIES
    }




class ProcurementAPLineMapping(BaseModel):
    supplier_invoice_line_id: int = Field(gt=0)
    expense_account_id: int = Field(gt=0)


class ProcurementAPIntegrationIn(BaseModel):
    due_date: date
    payable_control_account_id: int = Field(gt=0)
    tax_account_id: int | None = Field(default=None, gt=0)
    lines: list[ProcurementAPLineMapping] = Field(min_length=1, max_length=200)

    @model_validator(mode="after")
    def unique_source_lines(self):
        ids = [x.supplier_invoice_line_id for x in self.lines]
        if len(ids) != len(set(ids)):
            raise ValueError("Each matched supplier invoice line must be mapped exactly once")
        return self


class AccountingRefundIn(BaseModel):
    payment_account_id: int = Field(gt=0)
    amount: Decimal = Field(gt=0, le=Decimal("9999999999999999"), multiple_of=CENT)
    refund_date: date
    reference: str = Field(default="", max_length=120)
    idempotency_key: str = Field(min_length=8, max_length=100)


def _audit(db, user_id, organization_id, action, resource_type, resource_id, detail=""):
    db.add(AuditEvent(actor_user_id=user_id, organization_id=organization_id,
                      action=action, resource_type=resource_type,
                      resource_id=str(resource_id), detail=detail))


def _visible_branch(membership, branch_id):
    if branch_id is not None and not can_access_branch(membership, branch_id):
        raise HTTPException(404, "Accounting record not found")


def _fx_journal_evidence(
    db, organization_id, journal_id, expected_total, allowed_branches,
    expected_reference=None, expected_date=None,
):
    journal = db.query(AccountingJournal).filter_by(
        id=journal_id, organization_id=organization_id
    ).first()
    if not journal:
        return ["journal_missing"], None
    if allowed_branches is not None and journal.branch_id not in allowed_branches:
        return [], None
    lines = db.query(AccountingJournalLine).filter_by(
        organization_id=organization_id, journal_id=journal.id
    ).all()
    debit = sum((Decimal(row.debit) for row in lines), Decimal("0.00"))
    credit = sum((Decimal(row.credit) for row in lines), Decimal("0.00"))
    expected = Decimal(expected_total).quantize(CENT, rounding=ROUND_HALF_UP)
    issues = []
    if expected_reference is not None and journal.reference != expected_reference:
        issues.append("journal_reference_mismatch")
    if expected_date is not None and journal.entry_date.date() != expected_date:
        issues.append("journal_date_mismatch")
    if len(lines) < 2 or any(
        Decimal(row.debit) < 0 or Decimal(row.credit) < 0
        or ((Decimal(row.debit) > 0) == (Decimal(row.credit) > 0))
        for row in lines
    ):
        issues.append("journal_line_structure_invalid")
    if any(row.branch_id != journal.branch_id for row in lines):
        issues.append("journal_line_branch_mismatch")
    account_ids = {row.account_id for row in lines}
    owned_accounts = db.query(AccountingAccount.id).filter(
        AccountingAccount.organization_id == organization_id,
        AccountingAccount.id.in_(account_ids or [-1]),
    ).all()
    if {row[0] for row in owned_accounts} != account_ids:
        issues.append("journal_account_tenant_mismatch")
    if journal.status != "posted":
        issues.append("journal_not_posted")
    if debit <= 0 or debit != credit or debit != expected:
        issues.append("journal_total_or_balance_mismatch")
    return issues, journal


def _net_settled_amount(gross_receipts, posted_refunds):
    """Return net cash settled after posted credit-note refunds."""
    return (Decimal(gross_receipts or 0) - Decimal(posted_refunds or 0)).quantize(
        CENT, rounding=ROUND_HALF_UP
    )


@router.get("/cash-flow")
def accounting_cash_flow(
    start_date: date,
    end_date: date,
    cash_account_ids: list[int] = Query(..., min_length=1),
    membership=Depends(active_membership),
    db: Session = Depends(get_db),
):
    """Ledger-derived cash movement report using selected cash/bank accounts."""
    require_permission(membership, "read")
    if end_date < start_date:
        raise HTTPException(422, "End date must not precede start date")
    if len(cash_account_ids) != len(set(cash_account_ids)):
        raise HTTPException(422, "Cash account IDs must be unique")
    accounts = db.query(AccountingAccount).filter(
        AccountingAccount.organization_id == membership.organization_id,
        AccountingAccount.id.in_(cash_account_ids),
    ).all()
    by_id = {x.id: x for x in accounts}
    if set(by_id) != set(cash_account_ids):
        raise HTTPException(404, "One or more cash accounts were not found")
    if any(x.account_type != "asset" for x in accounts):
        raise HTTPException(422, "Cash-flow accounts must be asset accounts")

    start = datetime.combine(start_date, time.min, tzinfo=timezone.utc)
    end = datetime.combine(end_date, time.max, tzinfo=timezone.utc)
    q = db.query(AccountingJournalLine, AccountingJournal, AccountingAccount).join(
        AccountingJournal, AccountingJournal.id == AccountingJournalLine.journal_id
    ).join(AccountingAccount, AccountingAccount.id == AccountingJournalLine.account_id).filter(
        AccountingJournalLine.organization_id == membership.organization_id,
        AccountingJournal.organization_id == membership.organization_id,
        AccountingAccount.organization_id == membership.organization_id,
        AccountingJournal.status == "posted",
        AccountingJournal.entry_date >= start,
        AccountingJournal.entry_date <= end,
    )
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        if not allowed:
            return {"period": {"start_date": start_date.isoformat(), "end_date": end_date.isoformat()},
                    "cash_accounts": cash_account_ids, "opening_balance": "0.00",
                    "operating": "0.00", "investing": "0.00", "financing": "0.00",
                    "net_change": "0.00", "closing_balance": "0.00", "transactions": 0}
        q = q.filter((AccountingJournalLine.branch_id.is_(None)) |
                     (AccountingJournalLine.branch_id.in_(allowed)))
    rows = q.all()
    grouped = {}
    for line, journal, account in rows:
        grouped.setdefault(journal.id, []).append((line, journal, account))

    totals = {"operating": Decimal("0.00"), "investing": Decimal("0.00"),
              "financing": Decimal("0.00"), "unclassified": Decimal("0.00")}
    cash_net = Decimal("0.00")
    for journal_rows in grouped.values():
        cash_delta = sum((Decimal(line.debit) - Decimal(line.credit)
                          for line, _, account in journal_rows if account.id in by_id), Decimal("0.00"))
        if not cash_delta:
            continue
        cash_net += cash_delta
        weights = {"operating": Decimal("0"), "investing": Decimal("0"), "financing": Decimal("0")}
        for line, _, account in journal_rows:
            if account.id in by_id:
                continue
            magnitude = abs(Decimal(line.debit) - Decimal(line.credit))
            if account.account_type in ("revenue", "expense"):
                weights["operating"] += magnitude
            elif account.account_type == "asset":
                weights["investing"] += magnitude
            elif account.account_type in ("liability", "equity"):
                weights["financing"] += magnitude
        weight_total = sum(weights.values(), Decimal("0"))
        if not weight_total:
            totals["unclassified"] += cash_delta
            continue
        # Allocate a multi-account journal proportionally; the final bucket absorbs rounding.
        active = [k for k, v in weights.items() if v]
        remaining = cash_delta
        for key in active[:-1]:
            share = (cash_delta * weights[key] / weight_total).quantize(CENT, rounding=ROUND_HALF_UP)
            totals[key] += share
            remaining -= share
        totals[active[-1]] += remaining

    opening_q = db.query(func.coalesce(func.sum(AccountingJournalLine.debit - AccountingJournalLine.credit), 0)).join(
        AccountingJournal, AccountingJournal.id == AccountingJournalLine.journal_id
    ).filter(
        AccountingJournalLine.organization_id == membership.organization_id,
        AccountingJournalLine.account_id.in_(cash_account_ids),
        AccountingJournal.organization_id == membership.organization_id,
        AccountingJournal.status == "posted",
        AccountingJournal.entry_date < start,
    )
    if allowed is not None:
        opening_q = opening_q.filter((AccountingJournalLine.branch_id.is_(None)) |
                                     (AccountingJournalLine.branch_id.in_(allowed)))
    opening = Decimal(opening_q.scalar() or 0)
    net = sum(totals.values(), Decimal("0.00"))
    return {
        "period": {"start_date": start_date.isoformat(), "end_date": end_date.isoformat()},
        "cash_accounts": [{"id": x.id, "code": x.code, "name": x.name} for x in accounts],
        "opening_balance": str(opening),
        "operating": str(totals["operating"]),
        "investing": str(totals["investing"]),
        "financing": str(totals["financing"]),
        "unclassified": str(totals["unclassified"]),
        "net_change": str(net),
        "closing_balance": str(opening + net),
        "transactions": len(grouped),
        "method": "ledger-derived; journal counterpart account types; multi-category journals allocated proportionally",
    }


@router.get("/statutory-tax-summary")
def accounting_statutory_tax_summary(
    start_date: date,
    end_date: date,
    tax_account_ids: list[int] = Query(..., min_length=1),
    membership=Depends(active_membership),
    db: Session = Depends(get_db),
):
    """Prepare a tax-ledger workpaper; does not determine tax law or submit returns."""
    require_permission(membership, "read")
    if end_date < start_date:
        raise HTTPException(422, "End date must not precede start date")
    if len(tax_account_ids) != len(set(tax_account_ids)):
        raise HTTPException(422, "Tax account IDs must be unique")
    accounts = db.query(AccountingAccount).filter(
        AccountingAccount.organization_id == membership.organization_id,
        AccountingAccount.id.in_(tax_account_ids),
    ).all()
    by_id = {x.id: x for x in accounts}
    if set(by_id) != set(tax_account_ids):
        raise HTTPException(404, "One or more tax accounts were not found")
    if any(x.account_type not in ("asset", "liability") for x in accounts):
        raise HTTPException(422, "Tax accounts must be asset (input tax) or liability (output tax) accounts")
    start = datetime.combine(start_date, time.min, tzinfo=timezone.utc)
    end = datetime.combine(end_date, time.max, tzinfo=timezone.utc)
    q = db.query(AccountingJournalLine).join(
        AccountingJournal, AccountingJournal.id == AccountingJournalLine.journal_id
    ).filter(
        AccountingJournalLine.organization_id == membership.organization_id,
        AccountingJournal.organization_id == membership.organization_id,
        AccountingJournal.status == "posted",
        AccountingJournal.entry_date >= start,
        AccountingJournal.entry_date <= end,
        AccountingJournalLine.account_id.in_(tax_account_ids),
    )
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        if not allowed:
            return {"period": {"start_date": start_date.isoformat(), "end_date": end_date.isoformat()},
                    "accounts": [], "output_tax": "0.00", "input_tax": "0.00", "net_tax_payable": "0.00"}
        q = q.filter((AccountingJournalLine.branch_id.is_(None)) |
                     (AccountingJournalLine.branch_id.in_(allowed)))
    totals = {x.id: {"debit": Decimal("0.00"), "credit": Decimal("0.00")} for x in accounts}
    for line in q.all():
        totals[line.account_id]["debit"] += Decimal(line.debit)
        totals[line.account_id]["credit"] += Decimal(line.credit)
    output_tax = Decimal("0.00")
    input_tax = Decimal("0.00")
    result = []
    for account in accounts:
        debit, credit = totals[account.id]["debit"], totals[account.id]["credit"]
        movement = credit - debit if account.account_type == "liability" else debit - credit
        if account.account_type == "liability":
            output_tax += movement
        else:
            input_tax += movement
        result.append({"account_id": account.id, "code": account.code, "name": account.name,
                       "tax_role": "output_tax" if account.account_type == "liability" else "input_tax",
                       "debits": str(debit), "credits": str(credit), "net_movement": str(movement)})
    return {
        "period": {"start_date": start_date.isoformat(), "end_date": end_date.isoformat()},
        "accounts": result, "output_tax": str(output_tax), "input_tax": str(input_tax),
        "net_tax_payable": str(output_tax - input_tax),
        "basis": "posted general-ledger movements in operator-selected tax accounts",
        "filing_status": "workpaper_only",
        "disclaimer": "Not a KRA/eTIMS filing, tax determination, tax invoice validation, or statutory certification.",
    }


@router.post("/procurement-invoices/{supplier_invoice_id}/integrate", status_code=201)
def integrate_procurement_invoice_to_ap(
    supplier_invoice_id: int,
    payload: ProcurementAPIntegrationIn,
    membership=Depends(active_membership),
    user=Depends(current_user),
    db: Session = Depends(get_db),
):
    """Convert a three-way-matched procurement bill into a controlled AP draft."""
    require_permission(membership, "manage")
    source = db.query(ProcurementSupplierInvoice).filter_by(
        id=supplier_invoice_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not source:
        raise HTTPException(404, "Matched procurement invoice not found")
    existing = db.query(AccountingProcurementLink).filter_by(
        organization_id=membership.organization_id, procurement_invoice_id=source.id
    ).first()
    if existing:
        return {"procurement_invoice_id": source.id, "accounting_invoice_id": existing.accounting_invoice_id,
                "status": "already_integrated"}
    if source.status != "matched":
        raise HTTPException(409, "Only a three-way-matched supplier invoice can be integrated")
    if payload.due_date < source.invoice_date.date():
        raise HTTPException(422, "AP due date cannot precede the supplier invoice date")
    order = db.query(ProcurementPurchaseOrder).filter_by(
        id=source.purchase_order_id, organization_id=membership.organization_id,
        supplier_id=source.supplier_id,
    ).first()
    if not order:
        raise HTTPException(409, "Source purchase order is unavailable")
    _procurement_branch_check(db, membership, order.branch_id)
    org = db.query(Organization).filter_by(id=membership.organization_id, is_active=True).first()
    if not org or source.currency != org.currency:
        raise HTTPException(422, "Procurement invoice currency must match the accounting base currency")
    payable = db.query(AccountingAccount).filter_by(
        id=payload.payable_control_account_id, organization_id=membership.organization_id
    ).first()
    if not payable or payable.account_type != "liability":
        raise HTTPException(422, "AP control account must be an organization liability account")
    source_lines = db.query(ProcurementSupplierInvoiceLine).filter_by(
        organization_id=membership.organization_id, invoice_id=source.id
    ).order_by(ProcurementSupplierInvoiceLine.id).all()
    mapping = {x.supplier_invoice_line_id: x.expense_account_id for x in payload.lines}
    if set(mapping) != {x.id for x in source_lines}:
        raise HTTPException(422, "Map every matched procurement invoice line exactly once")
    account_ids = set(mapping.values())
    if payload.tax_account_id:
        account_ids.add(payload.tax_account_id)
    ledger_accounts = {x.id: x for x in db.query(AccountingAccount).filter(
        AccountingAccount.organization_id == membership.organization_id,
        AccountingAccount.id.in_(account_ids),
    ).all()}
    if set(ledger_accounts) != account_ids:
        raise HTTPException(404, "One or more mapped ledger accounts were not found")
    if any(ledger_accounts[x].account_type not in ("expense", "asset") for x in mapping.values()):
        raise HTTPException(422, "Supplier invoice lines must map to expense or asset accounts")
    if source.tax_total and (not payload.tax_account_id or ledger_accounts[payload.tax_account_id].account_type != "asset"):
        raise HTTPException(422, "Input-tax asset account is required for a taxed supplier invoice")
    if not source.tax_total and payload.tax_account_id:
        raise HTTPException(422, "Omit the input-tax account when the supplier invoice has no tax")
    if not source.tax_total and payload.tax_account_id:
        raise HTTPException(422, "Omit tax account when the supplier invoice has no tax")
    subtotal = Decimal(source.subtotal)
    if subtotal <= 0 or Decimal(source.tax_total) < 0:
        raise HTTPException(422, "Matched supplier invoice totals are invalid")
    invoice_number = f"PROC-{source.id}"
    duplicate = db.query(AccountingInvoice).filter_by(
        organization_id=membership.organization_id, invoice_number=invoice_number
    ).first()
    if duplicate:
        raise HTTPException(409, "A ledger invoice with this procurement source already exists without its bridge record")
    ledger_invoice = AccountingInvoice(
        organization_id=membership.organization_id, branch_id=order.branch_id,
        invoice_type="payable", supplier_id=source.supplier_id, invoice_number=invoice_number,
        issue_date=source.invoice_date, due_date=datetime.combine(payload.due_date, time.min, tzinfo=timezone.utc),
        currency=source.currency, control_account_id=payable.id, subtotal=subtotal,
        tax_total=Decimal(source.tax_total), total=subtotal + Decimal(source.tax_total),
        amount_paid=Decimal("0.00"), status="draft", created_by=user.id,
    )
    db.add(ledger_invoice)
    db.flush()
    line_subtotals = [
        (Decimal(line.quantity) * Decimal(line.unit_cost)).quantize(CENT, rounding=ROUND_HALF_UP)
        for line in source_lines
    ]
    taxable_indexes = [i for i, value in enumerate(line_subtotals) if value > 0]
    last_taxable_index = taxable_indexes[-1] if taxable_indexes else -1
    allocated = Decimal("0.00")
    for index, line in enumerate(source_lines):
        line_sub = line_subtotals[index]
        if not source.tax_total or not line_sub:
            tax_amount = Decimal("0.00")
        elif index == last_taxable_index:
            tax_amount = Decimal(source.tax_total) - allocated
        else:
            tax_amount = (Decimal(source.tax_total) * line_sub / subtotal).quantize(CENT, rounding=ROUND_HALF_UP)
            allocated += tax_amount
        tax_rate = ((tax_amount * Decimal("100") / line_sub).quantize(Decimal("0.0001"))
                    if line_sub else Decimal("0.0000"))
        db.add(AccountingInvoiceLine(
            organization_id=membership.organization_id, invoice_id=ledger_invoice.id,
            account_id=mapping[line.id], tax_account_id=payload.tax_account_id,
            description=f"Procurement invoice {source.invoice_number} · PO line {line.purchase_order_line_id}",
            quantity=line.quantity, unit_price=line.unit_cost, subtotal=line_sub,
            tax_rate=tax_rate, tax_amount=tax_amount, total=line_sub + tax_amount,
        ))
    db.add(AccountingProcurementLink(
        organization_id=membership.organization_id, procurement_invoice_id=source.id,
        accounting_invoice_id=ledger_invoice.id, created_by=user.id,
    ))
    source.status = "accounted"
    # Force the same maker-checker approval path as manually entered supplier bills.
    db.add(AccountingInvoiceApproval(
        organization_id=membership.organization_id, invoice_id=ledger_invoice.id,
        submitted_by=user.id, status="pending",
    ))
    _audit(db, user.id, membership.organization_id, "accounting.procurement_invoice.integrated",
           "accounting_invoice", ledger_invoice.id, f"procurement_invoice_id={source.id}")
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Procurement invoice integration conflicted with another request")
    return {"procurement_invoice_id": source.id, "accounting_invoice_id": ledger_invoice.id,
            "invoice_number": ledger_invoice.invoice_number, "status": "draft",
            "approval_status": "pending", "total": str(ledger_invoice.total)}


@router.post("/credit-notes/{credit_note_id}/refund", status_code=201)
def refund_accounting_credit_note(
    credit_note_id: int,
    payload: AccountingRefundIn,
    membership=Depends(active_membership),
    user=Depends(current_user),
    db: Session = Depends(get_db),
):
    """Record a cash refund against a posted AR/AP credit note and post its journal."""
    require_permission(membership, "manage")
    note = db.query(AccountingCreditNote).filter_by(
        id=credit_note_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not note or note.status != "posted":
        raise HTTPException(404, "Posted credit note not found")
    invoice = db.query(AccountingInvoice).filter_by(
        id=note.invoice_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not invoice:
        raise HTTPException(404, "Credit note invoice not found")
    _visible_branch(membership, note.branch_id)
    duplicate = db.query(AccountingRefund).filter_by(
        organization_id=membership.organization_id, idempotency_key=payload.idempotency_key
    ).first()
    if duplicate:
        if (duplicate.credit_note_id == note.id and duplicate.amount == payload.amount
                and duplicate.payment_account_id == payload.payment_account_id
                and duplicate.refund_date.date() == payload.refund_date
                and duplicate.reference == payload.reference.strip()):
            return {"id": duplicate.id, "status": "already_applied", "journal_id": duplicate.journal_id}
        raise HTTPException(409, "Refund idempotency key has already been used")
    already_refunded = db.query(func.coalesce(func.sum(AccountingRefund.amount), 0)).filter_by(
        organization_id=membership.organization_id, credit_note_id=note.id
    ).scalar() or Decimal("0.00")
    if payload.amount > Decimal(note.total) - Decimal(already_refunded):
        raise HTTPException(422, "Refund exceeds the remaining credit-note balance")
    if payload.amount > Decimal(invoice.amount_paid):
        raise HTTPException(422, "Refund exceeds cash previously settled against the invoice")
    _accounting_assert_period_open(db, membership.organization_id, payload.refund_date)
    cash = db.query(AccountingAccount).filter_by(
        id=payload.payment_account_id, organization_id=membership.organization_id
    ).first()
    if not cash or cash.account_type != "asset":
        raise HTTPException(422, "Refund cash/bank account must be an organization asset account")
    amount = payload.amount
    if invoice.invoice_type == "receivable":
        lines = [
            {"account_id": invoice.control_account_id, "description": "Customer refund " + note.credit_note_number,
             "debit": amount, "credit": Decimal("0.00")},
            {"account_id": cash.id, "description": "Cash refund " + note.credit_note_number,
             "debit": Decimal("0.00"), "credit": amount},
        ]
    else:
        lines = [
            {"account_id": cash.id, "description": "Supplier refund received " + note.credit_note_number,
             "debit": amount, "credit": Decimal("0.00")},
            {"account_id": invoice.control_account_id, "description": "Settle supplier credit " + note.credit_note_number,
             "debit": Decimal("0.00"), "credit": amount},
        ]
    journal = _accounting_make_journal(
        db, membership, user, payload.refund_date, payload.reference or note.credit_note_number,
        "Credit note refund " + note.credit_note_number, lines, invoice.branch_id,
    )
    refund = AccountingRefund(
        organization_id=membership.organization_id, invoice_id=invoice.id, credit_note_id=note.id,
        payment_account_id=cash.id, journal_id=journal.id, amount=amount,
        refund_date=datetime.combine(payload.refund_date, time.min, tzinfo=timezone.utc),
        reference=payload.reference.strip(), idempotency_key=payload.idempotency_key, created_by=user.id,
    )
    db.add(refund)
    invoice.amount_paid = Decimal(invoice.amount_paid) - amount
    invoice.status = "paid" if invoice.amount_paid == invoice.total else (
        "partially_paid" if invoice.amount_paid > 0 else "posted"
    )
    _audit(db, user.id, membership.organization_id, "accounting.credit_note.refunded",
           "accounting_refund", credit_note_id, str(amount))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Refund conflicts with another request")
    return {"id": refund.id, "credit_note_id": note.id, "invoice_id": invoice.id,
            "direction": "customer_refund" if invoice.invoice_type == "receivable" else "supplier_refund",
            "amount": str(amount), "status": "posted", "journal_id": journal.id}


@router.get("/refunds")
def list_accounting_refunds(
    invoice_id: int | None = None,
    membership=Depends(active_membership),
    db: Session = Depends(get_db),
):
    require_permission(membership, "read")
    q = db.query(AccountingRefund).filter_by(organization_id=membership.organization_id)
    if invoice_id is not None:
        q = q.filter(AccountingRefund.invoice_id == invoice_id)
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        if not allowed:
            return []
        q = q.join(AccountingInvoice, AccountingInvoice.id == AccountingRefund.invoice_id).filter(
            (AccountingInvoice.branch_id.is_(None)) | (AccountingInvoice.branch_id.in_(allowed))
        )
    rows = q.order_by(AccountingRefund.id.desc()).limit(500).all()
    return [{"id": x.id, "invoice_id": x.invoice_id, "credit_note_id": x.credit_note_id,
             "amount": str(x.amount), "refund_date": x.refund_date.date().isoformat(),
             "reference": x.reference, "journal_id": x.journal_id} for x in rows]



class AccountingYearEndCloseIn(BaseModel):
    retained_earnings_account_id: int = Field(gt=0)
    confirmation_code: str = Field(min_length=2, max_length=40)


def _year_end_close_calculation(db, membership, period, retained_earnings_account_id):
    if branch_scope_ids(membership) is not None:
        raise HTTPException(403, "Year-end close requires organization-wide branch access")
    retained = db.query(AccountingAccount).filter_by(
        id=retained_earnings_account_id, organization_id=membership.organization_id, is_active=True
    ).first()
    if not retained or retained.account_type != "equity":
        raise HTTPException(422, "Retained-earnings account must be an active organization equity account")
    start, end = period.start_date, period.end_date
    q = db.query(AccountingAccount, AccountingJournalLine).join(
        AccountingJournalLine, AccountingJournalLine.account_id == AccountingAccount.id
    ).join(AccountingJournal, AccountingJournal.id == AccountingJournalLine.journal_id).filter(
        AccountingAccount.organization_id == membership.organization_id,
        AccountingJournalLine.organization_id == membership.organization_id,
        AccountingJournal.organization_id == membership.organization_id,
        AccountingJournal.status == "posted",
        AccountingJournal.entry_date >= start,
        AccountingJournal.entry_date <= end,
        AccountingAccount.account_type.in_(("revenue", "expense")),
    )
    balances = {}
    for account, line in q.all():
        row = balances.setdefault(account.id, {
            "account": account, "debit": Decimal("0.00"), "credit": Decimal("0.00")
        })
        row["debit"] += Decimal(line.debit)
        row["credit"] += Decimal(line.credit)
    journal_lines = []
    revenue_total = Decimal("0.00")
    expense_total = Decimal("0.00")
    for item in balances.values():
        account = item["account"]
        if account.account_type == "revenue":
            balance = item["credit"] - item["debit"]
            revenue_total += balance
            if balance > 0:
                journal_lines.append({"account_id": account.id, "description": "Close revenue " + account.code,
                                      "debit": balance, "credit": Decimal("0.00")})
            elif balance < 0:
                journal_lines.append({"account_id": account.id, "description": "Close revenue reversal " + account.code,
                                      "debit": Decimal("0.00"), "credit": -balance})
        else:
            balance = item["debit"] - item["credit"]
            expense_total += balance
            if balance > 0:
                journal_lines.append({"account_id": account.id, "description": "Close expense " + account.code,
                                      "debit": Decimal("0.00"), "credit": balance})
            elif balance < 0:
                journal_lines.append({"account_id": account.id, "description": "Close expense reversal " + account.code,
                                      "debit": -balance, "credit": Decimal("0.00")})
    net_income = revenue_total - expense_total
    if net_income > 0:
        journal_lines.append({"account_id": retained.id, "description": "Transfer net income to retained earnings",
                              "debit": Decimal("0.00"), "credit": net_income})
    elif net_income < 0:
        journal_lines.append({"account_id": retained.id, "description": "Transfer net loss to retained earnings",
                              "debit": -net_income, "credit": Decimal("0.00")})
    return {
        "retained_earnings_account": {"id": retained.id, "code": retained.code, "name": retained.name},
        "revenue": revenue_total, "expenses": expense_total, "net_income": net_income,
        "lines": journal_lines,
    }


@router.get("/fiscal-periods/{period_id}/year-end-close-preview")
def accounting_year_end_close_preview(
    period_id: int,
    retained_earnings_account_id: int = Query(..., gt=0),
    membership=Depends(active_membership),
    db: Session = Depends(get_db),
):
    require_permission(membership, "read")
    period = db.query(AccountingFiscalPeriod).filter_by(
        id=period_id, organization_id=membership.organization_id
    ).first()
    if not period:
        raise HTTPException(404, "Fiscal period not found")
    if period.status != "open":
        raise HTTPException(409, "Year-end preview requires an open fiscal period")
    calculation = _year_end_close_calculation(db, membership, period, retained_earnings_account_id)
    checks = _accounting_period_close_check(db, membership.organization_id, period)
    return {
        "period_id": period.id, "period_code": period.code,
        "start_date": period.start_date.date().isoformat(), "end_date": period.end_date.date().isoformat(),
        "close_checks": checks, "ready_to_close": checks["ready_to_close"],
        "retained_earnings_account": calculation["retained_earnings_account"],
        "revenue": str(calculation["revenue"]), "expenses": str(calculation["expenses"]),
        "net_income": str(calculation["net_income"]),
        "journal_lines": [{"account_id": x["account_id"], "description": x["description"],
                           "debit": str(x["debit"]), "credit": str(x["credit"])}
                          for x in calculation["lines"]],
        "requires_confirmation": period.code,
    }


@router.post("/fiscal-periods/{period_id}/year-end-close")
def post_accounting_year_end_close(
    period_id: int,
    payload: AccountingYearEndCloseIn,
    membership=Depends(active_membership),
    user=Depends(current_user),
    db: Session = Depends(get_db),
):
    require_permission(membership, "manage")
    period = db.query(AccountingFiscalPeriod).filter_by(
        id=period_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not period:
        raise HTTPException(404, "Fiscal period not found")
    if period.status != "open":
        raise HTTPException(409, "Fiscal period is already closed")
    if payload.confirmation_code != period.code:
        raise HTTPException(422, "Fiscal period confirmation code does not match")
    checks = _accounting_period_close_check(db, membership.organization_id, period)
    if not checks["ready_to_close"]:
        raise HTTPException(409, detail={
            "message": "Fiscal period has unresolved close blockers",
            "period_id": period.id, "blockers": checks["blockers"], "checks": checks["checks"],
        })
    reference = "YEAR-END-CLOSE-" + str(period.id)
    duplicate = db.query(AccountingJournal).filter_by(
        organization_id=membership.organization_id, reference=reference, status="posted"
    ).first()
    if duplicate:
        raise HTTPException(409, "A year-end closing journal already exists for this fiscal period")
    calculation = _year_end_close_calculation(db, membership, period, payload.retained_earnings_account_id)
    journal = None
    if calculation["lines"]:
        journal = _accounting_make_journal(
            db, membership, user, period.end_date.date(), reference,
            "Fiscal year-end close " + period.code, calculation["lines"], None,
        )
    period.status = "closed"
    period.closed_by = user.id
    period.closed_at = datetime.now(timezone.utc)
    _audit(db, user.id, membership.organization_id, "accounting.period.year_end_closed",
           "accounting_period", period.id, reference)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Year-end close conflicted with another posting")
    return {
        "period_id": period.id, "period_code": period.code, "status": period.status,
        "journal_id": journal.id if journal else None,
        "journal_number": journal.journal_number if journal else None,
        "net_income": str(calculation["net_income"]), "closed_at": period.closed_at.isoformat(),
    }


@router.get("/industry-reconciliation")
def accounting_industry_reconciliation(
    start_date: date | None = None,
    end_date: date | None = None,
    membership=Depends(active_membership),
    db: Session = Depends(get_db),
):
    """Run shared ledger/subledger controls across industry workflows for one tenant."""
    require_permission(membership, "read")
    if start_date and end_date and end_date < start_date:
        raise HTTPException(422, "End date must not precede start date")

    allowed = branch_scope_ids(membership)
    journal_query = db.query(AccountingJournal).filter_by(
        organization_id=membership.organization_id, status="posted"
    )
    if start_date:
        journal_query = journal_query.filter(
            AccountingJournal.entry_date >= datetime.combine(start_date, time.min, tzinfo=timezone.utc)
        )
    if end_date:
        journal_query = journal_query.filter(
            AccountingJournal.entry_date <= datetime.combine(end_date, time.max, tzinfo=timezone.utc)
        )
    if allowed is not None:
        journal_query = journal_query.filter(AccountingJournal.branch_id.in_(allowed)) if allowed else journal_query.filter(False)
    journal_rows = journal_query.order_by(AccountingJournal.id).limit(10001).all()
    journals_truncated = len(journal_rows) > 10000
    journals = journal_rows[:10000]

    journal_ids = [row.id for row in journals]
    journal_totals = {}
    if journal_ids:
        journal_totals = {
            row[0]: (Decimal(row[1] or 0), Decimal(row[2] or 0))
            for row in db.query(
                AccountingJournalLine.journal_id,
                func.coalesce(func.sum(AccountingJournalLine.debit), 0),
                func.coalesce(func.sum(AccountingJournalLine.credit), 0),
            ).filter(
                AccountingJournalLine.organization_id == membership.organization_id,
                AccountingJournalLine.journal_id.in_(journal_ids),
            ).group_by(AccountingJournalLine.journal_id).all()
        }
    unbalanced_journals = []
    for journal in journals:
        debit, credit = journal_totals.get(journal.id, (Decimal("0.00"), Decimal("0.00")))
        if debit != credit or debit <= 0:
            unbalanced_journals.append({
                "journal_id": journal.id, "journal_number": journal.journal_number,
                "reference": journal.reference, "debit_total": str(debit),
                "credit_total": str(credit),
            })

    invoice_query = db.query(AccountingInvoice).filter(
        AccountingInvoice.organization_id == membership.organization_id,
        AccountingInvoice.status.in_(["posted", "partially_paid", "paid"]),
    )
    if start_date:
        invoice_query = invoice_query.filter(
            AccountingInvoice.issue_date >= datetime.combine(start_date, time.min, tzinfo=timezone.utc)
        )
    if end_date:
        invoice_query = invoice_query.filter(
            AccountingInvoice.issue_date <= datetime.combine(end_date, time.max, tzinfo=timezone.utc)
        )
    if allowed is not None:
        invoice_query = invoice_query.filter(AccountingInvoice.branch_id.in_(allowed)) if allowed else invoice_query.filter(False)
    invoice_rows = invoice_query.order_by(AccountingInvoice.id).limit(10001).all()
    invoices_truncated = len(invoice_rows) > 10000
    invoices = invoice_rows[:10000]
    invoice_ids = [row.id for row in invoices]
    payment_totals = {}
    payment_mismatches = []
    payment_rows = db.query(
        AccountingInvoicePayment, AccountingInvoice, AccountingJournal,
    ).join(
        AccountingInvoice,
        AccountingInvoice.id == AccountingInvoicePayment.invoice_id,
    ).join(
        AccountingJournal,
        AccountingJournal.id == AccountingInvoicePayment.journal_id,
    ).filter(
        AccountingInvoicePayment.organization_id == membership.organization_id,
        AccountingInvoice.organization_id == membership.organization_id,
        AccountingJournal.organization_id == membership.organization_id,
        AccountingInvoicePayment.invoice_id.in_(invoice_ids or [-1]),
    ).order_by(AccountingInvoicePayment.id).limit(10001).all()
    payments_truncated = len(payment_rows) > 10000
    payment_rows = payment_rows[:10000]
    for payment, payment_invoice, payment_journal in payment_rows:
        if allowed is not None and payment_invoice.branch_id not in allowed:
            continue
        payment_totals[payment.invoice_id] = payment_totals.get(
            payment.invoice_id, Decimal("0.00")
        ) + Decimal(payment.amount)
        payment_lines = db.query(AccountingJournalLine).filter_by(
            organization_id=membership.organization_id, journal_id=payment.journal_id
        ).all()
        payment_account = db.query(AccountingAccount).filter_by(
            id=payment.payment_account_id, organization_id=membership.organization_id
        ).first()
        account_debit = sum((Decimal(line.debit) for line in payment_lines
                             if line.account_id == payment.payment_account_id), Decimal("0.00"))
        account_credit = sum((Decimal(line.credit) for line in payment_lines
                              if line.account_id == payment.payment_account_id), Decimal("0.00"))
        expected_leg = (
            account_debit == Decimal(payment.amount) and account_credit == 0
            if payment_invoice.invoice_type == "receivable"
            else account_credit == Decimal(payment.amount) and account_debit == 0
        )
        if (payment_journal.status != "posted"
                or payment_journal.branch_id != payment_invoice.branch_id
                or payment_journal.entry_date.date() != payment.payment_date.date()
                or not payment_account or payment_account.account_type != "asset"
                or not expected_leg
                or any(line.branch_id != payment_invoice.branch_id for line in payment_lines)):
            payment_mismatches.append({
                "payment_id": payment.id, "invoice_id": payment.invoice_id,
                "journal_id": payment.journal_id, "issue": "payment_journal_source_mismatch",
            })
    # Refunds reduce the invoice's net settled amount. Comparing amount_paid
    # with gross receipts alone incorrectly reports every valid refund as drift.
    refund_rows = db.query(AccountingRefund, AccountingCreditNote, AccountingInvoice).join(
        AccountingCreditNote,
        AccountingCreditNote.id == AccountingRefund.credit_note_id,
    ).join(
        AccountingInvoice,
        AccountingInvoice.id == AccountingRefund.invoice_id,
    ).filter(
        AccountingRefund.organization_id == membership.organization_id,
        AccountingCreditNote.organization_id == membership.organization_id,
        AccountingInvoice.organization_id == membership.organization_id,
        AccountingRefund.invoice_id.in_(invoice_ids or [-1]),
    ).order_by(AccountingRefund.id).limit(10001).all()
    refunds_truncated = len(refund_rows) > 10000
    refund_rows = refund_rows[:10000]
    refund_totals = {}
    refund_note_totals = {}
    refund_mismatches = []
    refund_notes = {}
    for refund, credit_note, refund_invoice in refund_rows:
        if allowed is not None and refund_invoice.branch_id not in allowed:
            # Never include a cross-branch record in a branch-scoped report.
            continue
        refund_totals[refund.invoice_id] = refund_totals.get(
            refund.invoice_id, Decimal("0.00")
        ) + Decimal(refund.amount)
        refund_note_totals[refund.credit_note_id] = refund_note_totals.get(
            refund.credit_note_id, Decimal("0.00")
        ) + Decimal(refund.amount)
        refund_notes[refund.credit_note_id] = credit_note
        credit_note_journal = db.query(AccountingJournal).filter_by(
            id=credit_note.journal_id, organization_id=membership.organization_id
        ).first() if credit_note.journal_id else None
        credit_note_lines = db.query(AccountingJournalLine).filter_by(
            organization_id=membership.organization_id,
            journal_id=credit_note.journal_id,
        ).all() if credit_note.journal_id else []
        credit_note_debit = sum((Decimal(line.debit) for line in credit_note_lines), Decimal("0.00"))
        credit_note_credit = sum((Decimal(line.credit) for line in credit_note_lines), Decimal("0.00"))
        if (credit_note.invoice_id != refund.invoice_id or credit_note.status != "posted"
                or not credit_note_journal or credit_note_journal.status != "posted"
                or credit_note.branch_id != refund_invoice.branch_id
                or credit_note_journal.branch_id != refund_invoice.branch_id
                or credit_note_debit <= 0 or credit_note_debit != credit_note_credit
                or credit_note_debit != Decimal(credit_note.total)
                or any(line.branch_id != refund_invoice.branch_id for line in credit_note_lines)):
            refund_mismatches.append({
                "refund_id": refund.id, "issue": "credit_note_source_missing_or_mismatched"
            })
        journal = db.query(AccountingJournal).filter_by(
            id=refund.journal_id, organization_id=membership.organization_id
        ).first()
        lines = db.query(AccountingJournalLine).filter_by(
            organization_id=membership.organization_id, journal_id=refund.journal_id
        ).all()
        payment_account = db.query(AccountingAccount).filter_by(
            id=refund.payment_account_id, organization_id=membership.organization_id
        ).first()
        debit = sum((Decimal(row.debit) for row in lines), Decimal("0.00"))
        credit = sum((Decimal(row.credit) for row in lines), Decimal("0.00"))
        cash_debit = sum((Decimal(row.debit) for row in lines
                          if row.account_id == refund.payment_account_id), Decimal("0.00"))
        cash_credit = sum((Decimal(row.credit) for row in lines
                           if row.account_id == refund.payment_account_id), Decimal("0.00"))
        expected_cash = (
            (cash_credit == Decimal(refund.amount) and cash_debit == 0)
            if refund_invoice.invoice_type == "receivable"
            else (cash_debit == Decimal(refund.amount) and cash_credit == 0)
        )
        if (not journal or journal.status != "posted" or debit <= 0 or debit != credit
                or debit != Decimal(refund.amount) or not expected_cash
                or not payment_account or payment_account.account_type != "asset"
                or journal.branch_id != refund_invoice.branch_id
                or any(line.branch_id != refund_invoice.branch_id for line in lines)
                or journal.entry_date.date() != refund.refund_date.date()):
            refund_mismatches.append({
                "refund_id": refund.id, "journal_id": refund.journal_id,
                "issue": "refund_journal_or_cash_leg_mismatch",
            })
    for note_id, total_refunded in refund_note_totals.items():
        note = refund_notes.get(note_id)
        if note and total_refunded > Decimal(note.total):
            refund_mismatches.append({
                "credit_note_id": note_id, "issue": "refunds_exceed_credit_note_total"
            })

    invoice_payment_mismatches = []
    for invoice in invoices:
        recorded = Decimal(invoice.amount_paid or 0)
        gross_receipts = payment_totals.get(invoice.id, Decimal("0.00"))
        refunded = refund_totals.get(invoice.id, Decimal("0.00"))
        evidenced = _net_settled_amount(gross_receipts, refunded)
        if recorded != evidenced or recorded < 0 or recorded > Decimal(invoice.total):
            invoice_payment_mismatches.append({
                "invoice_id": invoice.id, "invoice_number": invoice.invoice_number,
                "recorded_amount_paid": str(recorded),
                "posted_payment_total": str(gross_receipts),
                "posted_refund_total": str(refunded),
                "net_settled_total": str(evidenced),
                "invoice_total": str(invoice.total),
            })

    source_invoice_query = db.query(ProcurementSupplierInvoice).filter(
        ProcurementSupplierInvoice.organization_id == membership.organization_id,
        ProcurementSupplierInvoice.status == "accounted",
    )
    if start_date:
        source_invoice_query = source_invoice_query.filter(
            ProcurementSupplierInvoice.invoice_date >= datetime.combine(start_date, time.min, tzinfo=timezone.utc)
        )
    if end_date:
        source_invoice_query = source_invoice_query.filter(
            ProcurementSupplierInvoice.invoice_date <= datetime.combine(end_date, time.max, tzinfo=timezone.utc)
        )
    if allowed is not None:
        source_invoice_query = source_invoice_query.join(
            ProcurementPurchaseOrder,
            ProcurementPurchaseOrder.id == ProcurementSupplierInvoice.purchase_order_id,
        ).filter(ProcurementPurchaseOrder.branch_id.in_(allowed)) if allowed else source_invoice_query.filter(False)
    source_invoice_rows = source_invoice_query.order_by(ProcurementSupplierInvoice.id).limit(10001).all()
    source_invoices_truncated = len(source_invoice_rows) > 10000
    source_invoices = source_invoice_rows[:10000]
    source_po_ids = {row.purchase_order_id for row in source_invoices}
    source_po_branches = {
        row.id: row.branch_id
        for row in db.query(ProcurementPurchaseOrder).filter(
            ProcurementPurchaseOrder.organization_id == membership.organization_id,
            ProcurementPurchaseOrder.id.in_(source_po_ids),
        ).all()
    } if source_po_ids else {}
    procurement_link_rows = db.query(AccountingProcurementLink).filter(
        AccountingProcurementLink.organization_id == membership.organization_id,
        AccountingProcurementLink.procurement_invoice_id.in_(
            [row.id for row in source_invoices] or [-1]
        ),
    ).order_by(AccountingProcurementLink.id).limit(10001).all()
    procurement_links_truncated = len(procurement_link_rows) > 10000
    procurement_links = {
        row.procurement_invoice_id: row for row in procurement_link_rows[:10000]
    }
    procurement_ap_mismatches = []
    for source in source_invoices:
        link = procurement_links.get(source.id)
        ap = db.query(AccountingInvoice).filter_by(
            id=link.accounting_invoice_id, organization_id=membership.organization_id
        ).first() if link else None
        expected = Decimal(source.subtotal) + Decimal(source.tax_total)
        expected_branch_id = source_po_branches.get(source.purchase_order_id)
        ap_journal = db.query(AccountingJournal).filter_by(
            id=ap.journal_id, organization_id=membership.organization_id
        ).first() if ap and ap.journal_id else None
        ap_lines = db.query(AccountingJournalLine).filter_by(
            organization_id=membership.organization_id, journal_id=ap.journal_id
        ).all() if ap and ap.journal_id else []
        ap_debit = sum((Decimal(line.debit) for line in ap_lines), Decimal("0.00"))
        ap_credit = sum((Decimal(line.credit) for line in ap_lines), Decimal("0.00"))
        if (not ap or ap.invoice_type != "payable" or ap.supplier_id != source.supplier_id
                or ap.branch_id != expected_branch_id or Decimal(ap.total) != expected
                or ap.status not in ("posted", "partially_paid", "paid")
                or not ap_journal or ap_journal.status != "posted"
                or ap_journal.branch_id != expected_branch_id
                or ap_debit <= 0 or ap_debit != ap_credit or ap_debit != expected
                or any(line.branch_id != expected_branch_id for line in ap_lines)):
            procurement_ap_mismatches.append({
                "supplier_invoice_id": source.id, "invoice_number": source.invoice_number,
                "expected_ap_total": str(expected), "accounting_invoice_id": ap.id if ap else None,
                "actual_ap_total": str(ap.total) if ap else None,
            })

    bank_query = db.query(AccountingBankStatementLine).filter_by(
        organization_id=membership.organization_id
    ).filter(AccountingBankStatementLine.matched_journal_line_id.is_(None))
    if start_date:
        bank_query = bank_query.filter(
            AccountingBankStatementLine.transaction_date >= datetime.combine(start_date, time.min, tzinfo=timezone.utc)
        )
    if end_date:
        bank_query = bank_query.filter(
            AccountingBankStatementLine.transaction_date <= datetime.combine(end_date, time.max, tzinfo=timezone.utc)
        )
    if allowed is not None:
        from app.core.models import AccountingBankStatement
        bank_query = bank_query.join(
            AccountingBankStatement,
            AccountingBankStatement.id == AccountingBankStatementLine.statement_id,
        ).filter(AccountingBankStatement.branch_id.in_(allowed)) if allowed else bank_query.filter(False)
    unmatched_bank_lines = bank_query.count()

    # Verify every FX subledger record against its posted journal and its
    # immutable rate/position snapshot; a balanced but unrelated journal is not enough.
    fx_checks = {}
    fx_mismatches = []
    fx_truncated = []
    fx_families = (
        ("postings", AccountingFxPosting),
        ("revaluations", AccountingFxRevaluation),
        ("settlements", AccountingFxSettlement),
    )
    for family, model in fx_families:
        query = db.query(model).filter_by(organization_id=membership.organization_id)
        fx_rows_raw = query.order_by(model.id).limit(10001).all()
        if len(fx_rows_raw) > 10000:
            fx_truncated.append(family)
        fx_rows = fx_rows_raw[:10000]
        checked = 0
        family_mismatches = []
        for record in fx_rows:
            journal = db.query(AccountingJournal).filter_by(
                id=record.journal_id, organization_id=membership.organization_id
            ).first()
            if not journal:
                if allowed is None:
                    family_mismatches.append({"id": record.id, "issue": "journal_missing"})
                continue
            if allowed is not None and journal.branch_id not in allowed:
                continue
            record_date = record.valuation_date if family == "revaluations" else journal.entry_date
            if start_date and record_date.date() < start_date:
                continue
            if end_date and record_date.date() > end_date:
                continue
            checked += 1
            if family == "postings":
                rate = db.query(AccountingFxRate).filter_by(
                    id=record.rate_id, organization_id=membership.organization_id
                ).first()
                if not rate or rate.currency != record.currency or Decimal(rate.units_per_base) <= 0:
                    family_mismatches.append({"id": record.id, "issue": "rate_source_missing_or_mismatched"})
                    continue
                expected_base = (Decimal(record.foreign_amount) / Decimal(rate.units_per_base)).quantize(
                    CENT, rounding=ROUND_HALF_UP
                )
                if (expected_base != Decimal(record.base_amount)
                        or rate.rate_date > journal.entry_date):
                    family_mismatches.append({"id": record.id, "issue": "base_amount_or_rate_date_mismatch"})
                expected_total = record.base_amount
            elif family == "revaluations":
                if (Decimal(record.closing_rate) <= 0
                        or not str(record.closing_rate_source).strip()):
                    family_mismatches.append({"id": record.id, "issue": "closing_rate_evidence_missing"})
                snapshot_gain = Decimal("0.00")
                snapshot_loss = Decimal("0.00")
                snapshot_ids = []
                snapshot_invalid = False
                for position in (record.position_snapshot or []):
                    try:
                        account_id = int(position["account_id"])
                        position_type = position["position_type"]
                        foreign_balance = Decimal(str(position["foreign_balance"]))
                        carrying = Decimal(str(position["carrying_base_amount"]))
                        closing_base = Decimal(str(position["closing_base_amount"]))
                        difference = Decimal(str(position["difference"]))
                        expected_closing = (foreign_balance / Decimal(record.closing_rate)).quantize(
                            CENT, rounding=ROUND_HALF_UP
                        )
                        if (position_type not in ("asset", "liability") or foreign_balance <= 0
                                or expected_closing != closing_base
                                or closing_base - carrying != difference):
                            snapshot_invalid = True
                        snapshot_ids.append(account_id)
                        gain = ((difference > 0 and position_type == "asset")
                                or (difference < 0 and position_type == "liability"))
                        if difference:
                            if gain:
                                snapshot_gain += abs(difference)
                            else:
                                snapshot_loss += abs(difference)
                    except (KeyError, TypeError, ValueError, ArithmeticError):
                        snapshot_invalid = True
                if (snapshot_invalid or len(snapshot_ids) != len(set(snapshot_ids))
                        or snapshot_gain != Decimal(record.total_gain)
                        or snapshot_loss != Decimal(record.total_loss)):
                    family_mismatches.append({"id": record.id, "issue": "position_snapshot_gain_loss_mismatch"})
                snapshot_accounts = db.query(AccountingAccount).filter(
                    AccountingAccount.organization_id == membership.organization_id,
                    AccountingAccount.id.in_(snapshot_ids or [-1]),
                ).all()
                snapshot_account_types = {row.id: row.account_type for row in snapshot_accounts}
                if len(snapshot_account_types) != len(snapshot_ids) or any(
                    snapshot_account_types.get(position["account_id"]) != (
                        "asset" if position["position_type"] == "asset" else "liability"
                    ) for position in (record.position_snapshot or [])
                    if isinstance(position, dict) and "account_id" in position and "position_type" in position
                ):
                    family_mismatches.append({"id": record.id, "issue": "position_snapshot_account_mismatch"})
                expected_total = Decimal(record.total_gain) + Decimal(record.total_loss)
            else:
                if Decimal(record.settlement_rate) <= 0:
                    family_mismatches.append({"id": record.id, "issue": "settlement_rate_invalid"})
                    continue
                if record.position_type not in ("asset", "liability"):
                    family_mismatches.append({"id": record.id, "issue": "settlement_position_type_invalid"})
                    continue
                calculated_settlement = (
                    Decimal(record.foreign_amount) / Decimal(record.settlement_rate)
                ).quantize(CENT, rounding=ROUND_HALF_UP)
                difference = calculated_settlement - Decimal(record.carrying_base_amount)
                gain = ((difference > 0 and record.position_type == "asset")
                        or (difference < 0 and record.position_type == "liability"))
                loss = ((difference < 0 and record.position_type == "asset")
                        or (difference > 0 and record.position_type == "liability"))
                expected_gain = abs(difference) if gain else Decimal("0.00")
                expected_loss = abs(difference) if loss else Decimal("0.00")
                if (calculated_settlement != Decimal(record.settlement_base_amount)
                        or expected_gain != Decimal(record.realized_gain)
                        or expected_loss != Decimal(record.realized_loss)):
                    family_mismatches.append({"id": record.id, "issue": "settlement_rate_or_realized_fx_mismatch"})
                expected_total = max(
                    Decimal(record.settlement_base_amount),
                    Decimal(record.carrying_base_amount),
                )
                if (Decimal(record.settlement_rate) <= 0
                        or not str(record.settlement_rate_source).strip()):
                    family_mismatches.append({"id": record.id, "issue": "settlement_rate_evidence_missing"})
            expected_reference = (
                record.reference if family in ("postings", "settlements")
                else f"FX-REVAL-{record.currency}-{record.valuation_date.date().isoformat()}"
            )
            expected_date = (
                record.valuation_date.date() if family == "revaluations"
                else journal.entry_date.date()
            )
            journal_issues, checked_journal = _fx_journal_evidence(
                db, membership.organization_id, record.journal_id, expected_total,
                allowed, expected_reference, expected_date
            )
            if journal_issues:
                family_mismatches.append({
                    "id": record.id, "journal_id": record.journal_id,
                    "issue": "journal_evidence_mismatch", "details": journal_issues,
                })
        fx_checks[family] = {"checked": checked, "mismatches": family_mismatches}
        fx_mismatches.extend(
            {"family": family, **item} for item in family_mismatches
        )

    # Validate every imported statement's arithmetic and every claimed match
    # against the exact posted bank-account journal leg.
    statement_query = db.query(AccountingBankStatement).filter(
        AccountingBankStatement.organization_id == membership.organization_id
    )
    if start_date:
        statement_query = statement_query.filter(
            AccountingBankStatement.end_date >= datetime.combine(start_date, time.min, tzinfo=timezone.utc)
        )
    if end_date:
        statement_query = statement_query.filter(
            AccountingBankStatement.start_date <= datetime.combine(end_date, time.max, tzinfo=timezone.utc)
        )
    if allowed is not None:
        statement_query = statement_query.filter(
            AccountingBankStatement.branch_id.in_(allowed)
        ) if allowed else statement_query.filter(False)
    statement_rows = statement_query.order_by(AccountingBankStatement.id).limit(10001).all()
    statements_truncated = len(statement_rows) > 10000
    statements = statement_rows[:10000]
    statement_ids = [row.id for row in statements]
    bank_line_query = db.query(
        AccountingBankStatementLine, AccountingBankStatement,
        AccountingJournalLine, AccountingJournal,
    ).join(
        AccountingBankStatement,
        AccountingBankStatement.id == AccountingBankStatementLine.statement_id,
    ).outerjoin(
        AccountingJournalLine,
        AccountingJournalLine.id == AccountingBankStatementLine.matched_journal_line_id,
    ).outerjoin(
        AccountingJournal,
        AccountingJournal.id == AccountingJournalLine.journal_id,
    ).filter(
        AccountingBankStatementLine.organization_id == membership.organization_id,
        AccountingBankStatement.organization_id == membership.organization_id,
        AccountingBankStatementLine.statement_id.in_(statement_ids or [-1]),
    )
    bank_line_rows = bank_line_query.order_by(
        AccountingBankStatementLine.id
    ).limit(10001).all()
    bank_lines_truncated = len(bank_line_rows) > 10000
    bank_line_rows = bank_line_rows[:10000]
    bank_statement_mismatches = []
    statement_line_totals = {}
    for bank_line, statement, journal_line, journal in bank_line_rows:
        statement_line_totals[statement.id] = statement_line_totals.get(
            statement.id, Decimal("0.00")
        ) + Decimal(bank_line.amount)
        if (bank_line.bank_account_id != statement.bank_account_id
                or bank_line.transaction_date < statement.start_date
                or bank_line.transaction_date > statement.end_date):
            bank_statement_mismatches.append({
                "statement_id": statement.id, "line_id": bank_line.id,
                "issue": "statement_account_or_transaction_date_mismatch",
            })
        if bank_line.matched_journal_line_id is not None:
            movement = (
                Decimal(journal_line.debit) - Decimal(journal_line.credit)
                if journal_line else None
            )
            if (not journal_line or not journal or journal.status != "posted"
                    or journal.organization_id != membership.organization_id
                    or journal_line.organization_id != membership.organization_id
                    or journal_line.account_id != statement.bank_account_id
                    or journal_line.branch_id != journal.branch_id
                    or (statement.branch_id is not None
                        and (journal.branch_id != statement.branch_id
                             or journal_line.branch_id != statement.branch_id))
                    or journal.entry_date < statement.start_date
                    or journal.entry_date > statement.end_date
                    or movement != Decimal(bank_line.amount)
                    or bank_line.matched_by is None or bank_line.matched_at is None):
                bank_statement_mismatches.append({
                    "statement_id": statement.id, "line_id": bank_line.id,
                    "journal_line_id": bank_line.matched_journal_line_id,
                    "issue": "matched_bank_line_evidence_mismatch",
                })
    for statement in statements:
        bank_account = db.query(AccountingAccount).filter_by(
            id=statement.bank_account_id, organization_id=membership.organization_id
        ).first()
        if (not bank_account or bank_account.account_type != "asset"
                or statement.start_date > statement.end_date
                or statement.status not in ("draft", "reconciled")):
            bank_statement_mismatches.append({
                "statement_id": statement.id, "issue": "statement_header_or_bank_account_invalid",
            })
        movement_total = statement_line_totals.get(statement.id, Decimal("0.00"))
        if Decimal(statement.opening_balance) + movement_total != Decimal(statement.closing_balance):
            bank_statement_mismatches.append({
                "statement_id": statement.id, "issue": "statement_opening_movement_closing_mismatch",
                "expected_closing_balance": str(Decimal(statement.opening_balance) + movement_total),
                "recorded_closing_balance": str(statement.closing_balance),
            })
        statement_lines = [row[0] for row in bank_line_rows if row[0].statement_id == statement.id]
        if statement.status == "reconciled" and (
            not statement_lines or any(line.matched_journal_line_id is None for line in statement_lines)
        ):
            bank_statement_mismatches.append({
                "statement_id": statement.id, "issue": "reconciled_statement_has_unmatched_or_no_lines",
            })

    blockers = []
    truncated_scans = [
        name for name, truncated in (
            ("posted_journals", journals_truncated),
            ("posted_invoices", invoices_truncated),
            ("procurement_supplier_invoices", source_invoices_truncated),
            ("accounting_procurement_links", procurement_links_truncated),
            ("accounting_invoice_payments", payments_truncated),
            ("accounting_refunds", refunds_truncated),
            ("bank_statements", statements_truncated),
            ("bank_statement_lines", bank_lines_truncated),
        ) if truncated
    ]
    if truncated_scans:
        blockers.append({
            "check": "reconciliation_scan_limit",
            "status": "incomplete",
            "scans": truncated_scans,
            "limit": 10000,
        })
    if unbalanced_journals:
        blockers.append({"check": "posted_journal_balance", "count": len(unbalanced_journals)})
    if fx_truncated:
        blockers.append({"check": "fx_reconciliation_scan_limit", "families": fx_truncated})
    if fx_mismatches:
        blockers.append({"check": "fx_source_to_gl", "count": len(fx_mismatches)})
    if invoice_payment_mismatches or payment_mismatches:
        blockers.append({"check": "invoice_payment_subledger", "count": len(invoice_payment_mismatches) + len(payment_mismatches)})
    if refund_mismatches:
        blockers.append({"check": "credit_note_refund_reconciliation", "count": len(refund_mismatches)})
    if bank_statement_mismatches:
        blockers.append({"check": "bank_statement_ledger_evidence", "count": len(bank_statement_mismatches)})
    if procurement_ap_mismatches:
        blockers.append({"check": "procurement_ap_integration", "count": len(procurement_ap_mismatches)})
    if unmatched_bank_lines:
        blockers.append({"check": "bank_statement_matching", "count": unmatched_bank_lines})

    # Do not report a green cross-industry close while any operational source
    # family lacks an immutable source-to-ledger reconciliation adapter.
    industry_source_adapters = industry_source_reconciliation_status()
    blockers.append({
        "check": "industry_source_reconciliation_adapters",
        "count": len(industry_source_adapters),
        "status": "incomplete",
    })
    return {
        "organization_id": membership.organization_id,
        "period": {"start_date": start_date.isoformat() if start_date else None,
                   "end_date": end_date.isoformat() if end_date else None},
        "checks": {
            "posted_journals": {"checked": len(journals), "unbalanced": unbalanced_journals},
            "fx_source_to_gl": fx_checks,
            "posted_invoice_payment_subledgers": {
                "checked": len(invoices), "mismatches": invoice_payment_mismatches,
                "refunds_checked": len(refund_rows), "refund_mismatches": refund_mismatches,
                "payments_checked": len(payment_rows), "payment_mismatches": payment_mismatches,
            },
            "procurement_ap_integrations": {
                "checked": len(source_invoices), "links_checked": len(procurement_links),
                "mismatches": procurement_ap_mismatches,
            },
            "bank_statement_lines": {
                "unmatched": unmatched_bank_lines, "statements_checked": len(statements),
                "lines_checked": len(bank_line_rows), "mismatches": bank_statement_mismatches,
            },
            "industry_source_reconciliation": industry_source_adapters,
        },
        "blockers": blockers,
        "ready": not blockers,
        "limitations": [
            "This shared control verifies the common accounting ledger, net invoice receipts after refunds, procurement AP links, statement arithmetic and matched bank-ledger evidence.",
            "Industry source reconciliation is an explicit blocking gate until every listed source family has an immutable source-to-ledger adapter and acceptance tests.",
            "A clean result is not a substitute for PostgreSQL tenant-isolation tests or provider settlement confirmation.",
        ],
    }
