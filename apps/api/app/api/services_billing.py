"""Service quotation conversion and recurring AR invoice generation."""
import calendar
from datetime import date, datetime, timezone, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.schemas import AccountingInvoicePaymentIn
from app.core.models import (
    AccountingAccount, AccountingBankStatementLine, AccountingBankMatchAllocation, AccountingInvoice, AccountingInvoiceLine, AccountingInvoicePayment,
    AccountingJournal, AccountingJournalLine, AuditEvent, CRMContact, Organization, Record, User,
)
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.core.authorization import require_permission, can_access_branch
from app.api.industry_workflows import _assert_industry_branch, _validate_initial_linked_relationship
from app.api.routes import _accounting_get_accounts, _accounting_make_journal, record_accounting_invoice_payment

router = APIRouter(prefix="/api/v1/services", tags=["services billing"])
CENT = Decimal("0.01")


def _money(value):
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def _month_after(value: date, months: int) -> date:
    month_index = value.month - 1 + months
    year = value.year + month_index // 12
    month = month_index % 12 + 1
    return date(year, month, min(value.day, calendar.monthrange(year, month)[1]))


def _record(db, membership, record_id, kind):
    row = db.query(Record).filter_by(
        id=record_id, organization_id=membership.organization_id,
        module_key="industry_operations", record_type=f"services.{kind}",
    ).with_for_update().first()
    if not row or (row.branch_id and not can_access_branch(membership, row.branch_id)):
        raise HTTPException(404, f"Service {kind.replace('_', ' ')} not found")
    _assert_industry_branch(membership, row.branch_id)
    return row


def _quotation_total(data):
    for key in ("total_amount", "total", "amount"):
        if data.get(key) not in (None, ""):
            return _money(data[key])
    lines = data.get("lines") or []
    total = Decimal("0")
    for line in lines:
        quantity = Decimal(str(line.get("quantity", "0")))
        unit_price = Decimal(str(line.get("unit_price", "0")))
        tax_rate = Decimal(str(line.get("tax_rate", "0")))
        subtotal = _money(quantity * unit_price)
        total += subtotal + _money(subtotal * tax_rate / Decimal("100"))
    return _money(total)


@router.post("/quotations/{quotation_id}/convert-to-contract", status_code=201)
def convert_service_quotation_to_contract(
    quotation_id: int, payload: dict = Body(default={}),
    membership=Depends(active_membership), user: User=Depends(current_user),
    db: Session=Depends(get_db),
):
    require_permission(membership, "create")
    quotation = _record(db, membership, quotation_id, "quotations")
    data = quotation.data or {}
    existing = db.query(Record).filter_by(
        organization_id=membership.organization_id, module_key="industry_operations",
        record_type="services.contracts", branch_id=quotation.branch_id,
    ).all()
    for contract in existing:
        if str((contract.data or {}).get("quotation_id")) == str(quotation.id):
            return {"contract_id": contract.id, "status": "already_converted"}
    if data.get("status") != "accepted":
        raise HTTPException(409, "Only an accepted service quotation can become a contract")
    try:
        contact_id = int(data.get("contact_id"))
    except (TypeError, ValueError):
        raise HTTPException(422, "Accepted service quotation must identify a CRM customer contact")
    contact = db.query(CRMContact).filter_by(
        id=contact_id, organization_id=membership.organization_id,
    ).first()
    if not contact or (contact.branch_id not in (None, quotation.branch_id)):
        raise HTTPException(404, "Service quotation customer contact not found in this branch")
    try:
        amount = _quotation_total(data)
    except (TypeError, ValueError, ArithmeticError):
        raise HTTPException(422, "Service quotation lines or total are invalid")
    if amount <= 0:
        raise HTTPException(422, "Service quotation must have a positive total")
    organization = db.query(Organization).filter_by(
        id=membership.organization_id, is_active=True,
    ).first()
    currency = str(data.get("currency") or (organization.currency if organization else "")).upper()
    if not organization or currency != organization.currency:
        raise HTTPException(422, "Service contract currency must match organization accounting currency")
    try:
        start_date = date.fromisoformat(str(payload.get("start_date") or date.today().isoformat()))
        end_date = date.fromisoformat(str(payload["end_date"])) if payload.get("end_date") else None
    except ValueError:
        raise HTTPException(422, "Contract dates must be valid ISO calendar dates")
    if end_date and end_date < start_date:
        raise HTTPException(422, "Contract end date cannot precede its start date")
    contract_data = {
        "status": "draft", "quotation_id": quotation.id, "contact_id": contact.id,
        "amount": str(amount), "currency": currency,
        "description": str(data.get("description") or data.get("title") or f"Service contract from quotation {quotation.id}")[:240],
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat() if end_date else None,
    }
    contract = Record(
        organization_id=membership.organization_id, module_key="industry_operations",
        record_type="services.contracts", data=contract_data,
        branch_id=quotation.branch_id, created_by=user.id,
    )
    db.add(contract)
    db.flush()
    _validate_initial_linked_relationship(db, membership, contract, "services", "contracts")
    quotation.data = {**data, "status": "converted", "contract_id": contract.id}
    quotation.updated_at = datetime.now(timezone.utc)
    db.add(AuditEvent(
        organization_id=membership.organization_id, actor_user_id=user.id,
        action="services.quotation.converted_to_contract", resource_type="services.contracts",
        resource_id=str(contract.id), detail=f"quotation_id={quotation.id};amount={amount}",
    ))
    db.commit()
    return {"contract_id": contract.id, "quotation_id": quotation.id, "status": "draft",
            "amount": str(amount), "currency": currency}


