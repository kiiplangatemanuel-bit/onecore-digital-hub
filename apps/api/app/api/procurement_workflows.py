from datetime import date, datetime, time, timezone, timedelta
import csv
import io
import re
from urllib.parse import urljoin

from fastapi import Request
from decimal import Decimal
import hashlib
import secrets

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field, model_validator, field_validator
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db, SessionLocal
from app.core.models import (
    AccountingAccount, AccountingInvoice, AccountingInvoicePayment, AccountingJournal, AccountingJournalLine,
    AccountingInvoiceLine, AccountingCreditNote, AccountingCreditNoteLine, AccountingProcurementLink,
    AccountingBankStatement, AccountingBankStatementLine, AccountingBankMatchAllocation, ProcurementSupplier, ProcurementPurchaseOrder,
    ProcurementPurchaseOrderLine, ProcurementApprovalRule, ProcurementApprovalAction,
    ProcurementRFQ, ProcurementRFQLine, ProcurementRFQInvitation, ProcurementRFQQuote, ProcurementRFQQuoteLine,
    ProcurementSupplierReturn, ProcurementSupplierReturnLine, ProcurementGoodsReceipt, ProcurementGoodsReceiptLine,
    InventoryProduct,
    AccountingInvoiceApproval,
    ProcurementSupplierInvoice, ProcurementSupplierInvoiceLine, MpesaPaymentIntent, MpesaRefundIntent,
    Record, Membership, User, Organization,
)
from app.core.procurement_workflow_models import (
    ProcurementSettlement, ProcurementSettlementAllocation, ProcurementApprovalDelegation,
    ProcurementSupplierPortalToken, ProcurementInvoiceDiscrepancy,
    ProcurementSupplierStatement, ProcurementSupplierStatementLine, ProcurementPurchaseOrderAmendment, ProcurementDeliveryMilestone,
    ProcurementLandedCost, ProcurementLandedCostAllocation,
)
from app.core.security import current_user, set_provider_callback_token_context, set_verified_organization_context, set_verified_branch_scope
from app.core.config import settings
from app.core.inventory_models import InventoryBatch, InventoryWarehouse
from app.core.tenancy import active_membership
from app.core.authorization import require_permission, branch_scope_ids, can_access_branch
from app.api.routes import _accounting_make_journal, _accounting_assert_period_open, _procurement_branch_check, audit

router = APIRouter(prefix="/api/v1/procurement", tags=["procurement-settlement-and-governance"])
CENT = Decimal("0.01")





class SupplierCsvImportIn(BaseModel):
    csv_text: str = Field(min_length=1, max_length=1_000_000)


class SettlementAllocationIn(BaseModel):
    invoice_id: int = Field(gt=0)
    amount: Decimal = Field(gt=0, multiple_of=CENT, le=Decimal("9999999999999999"))


class AutoAPIntegrationIn(BaseModel):
    due_date: date
    payable_control_account_id: int = Field(gt=0)
    expense_account_id: int = Field(gt=0)
    tax_account_id: int | None = Field(default=None, gt=0)


class LandedCostCreateIn(BaseModel):
    invoice_number: str = Field(min_length=2, max_length=55, pattern=r"^[A-Za-z0-9._/-]+$")
    invoice_date: date
    due_date: date
    reference: str = Field(min_length=2, max_length=100)
    amount: Decimal = Field(gt=0, multiple_of=CENT, le=Decimal("9999999999999999"))
    tax_total: Decimal = Field(default=Decimal("0.00"), ge=0, multiple_of=CENT, le=Decimal("9999999999999999"))
    tax_account_id: int | None = Field(default=None, gt=0)
    currency: str = Field(default="KES", pattern=r"^[A-Z]{3}$")
    allocation_basis: str = Field(default="value", pattern=r"^(value|quantity|equal)$")
    inventory_asset_account_id: int = Field(gt=0)
    payable_control_account_id: int = Field(gt=0)
    idempotency_key: str = Field(min_length=8, max_length=100)

    @model_validator(mode="after")
    def valid_dates(self):
        if self.due_date < self.invoice_date:
            raise ValueError("Landed-cost due date cannot precede invoice date")
        if self.amount + self.tax_total > Decimal("9999999999999999.99"):
            raise ValueError("Landed-cost invoice total exceeds the supported accounting range")
        if self.tax_total > 0 and not self.tax_account_id:
            raise ValueError("A tax account is required when landed-cost tax is supplied")
        if self.tax_total == 0 and self.tax_account_id:
            raise ValueError("A tax account must be omitted when landed-cost tax is zero")
        return self


class SettlementCreateIn(BaseModel):
    supplier_id: int = Field(gt=0)
    payment_account_id: int = Field(gt=0)
    payment_date: date
    provider: str = Field(default="manual", pattern=r"^(manual|bank_transfer|mpesa)$")
    provider_reference: str = Field(default="", max_length=120)
    provider_phone_number: str = Field(default="", max_length=20)
    reference: str = Field(min_length=2, max_length=120)
    idempotency_key: str = Field(min_length=8, max_length=100)
    allocations: list[SettlementAllocationIn] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def unique_invoices(self):
        ids = [x.invoice_id for x in self.allocations]
        if len(ids) != len(set(ids)):
            raise ValueError("Each AP invoice may be allocated once per settlement")
        return self


class SettlementVerifyIn(BaseModel):
    provider_reference: str = Field(min_length=2, max_length=120)
    bank_statement_line_id: int | None = Field(default=None, gt=0)
    verification_note: str = Field(default="", max_length=500)


class DelegationIn(BaseModel):
    branch_id: str | None = Field(default=None, max_length=36)
    principal_user_id: int = Field(gt=0)
    delegate_user_id: int = Field(gt=0)
    starts_at: datetime
    ends_at: datetime
    reason: str = Field(min_length=5, max_length=500)


class ApprovalEscalationIn(BaseModel):
    principal_user_id: int = Field(gt=0)
    escalation_to_user_id: int = Field(gt=0)
    reason: str = Field(min_length=5, max_length=500)
    validity_hours: int = Field(default=24, ge=1, le=168)


class PortalTokenIn(BaseModel):
    supplier_id: int = Field(gt=0)
    expires_at: datetime


class SupplierStatementLineIn(BaseModel):
    transaction_date: date
    description: str = Field(min_length=1, max_length=240)
    reference: str = Field(default="", max_length=120)
    amount: Decimal = Field(multiple_of=CENT, le=Decimal("9999999999999999"), ge=Decimal("-9999999999999999"))

    @model_validator(mode="after")
    def nonzero_amount(self):
        if self.amount == 0:
            raise ValueError("Statement line amount cannot be zero")
        return self


class SupplierStatementIn(BaseModel):
    supplier_id: int = Field(gt=0)
    statement_reference: str = Field(min_length=2, max_length=80)
    start_date: date
    end_date: date
    opening_balance: Decimal
    closing_balance: Decimal
    lines: list[SupplierStatementLineIn] = Field(min_length=0, max_length=5000)


class StatementMatchIn(BaseModel):
    invoice_id: int | None = Field(default=None, gt=0)
    payment_id: int | None = Field(default=None, gt=0)
    credit_note_id: int | None = Field(default=None, gt=0)
    settlement_id: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def one_target(self):
        if sum(bool(x) for x in (self.invoice_id, self.payment_id, self.credit_note_id, self.settlement_id)) != 1:
            raise ValueError("Choose exactly one invoice, payment, credit note or settlement")
        return self


class DiscrepancyIn(BaseModel):
    code: str = Field(pattern=r"^(price|quantity|tax|currency|duplicate|receipt|other)$")
    details: dict = Field(default_factory=dict)


class DiscrepancyResolveIn(BaseModel):
    resolution_note: str = Field(min_length=5, max_length=500)


class SupplierReturnCreditNoteIn(BaseModel):
    accounting_invoice_id: int = Field(gt=0)
    credit_note_number: str = Field(min_length=2, max_length=60, pattern=r"^[A-Za-z0-9._/-]+$")
    issue_date: date
    reason: str = Field(min_length=5, max_length=500)
    idempotency_key: str = Field(min_length=8, max_length=100)


def _visible_invoice(db, membership, invoice_id, lock=False):
    q = db.query(AccountingInvoice).filter_by(
        id=invoice_id, organization_id=membership.organization_id, invoice_type="payable"
    )
    if lock:
        q = q.with_for_update()
    row = q.first()
    if not row or (row.branch_id and not can_access_branch(membership, row.branch_id)):
        raise HTTPException(404, "Supplier payable invoice not found")
    return row


def _settlement_response(row):
    return {
        "id": row.id, "supplier_id": row.supplier_id, "amount": str(row.amount),
        "currency": row.currency, "provider": row.provider, "provider_reference": row.provider_reference,
        "provider_phone": ("••••" + row.provider_phone_number[-4:]) if row.provider_phone_number else "",
        "reference": row.reference, "status": row.status, "journal_id": row.journal_id,
        "payment_date": row.payment_date.date().isoformat(),
    }


