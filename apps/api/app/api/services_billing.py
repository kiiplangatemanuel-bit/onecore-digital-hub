"""Service quotation conversion and recurring AR invoice generation."""
import calendar
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import (
    AccountingAccount, AccountingInvoice, AccountingInvoiceLine, AuditEvent,
    CRMContact, Organization, Record, User,
)
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.core.authorization import require_permission, can_access_branch
from app.api.industry_workflows import _assert_industry_branch, _validate_initial_linked_relationship
from app.api.routes import _accounting_get_accounts, _accounting_make_journal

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
    billing = _record(db, membership, billing_id, "recurring_billing")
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