@router.post("/contracts/{contract_id}/recurring-billing", status_code=201)
def create_service_recurring_billing(
    contract_id: int, payload: dict = Body(...),
    membership=Depends(active_membership), user: User=Depends(current_user),
    db: Session=Depends(get_db),
):
    require_permission(membership, "create")
    contract = _record(db, membership, contract_id, "contracts")
    if (contract.data or {}).get("status") != "active":
        raise HTTPException(409, "Only an active service contract can be scheduled for recurring billing")
    data = contract.data or {}
    frequency = payload.get("frequency_months", 1)
    due_days = payload.get("due_days", 14)
    try:
        frequency, due_days = int(frequency), int(due_days)
        next_date = date.fromisoformat(str(payload.get("next_invoice_date")))
        amount = _money(payload.get("amount", data.get("amount")))
        contact_id = int(data.get("contact_id"))
        control_id = int(payload.get("control_account_id"))
        revenue_id = int(payload.get("revenue_account_id"))
        tax_rate = Decimal(str(payload.get("tax_rate", "0")))
        tax_account_id = int(payload["tax_account_id"]) if payload.get("tax_account_id") else None
    except (TypeError, ValueError, ArithmeticError):
        raise HTTPException(422, "Recurring billing requires valid amount, dates, customer and ledger accounts")
    if not 1 <= frequency <= 12 or not 0 <= due_days <= 90 or amount <= 0 or not 0 <= tax_rate <= 100:
        raise HTTPException(422, "Recurring billing frequency, due days, amount or tax rate is invalid")
    contract_data = contract.data or {}
    try:
        contract_start = date.fromisoformat(str(contract_data.get("start_date"))) if contract_data.get("start_date") else None
        contract_end = date.fromisoformat(str(contract_data.get("end_date"))) if contract_data.get("end_date") else None
    except ValueError:
        raise HTTPException(409, "Service contract term dates are invalid")
    if (contract_start and next_date < contract_start) or (contract_end and next_date > contract_end):
        raise HTTPException(422, "First recurring invoice date must fall within the service contract term")
    if tax_rate > 0 and not tax_account_id:
        raise HTTPException(422, "A tax liability account is required when recurring billing is taxable")
    if tax_rate == 0 and tax_account_id:
        raise HTTPException(422, "A tax account must be omitted when recurring billing is not taxable")
    organization = db.query(Organization).filter_by(id=membership.organization_id, is_active=True).first()
    contact = db.query(CRMContact).filter_by(
        id=contact_id, organization_id=membership.organization_id,
    ).first()
    if (not organization or data.get("currency") != organization.currency
            or not contact or contact.branch_id not in (None, contract.branch_id)):
        raise HTTPException(422, "Contract customer and currency must be valid for this branch")
    account_ids = {control_id, revenue_id}
    if tax_account_id:
        account_ids.add(tax_account_id)
    accounts = _accounting_get_accounts(db, membership.organization_id, account_ids)
    if accounts[control_id].account_type != "asset" or accounts[revenue_id].account_type != "revenue":
        raise HTTPException(422, "Recurring billing requires an asset receivable and revenue account")
    if tax_account_id and accounts[tax_account_id].account_type != "liability":
        raise HTTPException(422, "Recurring billing tax account must be a liability")
    if len(account_ids) != (3 if tax_account_id else 2):
        raise HTTPException(422, "Recurring billing ledger accounts must be distinct")
    existing_schedules = db.query(Record).filter_by(
        organization_id=membership.organization_id, module_key="industry_operations",
        record_type="services.recurring_billing", branch_id=contract.branch_id,
    ).with_for_update().all()
    if any(str((row.data or {}).get("contract_id")) == str(contract.id)
           and (row.data or {}).get("status") != "cancelled" for row in existing_schedules):
        raise HTTPException(409, "An active recurring billing schedule already exists for this contract")
    billing = Record(
        organization_id=membership.organization_id, module_key="industry_operations",
        record_type="services.recurring_billing",
        data={
            "status": "draft", "contract_id": contract.id, "contact_id": contact_id,
            "amount": str(amount), "currency": organization.currency,
            "frequency_months": frequency, "due_days": due_days,
            "next_invoice_date": next_date.isoformat(),
            "control_account_id": control_id, "revenue_account_id": revenue_id,
            "tax_rate": str(tax_rate), "tax_account_id": tax_account_id,
            "generated_invoices": [],
        },
        branch_id=contract.branch_id, created_by=user.id,
    )
    db.add(billing)
    db.flush()
    _validate_initial_linked_relationship(db, membership, billing, "services", "recurring_billing")
    db.add(AuditEvent(
        organization_id=membership.organization_id, actor_user_id=user.id,
        action="services.recurring_billing.created", resource_type="services.recurring_billing",
        resource_id=str(billing.id), detail=f"contract_id={contract.id};frequency_months={frequency}",
    ))
    db.commit()
    return {"recurring_billing_id": billing.id, "contract_id": contract.id, "status": "draft",
            "next_invoice_date": next_date.isoformat()}