@router.post("/supplier-settlements", status_code=201)
def create_supplier_settlement(payload: SettlementCreateIn, membership=Depends(active_membership),
                               user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Create an idempotent settlement instruction; money is not marked paid until independently verified."""
    require_permission(membership, "manage")
    requested_phone = payload.provider_phone_number or ""
    if payload.provider == "mpesa":
        from app.api.mpesa import normalize_phone
        try:
            requested_phone = normalize_phone(requested_phone)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
    existing = db.query(ProcurementSettlement).filter_by(
        organization_id=membership.organization_id, idempotency_key=payload.idempotency_key
    ).first()
    if existing:
        prior_allocations = db.query(ProcurementSettlementAllocation).filter_by(
            organization_id=membership.organization_id, settlement_id=existing.id
        ).all()
        prior_map = {x.invoice_id: Decimal(x.amount) for x in prior_allocations}
        requested_map = {x.invoice_id: Decimal(x.amount) for x in payload.allocations}
        same = (existing.supplier_id == payload.supplier_id
                and existing.payment_account_id == payload.payment_account_id
                and existing.reference == payload.reference.strip()
                and existing.provider == payload.provider
                and existing.payment_date.date() == payload.payment_date
                and existing.provider_phone_number == requested_phone
                and (payload.provider == "mpesa" or existing.provider_reference == payload.provider_reference.strip())
                and existing.currency == cash_currency(db, membership.organization_id)
                and prior_map == requested_map)
        if not same:
            raise HTTPException(409, "Settlement idempotency key was used for different payment data")
        return {**_settlement_response(existing), "status": "already_exists"}
    supplier = db.query(ProcurementSupplier).filter_by(
        id=payload.supplier_id, organization_id=membership.organization_id, is_active=True
    ).first()
    if not supplier:
        raise HTTPException(404, "Supplier not found")
    cash = db.query(AccountingAccount).filter_by(
        id=payload.payment_account_id, organization_id=membership.organization_id, is_active=True
    ).first()
    if not cash or cash.account_type != "asset":
        raise HTTPException(422, "Settlement account must be an active cash/bank asset account")
    invoice_ids = sorted(x.invoice_id for x in payload.allocations)
    invoices = db.query(AccountingInvoice).filter(
        AccountingInvoice.organization_id == membership.organization_id,
        AccountingInvoice.id.in_(invoice_ids),
    ).order_by(AccountingInvoice.id).with_for_update().all()
    by_id = {x.id: x for x in invoices}
    if set(by_id) != set(invoice_ids):
        raise HTTPException(404, "One or more supplier invoices were not found")
    currency = None
    branch_ids = set()
    total = Decimal("0.00")
    for item in payload.allocations:
        invoice = by_id[item.invoice_id]
        if invoice.invoice_type != "payable" or invoice.supplier_id != supplier.id:
            raise HTTPException(422, "Every allocation must target a payable invoice for this supplier")
        if invoice.status not in {"posted", "partially_paid"}:
            raise HTTPException(409, "Only posted and partially paid AP invoices can be settled")
        if not can_access_branch(membership, invoice.branch_id):
            raise HTTPException(404, "Supplier invoice not found")
        branch_ids.add(invoice.branch_id)
        balance = Decimal(invoice.total) - Decimal(invoice.amount_paid)
        if item.amount > balance:
            raise HTTPException(422, f"Allocation exceeds invoice {invoice.invoice_number} outstanding balance")
        if currency is None:
            currency = invoice.currency
        elif currency != invoice.currency:
            raise HTTPException(422, "A settlement cannot combine invoices in different currencies")
        total += item.amount
    if len(branch_ids) > 1:
        raise HTTPException(422, "A settlement batch cannot span multiple branches")
    if currency != cash_currency(db, membership.organization_id):
        # The ledger is single-base-currency; foreign-currency payments require a configured FX workflow.
        raise HTTPException(422, "Settlement currency must equal the organization's accounting base currency")
    callback_token = ""
    provider_phone = ""
    if payload.provider == "mpesa":
        if currency != "KES" or total != total.quantize(Decimal("1")):
            raise HTTPException(422, "M-Pesa B2C supplier payouts require whole KES amounts")
        if not payload.provider_phone_number:
            raise HTTPException(422, "A supplier M-Pesa phone number is required for B2C settlement")
        from app.api.mpesa import _enabled, normalize_phone
        _enabled()
        if not all((settings.mpesa_initiator_name, settings.mpesa_security_credential,
                    settings.mpesa_b2c_result_url, settings.mpesa_b2c_timeout_url)):
            raise HTTPException(503, "M-Pesa B2C initiator, encrypted credential and callback URLs are required")
        if not settings.mpesa_b2c_result_url.startswith("https://") or not settings.mpesa_b2c_timeout_url.startswith("https://"):
            raise HTTPException(503, "M-Pesa B2C result and timeout URLs must use public HTTPS")
        provider_phone = requested_phone
        callback_token = secrets.token_urlsafe(32)
    row = ProcurementSettlement(
        organization_id=membership.organization_id, supplier_id=supplier.id,
        payment_account_id=cash.id, amount=total, currency=currency,
        provider=payload.provider, provider_reference=payload.provider_reference.strip(),
        provider_phone_number=provider_phone,
        callback_token_hash=hashlib.sha256(callback_token.encode()).hexdigest() if callback_token else "",
        reference=payload.reference.strip(),
        status="pending_provider" if payload.provider == "mpesa" else "pending_verification",
        payment_date=datetime.combine(payload.payment_date, time.min, tzinfo=timezone.utc),
        idempotency_key=payload.idempotency_key, created_by=user.id,
    )
    db.add(row)
    db.flush()
    for item in payload.allocations:
        db.add(ProcurementSettlementAllocation(
            organization_id=membership.organization_id, settlement_id=row.id,
            invoice_id=item.invoice_id, amount=item.amount,
        ))
    audit(db, user.id, membership.organization_id, "procurement.settlement.initiated",
          "procurement_settlement", row.id, f"{row.amount}:{row.provider}:{row.reference}")
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Settlement conflicts with another request")
    db.refresh(row)
    if row.provider == "mpesa":
        from app.api.mpesa import _post
        try:
            response = _post("mpesa/b2c/v1/paymentrequest", {
                "InitiatorName": settings.mpesa_initiator_name,
                "SecurityCredential": settings.mpesa_security_credential,
                "CommandID": "BusinessPayment", "Amount": int(total),
                "PartyA": settings.mpesa_shortcode, "PartyB": provider_phone,
                "Remarks": f"OneCore supplier settlement {row.id}"[:100],
                "QueueTimeOutURL": urljoin(settings.mpesa_b2c_timeout_url.rstrip("/") + "/", callback_token),
                "ResultURL": urljoin(settings.mpesa_b2c_result_url.rstrip("/") + "/", callback_token),
                "Occasion": f"SUP-{row.id}"[:20],
            })
            if response.get("ResponseCode") == "0":
                response_conversation = str(response.get("ConversationID") or "")[:100]
                response_originator = str(response.get("OriginatorConversationID") or "")[:100]
                if ((row.provider_conversation_id and response_conversation and row.provider_conversation_id != response_conversation)
                        or (row.provider_originator_id and response_originator and row.provider_originator_id != response_originator)):
                    row.status = "exception"
                    row.provider_result_description = "Daraja response correlation does not match an earlier callback"
                else:
                    row.provider_conversation_id = row.provider_conversation_id or response_conversation
                    row.provider_originator_id = row.provider_originator_id or response_originator
                    if not row.provider_conversation_id or not row.provider_originator_id:
                        if row.status != "provider_confirmed":
                            row.status = "unknown"
                            row.provider_result_description = "Daraja accepted request without correlation IDs; reconcile before retrying"
            else:
                row.status = "failed"
                row.provider_result_description = str(response.get("ResponseDescription") or response.get("errorMessage") or "Daraja rejected B2C request")[:500]
        except HTTPException as exc:
            row.status = "unknown" if exc.status_code == 503 else "failed"
            row.provider_result_description = str(exc.detail)[:500]
        db.commit()
        db.refresh(row)
    return _settlement_response(row)


def cash_currency(db, organization_id):
    from app.core.models import Organization
    org = db.query(Organization).filter_by(id=organization_id, is_active=True).first()
    return org.currency if org else None


def _require_independent_settlement_verifier(settlement: ProcurementSettlement, user: User) -> None:
    if settlement.created_by == user.id:
        raise HTTPException(403, "The supplier settlement creator cannot independently verify or post the same settlement")


@router.post("/supplier-settlements/{settlement_id}/verify")
def verify_supplier_settlement(settlement_id: int, payload: SettlementVerifyIn,
                               membership=Depends(active_membership), user: User = Depends(current_user),
                               db: Session = Depends(get_db)):
    """Verify a bank/provider-confirmed payment and atomically post AP allocations and cash journal."""
    require_permission(membership, "manage")
    settlement = db.query(ProcurementSettlement).filter_by(
        id=settlement_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not settlement:
        raise HTTPException(404, "Settlement not found")
    if settlement.status == "settled":
        if settlement.provider_reference != payload.provider_reference.strip():
            raise HTTPException(409, "Settlement is already verified against a different provider reference")
        return {**_settlement_response(settlement), "status": "already_settled"}
    _require_independent_settlement_verifier(settlement, user)
    if settlement.provider == "mpesa":
        if settlement.status != "provider_confirmed" or settlement.provider_reference != payload.provider_reference.strip():
            raise HTTPException(409, "M-Pesa settlement must have a verified successful B2C callback before posting")
        if payload.bank_statement_line_id is not None:
            raise HTTPException(422, "M-Pesa settlement evidence is supplied by the verified provider callback")
    elif settlement.status != "pending_verification":
        raise HTTPException(409, "Only pending settlements can be verified")
    allocations = db.query(ProcurementSettlementAllocation).filter_by(
        organization_id=membership.organization_id, settlement_id=settlement.id
    ).order_by(ProcurementSettlementAllocation.invoice_id).all()
    if not allocations or sum((Decimal(x.amount) for x in allocations), Decimal("0.00")) != Decimal(settlement.amount):
        raise HTTPException(409, "Settlement allocation total does not reconcile to payment amount")
    invoice_ids = sorted(x.invoice_id for x in allocations)
    invoices = db.query(AccountingInvoice).filter(
        AccountingInvoice.organization_id == membership.organization_id,
        AccountingInvoice.id.in_(invoice_ids),
    ).order_by(AccountingInvoice.id).with_for_update().all()
    by_id = {x.id: x for x in invoices}
    if set(by_id) != set(invoice_ids):
        raise HTTPException(409, "An allocated AP invoice is no longer available")
    cash = db.query(AccountingAccount).filter_by(
        id=settlement.payment_account_id, organization_id=membership.organization_id, is_active=True
    ).first()
    if not cash or cash.account_type != "asset":
        raise HTTPException(409, "Settlement cash/bank account is no longer active")
    bank_evidence = None
    if settlement.provider != "mpesa":
        # A user-entered reference is not proof of payment. Require a previously
        # imported, still-unmatched statement line for this exact bank account,
        # reference and amount before posting the supplier payout.
        reference = payload.provider_reference.strip()
        if payload.bank_statement_line_id is None:
            raise HTTPException(422, "Select an eligible imported bank-statement line before verifying a manual supplier settlement")
        bank_evidence = db.query(AccountingBankStatementLine).join(
            AccountingBankStatement,
            AccountingBankStatement.id == AccountingBankStatementLine.statement_id,
        ).filter(
            AccountingBankStatementLine.id == payload.bank_statement_line_id,
            AccountingBankStatementLine.organization_id == membership.organization_id,
            AccountingBankStatement.bank_account_id == cash.id,
            AccountingBankStatementLine.reference == reference,
            AccountingBankStatementLine.matched_journal_line_id.is_(None),
            AccountingBankStatementLine.amount == -Decimal(settlement.amount),
        ).with_for_update().first()
        if not bank_evidence:
            raise HTTPException(
                409,
                "Supplier settlement requires an unmatched imported bank-statement debit/outflow with the same account, reference and amount",
            )
        if db.query(AccountingBankMatchAllocation.id).filter_by(
            organization_id=membership.organization_id,statement_line_id=bank_evidence.id,
        ).first():
            raise HTTPException(409, "Supplier settlement bank evidence has already been allocated")
        # Lock and validate the parent statement as well as its line. This prevents
        # settlement against a reconciled/closed statement or a line outside the
        # settlement date and branch context.
        bank_statement = db.query(AccountingBankStatement).filter_by(
            id=bank_evidence.statement_id,
            organization_id=membership.organization_id,
        ).with_for_update().first()
        if not bank_statement or bank_statement.status != "draft":
            raise HTTPException(409, "Supplier settlement evidence must belong to an open draft bank statement")
        transaction_day = bank_evidence.transaction_date.date()
        if not (bank_statement.start_date.date() <= transaction_day <= bank_statement.end_date.date()):
            raise HTTPException(409, "Bank evidence transaction falls outside its statement date range")
        if transaction_day != settlement.payment_date.date():
            raise HTTPException(409, "Bank evidence date does not match the supplier settlement date")
        payable_branch_ids = {invoice.branch_id for invoice in invoices}
        if len(payable_branch_ids) != 1:
            raise HTTPException(409, "A single supplier settlement cannot span multiple payable branches")
        payable_branch_id = next(iter(payable_branch_ids))
        if any(invoice.branch_id and not can_access_branch(membership, invoice.branch_id)
               for invoice in invoices):
            raise HTTPException(404, "Supplier payable invoice not found")
        if bank_statement.branch_id != payable_branch_id:
            raise HTTPException(409, "Bank evidence branch does not match the supplier payable branch")
    _accounting_assert_period_open(db, membership.organization_id, settlement.payment_date.date())
    lines = []
    for allocation in allocations:
        invoice = by_id[allocation.invoice_id]
        if invoice.invoice_type != "payable" or invoice.supplier_id != settlement.supplier_id:
            raise HTTPException(409, "Settlement allocation no longer matches supplier payable")
        if invoice.status not in {"posted", "partially_paid"}:
            raise HTTPException(409, "Allocated invoice is not in a payable settlement state")
        amount = Decimal(allocation.amount)
        if amount > Decimal(invoice.total) - Decimal(invoice.amount_paid):
            raise HTTPException(409, "Invoice balance changed after settlement instruction")
        lines.append({"account_id": invoice.control_account_id,
                      "description": "Settle supplier invoice " + invoice.invoice_number,
                      "debit": amount, "credit": Decimal("0.00")})
    lines.append({"account_id": cash.id, "description": "Supplier payment " + settlement.reference,
                  "debit": Decimal("0.00"), "credit": Decimal(settlement.amount)})
    journal = _accounting_make_journal(
        db, membership, user, settlement.payment_date.date(), payload.provider_reference.strip(),
        "Supplier settlement " + settlement.reference, lines,
        invoices[0].branch_id,
    )
    if bank_evidence is not None:
        cash_journal_line = db.query(AccountingJournalLine).filter_by(
            organization_id=membership.organization_id,
            journal_id=journal.id,
            account_id=cash.id,
        ).filter(
            AccountingJournalLine.credit == Decimal(settlement.amount),
            AccountingJournalLine.debit == Decimal("0.00"),
        ).with_for_update().first()
        if not cash_journal_line:
            raise HTTPException(409, "Posted supplier cash journal does not match the imported bank evidence")
        bank_evidence.matched_journal_line_id = cash_journal_line.id
        bank_evidence.matched_by = user.id
        bank_evidence.matched_at = datetime.now(timezone.utc)
        db.add(AccountingBankMatchAllocation(
            organization_id=membership.organization_id,statement_id=bank_statement.id,
            statement_line_id=bank_evidence.id,journal_line_id=cash_journal_line.id,branch_id=cash_journal_line.branch_id,
            amount=Decimal(cash_journal_line.debit)-Decimal(cash_journal_line.credit),
            idempotency_key=f"procurement-settlement-bank-{settlement.id}",allocated_by=user.id,
        ))
        settlement.bank_statement_line_id = bank_evidence.id
    for allocation in allocations:
        invoice = by_id[allocation.invoice_id]
        amount = Decimal(allocation.amount)
        payment = AccountingInvoicePayment(
            organization_id=membership.organization_id, invoice_id=invoice.id,
            payment_account_id=cash.id, journal_id=journal.id, amount=amount,
            payment_date=settlement.payment_date, reference=payload.provider_reference.strip(),
            idempotency_key=f"proc-settlement-{settlement.id}-{invoice.id}", created_by=user.id,
        )
        db.add(payment)
        db.flush()
        allocation.accounting_payment_id = payment.id
        invoice.amount_paid = Decimal(invoice.amount_paid) + amount
        invoice.status = "paid" if invoice.amount_paid == invoice.total else "partially_paid"
    if settlement.provider != "mpesa":
        settlement.provider_reference = payload.provider_reference.strip()
    settlement.status = "settled"
    settlement.journal_id = journal.id
    settlement.verified_by = user.id
    settlement.verified_at = datetime.now(timezone.utc)
    audit(db, user.id, membership.organization_id, "procurement.settlement.verified",
          "procurement_settlement", settlement.id,
          f"{payload.verification_note.strip()};bank_statement_line_id={settlement.bank_statement_line_id}")
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Settlement verification conflicted with another request")
    return {**_settlement_response(settlement), "status": "settled",
            "journal_id": journal.id, "allocation_count": len(allocations)}




def _supplier_b2c_callback(db: Session, token: str, body: dict, timeout: bool = False):
    digest = hashlib.sha256(token.encode()).hexdigest()
    set_provider_callback_token_context(db, digest)
    settlement = db.query(ProcurementSettlement).filter_by(
        callback_token_hash=digest, provider="mpesa"
    ).with_for_update().first()
    if not settlement:
        return False
    set_verified_organization_context(db, settlement.organization_id)
    # The settlement record is organization-scoped (it has no branch_id) and
    # may allocate to invoices in multiple branches. The callback token binds
    # this transaction to that single settlement before using tenant-wide scope.
    set_verified_branch_scope(db, "*")
    result = body.get("Result") or body
    conversation = str(result.get("ConversationID") or "")
    if not conversation:
        return False
    if not settlement.provider_conversation_id and settlement.status in {"pending_provider", "unknown"}:
        settlement.provider_conversation_id = conversation[:100]
        settlement.provider_originator_id = str(result.get("OriginatorConversationID") or "")[:100]
    elif conversation != settlement.provider_conversation_id:
        return False
    callback_originator = str(result.get("OriginatorConversationID") or "")
    if settlement.provider_originator_id and callback_originator and callback_originator != settlement.provider_originator_id:
        return False
    if settlement.status in {"settled", "provider_confirmed"}:
        return True
    settlement.provider_result_code = str(result.get("ResultCode") if result.get("ResultCode") is not None else "")[:40]
    settlement.provider_result_description = str(result.get("ResultDesc") or ("Provider timeout" if timeout else ""))[:500]
    if timeout:
        settlement.status = "unknown"
    elif settlement.provider_result_code == "0":
        params = ((result.get("ResultParameters") or {}).get("ResultParameter") or [])
        metadata = {str(x.get("Key")): x.get("Value") for x in params if isinstance(x, dict)}
        try:
            paid = Decimal(str(metadata.get("TransactionAmount"))).quantize(CENT)
        except Exception:
            settlement.status = "exception"
            settlement.provider_result_description = "Successful B2C callback is missing a valid transaction amount"
            db.commit()
            return True
        receipt = str(metadata.get("TransactionReceipt") or "").strip()
        if paid != Decimal(settlement.amount).quantize(CENT) or not receipt:
            settlement.status = "exception"
            settlement.provider_result_description = "B2C callback amount or receipt does not match the settlement"
            db.commit()
            return True
        duplicate = db.query(ProcurementSettlement).filter(
            ProcurementSettlement.provider_reference == receipt,
            ProcurementSettlement.id != settlement.id,
        ).first()
        cross_system_duplicate = (
            db.query(MpesaPaymentIntent).filter_by(mpesa_receipt_number=receipt).first()
            or db.query(MpesaRefundIntent).filter_by(mpesa_receipt_number=receipt).first()
        )
        if duplicate or cross_system_duplicate:
            settlement.status = "exception"
            settlement.provider_result_description = "M-Pesa receipt has already been used by another supplier settlement"
            db.commit()
            return True
        settlement.provider_reference = receipt[:120]
        settlement.status = "provider_confirmed"
    else:
        settlement.status = "failed"
    db.commit()
    return True


@router.post("/supplier-settlements/callbacks/b2c/result/{token}")
async def supplier_b2c_result_callback(token: str, request: Request):
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(400, "Invalid M-Pesa B2C callback JSON")
    db = SessionLocal()
    try:
        if not _supplier_b2c_callback(db, token, body):
            raise HTTPException(404, "Unknown or mismatched supplier B2C callback")
        return {"ResultCode": 0, "ResultDesc": "Accepted"}
    finally:
        db.close()


@router.post("/supplier-settlements/callbacks/b2c/timeout/{token}")
async def supplier_b2c_timeout_callback(token: str, request: Request):
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(400, "Invalid M-Pesa B2C timeout JSON")
    db = SessionLocal()
    try:
        if not _supplier_b2c_callback(db, token, body, timeout=True):
            raise HTTPException(404, "Unknown or mismatched supplier B2C timeout")
        return {"ResultCode": 0, "ResultDesc": "Accepted"}
    finally:
        db.close()

@router.get("/supplier-settlements")
def list_supplier_settlements(supplier_id: int | None = Query(default=None, gt=0),
                              membership=Depends(active_membership), db: Session = Depends(get_db)):
    require_permission(membership, "read")
    q = db.query(ProcurementSettlement).filter_by(organization_id=membership.organization_id)
    if supplier_id:
        q = q.filter(ProcurementSettlement.supplier_id == supplier_id)
    rows = q.order_by(ProcurementSettlement.id.desc()).limit(500).all()
    visible = []
    for row in rows:
        allocated = db.query(AccountingInvoice.branch_id).join(
            ProcurementSettlementAllocation,
            ProcurementSettlementAllocation.invoice_id == AccountingInvoice.id
        ).filter(ProcurementSettlementAllocation.settlement_id == row.id).all()
        if all(can_access_branch(membership, branch_id) for (branch_id,) in allocated):
            visible.append(_settlement_response(row))
    return visible


@router.get("/supplier-settlements/{settlement_id}/bank-evidence")
def supplier_settlement_bank_evidence(
    settlement_id: int,
    membership=Depends(active_membership),
    db: Session = Depends(get_db),
):
    """List imported, unmatched statement outflows eligible to evidence a settlement."""
    require_permission(membership, "read")
    settlement = db.query(ProcurementSettlement).filter_by(
        id=settlement_id, organization_id=membership.organization_id,
        status="pending_verification",
    ).first()
    if not settlement or settlement.provider == "mpesa":
        raise HTTPException(404, "Pending manual supplier settlement not found")
    allocations = db.query(ProcurementSettlementAllocation, AccountingInvoice).join(
        AccountingInvoice, AccountingInvoice.id == ProcurementSettlementAllocation.invoice_id
    ).filter(
        ProcurementSettlementAllocation.organization_id == membership.organization_id,
        ProcurementSettlementAllocation.settlement_id == settlement.id,
        AccountingInvoice.organization_id == membership.organization_id,
    ).all()
    if not allocations or any(not can_access_branch(membership, invoice.branch_id)
                              for _, invoice in allocations):
        raise HTTPException(404, "Pending manual supplier settlement not found")
    branch_ids = {invoice.branch_id for _, invoice in allocations}
    if len(branch_ids) != 1:
        raise HTTPException(409, "Settlement allocations span multiple branches")
    payment_day = settlement.payment_date.date()
    expected_outflow = -Decimal(settlement.amount)
    rows = db.query(AccountingBankStatementLine, AccountingBankStatement).join(
        AccountingBankStatement,
        AccountingBankStatement.id == AccountingBankStatementLine.statement_id,
    ).filter(
        AccountingBankStatementLine.organization_id == membership.organization_id,
        AccountingBankStatement.organization_id == membership.organization_id,
        AccountingBankStatement.bank_account_id == settlement.payment_account_id,
        AccountingBankStatement.branch_id == next(iter(branch_ids)),
        AccountingBankStatement.status == "draft",
        AccountingBankStatementLine.matched_journal_line_id.is_(None),
        AccountingBankStatementLine.amount == expected_outflow,
    ).order_by(AccountingBankStatementLine.transaction_date.desc(),
               AccountingBankStatementLine.id.desc()).limit(100).all()
    eligible = []
    for line, statement in rows:
        transaction_day = line.transaction_date.date()
        if (statement.start_date.date() <= transaction_day <= statement.end_date.date()
                and transaction_day == payment_day):
            eligible.append({
                "bank_statement_line_id": line.id,
                "statement_id": statement.id,
                "statement_reference": statement.statement_reference,
                "transaction_date": transaction_day.isoformat(),
                "reference": line.reference,
                "amount": str(line.amount),
                "currency": settlement.currency,
                "bank_account_id": statement.bank_account_id,
                "branch_id": statement.branch_id,
            })
    return eligible


@router.get("/supplier-settlements/{settlement_id}/remittance")
def supplier_remittance_advice(settlement_id: int, membership=Depends(active_membership),
                                db: Session = Depends(get_db)):
    require_permission(membership, "read")
    row = db.query(ProcurementSettlement).filter_by(
        id=settlement_id, organization_id=membership.organization_id, status="settled"
    ).first()
    if not row:
        raise HTTPException(404, "Verified supplier settlement not found")
    allocations_scope = db.query(ProcurementSettlementAllocation, AccountingInvoice).join(
        AccountingInvoice, AccountingInvoice.id == ProcurementSettlementAllocation.invoice_id
    ).filter(ProcurementSettlementAllocation.settlement_id == row.id).all()
    if any(not can_access_branch(membership, invoice.branch_id)
           for _, invoice in allocations_scope):
        raise HTTPException(404, "Verified supplier settlement not found")
    supplier = db.query(ProcurementSupplier).filter_by(
        id=row.supplier_id, organization_id=membership.organization_id
    ).first()
    allocations = db.query(ProcurementSettlementAllocation, AccountingInvoice).join(
        AccountingInvoice, AccountingInvoice.id == ProcurementSettlementAllocation.invoice_id
    ).filter(ProcurementSettlementAllocation.settlement_id == row.id,
              ProcurementSettlementAllocation.organization_id == membership.organization_id).all()
    return {
        "remittance_number": f"REM-{row.id:08d}", "supplier": supplier.name if supplier else "",
        "supplier_id": row.supplier_id, "payment_date": row.payment_date.date().isoformat(),
        "provider": row.provider, "provider_reference": row.provider_reference,
        "payment_reference": row.reference, "currency": row.currency, "total_paid": str(row.amount),
        "journal_id": row.journal_id,
        "allocations": [{"invoice_id": invoice.id, "invoice_number": invoice.invoice_number,
                         "amount": str(allocation.amount), "balance_after_payment": str(Decimal(invoice.total)-Decimal(invoice.amount_paid))}
                        for allocation, invoice in allocations],
        "status": "verified",
    }


@router.post("/approval-delegations", status_code=201)
def create_approval_delegation(payload: DelegationIn, membership=Depends(active_membership),
                               user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_permission(membership, "manage")
    now = datetime.now(timezone.utc)
    starts = payload.starts_at if payload.starts_at.tzinfo else payload.starts_at.replace(tzinfo=timezone.utc)
    ends = payload.ends_at if payload.ends_at.tzinfo else payload.ends_at.replace(tzinfo=timezone.utc)
    if payload.principal_user_id == payload.delegate_user_id or starts >= ends or ends <= now:
        raise HTTPException(422, "Delegation users and validity window are invalid")
    if payload.branch_id and not can_access_branch(membership, payload.branch_id):
        raise HTTPException(404, "Branch not found")
    if payload.branch_id is None and branch_scope_ids(membership) is not None:
        raise HTTPException(403, "Branch-scoped administrators must specify the delegated branch")
    members = db.query(Membership).filter(
        Membership.organization_id == membership.organization_id, Membership.is_active == True,
        Membership.user_id.in_([payload.principal_user_id, payload.delegate_user_id])
    ).all()
    if {x.user_id for x in members} != {payload.principal_user_id, payload.delegate_user_id}:
        raise HTTPException(422, "Principal and delegate must be active organization members")
    role_rank = {"staff": 0, "accountant": 1, "manager": 2, "branch_admin": 3, "org_admin": 4}
    member_by_id = {x.user_id: x for x in members}
    if role_rank.get(member_by_id[payload.delegate_user_id].role, -1) < role_rank.get(member_by_id[payload.principal_user_id].role, -1):
        raise HTTPException(422, "Delegate must have the same or higher approval authority than the principal")
    if payload.branch_id and any(
        member.branch_scope != "*" and payload.branch_id not in {v.strip() for v in member.branch_scope.split(",")}
        for member in members
    ):
        raise HTTPException(403, "Principal and delegate must both have access to the delegated branch")
    overlap = db.query(ProcurementApprovalDelegation).filter(
        ProcurementApprovalDelegation.organization_id == membership.organization_id,
        ProcurementApprovalDelegation.principal_user_id == payload.principal_user_id,
        ProcurementApprovalDelegation.revoked_at.is_(None),
        ProcurementApprovalDelegation.starts_at < ends,
        ProcurementApprovalDelegation.ends_at > starts,
    ).first()
    if overlap:
        raise HTTPException(409, "Principal already has an overlapping active delegation")
    row = ProcurementApprovalDelegation(
        organization_id=membership.organization_id, branch_id=payload.branch_id,
        principal_user_id=payload.principal_user_id, delegate_user_id=payload.delegate_user_id,
        starts_at=starts, ends_at=ends, reason=payload.reason.strip(), created_by=user.id,
    )
    db.add(row)
    db.commit()
    audit(db, user.id, membership.organization_id, "procurement.approval.delegation.created",
          "procurement_approval_delegation", row.id, row.reason)
    return {"id": row.id, "principal_user_id": row.principal_user_id,
            "delegate_user_id": row.delegate_user_id, "starts_at": starts.isoformat(),
            "ends_at": ends.isoformat(), "status": "active"}


@router.get("/approval-delegations")
def list_approval_delegations(membership=Depends(active_membership), db: Session = Depends(get_db)):
    require_permission(membership, "read")
    rows = db.query(ProcurementApprovalDelegation).filter_by(
        organization_id=membership.organization_id
    ).order_by(ProcurementApprovalDelegation.id.desc()).limit(300).all()
    return [{"id": x.id, "branch_id": x.branch_id, "principal_user_id": x.principal_user_id,
             "delegate_user_id": x.delegate_user_id, "starts_at": x.starts_at.isoformat(),
             "ends_at": x.ends_at.isoformat(), "reason": x.reason,
             "revoked_at": x.revoked_at.isoformat() if x.revoked_at else None} for x in rows]


@router.post("/approval-delegations/{delegation_id}/revoke")
def revoke_approval_delegation(delegation_id: int, membership=Depends(active_membership),
                               user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_permission(membership, "manage")
    row = db.query(ProcurementApprovalDelegation).filter_by(
        id=delegation_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not row:
        raise HTTPException(404, "Delegation not found")
    if row.revoked_at is None:
        row.revoked_at = datetime.now(timezone.utc)
        db.commit()
        audit(db, user.id, membership.organization_id, "procurement.approval.delegation.revoked",
              "procurement_approval_delegation", row.id)
    return {"id": row.id, "status": "revoked"}




@router.post("/orders/{order_id}/escalate-approval", status_code=201)
def escalate_purchase_order_approval(order_id: int, payload: ApprovalEscalationIn,
                                     membership=Depends(active_membership), user: User = Depends(current_user),
                                     db: Session = Depends(get_db)):
    """Create a time-limited substitution to a higher-level approver for the next outstanding tier."""
    require_permission(membership, "manage")
    order = db.query(ProcurementPurchaseOrder).filter_by(
        id=order_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not order or not can_access_branch(membership, order.branch_id):
        raise HTTPException(404, "Purchase order not found")
    if order.status != "draft":
        raise HTTPException(409, "Only a draft purchase order awaiting approval can be escalated")
    principal = db.query(Membership).filter_by(
        organization_id=membership.organization_id, user_id=payload.principal_user_id, is_active=True
    ).first()
    target = db.query(Membership).filter_by(
        organization_id=membership.organization_id, user_id=payload.escalation_to_user_id, is_active=True
    ).first()
    if not principal or not target or principal.user_id == target.user_id:
        raise HTTPException(422, "Escalation principal and target must be distinct active organization members")
    if principal.user_id == order.created_by:
        raise HTTPException(403, "The purchase-order creator cannot delegate approval of their own order")
    if order.branch_id and any(
        member.branch_scope != "*" and order.branch_id not in {v.strip() for v in member.branch_scope.split(",")}
        for member in (principal, target)
    ):
        raise HTTPException(403, "Both approvers must have access to the purchase-order branch")
    lines = db.query(ProcurementPurchaseOrderLine).filter_by(
        organization_id=membership.organization_id, purchase_order_id=order.id
    ).all()
    amount = sum((Decimal(x.quantity_ordered) * Decimal(x.unit_cost) for x in lines), Decimal("0.00"))
    rules = db.query(ProcurementApprovalRule).filter(
        ProcurementApprovalRule.organization_id == membership.organization_id,
        ProcurementApprovalRule.is_active == True,
        ProcurementApprovalRule.minimum_amount <= amount,
    ).order_by(ProcurementApprovalRule.approval_level).all()
    rules = [x for x in rules if x.maximum_amount is None or amount <= x.maximum_amount]
    actions = db.query(ProcurementApprovalAction).filter_by(
        organization_id=membership.organization_id, entity_type="purchase_order", entity_id=order.id
    ).all()
    approved = {x.approval_level for x in actions if x.action == "approved"}
    next_rule = next((x for x in rules if x.approval_level not in approved), None)
    if not next_rule or principal.role != next_rule.approver_role:
        raise HTTPException(403, "Principal is not the approver for the next outstanding tier")
    hierarchy = {"staff": 0, "accountant": 1, "manager": 2, "branch_admin": 3, "org_admin": 4}
    if hierarchy.get(target.role, -1) <= hierarchy.get(principal.role, -1):
        raise HTTPException(422, "Escalation target must have a higher approval authority than the principal")
    now = datetime.now(timezone.utc)
    ends = now + timedelta(hours=payload.validity_hours)
    overlap = db.query(ProcurementApprovalDelegation).filter(
        ProcurementApprovalDelegation.organization_id == membership.organization_id,
        ProcurementApprovalDelegation.principal_user_id == principal.user_id,
        ProcurementApprovalDelegation.revoked_at.is_(None),
        ProcurementApprovalDelegation.starts_at < ends,
        ProcurementApprovalDelegation.ends_at > now,
    ).first()
    if overlap:
        raise HTTPException(409, "Principal already has an active or overlapping delegation")
    row = ProcurementApprovalDelegation(
        organization_id=membership.organization_id, branch_id=order.branch_id,
        principal_user_id=principal.user_id, delegate_user_id=target.user_id,
        starts_at=now, ends_at=ends, reason=("Escalation for PO " + order.order_number + ": " + payload.reason.strip())[:500],
        created_by=user.id,
    )
    db.add(row)
    db.commit()
    audit(db, user.id, membership.organization_id, "procurement.purchase_order.escalated",
          "purchase_order", order.id, f"delegation:{row.id};from:{principal.user_id};to:{target.user_id}")
    return {"order_id": order.id, "delegation_id": row.id, "principal_user_id": principal.user_id,
            "escalated_to_user_id": target.user_id, "approval_level": next_rule.approval_level,
            "expires_at": ends.isoformat(), "status": "escalated"}


@router.post("/orders/{order_id}/approve-as-delegate")
def approve_purchase_order_as_delegate(order_id: int, delegation_id: int,
                                       membership=Depends(active_membership),
                                       user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_permission(membership, "create")
    order = db.query(ProcurementPurchaseOrder).filter_by(
        id=order_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not order or not can_access_branch(membership, order.branch_id):
        raise HTTPException(404, "Purchase order not found")
    if order.status != "draft" or order.created_by == user.id:
        raise HTTPException(409, "Order is not awaiting approval or creator cannot approve")
    delegation = db.query(ProcurementApprovalDelegation).filter_by(
        id=delegation_id, organization_id=membership.organization_id,
        delegate_user_id=user.id, revoked_at=None,
    ).with_for_update().first()
    now = datetime.now(timezone.utc)
    if not delegation or not (delegation.starts_at <= now <= delegation.ends_at):
        raise HTTPException(403, "No active delegation authorizes this approval")
    if delegation.branch_id and delegation.branch_id != order.branch_id:
        raise HTTPException(403, "Delegation does not cover this purchase-order branch")
    principal_membership = db.query(Membership).filter_by(
        organization_id=membership.organization_id, user_id=delegation.principal_user_id, is_active=True
    ).first()
    if not principal_membership:
        raise HTTPException(403, "Delegating approver is no longer an active member")
    lines = db.query(ProcurementPurchaseOrderLine).filter_by(
        organization_id=membership.organization_id, purchase_order_id=order.id
    ).all()
    amount = sum((Decimal(x.quantity_ordered) * Decimal(x.unit_cost) for x in lines), Decimal("0.00"))
    rules = db.query(ProcurementApprovalRule).filter(
        ProcurementApprovalRule.organization_id == membership.organization_id,
        ProcurementApprovalRule.is_active == True,
        ProcurementApprovalRule.minimum_amount <= amount,
    ).order_by(ProcurementApprovalRule.approval_level).all()
    rules = [x for x in rules if x.maximum_amount is None or amount <= x.maximum_amount]
    if not rules:
        raise HTTPException(409, "No approval policy applies to this purchase order")
    if delegation.principal_user_id == order.created_by:
        raise HTTPException(403, "The purchase-order creator cannot delegate approval of their own order")
    actions = db.query(ProcurementApprovalAction).filter_by(
        organization_id=membership.organization_id, entity_type="purchase_order", entity_id=order.id
    ).all()
    action_levels = {x.approval_level for x in actions if x.action == "approved"}
    next_rule = next((x for x in rules if x.approval_level not in action_levels), None)
    if not next_rule or next_rule.approval_level != rules[0].approval_level:
        # A later level may be delegated only after all earlier levels have approved.
        next_rule = next((x for x in rules if x.approval_level not in action_levels), None)
    if not next_rule or next_rule.approver_role != principal_membership.role:
        raise HTTPException(403, "Delegation principal is not eligible for the current approval level")
    if db.query(ProcurementApprovalAction).filter_by(
        organization_id=membership.organization_id, entity_type="purchase_order",
        entity_id=order.id, approval_level=next_rule.approval_level
    ).first():
        raise HTTPException(409, "This approval level has already been decided")
    db.add(ProcurementApprovalAction(
        organization_id=membership.organization_id, entity_type="purchase_order",
        entity_id=order.id, approval_level=next_rule.approval_level,
        approver_user_id=user.id, action="approved", note=f"Delegated for user {delegation.principal_user_id}",
    ))
    approved_levels = action_levels | {next_rule.approval_level}
    if all(rule.approval_level in approved_levels for rule in rules):
        order.status = "approved"
        order.approved_by = user.id
        order.approved_at = now
    db.commit()
    audit(db, user.id, membership.organization_id, "procurement.purchase_order.delegated_approval",
          "purchase_order", order.id, f"delegation:{delegation.id};level:{next_rule.approval_level}")
    return {"id": order.id, "status": order.status, "approved_level": next_rule.approval_level,
            "remaining_levels": [x.approval_level for x in rules if x.approval_level not in approved_levels]}




class SupplierPortalQuoteLineIn(BaseModel):
    rfq_line_id: int = Field(gt=0)
    unit_price: Decimal = Field(ge=0, multiple_of=CENT, le=Decimal("9999999999999999"))
    tax_rate: Decimal = Field(default=Decimal("0"), ge=0, le=100)


class SupplierPortalQuoteIn(BaseModel):
    currency: str = Field(default="KES", pattern=r"^[A-Z]{3}$")
    delivery_days: int = Field(ge=0, le=3650)
    lines: list[SupplierPortalQuoteLineIn] = Field(min_length=1, max_length=200)

    @model_validator(mode="after")
    def unique_lines(self):
        ids = [x.rfq_line_id for x in self.lines]
        if len(ids) != len(set(ids)):
            raise ValueError("Each RFQ line must be quoted exactly once")
        return self


@router.get("/supplier-portal/rfqs")
def supplier_portal_rfqs(token: str = Header(default="", alias="X-Supplier-Portal-Token"),
                          db: Session = Depends(get_db)):
    access, supplier = _portal_supplier(token, db)
    invitations = db.query(ProcurementRFQInvitation).filter_by(
        organization_id=access.organization_id, supplier_id=supplier.id
    ).all()
    result = []
    for invite in invitations:
        rfq = db.query(ProcurementRFQ).filter_by(
            id=invite.rfq_id, organization_id=access.organization_id, status="open"
        ).first()
        if not rfq:
            continue
        lines = db.query(ProcurementRFQLine).filter_by(
            rfq_id=rfq.id, organization_id=access.organization_id
        ).order_by(ProcurementRFQLine.id).all()
        result.append({"id": rfq.id, "rfq_number": rfq.rfq_number,
                       "closing_date": rfq.closing_date.isoformat(),
                       "status": invite.status,
                       "lines": [{"id": x.id, "product_id": x.product_id, "quantity": str(x.quantity)} for x in lines]})
    return result


@router.post("/supplier-portal/rfqs/{rfq_id}/quotes", status_code=201)
def supplier_portal_submit_quote(rfq_id: int, payload: SupplierPortalQuoteIn,
                                 token: str = Header(default="", alias="X-Supplier-Portal-Token"),
                                 db: Session = Depends(get_db)):
    access, supplier = _portal_supplier(token, db)
    rfq = db.query(ProcurementRFQ).filter_by(
        id=rfq_id, organization_id=access.organization_id, status="open"
    ).with_for_update().first()
    if not rfq or rfq.closing_date.replace(tzinfo=timezone.utc) < datetime.now(timezone.utc):
        raise HTTPException(404, "Open RFQ not found")
    invitation = db.query(ProcurementRFQInvitation).filter_by(
        organization_id=access.organization_id, rfq_id=rfq.id, supplier_id=supplier.id
    ).first()
    if not invitation:
        raise HTTPException(403, "Supplier was not invited to this RFQ")
    if db.query(ProcurementRFQQuote).filter_by(
        organization_id=access.organization_id, rfq_id=rfq.id, supplier_id=supplier.id
    ).first():
        raise HTTPException(409, "Supplier has already submitted a quotation")
    rfq_lines = db.query(ProcurementRFQLine).filter_by(
        organization_id=access.organization_id, rfq_id=rfq.id
    ).all()
    if {x.rfq_line_id for x in payload.lines} != {x.id for x in rfq_lines}:
        raise HTTPException(422, "Quotation must price every RFQ line exactly once")
    quote = ProcurementRFQQuote(
        organization_id=access.organization_id, rfq_id=rfq.id, supplier_id=supplier.id,
        currency=payload.currency, delivery_days=payload.delivery_days, status="submitted",
        submitted_by=access.created_by,
    )
    db.add(quote)
    db.flush()
    for item in payload.lines:
        db.add(ProcurementRFQQuoteLine(
            organization_id=access.organization_id, quote_id=quote.id,
            rfq_line_id=item.rfq_line_id, unit_price=item.unit_price, tax_rate=item.tax_rate,
        ))
    invitation.status = "quoted"
    db.commit()
    return {"id": quote.id, "rfq_id": rfq.id, "status": "submitted"}


@router.get("/supplier-portal/purchase-orders/{order_id}")
def supplier_portal_purchase_order_detail(order_id: int,
        token: str = Header(default="", alias="X-Supplier-Portal-Token"), db: Session = Depends(get_db)):
    access, supplier = _portal_supplier(token, db)
    order = db.query(ProcurementPurchaseOrder).filter_by(
        id=order_id, organization_id=access.organization_id, supplier_id=supplier.id
    ).first()
    if not order or order.status not in {"approved", "partially_received", "received", "closed"}:
        raise HTTPException(404, "Purchase order not found")
    lines = db.query(ProcurementPurchaseOrderLine).filter_by(
        organization_id=access.organization_id, purchase_order_id=order.id
    ).all()
    return {"id": order.id, "order_number": order.order_number, "status": order.status,
            "currency": order.currency, "notes": order.notes,
            "lines": [{"id": x.id, "product_id": x.product_id, "quantity_ordered": str(x.quantity_ordered),
                       "quantity_received": str(x.quantity_received), "unit_cost": str(x.unit_cost)} for x in lines]}


@router.post("/supplier-portal/tokens/{token_id}/revoke")
def revoke_supplier_portal_token(token_id: int, membership=Depends(active_membership),
                                 user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_permission(membership, "manage")
    row = db.query(ProcurementSupplierPortalToken).filter_by(
        id=token_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not row:
        raise HTTPException(404, "Supplier portal token not found")
    if row.revoked_at is None:
        row.revoked_at = datetime.now(timezone.utc)
        db.commit()
        audit(db, user.id, membership.organization_id, "procurement.supplier_portal.token_revoked",
              "supplier_portal_token", row.id)
    return {"id": row.id, "status": "revoked"}

@router.post("/supplier-portal/tokens", status_code=201)
def create_supplier_portal_token(payload: PortalTokenIn, membership=Depends(active_membership),
                                 user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_permission(membership, "manage")
    if branch_scope_ids(membership) is not None:
        raise HTTPException(403, "Supplier portal access tokens require organization-wide branch access")
    supplier = db.query(ProcurementSupplier).filter_by(
        id=payload.supplier_id, organization_id=membership.organization_id, is_active=True
    ).first()
    if not supplier:
        raise HTTPException(404, "Supplier not found")
    expires = payload.expires_at if payload.expires_at.tzinfo else payload.expires_at.replace(tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    if expires <= now or expires > now + timedelta(days=366):
        raise HTTPException(422, "Portal token expiry must be within the next 12 months")
    raw = secrets.token_urlsafe(32)
    row = ProcurementSupplierPortalToken(
        organization_id=membership.organization_id, supplier_id=supplier.id,
        token_hash=hashlib.sha256(raw.encode()).hexdigest(),
        scopes={"read_purchase_orders": True, "read_invoices": True, "read_rfqs": True, "delivery_updates": True, "acknowledge_amendments": True},
        expires_at=expires, created_by=user.id,
    )
    db.add(row)
    db.commit()
    audit(db, user.id, membership.organization_id, "procurement.supplier_portal.token_created",
          "supplier_portal_token", row.id, f"supplier:{supplier.id};expires:{expires.isoformat()}")
    return {"id": row.id, "supplier_id": supplier.id, "token": raw,
            "expires_at": expires.isoformat(), "warning": "Store this token securely; it cannot be retrieved again."}


def _portal_supplier(token, db):
    if not token or len(token) > 200:
        raise HTTPException(401, "Supplier portal token is required")
    digest = hashlib.sha256(token.encode()).hexdigest()
    row = db.query(ProcurementSupplierPortalToken).filter_by(token_hash=digest).first()
    now = datetime.now(timezone.utc)
    if not row or row.revoked_at or row.expires_at <= now:
        raise HTTPException(401, "Supplier portal token is invalid or expired")
    supplier = db.query(ProcurementSupplier).filter_by(
        id=row.supplier_id, organization_id=row.organization_id, is_active=True
    ).first()
    if not supplier:
        raise HTTPException(401, "Supplier portal access is no longer active")
    return row, supplier


@router.get("/supplier-portal/purchase-orders")
def supplier_portal_purchase_orders(token: str = Header(default="", alias="X-Supplier-Portal-Token"),
                                    db: Session = Depends(get_db)):
    access, supplier = _portal_supplier(token, db)
    rows = db.query(ProcurementPurchaseOrder).filter(
        ProcurementPurchaseOrder.organization_id == access.organization_id,
        ProcurementPurchaseOrder.supplier_id == supplier.id,
        ProcurementPurchaseOrder.status.in_({"approved", "partially_received", "received", "closed"}),
    ).order_by(ProcurementPurchaseOrder.id.desc()).limit(200).all()
    return [{"id": x.id, "order_number": x.order_number, "status": x.status,
             "currency": x.currency, "created_at": x.created_at.isoformat()} for x in rows]


@router.get("/supplier-portal/invoices")
def supplier_portal_invoices(token: str = Header(default="", alias="X-Supplier-Portal-Token"),
                              db: Session = Depends(get_db)):
    access, supplier = _portal_supplier(token, db)
    rows = db.query(ProcurementSupplierInvoice).filter_by(
        organization_id=access.organization_id, supplier_id=supplier.id
    ).order_by(ProcurementSupplierInvoice.id.desc()).limit(200).all()
    return [{"id": x.id, "invoice_number": x.invoice_number, "invoice_date": x.invoice_date.date().isoformat(),
             "currency": x.currency, "status": x.status, "subtotal": str(x.subtotal),
             "tax_total": str(x.tax_total), "total": str(Decimal(x.subtotal)+Decimal(x.tax_total))}
            for x in rows]


@router.post("/supplier-portal/delivery-updates", status_code=201)
def supplier_portal_delivery_update(payload: dict,
                                    token: str = Header(default="", alias="X-Supplier-Portal-Token"),
                                    db: Session = Depends(get_db)):
    access, supplier = _portal_supplier(token, db)
    order_id = payload.get("purchase_order_id")
    status = payload.get("status")
    note = str(payload.get("note", "")).strip()
    if not isinstance(order_id, int) or status not in {"dispatched", "in_transit", "delayed", "delivered"} or len(note) > 500:
        raise HTTPException(422, "Valid purchase_order_id, delivery status and note are required")
    order = db.query(ProcurementPurchaseOrder).filter_by(
        id=order_id, organization_id=access.organization_id, supplier_id=supplier.id
    ).first()
    if not order or order.status not in {"approved", "partially_received", "received"}:
        raise HTTPException(404, "Purchase order not found")
    event = Record(organization_id=access.organization_id, module_key="procurement",
        record_type="supplier_delivery_update",
        data={"supplier_id": supplier.id, "purchase_order_id": order.id,
              "status": status, "note": note, "reported_at": datetime.now(timezone.utc).isoformat()},
        branch_id=order.branch_id, created_by=access.created_by)
    db.add(event)
    db.commit()
    return {"id": event.id, "purchase_order_id": order.id, "status": status, "recorded": True}


@router.post("/supplier-statements", status_code=201)
def import_supplier_statement(payload: SupplierStatementIn, membership=Depends(active_membership),
                              user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_permission(membership, "manage")
    if branch_scope_ids(membership) is not None:
        raise HTTPException(403, "Supplier statement reconciliation requires organization-wide branch access")
    supplier = db.query(ProcurementSupplier).filter_by(
        id=payload.supplier_id, organization_id=membership.organization_id
    ).first()
    if not supplier:
        raise HTTPException(404, "Supplier not found")
    if payload.end_date < payload.start_date:
        raise HTTPException(422, "Statement end date cannot precede start date")
    if len(payload.lines) != len({(x.transaction_date, x.reference, x.description) for x in payload.lines}):
        raise HTTPException(422, "Duplicate statement lines are not allowed")
    row = ProcurementSupplierStatement(
        organization_id=membership.organization_id, supplier_id=supplier.id,
        statement_reference=payload.statement_reference.strip(),
        start_date=datetime.combine(payload.start_date, time.min, tzinfo=timezone.utc),
        end_date=datetime.combine(payload.end_date, time.max, tzinfo=timezone.utc),
        opening_balance=payload.opening_balance, closing_balance=payload.closing_balance,
        status="open", created_by=user.id,
    )
    db.add(row)
    db.flush()
    for number, item in enumerate(payload.lines, start=1):
        db.add(ProcurementSupplierStatementLine(
            organization_id=membership.organization_id, statement_id=row.id, line_number=number,
            transaction_date=datetime.combine(item.transaction_date, time.min, tzinfo=timezone.utc),
            description=item.description.strip(), reference=item.reference.strip(), amount=item.amount,
        ))
    db.commit()
    audit(db, user.id, membership.organization_id, "procurement.supplier_statement.imported",
          "supplier_statement", row.id, row.statement_reference)
    return {"id": row.id, "statement_reference": row.statement_reference,
            "line_count": len(payload.lines), "status": row.status}



@router.get("/supplier-statements")
def list_supplier_statements(q: str = "", limit: int = 100,
                             membership=Depends(active_membership), db: Session = Depends(get_db)):
    require_permission(membership, "read")
    if branch_scope_ids(membership) is not None:
        raise HTTPException(403, "Supplier statement reconciliation requires organization-wide branch access")
    query = db.query(ProcurementSupplierStatement, ProcurementSupplier.name).join(
        ProcurementSupplier, ProcurementSupplier.id == ProcurementSupplierStatement.supplier_id
    ).filter(ProcurementSupplierStatement.organization_id == membership.organization_id)
    if q.strip():
        query = query.filter(or_(
            ProcurementSupplierStatement.statement_reference.ilike(f"%{q.strip()}%"),
            ProcurementSupplier.name.ilike(f"%{q.strip()}%"),
        ))
    rows = query.order_by(ProcurementSupplierStatement.created_at.desc()).limit(min(max(limit, 1), 500)).all()
    return [{"id": row.id, "supplier_id": row.supplier_id, "supplier": supplier_name,
             "statement_reference": row.statement_reference, "start_date": row.start_date.isoformat(),
             "end_date": row.end_date.isoformat(), "opening_balance": str(row.opening_balance),
             "closing_balance": str(row.closing_balance), "status": row.status,
             "created_at": row.created_at.isoformat()} for row, supplier_name in rows]


@router.get("/supplier-statements/{statement_id}")
def get_supplier_statement(statement_id: int, membership=Depends(active_membership),
                           db: Session = Depends(get_db)):
    require_permission(membership, "read")
    if branch_scope_ids(membership) is not None:
        raise HTTPException(403, "Supplier statement access requires organization-wide branch access")
    row = db.query(ProcurementSupplierStatement).filter_by(
        id=statement_id, organization_id=membership.organization_id
    ).first()
    if not row:
        raise HTTPException(404, "Supplier statement not found")
    if row.status == "reconciled":
        return {"id": row.id, "status": "already_reconciled"}
    if row.status != "open":
        raise HTTPException(409, "Only an open supplier statement can be reconciled")
    lines = db.query(ProcurementSupplierStatementLine).filter_by(
        statement_id=row.id, organization_id=membership.organization_id
    ).order_by(ProcurementSupplierStatementLine.line_number).all()
    return {"id": row.id, "supplier_id": row.supplier_id, "statement_reference": row.statement_reference,
            "opening_balance": str(row.opening_balance), "closing_balance": str(row.closing_balance),
            "status": row.status,
            "lines": [{"id": x.id, "line_number": x.line_number, "date": x.transaction_date.date().isoformat(),
                       "description": x.description, "reference": x.reference, "amount": str(x.amount),
                       "matched_invoice_id": x.matched_invoice_id, "matched_payment_id": x.matched_payment_id,
                       "matched_credit_note_id": x.matched_credit_note_id,
                       "matched_settlement_id": x.matched_settlement_id}
                      for x in lines]}


@router.post("/supplier-statements/{statement_id}/lines/{line_id}/match")
def match_supplier_statement_line(statement_id: int, line_id: int, payload: StatementMatchIn,
                                  membership=Depends(active_membership), user: User = Depends(current_user),
                                  db: Session = Depends(get_db)):
    require_permission(membership, "manage")
    if branch_scope_ids(membership) is not None:
        raise HTTPException(403, "Supplier statement matching requires organization-wide branch access")
    statement = db.query(ProcurementSupplierStatement).filter_by(
        id=statement_id, organization_id=membership.organization_id, status="open"
    ).with_for_update().first()
    line = db.query(ProcurementSupplierStatementLine).filter_by(
        id=line_id, statement_id=statement_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not statement or not line:
        raise HTTPException(404, "Open supplier statement line not found")
    if (line.matched_invoice_id or line.matched_payment_id
            or line.matched_credit_note_id or line.matched_settlement_id):
        raise HTTPException(409, "Statement line is already matched")
    if payload.invoice_id:
        target = db.query(AccountingInvoice).filter_by(
            id=payload.invoice_id, organization_id=membership.organization_id,
            supplier_id=statement.supplier_id, invoice_type="payable",
        ).first()
        duplicate_target = db.query(ProcurementSupplierStatementLine).filter(
            ProcurementSupplierStatementLine.organization_id == membership.organization_id,
            ProcurementSupplierStatementLine.matched_invoice_id == payload.invoice_id,
            ProcurementSupplierStatementLine.id != line.id,
        ).first()
        if (not target or Decimal(target.subtotal + target.tax_total) != abs(Decimal(line.amount))
                or Decimal(line.amount) <= 0
                or target.issue_date.date() < statement.start_date.date()
                or target.issue_date.date() > statement.end_date.date()
                or target.status not in {"posted", "partially_paid", "paid"}
                or duplicate_target):
            raise HTTPException(422, "Invoice supplier, period, sign, status or amount does not match the statement line")
        line.matched_invoice_id = target.id
    elif payload.payment_id:
        target = db.query(AccountingInvoicePayment).join(
            AccountingInvoice, AccountingInvoice.id == AccountingInvoicePayment.invoice_id
        ).filter(AccountingInvoicePayment.id == payload.payment_id,
                 AccountingInvoicePayment.organization_id == membership.organization_id,
                 AccountingInvoice.supplier_id == statement.supplier_id).first()
        duplicate_target = db.query(ProcurementSupplierStatementLine).filter(
            ProcurementSupplierStatementLine.organization_id == membership.organization_id,
            ProcurementSupplierStatementLine.matched_payment_id == payload.payment_id,
            ProcurementSupplierStatementLine.id != line.id,
        ).first()
        payment_in_matched_batch = db.query(ProcurementSupplierStatementLine).join(
            ProcurementSettlement,
            ProcurementSettlement.id == ProcurementSupplierStatementLine.matched_settlement_id,
        ).join(ProcurementSettlementAllocation,
               ProcurementSettlementAllocation.settlement_id == ProcurementSettlement.id).filter(
            ProcurementSupplierStatementLine.organization_id == membership.organization_id,
            ProcurementSettlementAllocation.accounting_payment_id == payload.payment_id,
        ).first()
        if (not target or Decimal(target.amount) != abs(Decimal(line.amount))
                or Decimal(line.amount) >= 0
                or target.payment_date.date() < statement.start_date.date()
                or target.payment_date.date() > statement.end_date.date()
                or duplicate_target or payment_in_matched_batch):
            raise HTTPException(422, "Payment supplier, period, sign or amount does not match the statement line")
        line.matched_payment_id = target.id
    elif payload.credit_note_id:
        target = db.query(AccountingCreditNote).join(
            AccountingInvoice, AccountingInvoice.id == AccountingCreditNote.invoice_id
        ).filter(AccountingCreditNote.id == payload.credit_note_id,
                 AccountingCreditNote.organization_id == membership.organization_id,
                 AccountingCreditNote.status == "posted",
                 AccountingInvoice.supplier_id == statement.supplier_id).first()
        duplicate_target = db.query(ProcurementSupplierStatementLine).filter(
            ProcurementSupplierStatementLine.organization_id == membership.organization_id,
            ProcurementSupplierStatementLine.matched_credit_note_id == payload.credit_note_id,
            ProcurementSupplierStatementLine.id != line.id,
        ).first()
        if (not target or Decimal(target.total) != abs(Decimal(line.amount))
                or Decimal(line.amount) >= 0
                or target.issue_date.date() < statement.start_date.date()
                or target.issue_date.date() > statement.end_date.date()
                or duplicate_target):
            raise HTTPException(422, "Credit note supplier, period, sign or amount does not match the statement line")
        line.matched_credit_note_id = target.id
    elif payload.settlement_id:
        target = db.query(ProcurementSettlement).filter_by(
            id=payload.settlement_id, organization_id=membership.organization_id,
            supplier_id=statement.supplier_id, status="settled",
        ).first()
        duplicate_target = db.query(ProcurementSupplierStatementLine).filter(
            ProcurementSupplierStatementLine.organization_id == membership.organization_id,
            ProcurementSupplierStatementLine.matched_settlement_id == payload.settlement_id,
            ProcurementSupplierStatementLine.id != line.id,
        ).first()
        allocation_payment_ids = [x[0] for x in db.query(ProcurementSettlementAllocation.accounting_payment_id).filter(
            ProcurementSettlementAllocation.organization_id == membership.organization_id,
            ProcurementSettlementAllocation.settlement_id == payload.settlement_id,
            ProcurementSettlementAllocation.accounting_payment_id.is_not(None),
        ).all()]
        individually_matched = db.query(ProcurementSupplierStatementLine).filter(
            ProcurementSupplierStatementLine.organization_id == membership.organization_id,
            ProcurementSupplierStatementLine.matched_payment_id.in_(allocation_payment_ids or [-1]),
        ).first()
        if (not target or Decimal(target.amount) != abs(Decimal(line.amount))
                or Decimal(line.amount) >= 0
                or target.payment_date.date() < statement.start_date.date()
                or target.payment_date.date() > statement.end_date.date()
                or duplicate_target or individually_matched):
            raise HTTPException(422, "Settlement supplier, period, sign, amount or prior payment matching does not match the statement line")
        line.matched_settlement_id = target.id
    line.matched_by = user.id
    line.matched_at = datetime.now(timezone.utc)
    db.commit()
    return {"id": line.id, "status": "matched"}


@router.post("/supplier-statements/{statement_id}/reconcile")
def reconcile_supplier_statement(statement_id: int, membership=Depends(active_membership),
                                 user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_permission(membership, "manage")
    if branch_scope_ids(membership) is not None:
        raise HTTPException(403, "Supplier statement reconciliation requires organization-wide branch access")
    row = db.query(ProcurementSupplierStatement).filter_by(
        id=statement_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not row:
        raise HTTPException(404, "Supplier statement not found")
    if row.status == "reconciled":
        return {"id": row.id, "status": "already_reconciled"}
    lines = db.query(ProcurementSupplierStatementLine).filter_by(
        statement_id=row.id, organization_id=membership.organization_id
    ).all()
    unmatched = [x.id for x in lines if not x.matched_invoice_id and not x.matched_payment_id
                 and not x.matched_credit_note_id and not x.matched_settlement_id]
    calculated = Decimal(row.opening_balance) + sum((Decimal(x.amount) for x in lines), Decimal("0.00"))
    if unmatched:
        raise HTTPException(409, {"message": "All supplier statement lines must be matched", "unmatched_line_ids": unmatched})
    if calculated != Decimal(row.closing_balance):
        raise HTTPException(409, {"message": "Supplier statement opening/closing balances do not reconcile",
                                   "calculated_closing_balance": str(calculated),
                                   "statement_closing_balance": str(row.closing_balance)})
    row.status = "reconciled"
    row.reconciled_by = user.id
    row.reconciled_at = datetime.now(timezone.utc)
    db.commit()
    audit(db, user.id, membership.organization_id, "procurement.supplier_statement.reconciled",
          "supplier_statement", row.id)
    return {"id": row.id, "status": row.status, "matched_lines": len(lines),
            "closing_balance": str(calculated)}






@router.post("/supplier-invoices/{supplier_invoice_id}/integrate-to-ap", status_code=201)
def auto_integrate_supplier_invoice_to_ap(supplier_invoice_id: int, payload: AutoAPIntegrationIn,
                                          membership=Depends(active_membership), user: User = Depends(current_user),
                                          db: Session = Depends(get_db)):
    """Map every matched supplier invoice line to a configured default expense/asset account and submit AP for maker-checker approval."""
    require_permission(membership, "manage")
    source = db.query(ProcurementSupplierInvoice).filter_by(
        id=supplier_invoice_id, organization_id=membership.organization_id
    ).first()
    if not source:
        raise HTTPException(404, "Matched supplier invoice not found")
    if source.status == "accounted":
        from app.core.models import AccountingProcurementLink
        link = db.query(AccountingProcurementLink).filter_by(
            organization_id=membership.organization_id, procurement_invoice_id=source.id
        ).first()
        if link:
            return {"procurement_invoice_id": source.id, "accounting_invoice_id": link.accounting_invoice_id,
                    "status": "already_integrated"}
    if source.status != "matched":
        raise HTTPException(409, "Only a three-way-matched supplier invoice can be integrated")
    source_lines = db.query(ProcurementSupplierInvoiceLine).filter_by(
        organization_id=membership.organization_id, invoice_id=source.id
    ).order_by(ProcurementSupplierInvoiceLine.id).all()
    if not source_lines:
        raise HTTPException(409, "Matched supplier invoice has no invoice lines")
    from app.api.accounting_completion import ProcurementAPIntegrationIn, ProcurementAPLineMapping, integrate_procurement_invoice_to_ap
    integration = ProcurementAPIntegrationIn(
        due_date=payload.due_date,
        payable_control_account_id=payload.payable_control_account_id,
        tax_account_id=payload.tax_account_id,
        lines=[ProcurementAPLineMapping(
            supplier_invoice_line_id=line.id, expense_account_id=payload.expense_account_id
        ) for line in source_lines],
    )
    result = integrate_procurement_invoice_to_ap(
        supplier_invoice_id, integration, membership, user, db
    )
    return {**result, "mapping_mode": "organization_selected_default_expense_account",
            "maker_checker": "pending_approval"}


@router.post("/goods-receipts/{receipt_id}/landed-costs", status_code=201)
def create_landed_cost(receipt_id: int, payload: LandedCostCreateIn,
                       membership=Depends(active_membership), user: User = Depends(current_user),
                       db: Session = Depends(get_db)):
    """Create a supplier AP draft for freight/duty/etc and allocate it across inspected GRN batches."""
    require_permission(membership, "manage")
    existing = db.query(ProcurementLandedCost).filter_by(
        organization_id=membership.organization_id, idempotency_key=payload.idempotency_key
    ).first()
    if existing:
        existing_invoice = db.query(AccountingInvoice).filter_by(
            id=existing.accounting_invoice_id, organization_id=membership.organization_id
        ).first()
        existing_line = db.query(AccountingInvoiceLine).filter_by(
            organization_id=membership.organization_id, invoice_id=existing.accounting_invoice_id
        ).first() if existing_invoice else None
        if (existing.goods_receipt_id != receipt_id or existing.invoice_number != payload.invoice_number.strip()
                or existing.reference != payload.reference.strip() or Decimal(existing.amount) != payload.amount
                or existing.allocation_basis != payload.allocation_basis or existing.currency != payload.currency
                or existing.invoice_date.date() != payload.invoice_date or existing.due_date.date() != payload.due_date
                or not existing_invoice or Decimal(existing_invoice.tax_total) != payload.tax_total
                or existing_invoice.control_account_id != payload.payable_control_account_id
                or not existing_line or existing_line.account_id != payload.inventory_asset_account_id
                or existing_line.tax_account_id != payload.tax_account_id):
            raise HTTPException(409, "Landed-cost idempotency key was used with different data")
        return {"id": existing.id, "accounting_invoice_id": existing.accounting_invoice_id,
                "status": existing.status, "result": "already_exists"}
    receipt = db.query(ProcurementGoodsReceipt).filter_by(
        id=receipt_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not receipt:
        raise HTTPException(404, "Goods receipt not found")
    if receipt.status != "inspected":
        raise HTTPException(409, "Landed costs can only be allocated to an inspected goods receipt")
    if not receipt.branch_id or not can_access_branch(membership, receipt.branch_id):
        raise HTTPException(404, "Goods receipt not found")
    order = db.query(ProcurementPurchaseOrder).filter_by(
        id=receipt.purchase_order_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not order:
        raise HTTPException(404, "Purchase order not found")
    if order.currency != payload.currency:
        raise HTTPException(422, "Landed-cost currency must match the purchase order currency")
    from app.core.models import Organization
    organization = db.query(Organization).filter_by(id=membership.organization_id, is_active=True).first()
    if not organization or payload.currency != organization.currency:
        raise HTTPException(422, "Landed-cost currency must match the accounting base currency")
    asset = db.query(AccountingAccount).filter_by(
        id=payload.inventory_asset_account_id, organization_id=membership.organization_id, is_active=True
    ).first()
    payable = db.query(AccountingAccount).filter_by(
        id=payload.payable_control_account_id, organization_id=membership.organization_id, is_active=True
    ).first()
    if not asset or asset.account_type != "asset":
        raise HTTPException(422, "Landed-cost capitalization requires an active inventory asset account")
    if not payable or payable.account_type != "liability":
        raise HTTPException(422, "Landed-cost supplier invoice requires an active AP liability control account")
    tax_account = None
    if payload.tax_total > 0:
        if not payload.tax_account_id:
            raise HTTPException(422, "A recoverable input-tax asset account is required when landed-cost tax is supplied")
        tax_account = db.query(AccountingAccount).filter_by(
            id=payload.tax_account_id, organization_id=membership.organization_id, is_active=True
        ).first()
        if not tax_account or tax_account.account_type != "asset":
            raise HTTPException(422, "Landed-cost input-tax account must be an active asset account")
    elif payload.tax_account_id:
        raise HTTPException(422, "Omit the tax account when landed-cost tax is zero")
    receipt_lines = db.query(ProcurementGoodsReceiptLine).filter_by(
        goods_receipt_id=receipt.id, organization_id=membership.organization_id
    ).order_by(ProcurementGoodsReceiptLine.id).with_for_update().all()
    eligible = []
    for line in receipt_lines:
        if Decimal(line.quantity_accepted) <= 0:
            continue
        if not line.inventory_batch_id:
            raise HTTPException(409, "Every accepted GRN line must be batch-linked before landed-cost capitalization")
        batch = db.query(InventoryBatch).filter(
            InventoryBatch.id == line.inventory_batch_id,
            InventoryBatch.organization_id == membership.organization_id,
            InventoryBatch.status == "available",
            InventoryBatch.product_id == line.product_id,
            InventoryBatch.warehouse_id.in_(db.query(InventoryWarehouse.id).filter_by(
                organization_id=membership.organization_id, branch_id=receipt.branch_id, is_active=True,
            )),
        ).with_for_update().first()
        if not batch:
            raise HTTPException(409, "An accepted receipt batch is no longer available for landed-cost allocation")
        po_line = db.query(ProcurementPurchaseOrderLine).filter_by(
            id=line.purchase_order_line_id, purchase_order_id=order.id,
            organization_id=membership.organization_id
        ).first()
        if not po_line or po_line.product_id != line.product_id:
            raise HTTPException(409, "Goods receipt line no longer matches its purchase-order line")
        quantity = Decimal(line.quantity_accepted)
        base_value = quantity * Decimal(po_line.unit_cost)
        weight = quantity if payload.allocation_basis == "quantity" else (base_value if payload.allocation_basis == "value" else Decimal("1"))
        eligible.append((line, batch, quantity, weight))
    if not eligible:
        raise HTTPException(409, "The inspected receipt contains no accepted batch-managed quantities")
    total_weight = sum((item[3] for item in eligible), Decimal("0"))
    if total_weight <= 0:
        raise HTTPException(422, "Landed-cost allocation basis has no positive weight")
    allocations = []
    allocated = Decimal("0.00")
    for index, (line, batch, quantity, weight) in enumerate(eligible):
        amount = payload.amount - allocated if index == len(eligible) - 1 else (payload.amount * weight / total_weight).quantize(CENT)
        allocated += amount
        allocations.append((line, batch, quantity, amount))
    invoice_number = "LAND-" + payload.invoice_number.strip()
    if db.query(AccountingInvoice).filter_by(
        organization_id=membership.organization_id, invoice_number=invoice_number
    ).first():
        raise HTTPException(409, "A landed-cost AP invoice already uses this supplier invoice number")
    invoice = AccountingInvoice(
        organization_id=membership.organization_id, branch_id=order.branch_id,
        invoice_type="payable", supplier_id=order.supplier_id, invoice_number=invoice_number,
        issue_date=datetime.combine(payload.invoice_date, time.min, tzinfo=timezone.utc),
        due_date=datetime.combine(payload.due_date, time.min, tzinfo=timezone.utc),
        currency=payload.currency, control_account_id=payable.id, subtotal=payload.amount,
        tax_total=payload.tax_total, total=payload.amount + payload.tax_total, amount_paid=Decimal("0.00"),
        status="draft", created_by=user.id,
    )
    db.add(invoice)
    db.flush()
    db.add(AccountingInvoiceLine(
        organization_id=membership.organization_id, invoice_id=invoice.id,
        account_id=asset.id, tax_account_id=tax_account.id if tax_account else None,
        description=f"Landed cost {payload.reference.strip()} · GRN {receipt.receipt_number}",
        quantity=Decimal("1.000"), unit_price=payload.amount, subtotal=payload.amount,
        tax_rate=((payload.tax_total * Decimal("100") / payload.amount).quantize(Decimal("0.0001"))
                  if payload.tax_total else Decimal("0.0000")),
        tax_amount=payload.tax_total, total=payload.amount + payload.tax_total,
    ))
    db.add(AccountingInvoiceApproval(
        organization_id=membership.organization_id, invoice_id=invoice.id, submitted_by=user.id, status="pending"
    ))
    landed = ProcurementLandedCost(
        organization_id=membership.organization_id, supplier_id=order.supplier_id,
        purchase_order_id=order.id, goods_receipt_id=receipt.id, accounting_invoice_id=invoice.id,
        reference=payload.reference.strip(), invoice_number=payload.invoice_number.strip(),
        invoice_date=datetime.combine(payload.invoice_date, time.min, tzinfo=timezone.utc),
        due_date=datetime.combine(payload.due_date, time.min, tzinfo=timezone.utc),
        amount=payload.amount, currency=payload.currency, allocation_basis=payload.allocation_basis,
        status="pending_ap_approval", idempotency_key=payload.idempotency_key, created_by=user.id,
    )
    db.add(landed)
    db.flush()
    for line, batch, quantity, amount in allocations:
        db.add(ProcurementLandedCostAllocation(
            organization_id=membership.organization_id, landed_cost_id=landed.id,
            goods_receipt_line_id=line.id, inventory_batch_id=batch.id,
            accepted_quantity=quantity, allocation_amount=amount,
        ))
    audit(db, user.id, membership.organization_id, "procurement.landed_cost.created",
          "procurement_landed_cost", landed.id, f"invoice:{invoice.id};amount:{payload.amount};basis:{payload.allocation_basis}")
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Landed-cost invoice conflicts with another request")
    return {"id": landed.id, "accounting_invoice_id": invoice.id, "invoice_number": invoice.invoice_number,
            "status": landed.status, "allocation_basis": landed.allocation_basis,
            "allocations": [{"goods_receipt_line_id": line.id, "inventory_batch_id": batch.id,
                             "accepted_quantity": str(quantity), "allocation_amount": str(amount)}
                            for line, batch, quantity, amount in allocations]}


@router.post("/landed-costs/{landed_cost_id}/capitalize")
def capitalize_landed_cost(landed_cost_id: int, membership=Depends(active_membership),
                            user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Release approved AP landed-cost charges into batch valuation exactly once."""
    require_permission(membership, "manage")
    landed = db.query(ProcurementLandedCost).filter_by(
        id=landed_cost_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not landed:
        raise HTTPException(404, "Landed-cost record not found")
    if landed.status == "capitalized":
        return {"id": landed.id, "status": "already_capitalized", "accounting_invoice_id": landed.accounting_invoice_id}
    if landed.created_by == user.id:
        raise HTTPException(403, "Landed-cost creator cannot independently capitalize the charge")
    invoice = db.query(AccountingInvoice).filter_by(
        id=landed.accounting_invoice_id, organization_id=membership.organization_id, invoice_type="payable"
    ).with_for_update().first()
    if not invoice or invoice.status not in {"posted", "partially_paid", "paid"}:
        raise HTTPException(409, "The linked AP invoice must be approved and posted before capitalization")
    receipt = db.query(ProcurementGoodsReceipt).filter_by(
        id=landed.goods_receipt_id, organization_id=membership.organization_id
    ).first()
    if not receipt or not can_access_branch(membership, receipt.branch_id):
        raise HTTPException(404, "Goods receipt not found")
    allocations = db.query(ProcurementLandedCostAllocation).filter_by(
        organization_id=membership.organization_id, landed_cost_id=landed.id
    ).order_by(ProcurementLandedCostAllocation.inventory_batch_id).all()
    if not allocations or sum((Decimal(x.allocation_amount) for x in allocations), Decimal("0.00")) != Decimal(landed.amount):
        raise HTTPException(409, "Landed-cost allocation total does not reconcile to the supplier invoice")
    for allocation in allocations:
        batch = db.query(InventoryBatch).filter_by(
            id=allocation.inventory_batch_id, organization_id=membership.organization_id
        ).with_for_update().first()
        if not batch:
            raise HTTPException(409, "An allocated inventory batch is missing")
    landed.status = "capitalized"
    landed.capitalized_by = user.id
    landed.capitalized_at = datetime.now(timezone.utc)
    audit(db, user.id, membership.organization_id, "procurement.landed_cost.capitalized",
          "procurement_landed_cost", landed.id, f"accounting_invoice_id:{invoice.id};amount:{landed.amount}")
    db.commit()
    return {"id": landed.id, "status": landed.status, "accounting_invoice_id": invoice.id,
            "capitalized_amount": str(landed.amount), "allocation_count": len(allocations)}


@router.get("/landed-costs")
def list_landed_costs(membership=Depends(active_membership), db: Session = Depends(get_db)):
    require_permission(membership, "read")
    rows = db.query(ProcurementLandedCost).filter_by(
        organization_id=membership.organization_id
    ).order_by(ProcurementLandedCost.id.desc()).limit(500).all()
    visible = []
    for row in rows:
        receipt = db.query(ProcurementGoodsReceipt).filter_by(
            id=row.goods_receipt_id, organization_id=membership.organization_id
        ).first()
        if receipt and can_access_branch(membership, receipt.branch_id):
            visible.append({"id": row.id, "supplier_id": row.supplier_id,
                            "purchase_order_id": row.purchase_order_id, "goods_receipt_id": row.goods_receipt_id,
                            "accounting_invoice_id": row.accounting_invoice_id, "invoice_number": row.invoice_number,
                            "amount": str(row.amount), "currency": row.currency, "allocation_basis": row.allocation_basis,
                            "status": row.status, "capitalized_at": row.capitalized_at.isoformat() if row.capitalized_at else None})
    return visible


@router.post("/supplier-returns/{return_id}/post-credit-note", status_code=201)
def post_supplier_return_credit_note(return_id: int, payload: SupplierReturnCreditNoteIn,
                                     membership=Depends(active_membership), user: User = Depends(current_user),
                                     db: Session = Depends(get_db)):
    """Convert returned accepted goods into a posted AP credit note, tied to the source matched invoice."""
    require_permission(membership, "manage")
    duplicate = db.query(AccountingCreditNote).filter_by(
        organization_id=membership.organization_id, idempotency_key=payload.idempotency_key
    ).first()
    if duplicate:
        if duplicate.credit_note_number != payload.credit_note_number.strip().upper():
            raise HTTPException(409, "Credit-note idempotency key was used for different data")
        return {"id": duplicate.id, "status": "already_posted" if duplicate.status == "posted" else duplicate.status,
                "journal_id": duplicate.journal_id, "total": str(duplicate.total)}
    duplicate_number = db.query(AccountingCreditNote).filter_by(
        organization_id=membership.organization_id,
        credit_note_number=payload.credit_note_number.strip().upper(),
    ).first()
    if duplicate_number:
        raise HTTPException(409, "Supplier credit-note number already exists")
    ret = db.query(ProcurementSupplierReturn).filter_by(
        id=return_id, organization_id=membership.organization_id, status="posted"
    ).with_for_update().first()
    if not ret:
        raise HTTPException(404, "Posted supplier return not found")
    receipt = db.query(ProcurementGoodsReceipt).filter_by(
        id=ret.goods_receipt_id, organization_id=membership.organization_id, status="inspected"
    ).first()
    if not receipt:
        raise HTTPException(409, "Supplier return does not reference an inspected goods receipt")
    order = db.query(ProcurementPurchaseOrder).filter_by(
        id=receipt.purchase_order_id, organization_id=membership.organization_id, supplier_id=ret.supplier_id
    ).first()
    if not order or not can_access_branch(membership, order.branch_id):
        raise HTTPException(404, "Purchase order not found")
    link = db.query(AccountingProcurementLink).filter_by(
        organization_id=membership.organization_id,
    ).join(ProcurementSupplierInvoice,
           ProcurementSupplierInvoice.id == AccountingProcurementLink.procurement_invoice_id).filter(
        ProcurementSupplierInvoice.purchase_order_id == order.id,
        ProcurementSupplierInvoice.supplier_id == ret.supplier_id,
        AccountingProcurementLink.accounting_invoice_id == payload.accounting_invoice_id,
    ).first()
    if not link:
        raise HTTPException(409, "No matched supplier invoice has been integrated into AP for this purchase order")
    invoice = db.query(AccountingInvoice).filter_by(
        id=link.accounting_invoice_id, organization_id=membership.organization_id,
        invoice_type="payable", supplier_id=ret.supplier_id,
    ).with_for_update().first()
    if not invoice or invoice.status not in {"posted", "partially_paid", "paid"}:
        raise HTTPException(409, "Source AP invoice must be posted before supplier credit-note posting")
    if not can_access_branch(membership, invoice.branch_id):
        raise HTTPException(404, "Supplier invoice not found")
    _accounting_assert_period_open(db, membership.organization_id, payload.issue_date)
    return_lines = db.query(ProcurementSupplierReturnLine, ProcurementGoodsReceiptLine).join(
        ProcurementGoodsReceiptLine,
        ProcurementGoodsReceiptLine.id == ProcurementSupplierReturnLine.receipt_line_id
    ).filter(
        ProcurementSupplierReturnLine.organization_id == membership.organization_id,
        ProcurementSupplierReturnLine.return_id == ret.id,
    ).all()
    if not return_lines:
        raise HTTPException(409, "Supplier return has no return lines")
    returned_by_po_line = {}
    for return_line, receipt_line in return_lines:
        po_line_id = receipt_line.purchase_order_line_id
        returned_by_po_line[po_line_id] = returned_by_po_line.get(po_line_id, Decimal("0.00")) + Decimal(return_line.quantity)
    prepared = []
    total_sub = Decimal("0.00")
    total_tax = Decimal("0.00")
    for po_line_id, returned_quantity in returned_by_po_line.items():
        ap_lines = db.query(AccountingInvoiceLine).filter(
            AccountingInvoiceLine.organization_id == membership.organization_id,
            AccountingInvoiceLine.invoice_id == invoice.id,
            AccountingInvoiceLine.description.contains(f"PO line {po_line_id}"),
        ).order_by(AccountingInvoiceLine.id).with_for_update().all()
        remaining_return = returned_quantity
        for ap_line in ap_lines:
            if remaining_return <= 0:
                break
            prior_credited = db.query(func.coalesce(func.sum(AccountingCreditNoteLine.quantity), 0)).join(
                AccountingCreditNote, AccountingCreditNote.id == AccountingCreditNoteLine.credit_note_id
            ).filter(
                AccountingCreditNote.organization_id == membership.organization_id,
                AccountingCreditNote.invoice_id == invoice.id,
                AccountingCreditNote.status == "posted",
                AccountingCreditNoteLine.invoice_line_id == ap_line.id,
            ).scalar() or Decimal("0")
            available = Decimal(ap_line.quantity) - Decimal(prior_credited)
            take = min(remaining_return, available)
            if take <= 0:
                continue
            if take == available:
                sub = Decimal(ap_line.subtotal) - sum(
                    (Decimal(x.subtotal) for x in db.query(AccountingCreditNoteLine).join(
                        AccountingCreditNote, AccountingCreditNote.id == AccountingCreditNoteLine.credit_note_id
                    ).filter(AccountingCreditNote.invoice_id == invoice.id,
                             AccountingCreditNote.status == "posted",
                             AccountingCreditNoteLine.invoice_line_id == ap_line.id).all()), Decimal("0.00"))
                tax = Decimal(ap_line.tax_amount) - sum(
                    (Decimal(x.tax_amount) for x in db.query(AccountingCreditNoteLine).join(
                        AccountingCreditNote, AccountingCreditNote.id == AccountingCreditNoteLine.credit_note_id
                    ).filter(AccountingCreditNote.invoice_id == invoice.id,
                             AccountingCreditNote.status == "posted",
                             AccountingCreditNoteLine.invoice_line_id == ap_line.id).all()), Decimal("0.00"))
            else:
                sub = (Decimal(ap_line.subtotal) * take / Decimal(ap_line.quantity)).quantize(CENT)
                tax = (Decimal(ap_line.tax_amount) * take / Decimal(ap_line.quantity)).quantize(CENT)
            prepared.append((ap_line, take, sub, tax))
            total_sub += sub
            total_tax += tax
            remaining_return -= take
        if remaining_return > 0:
            raise HTTPException(409, f"Returned quantity for PO line {po_line_id} exceeds invoiced quantity not yet credited")
    total = total_sub + total_tax
    if total <= 0:
        raise HTTPException(409, "Supplier return has no remaining invoice value to credit")
    note = AccountingCreditNote(
        organization_id=membership.organization_id, invoice_id=invoice.id, branch_id=invoice.branch_id,
        credit_note_number=payload.credit_note_number.strip().upper(),
        issue_date=datetime.combine(payload.issue_date, time.min, tzinfo=timezone.utc),
        reason=payload.reason.strip(), currency=invoice.currency, subtotal=total_sub, tax_total=total_tax,
        total=total, status="draft", idempotency_key=payload.idempotency_key,
        created_by=user.id,
    )
    db.add(note)
    db.flush()
    journal_lines = [{"account_id": invoice.control_account_id,
                      "description": "Accounts payable reduction " + note.credit_note_number,
                      "debit": total, "credit": Decimal("0.00")}]
    for ap_line, quantity, subtotal, tax in prepared:
        db.add(AccountingCreditNoteLine(
            organization_id=membership.organization_id, credit_note_id=note.id,
            invoice_line_id=ap_line.id, quantity=quantity, subtotal=subtotal,
            tax_amount=tax, total=subtotal+tax,
        ))
        journal_lines.append({"account_id": ap_line.account_id,
                              "description": "Purchase return credit " + note.credit_note_number,
                              "debit": Decimal("0.00"), "credit": subtotal})
        if tax:
            if not ap_line.tax_account_id:
                raise HTTPException(409, "Source AP invoice line has tax but no input-tax account mapping")
            journal_lines.append({"account_id": ap_line.tax_account_id,
                                  "description": "Input tax reversal " + note.credit_note_number,
                                  "debit": Decimal("0.00"), "credit": tax})
    journal = _accounting_make_journal(
        db, membership, user, payload.issue_date, note.credit_note_number,
        "Supplier credit note " + note.credit_note_number, journal_lines, invoice.branch_id,
    )
    note.status = "posted"
    note.journal_id = journal.id
    note.posted_by = user.id
    note.posted_at = datetime.now(timezone.utc)
    invoice.total = Decimal(invoice.total) - total
    invoice.status = "paid" if Decimal(invoice.amount_paid) >= Decimal(invoice.total) else (
        "partially_paid" if Decimal(invoice.amount_paid) > 0 else "posted"
    )
    ret.credit_note_reference = note.credit_note_number
    db.commit()
    audit(db, user.id, membership.organization_id, "procurement.supplier_return.credit_note_posted",
          "accounting_credit_note", note.id, f"return:{ret.id};total:{total}")
    return {"id": note.id, "credit_note_number": note.credit_note_number, "status": note.status,
            "supplier_return_id": ret.id, "accounting_invoice_id": invoice.id,
            "subtotal": str(note.subtotal), "tax_total": str(note.tax_total),
            "total": str(note.total), "journal_id": journal.id}


@router.post("/supplier-invoices/{supplier_invoice_id}/discrepancies", status_code=201)
def record_supplier_invoice_discrepancy(supplier_invoice_id: int, payload: DiscrepancyIn,
                                         membership=Depends(active_membership), user: User = Depends(current_user),
                                         db: Session = Depends(get_db)):
    require_permission(membership, "manage")
    invoice = db.query(ProcurementSupplierInvoice).filter_by(
        id=supplier_invoice_id, organization_id=membership.organization_id
    ).first()
    if not invoice:
        raise HTTPException(404, "Supplier invoice not found")
    order = db.query(ProcurementPurchaseOrder).filter_by(
        id=invoice.purchase_order_id, organization_id=membership.organization_id
    ).first()
    if not order or not can_access_branch(membership, order.branch_id):
        raise HTTPException(404, "Supplier invoice not found")
    if invoice.status not in {"matched", "accounted"}:
        raise HTTPException(409, "Discrepancies can only be raised against a matched or accounted invoice")
    row = ProcurementInvoiceDiscrepancy(
        organization_id=membership.organization_id, supplier_invoice_id=invoice.id,
        code=payload.code, details=payload.details, status="open", created_by=user.id,
    )
    db.add(row)
    db.commit()
    audit(db, user.id, membership.organization_id, "procurement.invoice.discrepancy.opened",
          "supplier_invoice_discrepancy", row.id, payload.code)
    return {"id": row.id, "supplier_invoice_id": invoice.id, "status": row.status, "code": row.code}


@router.post("/invoice-discrepancies/{discrepancy_id}/resolve")
def resolve_supplier_invoice_discrepancy(discrepancy_id: int, payload: DiscrepancyResolveIn,
                                          membership=Depends(active_membership), user: User = Depends(current_user),
                                          db: Session = Depends(get_db)):
    require_permission(membership, "manage")
    row = db.query(ProcurementInvoiceDiscrepancy).filter_by(
        id=discrepancy_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not row:
        raise HTTPException(404, "Invoice discrepancy not found")
    if row.status == "resolved":
        return {"id": row.id, "status": "already_resolved"}
    invoice = db.query(ProcurementSupplierInvoice).filter_by(
        id=row.supplier_invoice_id, organization_id=membership.organization_id
    ).first()
    if not invoice or invoice.status not in {"matched", "accounted"}:
        raise HTTPException(409, "Source invoice is not in a reconciled state")
    order = db.query(ProcurementPurchaseOrder).filter_by(
        id=invoice.purchase_order_id, organization_id=membership.organization_id
    ).first()
    if not order or not can_access_branch(membership, order.branch_id):
        raise HTTPException(404, "Invoice discrepancy not found")
    row.status = "resolved"
    row.resolution_note = payload.resolution_note.strip()
    row.resolved_by = user.id
    row.resolved_at = datetime.now(timezone.utc)
    db.commit()
    audit(db, user.id, membership.organization_id, "procurement.invoice.discrepancy.resolved",
          "supplier_invoice_discrepancy", row.id, row.resolution_note)
    return {"id": row.id, "status": row.status}




@router.post("/invoice-discrepancies/{discrepancy_id}/auto-resolve")
def auto_resolve_supplier_invoice_discrepancy(discrepancy_id: int,
                                              membership=Depends(active_membership),
                                              user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Resolve only when a fresh source-to-AP reconciliation proves the recorded discrepancy is no longer present."""
    require_permission(membership, "manage")
    row = db.query(ProcurementInvoiceDiscrepancy).filter_by(
        id=discrepancy_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not row:
        raise HTTPException(404, "Invoice discrepancy not found")
    if row.status == "resolved":
        return {"id": row.id, "status": "already_resolved"}
    source = db.query(ProcurementSupplierInvoice).filter_by(
        id=row.supplier_invoice_id, organization_id=membership.organization_id
    ).first()
    if not source or source.status not in {"matched", "accounted"}:
        raise HTTPException(409, "Source supplier invoice is not in a matched/accounted state")
    order = db.query(ProcurementPurchaseOrder).filter_by(
        id=source.purchase_order_id, organization_id=membership.organization_id
    ).first()
    if not order or not can_access_branch(membership, order.branch_id):
        raise HTTPException(404, "Invoice discrepancy not found")
    source_lines = db.query(ProcurementSupplierInvoiceLine).filter_by(
        organization_id=membership.organization_id, invoice_id=source.id
    ).all()
    po_lines = {x.id: x for x in db.query(ProcurementPurchaseOrderLine).filter_by(
        organization_id=membership.organization_id, purchase_order_id=order.id
    ).all()}
    valid = bool(source_lines)
    computed_subtotal = Decimal("0.00")
    for line in source_lines:
        po_line = po_lines.get(line.purchase_order_line_id)
        if not po_line or Decimal(line.unit_cost) != Decimal(po_line.unit_cost):
            valid = False
            break
        if Decimal(line.quantity) <= 0:
            valid = False
            break
        computed_subtotal += (Decimal(line.quantity) * Decimal(line.unit_cost)).quantize(CENT)
    if computed_subtotal != Decimal(source.subtotal) or source.currency != order.currency:
        valid = False
    ap_link = db.query(AccountingProcurementLink).filter_by(
        organization_id=membership.organization_id, procurement_invoice_id=source.id
    ).first()
    ap = db.query(AccountingInvoice).filter_by(
        id=ap_link.accounting_invoice_id, organization_id=membership.organization_id
    ).first() if ap_link else None
    source_total = Decimal(source.subtotal) + Decimal(source.tax_total)
    if source.status == "accounted" and (not ap or Decimal(ap.total) != source_total):
        valid = False
    if row.code == "currency" and source.currency != order.currency:
        valid = False
    if row.code == "tax":
        if Decimal(source.tax_total) < 0:
            valid = False
        if ap and Decimal(ap.tax_total) != Decimal(source.tax_total):
            valid = False
    if row.code in {"quantity", "receipt"}:
        billed_by_po_line = {}
        for line in source_lines:
            billed_by_po_line[line.purchase_order_line_id] = (
                billed_by_po_line.get(line.purchase_order_line_id, Decimal("0.00")) + Decimal(line.quantity)
            )
        for po_line_id, billed_quantity in billed_by_po_line.items():
            accepted = db.query(func.coalesce(func.sum(ProcurementGoodsReceiptLine.quantity_accepted), 0)).join(
                ProcurementGoodsReceipt, ProcurementGoodsReceipt.id == ProcurementGoodsReceiptLine.goods_receipt_id
            ).filter(ProcurementGoodsReceipt.organization_id == membership.organization_id,
                     ProcurementGoodsReceipt.purchase_order_id == order.id,
                     ProcurementGoodsReceipt.status == "inspected",
                     ProcurementGoodsReceiptLine.purchase_order_line_id == po_line_id).scalar() or Decimal("0")
            returned = db.query(func.coalesce(func.sum(ProcurementSupplierReturnLine.quantity), 0)).join(
                ProcurementSupplierReturn, ProcurementSupplierReturn.id == ProcurementSupplierReturnLine.return_id
            ).join(ProcurementGoodsReceiptLine,
                   ProcurementGoodsReceiptLine.id == ProcurementSupplierReturnLine.receipt_line_id).filter(
                ProcurementSupplierReturn.organization_id == membership.organization_id,
                ProcurementSupplierReturn.status == "posted",
                ProcurementGoodsReceiptLine.purchase_order_line_id == po_line_id).scalar() or Decimal("0")
            if billed_quantity > Decimal(accepted) - Decimal(returned):
                valid = False
                break
    if row.code == "other":
        valid = False
    if row.code == "duplicate":
        duplicate_count = db.query(ProcurementSupplierInvoice).filter_by(
            organization_id=membership.organization_id, supplier_id=source.supplier_id,
            invoice_number=source.invoice_number,
        ).count()
        if duplicate_count != 1:
            valid = False
    if not valid:
        return {"id": row.id, "status": "open", "auto_resolved": False,
                "message": "Current PO, invoice and AP evidence still contains a discrepancy; manual correction and review are required"}
    row.status = "resolved"
    row.resolution_note = "Automatically resolved after source purchase-order and supplier invoice reconciliation passed"
    row.resolved_by = user.id
    row.resolved_at = datetime.now(timezone.utc)
    db.commit()
    audit(db, user.id, membership.organization_id, "procurement.invoice.discrepancy.auto_resolved",
          "supplier_invoice_discrepancy", row.id, row.resolution_note)
    return {"id": row.id, "status": "resolved", "auto_resolved": True,
            "resolution_note": row.resolution_note}


@router.get("/accounting-reconciliation")
def procurement_accounting_reconciliation(start_date: date | None = None, end_date: date | None = None,
                                           membership=Depends(active_membership), db: Session = Depends(get_db)):
    require_permission(membership, "read")
    if branch_scope_ids(membership) is not None:
        raise HTTPException(403, "Consolidated procurement reconciliation requires organization-wide branch access")
    q = db.query(ProcurementSupplierInvoice).filter_by(organization_id=membership.organization_id)
    if start_date:
        q = q.filter(ProcurementSupplierInvoice.invoice_date >= datetime.combine(start_date, time.min, tzinfo=timezone.utc))
    if end_date:
        q = q.filter(ProcurementSupplierInvoice.invoice_date <= datetime.combine(end_date, time.max, tzinfo=timezone.utc))
    source = q.order_by(ProcurementSupplierInvoice.id).all()
    links = db.query(AccountingProcurementLink).filter_by(organization_id=membership.organization_id).all()
    link_map = {x.procurement_invoice_id: x for x in links}
    settlements_q = db.query(ProcurementSettlement).filter_by(
        organization_id=membership.organization_id, status="settled"
    )
    if start_date:
        settlements_q = settlements_q.filter(ProcurementSettlement.payment_date >= datetime.combine(start_date, time.min, tzinfo=timezone.utc))
    if end_date:
        settlements_q = settlements_q.filter(ProcurementSettlement.payment_date <= datetime.combine(end_date, time.max, tzinfo=timezone.utc))
    settlements = settlements_q.order_by(ProcurementSettlement.id).all()
    statement_lines_q = db.query(AccountingBankStatementLine).filter_by(
        organization_id=membership.organization_id
    )
    statement_lines = statement_lines_q.all()
    bank_matched_journal_ids = {x.matched_journal_line_id for x in statement_lines if x.matched_journal_line_id}
    result = []
    blockers = []
    for item in source:
        link = link_map.get(item.id)
        ap = db.query(AccountingInvoice).filter_by(
            id=link.accounting_invoice_id, organization_id=membership.organization_id
        ).first() if link else None
        source_total = Decimal(item.subtotal) + Decimal(item.tax_total)
        credits_total = Decimal("0.00")
        if ap:
            credits_total = db.query(func.coalesce(func.sum(AccountingCreditNote.total), 0)).filter_by(
                organization_id=membership.organization_id, invoice_id=ap.id, status="posted"
            ).scalar() or Decimal("0.00")
        expected_net = source_total - Decimal(credits_total)
        row = {"procurement_invoice_id": item.id, "supplier_invoice_number": item.invoice_number,
               "source_status": item.status, "accounting_invoice_id": ap.id if ap else None,
               "ap_status": ap.status if ap else "not_integrated",
               "source_gross_total": str(source_total),
               "posted_supplier_credits": str(credits_total),
               "expected_ap_net_total": str(expected_net),
               "ap_net_total": str(ap.total) if ap else None}
        if not ap:
            blockers.append({"invoice_id": item.id, "reason": "not_integrated_to_ap"})
        elif Decimal(ap.total) != expected_net:
            blockers.append({"invoice_id": item.id, "reason": "source_ap_credit_adjusted_total_mismatch"})
        result.append(row)
    settlement_results = []
    for settlement in settlements:
        allocations = db.query(ProcurementSettlementAllocation).filter_by(
            organization_id=membership.organization_id, settlement_id=settlement.id
        ).all()
        allocation_total = sum((Decimal(x.amount) for x in allocations), Decimal("0.00"))
        payment_pairs = []
        for allocation in allocations:
            payment = db.query(AccountingInvoicePayment).filter_by(
                id=allocation.accounting_payment_id, organization_id=membership.organization_id,
                journal_id=settlement.journal_id,
            ).first() if allocation.accounting_payment_id else None
            payment_pairs.append((allocation, payment))
        payments = [payment for _, payment in payment_pairs if payment]
        payment_total = sum((Decimal(x.amount) for x in payments), Decimal("0.00"))
        allocation_payment_consistent = all(
            payment is not None and payment.invoice_id == allocation.invoice_id
            and Decimal(payment.amount) == Decimal(allocation.amount)
            and payment.payment_account_id == settlement.payment_account_id
            for allocation, payment in payment_pairs
        )
        journal = db.query(AccountingJournal).filter_by(
            id=settlement.journal_id, organization_id=membership.organization_id, status="posted"
        ).first() if settlement.journal_id else None
        cash_lines = db.query(AccountingJournalLine).filter_by(
            organization_id=membership.organization_id, journal_id=settlement.journal_id,
            account_id=settlement.payment_account_id,
        ).all() if settlement.journal_id else []
        cash_credit = sum((Decimal(x.credit) - Decimal(x.debit) for x in cash_lines), Decimal("0.00"))
        payable_account_ids = set(db.query(AccountingInvoice.control_account_id).filter(
            AccountingInvoice.organization_id == membership.organization_id,
            AccountingInvoice.id.in_([x.invoice_id for x in allocations]),
        ).all())
        payable_account_ids = {x[0] for x in payable_account_ids}
        ap_journal_lines = db.query(AccountingJournalLine).filter(
            AccountingJournalLine.organization_id == membership.organization_id,
            AccountingJournalLine.journal_id == settlement.journal_id,
            AccountingJournalLine.account_id.in_(payable_account_ids or {-1}),
        ).all() if settlement.journal_id else []
        ap_debit = sum((Decimal(x.debit) - Decimal(x.credit) for x in ap_journal_lines), Decimal("0.00"))
        bank_matched = any(x.id in bank_matched_journal_ids for x in cash_lines)
        settled_ok = (allocation_total == Decimal(settlement.amount)
                      and payment_total == Decimal(settlement.amount)
                      and len(payments) == len(allocations)
                      and allocation_payment_consistent
                      and journal is not None and cash_credit == Decimal(settlement.amount)
                      and ap_debit == Decimal(settlement.amount))
        if not settled_ok:
            blockers.append({"settlement_id": settlement.id, "reason": "supplier_settlement_ap_cash_journal_mismatch"})
        if not bank_matched:
            blockers.append({"settlement_id": settlement.id, "reason": "supplier_settlement_not_matched_to_bank_statement"})
        settlement_results.append({
            "settlement_id": settlement.id, "supplier_id": settlement.supplier_id,
            "amount": str(settlement.amount), "provider_reference": settlement.provider_reference,
            "journal_id": settlement.journal_id, "allocation_total": str(allocation_total),
            "ap_payment_total": str(payment_total), "cash_journal_credit": str(cash_credit),
            "ap_control_debit": str(ap_debit), "bank_matched": bank_matched,
            "reconciled": settled_ok and bank_matched,
        })
    unmatched_bank_lines = [x.id for x in statement_lines if not x.matched_journal_line_id]
    if unmatched_bank_lines:
        blockers.append({"reason": "unmatched_bank_statement_lines", "line_ids": unmatched_bank_lines[:100]})
    return {
        "supplier_invoices": result, "settlements": settlement_results,
        "settled_supplier_payments": len(settlements),
        "bank_statement_lines": len(statement_lines),
        "bank_matched_lines": len(bank_matched_journal_ids),
        "unmatched_bank_lines": len(unmatched_bank_lines),
        "blockers": blockers, "ready": not blockers,
        "note": "Reconciliation checks source invoice gross totals, posted supplier credits, AP net balances, settlement allocations, AP payment records, posted cash journals and bank statement journal-line matches. External bank-feed completeness still depends on the configured statement import process.",
    }



class PurchaseOrderAmendmentLineIn(BaseModel):
    line_id: int = Field(gt=0)
    quantity_ordered: Decimal | None = Field(default=None, gt=0, le=Decimal("999999999999"), multiple_of=Decimal("0.001"))
    unit_cost: Decimal | None = Field(default=None, gt=0, le=Decimal("9999999999999999"), multiple_of=CENT)

    @model_validator(mode="after")
    def require_change(self):
        if self.quantity_ordered is None and self.unit_cost is None:
            raise ValueError("Each amendment line must change quantity or unit cost")
        return self


class PurchaseOrderAmendmentIn(BaseModel):
    reason: str = Field(min_length=5, max_length=500)
    lines: list[PurchaseOrderAmendmentLineIn] = Field(min_length=1, max_length=200)

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, value):
        value = value.strip()
        if len(value) < 5:
            raise ValueError("Amendment reason must contain at least five non-space characters")
        return value

    @model_validator(mode="after")
    def unique_lines(self):
        ids = [x.line_id for x in self.lines]
        if len(ids) != len(set(ids)):
            raise ValueError("Each purchase-order line may be amended only once")
        return self


class SupplierAmendmentResponseIn(BaseModel):
    decision: str = Field(pattern=r"^(accept|reject)$")
    note: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def rejection_note_required(self):
        if self.decision == "reject" and len(self.note.strip()) < 5:
            raise ValueError("A supplier rejection requires a reason of at least five characters")
        return self


@router.post("/orders/{order_id}/amendments", status_code=201)
def create_purchase_order_amendment(order_id: int, payload: PurchaseOrderAmendmentIn,
                                    membership=Depends(active_membership),
                                    user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Create an immutable, versioned PO change proposal; no PO values change until supplier and buyer approval."""
    require_permission(membership, "manage")
    order = db.query(ProcurementPurchaseOrder).filter_by(
        id=order_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not order or not can_access_branch(membership, order.branch_id):
        raise HTTPException(404, "Purchase order not found")
    if order.status not in {"approved", "partially_received", "received"}:
        raise HTTPException(409, "Only approved purchase orders can be amended")
    pending = db.query(ProcurementPurchaseOrderAmendment).filter(
        ProcurementPurchaseOrderAmendment.organization_id == membership.organization_id,
        ProcurementPurchaseOrderAmendment.purchase_order_id == order.id,
        ProcurementPurchaseOrderAmendment.status.in_(["pending_supplier_acknowledgement", "supplier_acknowledged"]),
    ).first()
    if pending:
        raise HTTPException(409, "Resolve the existing purchase-order amendment before creating another")
    lines = db.query(ProcurementPurchaseOrderLine).filter(
        ProcurementPurchaseOrderLine.organization_id == membership.organization_id,
        ProcurementPurchaseOrderLine.purchase_order_id == order.id,
        ProcurementPurchaseOrderLine.id.in_([x.line_id for x in payload.lines]),
    ).order_by(ProcurementPurchaseOrderLine.id).with_for_update().all()
    if len(lines) != len(payload.lines):
        raise HTTPException(404, "One or more purchase-order lines were not found")
    changes = []
    for requested in payload.lines:
        line = next(x for x in lines if x.id == requested.line_id)
        new_quantity = requested.quantity_ordered if requested.quantity_ordered is not None else Decimal(line.quantity_ordered)
        new_cost = requested.unit_cost if requested.unit_cost is not None else Decimal(line.unit_cost)
        if new_quantity == Decimal(line.quantity_ordered) and new_cost == Decimal(line.unit_cost):
            raise HTTPException(422, "Amendment line does not change the current purchase-order values")
        if new_quantity < Decimal(line.quantity_received):
            raise HTTPException(409, "Amended quantity cannot be below quantity already received")
        if requested.unit_cost is not None and Decimal(line.quantity_received) > 0:
            raise HTTPException(409, "Unit cost cannot be amended after any goods have been received for this line")
        invoiced = db.query(func.coalesce(func.sum(ProcurementSupplierInvoiceLine.quantity), 0)).join(
            ProcurementSupplierInvoice, ProcurementSupplierInvoice.id == ProcurementSupplierInvoiceLine.invoice_id
        ).filter(
            ProcurementSupplierInvoice.organization_id == membership.organization_id,
            ProcurementSupplierInvoice.purchase_order_id == order.id,
            ProcurementSupplierInvoiceLine.purchase_order_line_id == line.id,
            ProcurementSupplierInvoice.status.in_(["pending_match", "matched", "accounted"]),
        ).scalar() or Decimal("0")
        if new_quantity < Decimal(invoiced):
            raise HTTPException(409, "Amended quantity cannot be below an already invoiced quantity")
        if requested.unit_cost is not None:
            prior_invoice = db.query(ProcurementSupplierInvoiceLine.id).join(
                ProcurementSupplierInvoice, ProcurementSupplierInvoice.id == ProcurementSupplierInvoiceLine.invoice_id
            ).filter(
                ProcurementSupplierInvoice.organization_id == membership.organization_id,
                ProcurementSupplierInvoice.purchase_order_id == order.id,
                ProcurementSupplierInvoiceLine.purchase_order_line_id == line.id,
            ).first()
            if prior_invoice:
                raise HTTPException(409, "Unit cost cannot be amended after a supplier invoice exists for this line")
        changes.append({
            "line_id": line.id, "before_quantity": str(line.quantity_ordered),
            "before_unit_cost": str(line.unit_cost), "quantity_ordered": str(new_quantity),
            "unit_cost": str(new_cost),
        })
    current_version = db.query(func.coalesce(func.max(ProcurementPurchaseOrderAmendment.amendment_number), 0)).filter_by(
        organization_id=membership.organization_id, purchase_order_id=order.id
    ).scalar() or 0
    amendment = ProcurementPurchaseOrderAmendment(
        organization_id=membership.organization_id, purchase_order_id=order.id,
        amendment_number=current_version + 1, reason=payload.reason.strip(), changes=changes,
        status="pending_supplier_acknowledgement", created_by=user.id,
    )
    db.add(amendment)
    db.commit()
    audit(db, user.id, membership.organization_id, "procurement.purchase_order.amendment_created",
          "purchase_order_amendment", amendment.id, f"order:{order.id};version:{amendment.amendment_number}")
    return {"id": amendment.id, "purchase_order_id": order.id,
            "amendment_number": amendment.amendment_number, "status": amendment.status,
            "changes": changes}


@router.get("/supplier-portal/purchase-orders/{order_id}/amendments")
def supplier_portal_purchase_order_amendments(order_id: int,
        token: str = Header(default="", alias="X-Supplier-Portal-Token"), db: Session = Depends(get_db)):
    access, supplier = _portal_supplier(token, db)
    if not access.scopes.get("acknowledge_amendments", False):
        raise HTTPException(403, "Supplier portal token lacks amendment acknowledgement scope")
    order = db.query(ProcurementPurchaseOrder).filter_by(
        id=order_id, organization_id=access.organization_id, supplier_id=supplier.id
    ).first()
    if not order:
        raise HTTPException(404, "Purchase order not found")
    rows = db.query(ProcurementPurchaseOrderAmendment).filter_by(
        organization_id=access.organization_id, purchase_order_id=order.id
    ).order_by(ProcurementPurchaseOrderAmendment.amendment_number.desc()).all()
    return [{"id": x.id, "amendment_number": x.amendment_number, "reason": x.reason,
             "changes": x.changes, "status": x.status, "supplier_response_note": x.supplier_response_note,
             "created_at": x.created_at.isoformat()} for x in rows]


@router.post("/supplier-portal/purchase-orders/{order_id}/amendments/{amendment_id}/respond")
def supplier_portal_respond_to_purchase_order_amendment(order_id: int, amendment_id: int,
        payload: SupplierAmendmentResponseIn,
        token: str = Header(default="", alias="X-Supplier-Portal-Token"), db: Session = Depends(get_db)):
    access, supplier = _portal_supplier(token, db)
    if not access.scopes.get("acknowledge_amendments", False):
        raise HTTPException(403, "Supplier portal token lacks amendment acknowledgement scope")
    order = db.query(ProcurementPurchaseOrder).filter_by(
        id=order_id, organization_id=access.organization_id, supplier_id=supplier.id
    ).with_for_update().first()
    if not order:
        raise HTTPException(404, "Purchase order not found")
    amendment = db.query(ProcurementPurchaseOrderAmendment).filter_by(
        id=amendment_id, organization_id=access.organization_id, purchase_order_id=order.id
    ).with_for_update().first()
    if not amendment or amendment.status != "pending_supplier_acknowledgement":
        raise HTTPException(409, "Pending supplier amendment not found")
    amendment.status = "supplier_acknowledged" if payload.decision == "accept" else "supplier_rejected"
    amendment.supplier_response_note = payload.note.strip()
    amendment.supplier_responded_at = datetime.now(timezone.utc)
    amendment.supplier_responded_by = access.created_by
    db.commit()
    audit(db, access.created_by, access.organization_id, "procurement.purchase_order.amendment_supplier_response",
          "purchase_order_amendment", amendment.id, f"supplier:{supplier.id};decision:{payload.decision}")
    return {"id": amendment.id, "purchase_order_id": order.id, "status": amendment.status}


@router.get("/purchase-order-amendments")
def list_purchase_order_amendments(membership=Depends(active_membership), db: Session = Depends(get_db)):
    require_permission(membership, "read")
    query = db.query(ProcurementPurchaseOrderAmendment).filter_by(organization_id=membership.organization_id)
    rows = query.order_by(ProcurementPurchaseOrderAmendment.id.desc()).limit(200).all()
    result = []
    for amendment in rows:
        order = db.query(ProcurementPurchaseOrder).filter_by(
            id=amendment.purchase_order_id, organization_id=membership.organization_id
        ).first()
        if order and can_access_branch(membership, order.branch_id):
            result.append({"id": amendment.id, "purchase_order_id": order.id,
                           "order_number": order.order_number, "amendment_number": amendment.amendment_number,
                           "reason": amendment.reason, "changes": amendment.changes,
                           "status": amendment.status, "supplier_response_note": amendment.supplier_response_note,
                           "created_at": amendment.created_at.isoformat()})
    return result


@router.post("/purchase-order-amendments/{amendment_id}/approve")
def approve_purchase_order_amendment_by_id(amendment_id: int, membership=Depends(active_membership),
        user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_permission(membership, "manage")
    amendment = db.query(ProcurementPurchaseOrderAmendment).filter_by(
        id=amendment_id, organization_id=membership.organization_id
    ).first()
    if not amendment:
        raise HTTPException(404, "Purchase order amendment not found")
    return approve_purchase_order_amendment(amendment.purchase_order_id, amendment.id, membership, user, db)


@router.post("/orders/{order_id}/amendments/{amendment_id}/approve")
def approve_purchase_order_amendment(order_id: int, amendment_id: int,
        membership=Depends(active_membership), user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Apply a supplier-accepted amendment after rechecking received and invoiced quantities under row locks."""
    require_permission(membership, "manage")
    order = db.query(ProcurementPurchaseOrder).filter_by(
        id=order_id, organization_id=membership.organization_id
    ).with_for_update().first()
    amendment = db.query(ProcurementPurchaseOrderAmendment).filter_by(
        id=amendment_id, organization_id=membership.organization_id, purchase_order_id=order_id
    ).with_for_update().first()
    if not order or not amendment or not can_access_branch(membership, order.branch_id):
        raise HTTPException(404, "Purchase order amendment not found")
    if order.status not in {"approved", "partially_received", "received"}:
        raise HTTPException(409, "Purchase order is no longer in an amendable state")
    if amendment.status != "supplier_acknowledged":
        raise HTTPException(409, "Supplier acknowledgement is required before buyer approval")
    for change in sorted(amendment.changes, key=lambda x: x["line_id"]):
        line = db.query(ProcurementPurchaseOrderLine).filter_by(
            id=change["line_id"], organization_id=membership.organization_id, purchase_order_id=order.id
        ).with_for_update().first()
        if not line:
            raise HTTPException(409, "An amended purchase-order line no longer exists")
        if str(line.quantity_ordered) != change["before_quantity"] or str(line.unit_cost) != change["before_unit_cost"]:
            raise HTTPException(409, "Purchase-order line changed after amendment proposal; create a new amendment")
        new_quantity, new_cost = Decimal(change["quantity_ordered"]), Decimal(change["unit_cost"])
        if new_quantity < Decimal(line.quantity_received):
            raise HTTPException(409, "Amended quantity is below quantity already received")
        if new_cost != Decimal(line.unit_cost) and Decimal(line.quantity_received) > 0:
            raise HTTPException(409, "Cannot change unit cost after goods have been received")
        invoiced = db.query(func.coalesce(func.sum(ProcurementSupplierInvoiceLine.quantity), 0)).join(
            ProcurementSupplierInvoice, ProcurementSupplierInvoice.id == ProcurementSupplierInvoiceLine.invoice_id
        ).filter(
            ProcurementSupplierInvoice.organization_id == membership.organization_id,
            ProcurementSupplierInvoice.purchase_order_id == order.id,
            ProcurementSupplierInvoiceLine.purchase_order_line_id == line.id,
            ProcurementSupplierInvoice.status.in_(["pending_match", "matched", "accounted"]),
        ).scalar() or Decimal("0")
        if new_quantity < Decimal(invoiced):
            raise HTTPException(409, "Amended quantity is below quantity already invoiced")
        if new_cost != Decimal(line.unit_cost):
            prior_invoice = db.query(ProcurementSupplierInvoiceLine.id).join(
                ProcurementSupplierInvoice, ProcurementSupplierInvoice.id == ProcurementSupplierInvoiceLine.invoice_id
            ).filter(
                ProcurementSupplierInvoice.organization_id == membership.organization_id,
                ProcurementSupplierInvoice.purchase_order_id == order.id,
                ProcurementSupplierInvoiceLine.purchase_order_line_id == line.id,
            ).first()
            if prior_invoice:
                raise HTTPException(409, "Cannot change unit cost after a supplier invoice exists")
        line.quantity_ordered = new_quantity
        line.unit_cost = new_cost
    amendment.status = "approved"
    amendment.approved_by = user.id
    amendment.approved_at = datetime.now(timezone.utc)
    db.commit()
    audit(db, user.id, membership.organization_id, "procurement.purchase_order.amendment_approved",
          "purchase_order_amendment", amendment.id, f"order:{order.id};version:{amendment.amendment_number}")
    return {"id": amendment.id, "purchase_order_id": order.id,
            "amendment_number": amendment.amendment_number, "status": amendment.status}


class DeliveryMilestoneLineIn(BaseModel):
    purchase_order_line_id: int = Field(gt=0)
    quantity_expected: Decimal = Field(gt=0, multiple_of=Decimal("0.001"), le=Decimal("999999999999"))
    expected_delivery_at: datetime

    @field_validator("expected_delivery_at")
    @classmethod
    def delivery_date_must_be_aware_and_future(cls, value):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Expected delivery date must include a timezone")
        if value <= datetime.now(timezone.utc):
            raise ValueError("Expected delivery date must be in the future")
        return value


class DeliveryMilestonesIn(BaseModel):
    lines: list[DeliveryMilestoneLineIn] = Field(min_length=1, max_length=200)


class SupplierDeliveryMilestoneResponseIn(BaseModel):
    decision: str = Field(pattern=r"^(accept|reject)$")
    note: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def rejection_reason_required(self):
        if self.decision == "reject" and len(self.note.strip()) < 5:
            raise ValueError("A rejection requires a reason of at least five characters")
        return self


@router.post("/orders/{order_id}/delivery-milestones", status_code=201)
def create_delivery_milestones(order_id: int, payload: DeliveryMilestonesIn,
        membership=Depends(active_membership), user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_permission(membership, "manage")
    order = db.query(ProcurementPurchaseOrder).filter_by(
        id=order_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not order or not can_access_branch(membership, order.branch_id):
        raise HTTPException(404, "Purchase order not found")
    _procurement_branch_check(db, membership, order.branch_id)
    if order.status not in {"approved", "partially_received", "received"}:
        raise HTTPException(409, "Delivery milestones require an approved purchase order")
    lines = db.query(ProcurementPurchaseOrderLine).filter_by(
        organization_id=membership.organization_id, purchase_order_id=order.id
    ).order_by(ProcurementPurchaseOrderLine.id).with_for_update().all()
    by_id = {line.id: line for line in lines}
    requested = {}
    for item in payload.lines:
        if item.purchase_order_line_id not in by_id:
            raise HTTPException(404, "A delivery milestone line does not belong to this purchase order")
        requested[item.purchase_order_line_id] = requested.get(item.purchase_order_line_id, Decimal("0")) + item.quantity_expected
    for line_id, quantity in requested.items():
        line = by_id[line_id]
        scheduled = db.query(func.coalesce(func.sum(ProcurementDeliveryMilestone.quantity_expected), 0)).filter(
            ProcurementDeliveryMilestone.organization_id == membership.organization_id,
            ProcurementDeliveryMilestone.purchase_order_line_id == line_id,
            ProcurementDeliveryMilestone.status.in_(["awaiting_supplier_acknowledgement", "supplier_acknowledged"]),
        ).scalar() or Decimal("0")
        outstanding = Decimal(line.quantity_ordered) - Decimal(line.quantity_received) - Decimal(scheduled)
        if quantity > outstanding:
            raise HTTPException(409, f"Scheduled quantity exceeds outstanding PO quantity for line {line_id}")
    next_number = (db.query(func.coalesce(func.max(ProcurementDeliveryMilestone.milestone_number), 0)).filter_by(
        organization_id=membership.organization_id, purchase_order_id=order.id
    ).scalar() or 0) + 1
    created = []
    try:
        for offset, item in enumerate(payload.lines):
            row = ProcurementDeliveryMilestone(
                organization_id=membership.organization_id, purchase_order_id=order.id,
                purchase_order_line_id=item.purchase_order_line_id, milestone_number=next_number + offset,
                quantity_expected=item.quantity_expected, expected_delivery_at=item.expected_delivery_at,
                status="awaiting_supplier_acknowledgement", created_by=user.id,
            )
            db.add(row)
            created.append(row)
        db.flush()
        audit(db, user.id, membership.organization_id, "procurement.delivery_milestones.created",
              "purchase_order", order.id, f"milestones:{len(created)}")
        db.commit()
    except Exception:
        db.rollback()
        raise
    return [{"id": row.id, "milestone_number": row.milestone_number,
             "purchase_order_line_id": row.purchase_order_line_id,
             "quantity_expected": str(row.quantity_expected),
             "expected_delivery_at": row.expected_delivery_at.isoformat(), "status": row.status} for row in created]


@router.get("/delivery-milestones")
def list_delivery_milestones(membership=Depends(active_membership), db: Session = Depends(get_db)):
    require_permission(membership, "read")
    query = db.query(ProcurementDeliveryMilestone, ProcurementPurchaseOrder).join(
        ProcurementPurchaseOrder,
        (ProcurementPurchaseOrder.id == ProcurementDeliveryMilestone.purchase_order_id) &
        (ProcurementPurchaseOrder.organization_id == ProcurementDeliveryMilestone.organization_id),
    ).filter(ProcurementDeliveryMilestone.organization_id == membership.organization_id)
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        query = query.filter(ProcurementPurchaseOrder.branch_id.in_(allowed)) if allowed else query.filter(
            ProcurementPurchaseOrder.id == -1
        )
    rows = query.order_by(
        ProcurementDeliveryMilestone.expected_delivery_at.asc(),
        ProcurementDeliveryMilestone.id.asc(),
    ).limit(500).all()
    return [{
        "id": row.id, "purchase_order_id": order.id, "order_number": order.order_number,
        "milestone_number": row.milestone_number, "purchase_order_line_id": row.purchase_order_line_id,
        "quantity_expected": str(row.quantity_expected),
        "expected_delivery_at": row.expected_delivery_at.isoformat(), "status": row.status,
        "supplier_note": row.supplier_note,
        "supplier_responded_at": row.supplier_responded_at.isoformat() if row.supplier_responded_at else None,
    } for row, order in rows]


@router.get("/supplier-portal/purchase-orders/{order_id}/delivery-milestones")
def supplier_portal_delivery_milestones(order_id: int,
        token: str = Header(default="", alias="X-Supplier-Portal-Token"), db: Session = Depends(get_db)):
    access, supplier = _portal_supplier(token, db)
    if not access.scopes.get("delivery_updates", False):
        raise HTTPException(403, "Supplier portal token lacks delivery update scope")
    order = db.query(ProcurementPurchaseOrder).filter_by(
        id=order_id, organization_id=access.organization_id, supplier_id=supplier.id
    ).first()
    if not order:
        raise HTTPException(404, "Purchase order not found")
    rows = db.query(ProcurementDeliveryMilestone).filter_by(
        organization_id=access.organization_id, purchase_order_id=order.id
    ).order_by(ProcurementDeliveryMilestone.milestone_number).all()
    return [{"id": row.id, "milestone_number": row.milestone_number,
             "purchase_order_line_id": row.purchase_order_line_id,
             "quantity_expected": str(row.quantity_expected),
             "expected_delivery_at": row.expected_delivery_at.isoformat(), "status": row.status,
             "supplier_note": row.supplier_note} for row in rows]


@router.post("/supplier-portal/purchase-orders/{order_id}/delivery-milestones/{milestone_id}/respond")
def supplier_portal_respond_to_delivery_milestone(order_id: int, milestone_id: int,
        payload: SupplierDeliveryMilestoneResponseIn,
        token: str = Header(default="", alias="X-Supplier-Portal-Token"), db: Session = Depends(get_db)):
    access, supplier = _portal_supplier(token, db)
    if not access.scopes.get("delivery_updates", False):
        raise HTTPException(403, "Supplier portal token lacks delivery update scope")
    order = db.query(ProcurementPurchaseOrder).filter_by(
        id=order_id, organization_id=access.organization_id, supplier_id=supplier.id
    ).with_for_update().first()
    if not order:
        raise HTTPException(404, "Purchase order not found")
    row = db.query(ProcurementDeliveryMilestone).filter_by(
        id=milestone_id, organization_id=access.organization_id, purchase_order_id=order.id
    ).with_for_update().first()
    if not row or row.status != "awaiting_supplier_acknowledgement":
        raise HTTPException(409, "Pending delivery milestone not found")
    row.status = "supplier_acknowledged" if payload.decision == "accept" else "supplier_rejected"
    row.supplier_note = payload.note.strip()
    row.supplier_responded_at = datetime.now(timezone.utc)
    row.supplier_responded_by = access.created_by
    audit(db, access.created_by, access.organization_id, "procurement.delivery_milestone.supplier_response",
          "procurement_delivery_milestone", row.id, f"supplier:{supplier.id};decision:{payload.decision}")
    db.commit()
    return {"id": row.id, "purchase_order_id": order.id, "status": row.status,
            "supplier_note": row.supplier_note}


class DeliveryMilestoneReceiptIn(BaseModel):
    goods_receipt_line_id: int = Field(gt=0)


@router.post("/delivery-milestones/{milestone_id}/confirm-receipt")
def confirm_delivery_milestone_receipt(milestone_id: int, payload: DeliveryMilestoneReceiptIn,
        membership=Depends(active_membership), user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_permission(membership, "manage")
    milestone = db.query(ProcurementDeliveryMilestone).filter_by(
        id=milestone_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not milestone:
        raise HTTPException(404, "Delivery milestone not found")
    order = db.query(ProcurementPurchaseOrder).filter_by(
        id=milestone.purchase_order_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not order or not can_access_branch(membership, order.branch_id):
        raise HTTPException(404, "Purchase order not found")
    _procurement_branch_check(db, membership, order.branch_id)
    if milestone.status != "supplier_acknowledged":
        raise HTTPException(409, "Supplier must acknowledge the delivery milestone before receipt confirmation")
    receipt_line = db.query(ProcurementGoodsReceiptLine).filter_by(
        id=payload.goods_receipt_line_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not receipt_line:
        raise HTTPException(404, "Goods receipt line not found")
    receipt = db.query(ProcurementGoodsReceipt).filter_by(
        id=receipt_line.goods_receipt_id, organization_id=membership.organization_id,
        purchase_order_id=order.id, status="inspected",
    ).first()
    if not receipt or receipt_line.purchase_order_line_id != milestone.purchase_order_line_id:
        raise HTTPException(409, "Receipt line must belong to this purchase order line and be fully inspected")
    if Decimal(receipt_line.quantity_received) != Decimal(milestone.quantity_expected):
        raise HTTPException(409, "Goods receipt delivered quantity must exactly match the scheduled milestone quantity")
    if Decimal(receipt_line.quantity_accepted) != Decimal(milestone.quantity_expected):
        raise HTTPException(409, "Only a fully accepted goods receipt can complete this delivery milestone")
    if milestone.goods_receipt_line_id is not None:
        raise HTTPException(409, "Delivery milestone already has receipt evidence")
    duplicate = db.query(ProcurementDeliveryMilestone).filter(
        ProcurementDeliveryMilestone.organization_id == membership.organization_id,
        ProcurementDeliveryMilestone.goods_receipt_line_id == receipt_line.id,
    ).first()
    if duplicate:
        raise HTTPException(409, "Goods receipt line is already linked to another delivery milestone")
    milestone.goods_receipt_line_id = receipt_line.id
    milestone.actual_received_at = receipt.created_at
    milestone.status = "completed"
    audit(db, user.id, membership.organization_id, "procurement.delivery_milestone.receipt_confirmed",
          "procurement_delivery_milestone", milestone.id,
          f"goods_receipt:{receipt.id};receipt_line:{receipt_line.id}")
    db.commit()
    return {"id": milestone.id, "status": milestone.status,
            "actual_received_at": milestone.actual_received_at.isoformat(),
            "goods_receipt_id": receipt.id, "goods_receipt_line_id": receipt_line.id}


def _supplier_delivery_analytics(membership, db):
    query = db.query(ProcurementDeliveryMilestone, ProcurementPurchaseOrder, ProcurementSupplier).join(
        ProcurementPurchaseOrder,
        (ProcurementPurchaseOrder.id == ProcurementDeliveryMilestone.purchase_order_id) &
        (ProcurementPurchaseOrder.organization_id == ProcurementDeliveryMilestone.organization_id),
    ).join(
        ProcurementSupplier,
        (ProcurementSupplier.id == ProcurementPurchaseOrder.supplier_id) &
        (ProcurementSupplier.organization_id == ProcurementPurchaseOrder.organization_id),
    ).filter(
        ProcurementDeliveryMilestone.organization_id == membership.organization_id,
        ProcurementDeliveryMilestone.status == "completed",
        ProcurementDeliveryMilestone.actual_received_at.is_not(None),
    )
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        query = query.filter(ProcurementPurchaseOrder.branch_id.in_(allowed)) if allowed else query.filter(ProcurementPurchaseOrder.id == -1)
    aggregates = {}
    for milestone, order, supplier in query.order_by(ProcurementDeliveryMilestone.actual_received_at).all():
        bucket = aggregates.setdefault(supplier.id, {
            "supplier_id": supplier.id, "supplier": supplier.name, "completed_milestones": 0,
            "on_time_milestones": 0, "late_milestones": 0, "expected_quantity": Decimal("0"),
            "received_quantity": Decimal("0"), "total_variance_days": 0.0,
        })
        expected = milestone.expected_delivery_at
        actual = milestone.actual_received_at
        if expected.tzinfo is None:
            expected = expected.replace(tzinfo=timezone.utc)
        if actual.tzinfo is None:
            actual = actual.replace(tzinfo=timezone.utc)
        variance = (actual - expected).total_seconds() / 86400
        bucket["completed_milestones"] += 1
        bucket["on_time_milestones"] += int(variance <= 0)
        bucket["late_milestones"] += int(variance > 0)
        bucket["expected_quantity"] += Decimal(milestone.quantity_expected)
        bucket["received_quantity"] += Decimal(milestone.quantity_expected)
        bucket["total_variance_days"] += variance
    result = []
    for row in aggregates.values():
        count = row["completed_milestones"]
        result.append({
            "supplier_id": row["supplier_id"], "supplier": row["supplier"],
            "completed_milestones": count, "on_time_milestones": row["on_time_milestones"],
            "late_milestones": row["late_milestones"],
            "on_time_rate_percent": round(row["on_time_milestones"] * 100 / count, 2) if count else 0,
            "expected_quantity": str(row["expected_quantity"]),
            "accepted_quantity": str(row["received_quantity"]),
            "average_variance_days": round(row["total_variance_days"] / count, 2) if count else 0,
        })
    return result


@router.get("/supplier-performance/delivery-analytics")
def supplier_delivery_analytics(membership=Depends(active_membership), db: Session = Depends(get_db)):
    require_permission(membership, "read")
    return _supplier_delivery_analytics(membership, db)


@router.get("/supplier-performance/delivery-analytics.csv")
def export_supplier_delivery_analytics(membership=Depends(active_membership), db: Session = Depends(get_db)):
    require_permission(membership, "read")
    rows = _supplier_delivery_analytics(membership, db)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["supplier_id", "supplier", "completed_milestones", "on_time_milestones",
                     "late_milestones", "on_time_rate_percent", "expected_quantity",
                     "accepted_quantity", "average_variance_days"])
    for row in rows:
        writer.writerow([row[key] for key in ["supplier_id", "supplier", "completed_milestones",
            "on_time_milestones", "late_milestones", "on_time_rate_percent", "expected_quantity",
            "accepted_quantity", "average_variance_days"]])
    return Response(
        content=output.getvalue(), media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="supplier-delivery-analytics.csv"'},
    )



def _procurement_csv_cell(value):
    """Prevent spreadsheet formula execution while preserving exported text."""
    text_value = "" if value is None else str(value)
    if text_value.lstrip().startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + text_value
    return text_value




def _parse_supplier_import_csv(csv_text: str):
    required = ["name", "email", "phone", "tax_pin"]
    try:
        reader = csv.DictReader(io.StringIO(csv_text, newline=""))
        headers = reader.fieldnames or []
        if headers:
            headers[0] = headers[0].lstrip("\ufeff")
        if headers != required:
            return [], [{"row": 1, "field": "header", "message": "CSV header must be exactly: name,email,phone,tax_pin"}]
        rows, errors, seen = [], [], {}
        for row_number, raw in enumerate(reader, start=2):
            if row_number > 501:
                errors.append({"row": row_number, "field": "file", "message": "Maximum import size is 500 suppliers"})
                break
            if raw is None or None in raw:
                errors.append({"row": row_number, "field": "row", "message": "Row has more columns than the header"})
                continue
            name = (raw.get("name") or "").strip()
            email = (raw.get("email") or "").strip().lower() or None
            phone = (raw.get("phone") or "").strip() or None
            tax_pin = (raw.get("tax_pin") or "").strip().upper()
            if not any((name, email, phone, tax_pin)):
                continue
            if len(name) < 2 or len(name) > 180:
                errors.append({"row": row_number, "field": "name", "message": "Name must contain 2 to 180 characters"})
            if email and (len(email) > 320 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email)):
                errors.append({"row": row_number, "field": "email", "message": "Email address is invalid"})
            if phone and (len(phone) < 7 or len(phone) > 32):
                errors.append({"row": row_number, "field": "phone", "message": "Phone must contain 7 to 32 characters"})
            if len(tax_pin) > 24:
                errors.append({"row": row_number, "field": "tax_pin", "message": "Tax PIN exceeds 24 characters"})
            for key, value in (("email", email), ("tax_pin", tax_pin or None)):
                if value:
                    token = (key, value.casefold())
                    if token in seen:
                        errors.append({"row": row_number, "field": key, "message": f"Duplicate {key} in CSV (first seen on row {seen[token]})"})
                    else:
                        seen[token] = row_number
            rows.append({"row": row_number, "name": name, "email": email, "phone": phone, "tax_pin": tax_pin})
        if not rows:
            errors.append({"row": 2, "field": "file", "message": "CSV contains no supplier rows"})
        return rows, errors
    except csv.Error:
        return [], [{"row": 1, "field": "file", "message": "CSV could not be parsed"}]


def _supplier_import_db_duplicates(db: Session, organization_id: int, rows: list[dict]):
    emails = {row["email"] for row in rows if row["email"]}
    pins = {row["tax_pin"] for row in rows if row["tax_pin"]}
    existing = db.query(ProcurementSupplier).filter(
        ProcurementSupplier.organization_id == organization_id,
        or_(
            func.lower(ProcurementSupplier.email).in_(emails) if emails else ProcurementSupplier.id == -1,
            func.upper(ProcurementSupplier.tax_pin).in_(pins) if pins else ProcurementSupplier.id == -1,
        ),
    ).all()
    email_set = {row.email.lower() for row in existing if row.email}
    pin_set = {row.tax_pin.upper() for row in existing if row.tax_pin}
    return [
        {"row": row["row"], "field": "email", "message": "Email already belongs to an existing supplier"}
        for row in rows if row["email"] and row["email"] in email_set
    ] + [
        {"row": row["row"], "field": "tax_pin", "message": "Tax PIN already belongs to an existing supplier"}
        for row in rows if row["tax_pin"] and row["tax_pin"] in pin_set
    ]


@router.post("/suppliers/import/preview")
def preview_supplier_csv_import(payload: SupplierCsvImportIn, membership=Depends(active_membership),
                                db: Session = Depends(get_db)):
    require_permission(membership, "create")
    rows, errors = _parse_supplier_import_csv(payload.csv_text)
    if rows:
        errors.extend(_supplier_import_db_duplicates(db, membership.organization_id, rows))
    return {
        "valid": not errors, "row_count": len(rows), "errors": errors,
        "preview": [
            {"row": row["row"], "name": row["name"], "email": row["email"],
             "phone": row["phone"], "tax_pin": row["tax_pin"]}
            for row in rows[:20]
        ],
        "preview_truncated": len(rows) > 20,
    }


@router.post("/suppliers/import", status_code=201)
def import_supplier_csv(payload: SupplierCsvImportIn, membership=Depends(active_membership),
                        user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_permission(membership, "create")
    rows, errors = _parse_supplier_import_csv(payload.csv_text)
    if errors:
        raise HTTPException(422, {"message": "Supplier CSV validation failed", "errors": errors})
    # Serialize import batches for the same organization and recheck duplicates under the lock.
    organization = db.query(Organization).filter_by(id=membership.organization_id).with_for_update().first()
    if not organization:
        raise HTTPException(404, "Organization not found")
    errors = _supplier_import_db_duplicates(db, membership.organization_id, rows)
    if errors:
        raise HTTPException(409, {"message": "Supplier CSV contains existing suppliers", "errors": errors})
    created = []
    try:
        for row in rows:
            supplier = ProcurementSupplier(
                organization_id=membership.organization_id, name=row["name"], email=row["email"],
                phone=row["phone"], tax_pin=row["tax_pin"], created_by=user.id,
            )
            db.add(supplier)
            created.append(supplier)
        db.flush()
        audit(db, user.id, membership.organization_id, "procurement.suppliers.imported",
              "procurement_supplier_import", len(created), f"rows={len(created)}")
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Supplier import conflicted with an existing record; preview again") from exc
    return {"created_count": len(created), "supplier_ids": [row.id for row in created], "status": "imported"}


@router.get("/suppliers/export.csv")
def export_procurement_suppliers(
    membership=Depends(active_membership),
    db: Session=Depends(get_db),
):
    """Export organization-owned supplier master data without exposing other tenants."""
    require_permission(membership, "read")
    rows = db.query(ProcurementSupplier).filter(
        ProcurementSupplier.organization_id == membership.organization_id
    ).order_by(ProcurementSupplier.name.asc(), ProcurementSupplier.id.asc()).limit(10001).all()
    if len(rows) > 10000:
        raise HTTPException(413, "Supplier export exceeds 10,000 rows; narrow the export before retrying")
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["supplier_id", "name", "email", "phone", "tax_pin", "is_active", "created_at"])
    for row in rows:
        writer.writerow([
            row.id, _procurement_csv_cell(row.name), _procurement_csv_cell(row.email),
            _procurement_csv_cell(row.phone), _procurement_csv_cell(row.tax_pin),
            "true" if row.is_active else "false",
            row.created_at.isoformat() if row.created_at else "",
        ])
    return Response(
        content="\ufeff" + output.getvalue(), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="procurement-suppliers.csv"'},
    )


@router.get("/orders/export.csv")
def export_procurement_purchase_orders(
    membership=Depends(active_membership),
    db: Session=Depends(get_db),
):
    """Export PO lines as a tenant- and branch-scoped flat CSV for reconciliation."""
    require_permission(membership, "read")
    query = db.query(ProcurementPurchaseOrder, ProcurementSupplier, ProcurementPurchaseOrderLine).join(
        ProcurementSupplier,
        (ProcurementSupplier.id == ProcurementPurchaseOrder.supplier_id) &
        (ProcurementSupplier.organization_id == ProcurementPurchaseOrder.organization_id),
    ).outerjoin(
        ProcurementPurchaseOrderLine,
        (ProcurementPurchaseOrderLine.purchase_order_id == ProcurementPurchaseOrder.id) &
        (ProcurementPurchaseOrderLine.organization_id == ProcurementPurchaseOrder.organization_id),
    ).filter(ProcurementPurchaseOrder.organization_id == membership.organization_id)
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        query = query.filter(ProcurementPurchaseOrder.branch_id.in_(allowed)) if allowed else query.filter(
            ProcurementPurchaseOrder.id == -1
        )
    rows = query.order_by(
        ProcurementPurchaseOrder.created_at.desc(), ProcurementPurchaseOrder.id.desc(),
        ProcurementPurchaseOrderLine.id.asc(),
    ).limit(10001).all()
    if len(rows) > 10000:
        raise HTTPException(413, "Purchase-order export exceeds 10,000 rows; narrow the export before retrying")
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow([
        "purchase_order_id", "order_number", "supplier_id", "supplier_name", "branch_id",
        "status", "currency", "created_at", "purchase_order_line_id", "product_id",
        "quantity_ordered", "quantity_received", "unit_cost",
    ])
    for order, supplier, line in rows:
        writer.writerow([
            order.id, _procurement_csv_cell(order.order_number), supplier.id,
            _procurement_csv_cell(supplier.name), order.branch_id or "", order.status,
            order.currency, order.created_at.isoformat() if order.created_at else "",
            line.id if line else "", line.product_id if line else "",
            str(line.quantity_ordered) if line else "",
            str(line.quantity_received) if line else "",
            str(line.unit_cost) if line else "",
        ])
    return Response(
        content="\ufeff" + output.getvalue(), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="procurement-purchase-orders.csv"'},
    )



@router.get("/supplier-invoices/export.csv")
def export_procurement_supplier_invoices(
    membership=Depends(active_membership),
    db: Session=Depends(get_db),
):
    """Export supplier invoice headers and line details within the caller's branch scope."""
    require_permission(membership, "read")
    query = db.query(
        ProcurementSupplierInvoice, ProcurementSupplier, ProcurementPurchaseOrder,
        ProcurementSupplierInvoiceLine,
    ).join(
        ProcurementPurchaseOrder,
        (ProcurementPurchaseOrder.id == ProcurementSupplierInvoice.purchase_order_id) &
        (ProcurementPurchaseOrder.organization_id == ProcurementSupplierInvoice.organization_id),
    ).join(
        ProcurementSupplier,
        (ProcurementSupplier.id == ProcurementSupplierInvoice.supplier_id) &
        (ProcurementSupplier.organization_id == ProcurementSupplierInvoice.organization_id),
    ).outerjoin(
        ProcurementSupplierInvoiceLine,
        (ProcurementSupplierInvoiceLine.invoice_id == ProcurementSupplierInvoice.id) &
        (ProcurementSupplierInvoiceLine.organization_id == ProcurementSupplierInvoice.organization_id),
    ).filter(ProcurementSupplierInvoice.organization_id == membership.organization_id)
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        query = query.filter(ProcurementPurchaseOrder.branch_id.in_(allowed)) if allowed else query.filter(
            ProcurementPurchaseOrder.id == -1
        )
    rows = query.order_by(
        ProcurementSupplierInvoice.created_at.desc(), ProcurementSupplierInvoice.id.desc(),
        ProcurementSupplierInvoiceLine.id.asc(),
    ).limit(10001).all()
    if len(rows) > 10000:
        raise HTTPException(413, "Supplier-invoice export exceeds 10,000 rows; narrow the export before retrying")
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow([
        "supplier_invoice_id", "invoice_number", "supplier_id", "supplier_name",
        "purchase_order_id", "order_number", "branch_id", "invoice_date", "currency",
        "status", "subtotal", "tax_total", "invoice_line_id", "purchase_order_line_id",
        "quantity", "unit_cost",
    ])
    for invoice, supplier, order, line in rows:
        writer.writerow([
            invoice.id, _procurement_csv_cell(invoice.invoice_number), supplier.id,
            _procurement_csv_cell(supplier.name), order.id,
            _procurement_csv_cell(order.order_number), order.branch_id or "",
            invoice.invoice_date.isoformat() if invoice.invoice_date else "", invoice.currency,
            invoice.status, str(invoice.subtotal), str(invoice.tax_total),
            line.id if line else "", line.purchase_order_line_id if line else "",
            str(line.quantity) if line else "", str(line.unit_cost) if line else "",
        ])
    return Response(
        content="\ufeff" + output.getvalue(), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="procurement-supplier-invoices.csv"'},
    )


@router.get("/goods-receipts/export.csv")
def export_procurement_goods_receipts(
    membership=Depends(active_membership),
    db: Session=Depends(get_db),
):
    """Export GRN inspection quantities with organization and branch isolation."""
    require_permission(membership, "read")
    query = db.query(
        ProcurementGoodsReceipt, ProcurementPurchaseOrder, ProcurementSupplier,
        ProcurementGoodsReceiptLine,
    ).join(
        ProcurementPurchaseOrder,
        (ProcurementPurchaseOrder.id == ProcurementGoodsReceipt.purchase_order_id) &
        (ProcurementPurchaseOrder.organization_id == ProcurementGoodsReceipt.organization_id),
    ).join(
        ProcurementSupplier,
        (ProcurementSupplier.id == ProcurementPurchaseOrder.supplier_id) &
        (ProcurementSupplier.organization_id == ProcurementGoodsReceipt.organization_id),
    ).outerjoin(
        ProcurementGoodsReceiptLine,
        (ProcurementGoodsReceiptLine.goods_receipt_id == ProcurementGoodsReceipt.id) &
        (ProcurementGoodsReceiptLine.organization_id == ProcurementGoodsReceipt.organization_id),
    ).filter(ProcurementGoodsReceipt.organization_id == membership.organization_id)
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        query = query.filter(ProcurementGoodsReceipt.branch_id.in_(allowed)) if allowed else query.filter(
            ProcurementGoodsReceipt.id == -1
        )
    rows = query.order_by(
        ProcurementGoodsReceipt.created_at.desc(), ProcurementGoodsReceipt.id.desc(),
        ProcurementGoodsReceiptLine.id.asc(),
    ).limit(10001).all()
    if len(rows) > 10000:
        raise HTTPException(413, "Goods-receipt export exceeds 10,000 rows; narrow the export before retrying")
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow([
        "goods_receipt_id", "receipt_number", "purchase_order_id", "order_number",
        "supplier_id", "supplier_name", "branch_id", "status", "received_at",
        "inspected_at", "receipt_line_id", "purchase_order_line_id", "product_id",
        "quantity_received", "quantity_accepted", "quantity_rejected", "rejection_reason",
    ])
    for receipt, order, supplier, line in rows:
        writer.writerow([
            receipt.id, _procurement_csv_cell(receipt.receipt_number), order.id,
            _procurement_csv_cell(order.order_number), supplier.id,
            _procurement_csv_cell(supplier.name), receipt.branch_id or "", receipt.status,
            receipt.created_at.isoformat() if receipt.created_at else "",
            receipt.inspected_at.isoformat() if receipt.inspected_at else "",
            line.id if line else "", line.purchase_order_line_id if line else "",
            line.product_id if line else "", str(line.quantity_received) if line else "",
            str(line.quantity_accepted) if line else "", str(line.quantity_rejected) if line else "",
            _procurement_csv_cell(line.rejection_reason) if line else "",
        ])
    return Response(
        content="\ufeff" + output.getvalue(), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="procurement-goods-receipts.csv"'},
    )