@router.post("/recurring-billing/{billing_id}/generate-due-invoice")
def generate_service_recurring_invoice(
    billing_id: int, as_of: date | None = Query(default=None),
    membership=Depends(active_membership), user: User=Depends(current_user),
    db: Session=Depends(get_db),
):
    require_permission(membership, "create")
    # Serialize invoice generation for this schedule. The schedule is a JSON
    # Record, so a row lock is the database-level guard against two workers or
    # two administrators generating the same due invoice concurrently.
    billing = db.query(Record).filter_by(
        id=billing_id, organization_id=membership.organization_id,
        module_key="industry_operations", record_type="services.recurring_billing",
    ).with_for_update().first()
    if not billing:
        raise HTTPException(404, "Recurring billing schedule not found")
    data = dict(billing.data or {})
    if data.get("status") != "active":
        raise HTTPException(409, "Recurring billing schedule must be active")
    contract = db.query(Record).filter_by(
        id=data.get("contract_id"), organization_id=membership.organization_id,
        module_key="industry_operations", record_type="services.contracts",
        branch_id=billing.branch_id,
    ).with_for_update().first()
    if not contract or (contract.data or {}).get("status") != "active":
        raise HTTPException(409, "Recurring billing requires its linked active contract")
    try:
        due_date = date.fromisoformat(str(data.get("next_invoice_date")))
        amount = _money(data.get("amount"))
        frequency = int(data.get("frequency_months"))
        due_days = int(data.get("due_days", 14))
        contact_id = int(data.get("contact_id"))
        control_id = int(data.get("control_account_id"))
        revenue_id = int(data.get("revenue_account_id"))
        tax_rate = Decimal(str(data.get("tax_rate", "0")))
        tax_account_id = int(data["tax_account_id"]) if data.get("tax_account_id") else None
    except (TypeError, ValueError, ArithmeticError):
        raise HTTPException(409, "Recurring billing schedule is incomplete or invalid")
    if (not 1 <= frequency <= 12 or not 0 <= due_days <= 90 or amount <= 0
            or not Decimal("0") <= tax_rate <= Decimal("100")):
        raise HTTPException(409, "Recurring billing schedule values are invalid")
    if tax_rate > 0 and not tax_account_id:
        raise HTTPException(409, "Recurring billing tax account is missing")
    if tax_rate == 0 and tax_account_id:
        raise HTTPException(409, "Recurring billing tax mapping is invalid")
    if len({control_id, revenue_id, *([tax_account_id] if tax_account_id else [])}) != (3 if tax_account_id else 2):
        raise HTTPException(409, "Recurring billing ledger accounts must be distinct")
    contract_data = contract.data or {}
    try:
        contract_start = date.fromisoformat(str(contract_data.get("start_date"))) if contract_data.get("start_date") else None
        contract_end = date.fromisoformat(str(contract_data.get("end_date"))) if contract_data.get("end_date") else None
    except ValueError:
        raise HTTPException(409, "Service contract term dates are invalid")
    if contract_start and due_date < contract_start:
        raise HTTPException(409, "Recurring invoice date precedes the service contract term")
    if contract_end and due_date > contract_end:
        data["status"] = "cancelled"
        billing.data = data
        billing.updated_at = datetime.now(timezone.utc)
        db.commit()
        return {"status": "contract_expired", "next_invoice_date": due_date.isoformat()}
    cutoff = as_of or datetime.now(timezone.utc).date()
    if due_date > cutoff:
        return {"status": "not_due", "next_invoice_date": due_date.isoformat()}
    organization = db.query(Organization).filter_by(id=membership.organization_id, is_active=True).first()
    contact = db.query(CRMContact).filter_by(id=contact_id, organization_id=membership.organization_id).first()
    if (not organization or not contact or contact.branch_id not in (None, billing.branch_id)
            or data.get("currency") != organization.currency):
        raise HTTPException(409, "Recurring billing customer or currency is no longer valid")
    account_ids = {control_id, revenue_id}
    if tax_account_id:
        account_ids.add(tax_account_id)
    accounts = _accounting_get_accounts(db, membership.organization_id, account_ids)
    if accounts[control_id].account_type != "asset" or accounts[revenue_id].account_type != "revenue":
        raise HTTPException(409, "Recurring billing account mapping is invalid")
    if tax_account_id and accounts[tax_account_id].account_type != "liability":
        raise HTTPException(409, "Recurring billing tax mapping is invalid")
    subtotal = amount
    tax_amount = _money(subtotal * tax_rate / Decimal("100"))
    total = subtotal + tax_amount
    invoice_number = f"SRV-{billing.id}-{due_date:%Y%m%d}"
    existing = db.query(AccountingInvoice).filter_by(
        organization_id=membership.organization_id, invoice_number=invoice_number,
    ).first()
    if existing:
        raise HTTPException(409, "Invoice number already exists; reconcile schedule history before retrying")
    invoice = AccountingInvoice(
        organization_id=membership.organization_id, branch_id=billing.branch_id,
        invoice_type="receivable", contact_id=contact_id, supplier_id=None,
        crm_sales_order_id=None, invoice_number=invoice_number,
        issue_date=datetime.combine(due_date, datetime.min.time(), tzinfo=timezone.utc),
        due_date=datetime.combine(date.fromordinal(due_date.toordinal() + due_days), datetime.min.time(), tzinfo=timezone.utc),
        currency=organization.currency, control_account_id=control_id,
        subtotal=subtotal, tax_total=tax_amount, total=total, amount_paid=Decimal("0"),
        status="draft", created_by=user.id,
    )
    db.add(invoice)
    db.flush()
    description = f"Recurring service contract {contract.id}"
    db.add(AccountingInvoiceLine(
        organization_id=membership.organization_id, invoice_id=invoice.id,
        account_id=revenue_id, tax_account_id=tax_account_id,
        description=description, quantity=Decimal("1"), unit_price=subtotal,
        subtotal=subtotal, tax_rate=tax_rate, tax_amount=tax_amount, total=total,
    ))
    lines = [
        {"account_id": control_id, "description": "Accounts receivable " + invoice_number,
         "debit": total, "credit": Decimal("0")},
        {"account_id": revenue_id, "description": description,
         "debit": Decimal("0"), "credit": subtotal},
    ]
    if tax_amount:
        lines.append({"account_id": tax_account_id, "description": "Output tax " + invoice_number,
                      "debit": Decimal("0"), "credit": tax_amount})
    journal = _accounting_make_journal(
        db, membership, user, due_date, invoice_number,
        "Recurring service invoice " + invoice_number, lines, billing.branch_id,
    )
    invoice.status = "posted"
    invoice.journal_id = journal.id
    invoice.posted_by = user.id
    invoice.posted_at = datetime.now(timezone.utc)
    db.flush()
    generated = list(data.get("generated_invoices") or [])
    generated.append({"invoice_id": invoice.id, "invoice_number": invoice_number,
                      "issue_date": due_date.isoformat(), "journal_id": journal.id,
                      "amount": str(total)})
    data["generated_invoices"] = generated
    data["next_invoice_date"] = _month_after(due_date, frequency).isoformat()
    data["retry_attempts"] = 0
    data["next_retry_at"] = None
    data["last_error"] = ""
    data["retry_exhausted"] = False
    billing.data = data
    billing.updated_at = datetime.now(timezone.utc)
    db.add(AuditEvent(
        organization_id=membership.organization_id, actor_user_id=user.id,
        action="services.recurring_billing.invoice_generated", resource_type="accounting_invoice",
        resource_id=str(invoice.id),
        detail=f"billing_id={billing.id};contract_id={contract.id};journal_id={journal.id}",
    ))
    db.commit()
    return {"status": "generated", "invoice_id": invoice.id, "invoice_number": invoice_number,
            "journal_id": journal.id, "amount": str(total),
            "next_invoice_date": data["next_invoice_date"]}



@router.post("/recurring-billing/{billing_id}/retry")
def retry_service_recurring_invoice(
    billing_id: int, as_of: date | None = Query(default=None),
    membership=Depends(active_membership), user: User=Depends(current_user),
    db: Session=Depends(get_db),
):
    require_permission(membership, "manage")
    billing = db.query(Record).filter_by(
        id=billing_id, organization_id=membership.organization_id,
        module_key="industry_operations", record_type="services.recurring_billing",
    ).with_for_update().first()
    if not billing:
        raise HTTPException(404, "Recurring billing schedule not found")
    data = dict(billing.data or {})
    if data.get("status") != "active" or data.get("retry_exhausted"):
        raise HTTPException(409, "Recurring billing schedule is not eligible for automatic retry")
    now = datetime.now(timezone.utc)
    retry_at = data.get("next_retry_at")
    if retry_at:
        try:
            retry_at = datetime.fromisoformat(str(retry_at).replace("Z", "+00:00"))
            if retry_at.tzinfo is None:
                retry_at = retry_at.replace(tzinfo=timezone.utc)
        except ValueError:
            raise HTTPException(409, "Recurring billing retry timestamp is invalid")
        if retry_at > now:
            raise HTTPException(409, "Recurring invoice retry is not due yet")
    try:
        result = generate_service_recurring_invoice(
            billing_id, as_of=as_of, membership=membership, user=user, db=db,
        )
        if result.get("status") == "not_due":
            return result
        return result
    except HTTPException as exc:
        # Validation and state conflicts are deterministic. Retrying them would
        # hide a broken schedule behind a successful retry-scheduled response.
        db.rollback()
        if exc.status_code < 500:
            raise
        error_message = str(exc.detail)[:300]
    except Exception as exc:
        db.rollback()
        error_message = str(getattr(exc, "detail", "Recurring invoice generation failed"))[:300]

    billing = db.query(Record).filter_by(
        id=billing_id, organization_id=membership.organization_id,
        module_key="industry_operations", record_type="services.recurring_billing",
    ).with_for_update().first()
    if not billing:
        raise HTTPException(404, "Recurring billing schedule not found")
    data = dict(billing.data or {})
    attempts = int(data.get("retry_attempts", 0)) + 1
    delay_seconds = min(60 * (2 ** (attempts - 1)), 3600)
    retry_at = datetime.now(timezone.utc) + timedelta(seconds=delay_seconds)
    exhausted = attempts >= 5
    data.update(
        retry_attempts=attempts,
        next_retry_at=None if exhausted else retry_at.isoformat(),
        last_error=error_message,
        retry_exhausted=exhausted,
    )
    billing.data = data
    billing.updated_at = datetime.now(timezone.utc)
    db.add(AuditEvent(
        organization_id=membership.organization_id, actor_user_id=user.id,
        action="services.recurring_billing.retry_failed",
        resource_type="services.recurring_billing", resource_id=str(billing.id),
        detail=f"attempt={attempts};retry_at={retry_at.isoformat() if not exhausted else 'exhausted'}",
    ))
    db.commit()
    return {
        "status": "retry_exhausted" if exhausted else "retry_scheduled",
        "attempts": attempts,
        "next_retry_at": None if exhausted else retry_at.isoformat(),
        "error": data["last_error"],
    }


@router.get("/recurring-billing/{billing_id}/reconciliation")
def reconcile_service_recurring_billing(
    billing_id: int, membership=Depends(active_membership), db: Session=Depends(get_db),
):
    require_permission(membership, "read")
    billing = _record(db, membership, billing_id, "recurring_billing")
    data = billing.data or {}
    invoice_ids = [int(item["invoice_id"]) for item in data.get("generated_invoices", []) if item.get("invoice_id")]
    if not invoice_ids:
        return {"billing_id": billing.id, "status": "no_invoices", "invoices": [], "outstanding": "0.00"}
    invoices = db.query(AccountingInvoice).filter(
        AccountingInvoice.organization_id == membership.organization_id,
        AccountingInvoice.id.in_(invoice_ids),
        AccountingInvoice.branch_id == billing.branch_id,
    ).order_by(AccountingInvoice.id).all()
    by_id = {invoice.id: invoice for invoice in invoices}
    results = []
    outstanding = Decimal("0.00")
    reconciled = len(by_id) == len(set(invoice_ids))
    for invoice_id in invoice_ids:
        invoice = by_id.get(invoice_id)
        if not invoice:
            results.append({"invoice_id": invoice_id, "status": "missing"})
            reconciled = False
            continue
        payments = db.query(AccountingInvoicePayment).filter_by(
            organization_id=membership.organization_id, invoice_id=invoice.id,
        ).all()
        paid_from_allocations = sum((Decimal(str(payment.amount)) for payment in payments), Decimal("0"))
        paid_from_invoice = Decimal(str(invoice.amount_paid))
        balance = Decimal(str(invoice.total)) - paid_from_invoice
        outstanding += max(Decimal("0"), balance)
        journal = db.query(AccountingJournal).filter_by(
            id=invoice.journal_id, organization_id=membership.organization_id,
            branch_id=billing.branch_id, status="posted",
        ).first() if invoice.journal_id else None
        invoice_lines = db.query(AccountingInvoiceLine).filter_by(
            organization_id=membership.organization_id, invoice_id=invoice.id,
        ).all()
        journal_lines = db.query(AccountingJournalLine).filter_by(
            organization_id=membership.organization_id, journal_id=invoice.journal_id,
        ).all() if invoice.journal_id else []
        expected_accounts = {invoice.control_account_id: (Decimal(str(invoice.total)), Decimal("0.00"))}
        for invoice_line in invoice_lines:
            account_id = invoice_line.account_id
            debit, credit = expected_accounts.get(account_id, (Decimal("0.00"), Decimal("0.00")))
            expected_accounts[account_id] = (debit, credit + Decimal(str(invoice_line.subtotal)))
            if invoice_line.tax_account_id and Decimal(str(invoice_line.tax_amount)) > 0:
                debit, credit = expected_accounts.get(invoice_line.tax_account_id, (Decimal("0.00"), Decimal("0.00")))
                expected_accounts[invoice_line.tax_account_id] = (debit, credit + Decimal(str(invoice_line.tax_amount)))
        actual_accounts = {}
        for journal_line in journal_lines:
            debit, credit = actual_accounts.get(journal_line.account_id, (Decimal("0.00"), Decimal("0.00")))
            actual_accounts[journal_line.account_id] = (
                debit + Decimal(str(journal_line.debit)), credit + Decimal(str(journal_line.credit)),
            )
        invoice_journal_reconciled = bool(journal) and (
            journal.reference == invoice.invoice_number
            and journal.entry_date.date() == invoice.issue_date.date()
            and journal.branch_id == billing.branch_id
            and actual_accounts == expected_accounts
            and all(line.branch_id == billing.branch_id for line in journal_lines)
            and bool(journal_lines)
        )
        payment_journal_ids = [payment.journal_id for payment in payments]
        posted_payment_journals = db.query(AccountingJournal.id).filter(
            AccountingJournal.organization_id == membership.organization_id,
            AccountingJournal.branch_id == billing.branch_id,
            AccountingJournal.status == "posted",
            AccountingJournal.id.in_(payment_journal_ids or [-1]),
        ).all()
        payment_journals_reconciled = len(posted_payment_journals) == len(payments)
        expected_status = "paid" if paid_from_invoice == Decimal(str(invoice.total)) else (
            "partially_paid" if paid_from_invoice > 0 else "posted"
        )
        matches = (
            paid_from_allocations == paid_from_invoice
            and Decimal("0") <= paid_from_invoice <= Decimal(str(invoice.total))
            and invoice.status == expected_status and invoice_journal_reconciled
            and payment_journals_reconciled
        )
        reconciled = reconciled and matches
        results.append({
            "invoice_id": invoice.id, "invoice_number": invoice.invoice_number,
            "invoice_status": invoice.status, "total": str(invoice.total),
            "amount_paid": str(paid_from_invoice), "allocated_payments": str(paid_from_allocations),
            "outstanding": str(balance), "journal_id": invoice.journal_id,
            "journal_posted": bool(journal), "payment_journals_reconciled": payment_journals_reconciled,
            "reconciled": matches,
        })
    return {
        "billing_id": billing.id, "status": "reconciled" if reconciled else "exception",
        "currency": data.get("currency"), "outstanding": str(outstanding), "invoices": results,
    }


@router.post("/contracts/{contract_id}/amendments", status_code=201)
def create_service_contract_amendment(
    contract_id: int, payload: dict = Body(...),
    membership=Depends(active_membership), user: User=Depends(current_user),
    db: Session=Depends(get_db),
):
    require_permission(membership, "manage")
    contract = _record(db, membership, contract_id, "contracts")
    current = dict(contract.data or {})
    if current.get("status") != "active":
        raise HTTPException(409, "Only an active service contract can be amended")
    try:
        proposed_amount = _money(payload["amount"]) if payload.get("amount") not in (None, "") else None
        proposed_end = date.fromisoformat(str(payload["end_date"])) if payload.get("end_date") else None
    except (TypeError, ValueError, ArithmeticError):
        raise HTTPException(422, "Contract amendment amount or end date is invalid")
    if proposed_amount is not None and proposed_amount <= 0:
        raise HTTPException(422, "Amended contract amount must be positive")
    if proposed_end and current.get("start_date"):
        start = date.fromisoformat(str(current["start_date"]))
        if proposed_end < start:
            raise HTTPException(422, "Amended contract end date cannot precede its start date")
    if proposed_amount is None and proposed_end is None and not payload.get("description"):
        raise HTTPException(422, "Amendment must change the amount, end date or description")
    amendment_data = {
        "status": "draft", "contract_id": contract.id,
        "proposed_amount": str(proposed_amount) if proposed_amount is not None else None,
        "proposed_end_date": proposed_end.isoformat() if proposed_end else None,
        "proposed_description": str(payload.get("description") or "")[:240] or None,
        "reason": str(payload.get("reason") or "").strip()[:500],
        "requested_by": user.id, "requested_at": datetime.now(timezone.utc).isoformat(),
    }
    if len(amendment_data["reason"]) < 5:
        raise HTTPException(422, "A reason of at least five characters is required")
    amendment = Record(
        organization_id=membership.organization_id, module_key="industry_operations",
        record_type="services.contract_amendments", data=amendment_data,
        branch_id=contract.branch_id, created_by=user.id,
    )
    db.add(amendment)
    db.flush()
    _validate_initial_linked_relationship(db, membership, amendment, "services", "contract_amendments")
    db.add(AuditEvent(
        organization_id=membership.organization_id, actor_user_id=user.id,
        action="services.contract.amendment_requested", resource_type="services.contract_amendment",
        resource_id=str(amendment.id), detail=f"contract_id={contract.id};reason={amendment_data['reason']}",
    ))
    db.commit()
    return {"amendment_id": amendment.id, "contract_id": contract.id, "status": "draft"}


@router.post("/contract-amendments/{amendment_id}/decision")
def decide_service_contract_amendment(
    amendment_id: int, payload: dict = Body(...),
    membership=Depends(active_membership), user: User=Depends(current_user),
    db: Session=Depends(get_db),
):
    require_permission(membership, "manage")
    amendment = _record(db, membership, amendment_id, "contract_amendments")
    amendment_data = dict(amendment.data or {})
    if amendment_data.get("status") != "draft":
        raise HTTPException(409, "Only a pending contract amendment can be decided")
    decision = str(payload.get("decision") or "").lower()
    if decision not in {"approved", "rejected"}:
        raise HTTPException(422, "Amendment decision must be approved or rejected")
    if int(amendment_data.get("requested_by") or 0) == user.id:
        raise HTTPException(403, "The amendment requester cannot approve or reject their own amendment")
    contract = db.query(Record).filter_by(
        id=amendment_data.get("contract_id"), organization_id=membership.organization_id,
        module_key="industry_operations", record_type="services.contracts",
        branch_id=amendment.branch_id,
    ).with_for_update().first()
    if not contract or (contract.data or {}).get("status") != "active":
        raise HTTPException(409, "Amendment's service contract is no longer active")
    now = datetime.now(timezone.utc)
    if decision == "approved":
        contract_data = dict(contract.data or {})
        if amendment_data.get("proposed_amount") is not None:
            contract_data["amount"] = amendment_data["proposed_amount"]
        if amendment_data.get("proposed_end_date") is not None:
            contract_data["end_date"] = amendment_data["proposed_end_date"]
        if amendment_data.get("proposed_description"):
            contract_data["description"] = amendment_data["proposed_description"]
        history = list(contract_data.get("amendment_history") or [])
        history.append({
            "amendment_id": amendment.id, "approved_by": user.id,
            "approved_at": now.isoformat(), "reason": amendment_data["reason"],
            "changes": {
                "amount": amendment_data.get("proposed_amount"),
                "end_date": amendment_data.get("proposed_end_date"),
                "description": amendment_data.get("proposed_description"),
            },
        })
        contract_data["amendment_history"] = history
        contract.data = contract_data
        contract.updated_at = now
        schedules = db.query(Record).filter_by(
            organization_id=membership.organization_id, module_key="industry_operations",
            record_type="services.recurring_billing", branch_id=contract.branch_id,
        ).with_for_update().all()
        for schedule in schedules:
            schedule_data = dict(schedule.data or {})
            if str(schedule_data.get("contract_id")) == str(contract.id) and schedule_data.get("status") == "active":
                if amendment_data.get("proposed_amount") is not None:
                    schedule_data["amount"] = amendment_data["proposed_amount"]
                if amendment_data.get("proposed_end_date"):
                    next_invoice_date = date.fromisoformat(str(schedule_data.get("next_invoice_date")))
                    amended_end = date.fromisoformat(str(amendment_data["proposed_end_date"]))
                    if next_invoice_date > amended_end:
                        schedule_data.update(status="cancelled", retry_exhausted=True, next_retry_at=None)
                schedule.data = schedule_data
                schedule.updated_at = now
    amendment_data.update(status=decision, decided_by=user.id, decided_at=now.isoformat(),
                          decision_note=str(payload.get("note") or "").strip()[:500])
    amendment.data = amendment_data
    amendment.updated_at = now
    db.add(AuditEvent(
        organization_id=membership.organization_id, actor_user_id=user.id,
        action=f"services.contract.amendment_{decision}", resource_type="services.contract_amendment",
        resource_id=str(amendment.id), detail=f"contract_id={contract.id};decision={decision}",
    ))
    db.commit()
    return {"amendment_id": amendment.id, "contract_id": contract.id, "status": decision}


class ServiceWorkOrderInvoiceIn(BaseModel):
    invoice_number: str = Field(min_length=3, max_length=60)
    contact_id: int = Field(gt=0)
    issue_date: date
    due_date: date
    control_account_id: int = Field(gt=0)
    lines: list[dict] = Field(min_length=1, max_length=100)


@router.post("/{source_kind}/{source_id}/invoice", status_code=201)
def invoice_completed_service_work(
    source_kind: str, source_id: int, payload: ServiceWorkOrderInvoiceIn,
    membership=Depends(active_membership), user: User=Depends(current_user),
    db: Session=Depends(get_db),
):
    """Convert an independently completed job card/work order into a posted AR invoice."""
    require_permission(membership, "create")
    if source_kind not in {"job-cards", "work-orders"}:
        raise HTTPException(404, "Service invoice source must be a job card or work order")
    kind = "job_cards" if source_kind == "job-cards" else "work_orders"
    source = _record(db, membership, source_id, kind)
    source_data = dict(source.data or {})
    if source_data.get("status") != "completed":
        raise HTTPException(409, "Only completed and reviewed service work can be invoiced")
    linked_job_id = source_data.get("job_card_id") if kind == "work_orders" else None
    if linked_job_id:
        job = _record(db, membership, int(linked_job_id), "job_cards")
        if (job.data or {}).get("status") != "completed":
            raise HTTPException(409, "Linked job card must be independently reviewed and completed")
    if kind == "job_cards":
        linked_work_id = source_data.get("work_order_id")
        if linked_work_id:
            work = _record(db, membership, int(linked_work_id), "work_orders")
            if (work.data or {}).get("status") != "completed":
                raise HTTPException(409, "Linked work order must be completed before invoicing its job card")
    if source_data.get("accounting_invoice_id"):
        invoice = db.query(AccountingInvoice).filter_by(
            id=source_data["accounting_invoice_id"], organization_id=membership.organization_id,
            branch_id=source.branch_id,
        ).first()
        if not invoice or invoice.invoice_number != source_data.get("accounting_invoice_number"):
            raise HTTPException(409, "Existing service invoice link is invalid; reconcile before retrying")
        return {"status": "already_invoiced", "source_id": source.id,
                "invoice_id": invoice.id, "invoice_number": invoice.invoice_number}
    if payload.due_date < payload.issue_date:
        raise HTTPException(422, "Service invoice due date cannot precede its issue date")
    organization = db.query(Organization).filter_by(
        id=membership.organization_id, is_active=True,
    ).first()
    contact = db.query(CRMContact).filter_by(
        id=payload.contact_id, organization_id=membership.organization_id,
    ).first()
    if not organization or not contact or contact.branch_id not in (None, source.branch_id):
        raise HTTPException(422, "Service invoice customer must belong to this organization and branch")
    if source_data.get("contact_id") and str(source_data["contact_id"]) != str(contact.id):
        raise HTTPException(409, "Invoice customer must match the customer recorded on the service work")
    try:
        control = payload.control_account_id
        account_ids = {control}
        prepared = []
        subtotal_total = Decimal("0.00")
        tax_total = Decimal("0.00")
        for item in payload.lines:
            account_id = int(item.get("account_id"))
            quantity = Decimal(str(item.get("quantity")))
            unit_price = Decimal(str(item.get("unit_price")))
            tax_rate = Decimal(str(item.get("tax_rate", "0")))
            tax_account_id = int(item["tax_account_id"]) if item.get("tax_account_id") else None
            description = str(item.get("description") or "Completed service work").strip()
            if not description or len(description) > 240 or quantity <= 0 or unit_price < 0 or not 0 <= tax_rate <= 100:
                raise ValueError()
            line_subtotal = _money(quantity * unit_price)
            line_tax = _money(line_subtotal * tax_rate / Decimal("100"))
            if (line_tax > 0) != bool(tax_account_id):
                raise ValueError()
            account_ids.add(account_id)
            if tax_account_id:
                account_ids.add(tax_account_id)
            prepared.append((account_id, tax_account_id, description, quantity, unit_price,
                             line_subtotal, tax_rate, line_tax, line_subtotal + line_tax))
            subtotal_total += line_subtotal
            tax_total += line_tax
    except (TypeError, ValueError, ArithmeticError, InvalidOperation):
        raise HTTPException(422, "Service invoice lines require valid quantities, prices, revenue and tax accounts")
    revenue_ids = {row[0] for row in prepared}
    tax_ids = {row[1] for row in prepared if row[1]}
    if control in revenue_ids or control in tax_ids or revenue_ids.intersection(tax_ids):
        raise HTTPException(422, "Service invoice control, revenue and tax accounts must be distinct")
    accounts = _accounting_get_accounts(db, membership.organization_id, account_ids)
    if accounts[control].account_type != "asset":
        raise HTTPException(422, "Service invoice control account must be an asset receivable")
    for account_id, tax_id, *_ in prepared:
        if accounts[account_id].account_type != "revenue":
            raise HTTPException(422, "Service invoice line accounts must be revenue accounts")
        if tax_id and accounts[tax_id].account_type != "liability":
            raise HTTPException(422, "Service invoice tax accounts must be liabilities")
    total = subtotal_total + tax_total
    if total <= 0:
        raise HTTPException(422, "Service invoice total must be positive")
    if db.query(AccountingInvoice.id).filter_by(
        organization_id=membership.organization_id, invoice_number=payload.invoice_number,
    ).first():
        raise HTTPException(409, "Service invoice number already exists in this organization")
    invoice = AccountingInvoice(
        organization_id=membership.organization_id, branch_id=source.branch_id,
        invoice_type="receivable", contact_id=contact.id, supplier_id=None,
        crm_sales_order_id=None, invoice_number=payload.invoice_number,
        issue_date=datetime.combine(payload.issue_date, datetime.min.time(), tzinfo=timezone.utc),
        due_date=datetime.combine(payload.due_date, datetime.min.time(), tzinfo=timezone.utc),
        currency=organization.currency, control_account_id=control,
        subtotal=subtotal_total, tax_total=tax_total, total=total,
        amount_paid=Decimal("0.00"), status="draft", created_by=user.id,
    )
    db.add(invoice)
    db.flush()
    for account_id, tax_id, description, quantity, unit_price, line_subtotal, tax_rate, line_tax, line_total in prepared:
        db.add(AccountingInvoiceLine(
            organization_id=membership.organization_id, invoice_id=invoice.id,
            account_id=account_id, tax_account_id=tax_id, description=description,
            quantity=quantity, unit_price=unit_price, subtotal=line_subtotal,
            tax_rate=tax_rate, tax_amount=line_tax, total=line_total,
        ))
    journal_lines = [
        {"account_id": control, "description": f"Service receivable {payload.invoice_number}",
         "debit": total, "credit": Decimal("0.00")}
    ]
    for account_id, tax_id, description, quantity, unit_price, line_subtotal, tax_rate, line_tax, line_total in prepared:
        journal_lines.append({"account_id": account_id, "description": description,
                              "debit": Decimal("0.00"), "credit": line_subtotal})
        if line_tax:
            journal_lines.append({"account_id": tax_id, "description": f"Output tax: {description}",
                                  "debit": Decimal("0.00"), "credit": line_tax})
    journal = _accounting_make_journal(
        db, membership, user, payload.issue_date, payload.invoice_number,
        f"Completed service work {source_kind} {source.id}", journal_lines, source.branch_id,
    )
    invoice.status = "posted"
    invoice.journal_id = journal.id
    invoice.posted_by = user.id
    invoice.posted_at = datetime.now(timezone.utc)
    source_data.update(
        accounting_invoice_id=invoice.id, accounting_invoice_number=invoice.invoice_number,
        accounting_journal_id=journal.id, accounting_invoice_total=str(total),
        accounting_invoice_currency=organization.currency,
    )
    source.data = source_data
    source.updated_at = datetime.now(timezone.utc)
    db.add(AuditEvent(
        organization_id=membership.organization_id, actor_user_id=user.id,
        action="services.work_completed.invoiced", resource_type=f"services.{kind}",
        resource_id=str(source.id),
        detail=f"invoice_id={invoice.id};journal_id={journal.id};total={total}",
    ))
    db.commit()
    return {"status": "invoiced", "source_kind": kind, "source_id": source.id,
            "invoice_id": invoice.id, "invoice_number": invoice.invoice_number,
            "journal_id": journal.id, "total": str(total), "currency": organization.currency}


@router.get("/{source_kind}/{source_id}/invoice-reconciliation")
def reconcile_service_work_invoice(
    source_kind: str, source_id: int,
    membership=Depends(active_membership), db: Session=Depends(get_db),
):
    require_permission(membership, "read")
    if source_kind not in {"job-cards", "work-orders"}:
        raise HTTPException(404, "Service reconciliation source must be a job card or work order")
    kind = "job_cards" if source_kind == "job-cards" else "work_orders"
    source = _record(db, membership, source_id, kind)
    data = source.data or {}
    invoice_id = data.get("accounting_invoice_id")
    if not invoice_id:
        return {"source_id": source.id, "status": "not_invoiced", "reconciled": False}
    invoice = db.query(AccountingInvoice).filter_by(
        id=invoice_id, organization_id=membership.organization_id,
        branch_id=source.branch_id, invoice_type="receivable",
    ).first()
    if not invoice or invoice.invoice_number != data.get("accounting_invoice_number"):
        return {"source_id": source.id, "status": "exception", "reconciled": False,
                "issues": ["service_invoice_source_link_invalid"]}
    lines = db.query(AccountingInvoiceLine).filter_by(
        organization_id=membership.organization_id, invoice_id=invoice.id,
    ).all()
    journal = db.query(AccountingJournal).filter_by(
        id=invoice.journal_id, organization_id=membership.organization_id,
        branch_id=source.branch_id, status="posted",
    ).first() if invoice.journal_id else None
    journal_lines = db.query(AccountingJournalLine).filter_by(
        organization_id=membership.organization_id, journal_id=journal.id,
    ).all() if journal else []
    expected = {invoice.control_account_id: (Decimal(str(invoice.total)), Decimal("0.00"))}
    for line in lines:
        debit, credit = expected.get(line.account_id, (Decimal("0.00"), Decimal("0.00")))
        expected[line.account_id] = (debit, credit + Decimal(str(line.subtotal)))
        if line.tax_account_id and Decimal(str(line.tax_amount)) > 0:
            debit, credit = expected.get(line.tax_account_id, (Decimal("0.00"), Decimal("0.00")))
            expected[line.tax_account_id] = (debit, credit + Decimal(str(line.tax_amount)))
    actual = {}
    for line in journal_lines:
        debit, credit = actual.get(line.account_id, (Decimal("0.00"), Decimal("0.00")))
        actual[line.account_id] = (debit + Decimal(str(line.debit)), credit + Decimal(str(line.credit)))
    issues = []
    source_subtotal = sum((Decimal(str(line.subtotal)) for line in lines), Decimal("0.00"))
    source_tax = sum((Decimal(str(line.tax_amount)) for line in lines), Decimal("0.00"))
    source_total = sum((Decimal(str(line.total)) for line in lines), Decimal("0.00"))
    if (source_subtotal != Decimal(str(invoice.subtotal))
            or source_tax != Decimal(str(invoice.tax_total))
            or source_total != Decimal(str(invoice.total))
            or source_subtotal + source_tax != source_total):
        issues.append("service_invoice_line_totals_mismatch")
    if (not journal or journal.reference != invoice.invoice_number
            or journal.entry_date.date() != invoice.issue_date.date()
            or actual != expected or any(line.branch_id != source.branch_id for line in journal_lines)
            or sum((Decimal(str(line.debit)) for line in journal_lines), Decimal("0.00")) != Decimal(str(invoice.total))
            or sum((Decimal(str(line.credit)) for line in journal_lines), Decimal("0.00")) != Decimal(str(invoice.total))):
        issues.append("service_invoice_journal_mismatch")
    payments = db.query(AccountingInvoicePayment).filter_by(
        organization_id=membership.organization_id, invoice_id=invoice.id,
    ).all()
    paid_total = sum((Decimal(str(payment.amount)) for payment in payments), Decimal("0.00"))
    if paid_total != Decimal(str(invoice.amount_paid)) or not Decimal("0.00") <= paid_total <= Decimal(str(invoice.total)):
        issues.append("service_invoice_payment_subledger_mismatch")
    payment_results = []
    for payment in payments:
        payment_journal = db.query(AccountingJournal).filter_by(
            id=payment.journal_id, organization_id=membership.organization_id,
            status="posted", branch_id=source.branch_id, reference=payment.reference,
        ).first()
        payment_lines = db.query(AccountingJournalLine).filter_by(
            organization_id=membership.organization_id, journal_id=payment.journal_id,
        ).all()
        debits = sum((Decimal(str(line.debit)) for line in payment_lines), Decimal("0.00"))
        credits = sum((Decimal(str(line.credit)) for line in payment_lines), Decimal("0.00"))
        payment_accounts = {}
        for payment_line in payment_lines:
            debit, credit = payment_accounts.get(payment_line.account_id, (Decimal("0.00"), Decimal("0.00")))
            payment_accounts[payment_line.account_id] = (
                debit + Decimal(str(payment_line.debit)), credit + Decimal(str(payment_line.credit)),
            )
        bank_evidence_ok = True
        if payment.bank_statement_line_id:
            bank_line = db.query(AccountingBankStatementLine).filter_by(
                id=payment.bank_statement_line_id, organization_id=membership.organization_id,
            ).first()
            allocations = db.query(AccountingBankMatchAllocation).filter_by(
                organization_id=membership.organization_id, statement_line_id=bank_line.id,
            ).all() if bank_line else []
            allocation_total = sum((Decimal(row.amount) for row in allocations), Decimal("0.00"))
            matched_line = db.query(AccountingJournalLine).filter(
                AccountingJournalLine.organization_id == membership.organization_id,
                AccountingJournalLine.journal_id == payment.journal_id,
                AccountingJournalLine.account_id == payment.payment_account_id,
                AccountingJournalLine.id.in_([row.journal_line_id for row in allocations] or [-1]),
            ).first() if bank_line else None
            payment_allocation = sum((Decimal(row.amount) for row in allocations
                                      if matched_line and row.journal_line_id == matched_line.id), Decimal("0.00"))
            bank_evidence_ok = bool(
                bank_line and matched_line and allocation_total == Decimal(str(bank_line.amount))
                and payment_allocation == Decimal(str(payment.amount))
                and bank_line.reference.strip().upper() == payment.reference.strip().upper()
                and bank_line.transaction_date.date() == payment.payment_date.date()
            )
        payment_ok = bool(
            bank_evidence_ok and payment_journal and debits == Decimal(str(payment.amount))
            and credits == Decimal(str(payment.amount))
            and len(payment_lines) == 2
            and all(line.branch_id == source.branch_id for line in payment_lines)
            and payment_journal.entry_date.date() == payment.payment_date.date()
            and payment_accounts == {
                payment.payment_account_id: (Decimal(str(payment.amount)), Decimal("0.00")),
                invoice.control_account_id: (Decimal("0.00"), Decimal(str(payment.amount))),
            }
        )
        if not payment_ok:
            issues.append(f"service_payment_journal_mismatch:{payment.id}")
        payment_results.append({"payment_id": payment.id, "journal_id": payment.journal_id,
                                "amount": str(payment.amount), "reconciled": payment_ok})
    expected_status = "paid" if paid_total == Decimal(str(invoice.total)) else (
        "partially_paid" if paid_total > 0 else "posted")
    if invoice.status != expected_status:
        issues.append("service_invoice_status_mismatch")
    return {
        "source_id": source.id, "source_kind": kind, "source_status": data.get("status"),
        "invoice_id": invoice.id, "invoice_number": invoice.invoice_number,
        "invoice_total": str(invoice.total), "amount_paid": str(paid_total),
        "balance_due": str(Decimal(str(invoice.total)) - paid_total),
        "invoice_journal_id": invoice.journal_id, "payments": payment_results,
        "status": "reconciled" if not issues else "exception",
        "reconciled": not issues, "issues": issues,
    }


@router.post("/{source_kind}/{source_id}/payment")
def record_service_work_payment(
    source_kind: str, source_id: int, payload: AccountingInvoicePaymentIn,
    membership=Depends(active_membership), user: User=Depends(current_user),
    db: Session=Depends(get_db),
):
    require_permission(membership, "create")
    if source_kind not in {"job-cards", "work-orders"}:
        raise HTTPException(404, "Service payment source must be a job card or work order")
    kind = "job_cards" if source_kind == "job-cards" else "work_orders"
    source = _record(db, membership, source_id, kind)
    invoice_id = (source.data or {}).get("accounting_invoice_id")
    if not invoice_id:
        raise HTTPException(409, "Complete service work must be invoiced before payment")
    if payload.reference.strip():
        duplicate_reference = db.query(AccountingInvoicePayment).filter_by(
            organization_id=membership.organization_id, reference=payload.reference.strip(),
        ).first()
        if duplicate_reference and duplicate_reference.invoice_id != int(invoice_id):
            raise HTTPException(409, "Payment reference has already been allocated to another invoice")
    return record_accounting_invoice_payment(
        int(invoice_id), payload, membership=membership, user=user, db=db,
    )
