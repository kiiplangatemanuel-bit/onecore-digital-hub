"""University fee billing, receipt verification and shared-ledger integration."""
from __future__ import annotations

import hashlib
import secrets
from datetime import date, datetime, time, timezone
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.education_finance_models import EducationFeePayment, EducationFeeStructure, EducationFeeStructureLine
from app.core.education_models import EducationProgramme, EducationStudent
from app.core.education_academic_models import EducationAcademicYear, EducationSemester
from app.core.models import (
    AccountingAccount, AccountingBankStatement, AccountingBankStatementLine,
    AccountingInvoice, AccountingInvoiceApproval, AccountingInvoiceLine,
    AccountingInvoicePayment, AccountingJournalLine, AuditEvent, MpesaPaymentIntent,
    Organization, User,
)
from app.core.mpesa_settlement_models import MpesaSettlementLine
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.core.authorization import branch_scope_ids, can_access_branch, require_permission
from app.api.routes import _accounting_get_accounts, _accounting_make_journal

router = APIRouter(prefix="/api/v1/education/finance", tags=["education-finance"])
CENT = Decimal("0.01")
FINANCE_ROLES = {
    "org_admin", "branch_admin", "accountant", "university_admin",
    "education_finance", "education_finance_approver", "finance_controller", "finance_approver",
}
APPROVER_ROLES = {
    "org_admin", "branch_admin", "accountant", "university_admin",
    "education_finance_approver", "finance_controller", "finance_approver",
}


def _role(membership) -> str:
    return str(getattr(membership, "role", "") or "").lower()


def _finance(membership, permission: str = "read", approver: bool = False) -> None:
    require_permission(membership, permission)
    allowed = APPROVER_ROLES if approver else FINANCE_ROLES
    if _role(membership) not in allowed:
        raise HTTPException(403, "This action is restricted to authorised education finance staff")


def _branch_check(membership, branch_id: str | None) -> None:
    if not can_access_branch(membership, branch_id):
        raise HTTPException(404, "Education finance record not found")


def _audit(db: Session, membership, user: User, action: str, resource_type: str, resource_id: int, detail: str = "") -> None:
    db.add(AuditEvent(
        organization_id=membership.organization_id, actor_user_id=user.id,
        action=action, resource_type=resource_type, resource_id=str(resource_id),
        detail=str(detail)[:1000],
    ))


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "A duplicate education finance reference or conflicting financial record already exists")


def _student(db: Session, membership, user: User, student_id: int) -> EducationStudent:
    row = db.query(EducationStudent).filter_by(
        id=student_id, organization_id=membership.organization_id
    ).first()
    if not row:
        raise HTTPException(404, "Student not found")
    if _role(membership) == "student" and row.user_id != user.id:
        raise HTTPException(404, "Student not found")
    _branch_check(membership, row.branch_id)
    return row


def _current_student(db: Session, membership, user: User) -> EducationStudent:
    if _role(membership) != "student":
        raise HTTPException(403, "This portal route is reserved for the signed-in student")
    row = db.query(EducationStudent).filter_by(
        organization_id=membership.organization_id, user_id=user.id
    ).first()
    if not row:
        raise HTTPException(404, "Student profile is not linked to this OneCore account")
    _branch_check(membership, row.branch_id)
    return row


def _structure(db: Session, membership, structure_id: int, lock: bool = False) -> EducationFeeStructure:
    q = db.query(EducationFeeStructure).filter_by(
        id=structure_id, organization_id=membership.organization_id
    )
    if lock:
        q = q.with_for_update()
    row = q.first()
    if not row:
        raise HTTPException(404, "Fee structure not found")
    _branch_check(membership, row.branch_id)
    return row


def _invoice(db: Session, membership, invoice_id: int, lock: bool = False) -> AccountingInvoice:
    q = db.query(AccountingInvoice).filter_by(
        id=invoice_id, organization_id=membership.organization_id,
        invoice_type="receivable",
    ).filter(AccountingInvoice.education_student_id.is_not(None))
    if lock:
        q = q.with_for_update()
    row = q.first()
    if not row or (row.branch_id and not can_access_branch(membership, row.branch_id)):
        raise HTTPException(404, "Student fee invoice not found")
    _branch_check(membership, row.branch_id)
    return row


def _structure_out(row: EducationFeeStructure, lines: list[EducationFeeStructureLine]) -> dict[str, Any]:
    return {
        "id": row.id, "code": row.code, "name": row.name, "programme_id": row.programme_id,
        "academic_year_id": row.academic_year_id, "semester_id": row.semester_id,
        "branch_id": row.branch_id, "currency": row.currency, "status": row.status,
        "created_by": row.created_by, "submitted_by": row.submitted_by, "approved_by": row.approved_by,
        "decision_note": row.decision_note,
        "lines": [{"id": x.id, "code": x.code, "description": x.description,
                   "amount": str(x.amount), "revenue_account_id": x.revenue_account_id,
                   "sort_order": x.sort_order} for x in lines],
        "total": str(sum((Decimal(x.amount) for x in lines), Decimal("0.00"))),
    }


def _invoice_out(row: AccountingInvoice) -> dict[str, Any]:
    return {
        "id": row.id, "invoice_number": row.invoice_number, "student_id": row.education_student_id,
        "fee_structure_id": row.education_fee_structure_id, "branch_id": row.branch_id,
        "issue_date": row.issue_date.date().isoformat(), "due_date": row.due_date.date().isoformat(),
        "currency": row.currency, "subtotal": str(row.subtotal), "total": str(row.total),
        "amount_paid": str(row.amount_paid), "balance": str(Decimal(row.total) - Decimal(row.amount_paid)),
        "status": row.status, "control_account_id": row.control_account_id,
    }


def _student_invoice_out(row: AccountingInvoice) -> dict[str, Any]:
    result = _invoice_out(row)
    for key in ("fee_structure_id", "branch_id", "control_account_id"):
        result.pop(key, None)
    return result


def _student_payment_out(row: EducationFeePayment) -> dict[str, Any]:
    return {
        "id": row.id, "invoice_id": row.invoice_id, "amount": str(row.amount),
        "method": row.method, "reference": (row.provider_receipt or row.reference) if row.method == "mpesa" else row.reference,
        "provider_receipt": row.provider_receipt,
        "payment_date": row.payment_date.date().isoformat(), "status": row.status,
        "verification_reference": row.verification_reference,
    }


def _payment_out(row: EducationFeePayment) -> dict[str, Any]:
    return {
        "id": row.id, "student_id": row.student_id, "invoice_id": row.invoice_id,
        "amount": str(row.amount), "method": row.method, "reference": row.reference,
        "payment_date": row.payment_date.date().isoformat(), "status": row.status,
        "payment_account_id": row.payment_account_id, "bank_statement_line_id": row.bank_statement_line_id,
        "mpesa_settlement_line_id": row.mpesa_settlement_line_id,
        "provider_receipt": row.provider_receipt,
        "verification_reference": row.verification_reference, "journal_id": row.journal_id,
        "accounting_invoice_payment_id": row.accounting_invoice_payment_id,
        "created_by": row.created_by, "verified_by": row.verified_by,
    }


class FeeStructureLineIn(BaseModel):
    code: str = Field(min_length=2, max_length=40, pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
    description: str = Field(min_length=2, max_length=180)
    amount: Decimal = Field(gt=0, le=Decimal("999999999999"), decimal_places=2)
    revenue_account_id: int = Field(gt=0)
    sort_order: int = Field(default=100, ge=0, le=10000)


class FeeStructureCreate(BaseModel):
    programme_id: int = Field(gt=0)
    academic_year_id: int = Field(gt=0)
    semester_id: int | None = Field(default=None, gt=0)
    branch_id: str | None = Field(default=None, max_length=36)
    code: str = Field(min_length=2, max_length=40, pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
    name: str = Field(min_length=2, max_length=180)
    currency: str = Field(default="KES", min_length=3, max_length=3, pattern=r"^[A-Z]{3}$")
    lines: list[FeeStructureLineIn] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def unique_codes(self):
        codes = [x.code.strip().upper() for x in self.lines]
        if len(codes) != len(set(codes)):
            raise ValueError("Fee structure line codes must be unique")
        return self


class FeeStructureDecision(BaseModel):
    decision: str = Field(pattern="^(approve|reject)$")
    note: str = Field(min_length=5, max_length=500)


class StudentBillIn(BaseModel):
    fee_structure_id: int = Field(gt=0)
    control_account_id: int = Field(gt=0)
    issue_date: date
    due_date: date

    @model_validator(mode="after")
    def dates_valid(self):
        if self.due_date < self.issue_date:
            raise ValueError("Invoice due date cannot precede issue date")
        return self


class FeePaymentCreate(BaseModel):
    invoice_id: int = Field(gt=0)
    amount: Decimal = Field(gt=0, le=Decimal("999999999999"), decimal_places=2)
    method: str = Field(pattern="^(mpesa|bank|cash|card|other)$")
    reference: str = Field(min_length=3, max_length=120)
    idempotency_key: str = Field(min_length=8, max_length=100)
    payment_account_id: int = Field(gt=0)
    payment_date: date


class StudentFeeSTKPaymentCreate(BaseModel):
    invoice_id: int = Field(gt=0)
    amount: Decimal = Field(gt=0, le=Decimal("999999999999"), decimal_places=2)
    idempotency_key: str = Field(min_length=8, max_length=100)
    payment_date: date = Field(default_factory=date.today)


class FeePaymentVerify(BaseModel):
    payment_date: date
    bank_statement_line_id: int | None = Field(default=None, gt=0)
    verification_reference: str = Field(default="", max_length=180)
    note: str = Field(min_length=5, max_length=500)


class FeePaymentPost(BaseModel):
    posting_date: date


class EducationFeeSTKPushIn(BaseModel):
    phone_number: str = Field(min_length=9, max_length=20)


@router.post("/fee-structures", status_code=201)
def create_fee_structure(payload: FeeStructureCreate, membership=Depends(active_membership),
                         user: User = Depends(current_user), db: Session = Depends(get_db)):
    _finance(membership, "create")
    programme = db.query(EducationProgramme).filter_by(
        id=payload.programme_id, organization_id=membership.organization_id, is_active=True
    ).first()
    year = db.query(EducationAcademicYear).filter_by(
        id=payload.academic_year_id, organization_id=membership.organization_id
    ).first()
    semester = db.query(EducationSemester).filter_by(
        id=payload.semester_id, organization_id=membership.organization_id
    ).first() if payload.semester_id else None
    if not programme or not year:
        raise HTTPException(404, "Programme or academic year not found")
    if year.status == "closed":
        raise HTTPException(409, "A closed academic year cannot receive a new fee structure")
    if semester and (semester.academic_year_id != year.id or semester.status == "closed"):
        raise HTTPException(422, "Fee structure semester must belong to the selected academic year and remain open")
    branch_id = payload.branch_id or programme.branch_id or getattr(membership, "_active_branch_id", None)
    allowed_branches = branch_scope_ids(membership)
    if branch_id is None and allowed_branches is not None:
        if len(allowed_branches) == 1:
            branch_id = allowed_branches[0]
        else:
            raise HTTPException(422, "Select a branch before creating a fee structure")
    _branch_check(membership, branch_id)
    if programme.branch_id and branch_id != programme.branch_id:
        raise HTTPException(422, "Fee structure branch must match its programme")
    organization = db.query(Organization).filter_by(
        id=membership.organization_id, is_active=True
    ).first()
    if not organization or payload.currency != organization.currency:
        raise HTTPException(422, "Fee structure currency must match the organisation base currency")
    account_ids = {x.revenue_account_id for x in payload.lines}
    accounts = _accounting_get_accounts(db, membership.organization_id, account_ids)
    for account in accounts.values():
        if account.account_type != "revenue" or not account.allow_posting:
            raise HTTPException(422, "Every fee line must map to an active posting revenue account")
    row = EducationFeeStructure(
        organization_id=membership.organization_id, branch_id=branch_id,
        programme_id=programme.id, academic_year_id=year.id,
        semester_id=semester.id if semester else None,
        code=payload.code.strip().upper(), name=payload.name.strip(),
        currency=payload.currency, status="draft", created_by=user.id,
    )
    db.add(row)
    db.flush()
    for item in payload.lines:
        db.add(EducationFeeStructureLine(
            organization_id=membership.organization_id, branch_id=branch_id,
            fee_structure_id=row.id, code=item.code.strip().upper(),
            description=item.description.strip(), amount=item.amount,
            revenue_account_id=item.revenue_account_id, sort_order=item.sort_order,
        ))
    _audit(db, membership, user, "education.fee_structure.created", "education_fee_structure", row.id, row.code)
    _commit(db)
    db.refresh(row)
    lines = db.query(EducationFeeStructureLine).filter_by(
        organization_id=membership.organization_id, fee_structure_id=row.id
    ).order_by(EducationFeeStructureLine.sort_order, EducationFeeStructureLine.id).all()
    return _structure_out(row, lines)


@router.get("/fee-structures")
def list_fee_structures(membership=Depends(active_membership), user: User = Depends(current_user),
                        db: Session = Depends(get_db), programme_id: int | None = Query(default=None, gt=0),
                        status: str | None = Query(default=None, max_length=24)):
    _finance(membership, "read")
    q = db.query(EducationFeeStructure).filter_by(organization_id=membership.organization_id)
    if programme_id:
        q = q.filter_by(programme_id=programme_id)
    if status:
        q = q.filter_by(status=status)
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        if not allowed:
            return []
        q = q.filter(EducationFeeStructure.branch_id.is_(None) | EducationFeeStructure.branch_id.in_(allowed))
    rows = q.order_by(EducationFeeStructure.created_at.desc(), EducationFeeStructure.id.desc()).limit(500).all()
    result = []
    for row in rows:
        lines = db.query(EducationFeeStructureLine).filter_by(
            organization_id=membership.organization_id, fee_structure_id=row.id
        ).order_by(EducationFeeStructureLine.sort_order, EducationFeeStructureLine.id).all()
        result.append(_structure_out(row, lines))
    return result


@router.post("/fee-structures/{structure_id}/submit")
def submit_fee_structure(structure_id: int, membership=Depends(active_membership),
                         user: User = Depends(current_user), db: Session = Depends(get_db)):
    _finance(membership, "create")
    row = _structure(db, membership, structure_id, lock=True)
    if row.status not in {"draft", "rejected"}:
        raise HTTPException(409, "Only draft or rejected fee structures can be submitted")
    if not db.query(EducationFeeStructureLine).filter_by(
        organization_id=membership.organization_id, fee_structure_id=row.id
    ).first():
        raise HTTPException(409, "Fee structure must contain at least one fee line")
    row.status = "pending_approval"
    row.submitted_by = user.id
    row.submitted_at = datetime.now(timezone.utc)
    row.approved_by = None
    row.approved_at = None
    row.decision_note = ""
    _audit(db, membership, user, "education.fee_structure.submitted", "education_fee_structure", row.id)
    _commit(db)
    return {"id": row.id, "status": row.status}


@router.post("/fee-structures/{structure_id}/decision")
def decide_fee_structure(structure_id: int, payload: FeeStructureDecision,
                         membership=Depends(active_membership), user: User = Depends(current_user),
                         db: Session = Depends(get_db)):
    _finance(membership, "update", approver=True)
    row = _structure(db, membership, structure_id, lock=True)
    if row.status != "pending_approval":
        raise HTTPException(409, "Fee structure has no pending approval")
    if row.created_by == user.id or row.submitted_by == user.id:
        raise HTTPException(409, "Fee structure creator or submitter cannot approve their own fee structure")
    row.status = "active" if payload.decision == "approve" else "rejected"
    row.approved_by = user.id
    row.approved_at = datetime.now(timezone.utc)
    row.decision_note = payload.note.strip()
    _audit(db, membership, user, "education.fee_structure." + payload.decision + "d",
           "education_fee_structure", row.id, row.decision_note)
    _commit(db)
    return {"id": row.id, "status": row.status, "approved_by": row.approved_by}


@router.post("/billing/students/{student_id}/bill", status_code=201)
def bill_student(student_id: int, payload: StudentBillIn, membership=Depends(active_membership),
                 user: User = Depends(current_user), db: Session = Depends(get_db)):
    _finance(membership, "create")
    student = _student(db, membership, user, student_id)
    if student.status != "active":
        raise HTTPException(409, "Only active students can be billed")
    structure = _structure(db, membership, payload.fee_structure_id, lock=True)
    if structure.status != "active":
        raise HTTPException(409, "Only an approved active fee structure can be billed")
    if structure.programme_id != student.programme_id:
        raise HTTPException(422, "Fee structure programme does not match the student programme")
    if structure.branch_id and student.branch_id and structure.branch_id != student.branch_id:
        raise HTTPException(422, "Fee structure and student branches do not match")
    year = db.query(EducationAcademicYear).filter_by(
        id=structure.academic_year_id, organization_id=membership.organization_id
    ).first()
    semester = db.query(EducationSemester).filter_by(
        id=structure.semester_id, organization_id=membership.organization_id
    ).first() if structure.semester_id else None
    if not year or year.status == "closed" or (semester and semester.status == "closed"):
        raise HTTPException(409, "Fees cannot be billed against a closed academic year or semester")
    organization = db.query(Organization).filter_by(id=membership.organization_id).first()
    if not organization or organization.currency != structure.currency:
        raise HTTPException(422, "Fee structure currency no longer matches the organisation base currency")
    existing = db.query(AccountingInvoice).filter_by(
        organization_id=membership.organization_id, education_student_id=student.id,
        education_fee_structure_id=structure.id,
    ).first()
    if existing:
        return {**_invoice_out(existing), "status": existing.status, "already_billed": True}
    control = _accounting_get_accounts(db, membership.organization_id, {payload.control_account_id})[payload.control_account_id]
    if control.account_type != "asset" or not control.allow_posting:
        raise HTTPException(422, "Student receivables control account must be an active posting asset account")
    fee_lines = db.query(EducationFeeStructureLine).filter_by(
        organization_id=membership.organization_id, fee_structure_id=structure.id
    ).order_by(EducationFeeStructureLine.sort_order, EducationFeeStructureLine.id).all()
    if not fee_lines:
        raise HTTPException(409, "Fee structure has no billable lines")
    total = sum((Decimal(x.amount) for x in fee_lines), Decimal("0.00")).quantize(CENT)
    invoice_number = f"EDU-{payload.issue_date.year}-{student.id:07d}-{structure.id:05d}"
    invoice = AccountingInvoice(
        organization_id=membership.organization_id,
        branch_id=student.branch_id or structure.branch_id or getattr(membership, "_active_branch_id", None),
        invoice_type="receivable", contact_id=None, supplier_id=None, crm_sales_order_id=None,
        education_student_id=student.id, education_fee_structure_id=structure.id,
        invoice_number=invoice_number,
        issue_date=datetime.combine(payload.issue_date, time.min, tzinfo=timezone.utc),
        due_date=datetime.combine(payload.due_date, time.min, tzinfo=timezone.utc),
        currency=structure.currency, control_account_id=control.id,
        subtotal=total, tax_total=Decimal("0.00"), total=total, amount_paid=Decimal("0.00"),
        status="draft", created_by=user.id,
    )
    db.add(invoice)
    db.flush()
    for item in fee_lines:
        db.add(AccountingInvoiceLine(
            organization_id=membership.organization_id, invoice_id=invoice.id,
            account_id=item.revenue_account_id, tax_account_id=None,
            description=item.description, quantity=Decimal("1.000"),
            unit_price=item.amount, subtotal=item.amount, tax_rate=Decimal("0.0000"),
            tax_amount=Decimal("0.00"), total=item.amount,
        ))
    db.add(AccountingInvoiceApproval(
        organization_id=membership.organization_id, invoice_id=invoice.id,
        submitted_by=user.id, status="pending",
    ))
    _audit(db, membership, user, "education.student.fee_invoice_created",
           "accounting_invoice", invoice.id, f"student_id={student.id};structure_id={structure.id};total={total}")
    _commit(db)
    db.refresh(invoice)
    return {**_invoice_out(invoice), "approval_status": "pending", "already_billed": False}


@router.get("/invoices")
def list_student_fee_invoices(membership=Depends(active_membership), user: User = Depends(current_user),
                              db: Session = Depends(get_db), student_id: int | None = Query(default=None, gt=0),
                              status: str | None = Query(default=None, max_length=20)):
    if _role(membership) == "student":
        own = db.query(EducationStudent).filter_by(
            organization_id=membership.organization_id, user_id=user.id
        ).first()
        if not own:
            return []
        student_id = own.id
    else:
        _finance(membership, "read")
    q = db.query(AccountingInvoice).filter(
        AccountingInvoice.organization_id == membership.organization_id,
        AccountingInvoice.education_student_id.is_not(None),
    )
    if student_id:
        _student(db, membership, user, student_id)
        q = q.filter(AccountingInvoice.education_student_id == student_id)
    if _role(membership) == "student":
        q = q.filter(AccountingInvoice.status.in_(("posted", "partially_paid", "paid")))
    if status:
        q = q.filter(AccountingInvoice.status == status)
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        if not allowed:
            return []
        q = q.filter(AccountingInvoice.branch_id.is_(None) | AccountingInvoice.branch_id.in_(allowed))
    rows = q.order_by(AccountingInvoice.due_date, AccountingInvoice.id.desc()).limit(500).all()
    return [_student_invoice_out(x) if _role(membership) == "student" else _invoice_out(x) for x in rows]


@router.post("/students/me/payments", status_code=201)
def create_my_student_fee_stk_payment(payload: StudentFeeSTKPaymentCreate,
                                      membership=Depends(active_membership), user: User = Depends(current_user),
                                      db: Session = Depends(get_db)):
    require_permission(membership, "read")
    student = _current_student(db, membership, user)
    invoice = _invoice(db, membership, payload.invoice_id, lock=True)
    if invoice.education_student_id != student.id:
        raise HTTPException(404, "Student fee invoice not found")
    if invoice.status not in {"posted", "partially_paid"}:
        raise HTTPException(409, "Only approved and posted student invoices can receive payments")
    organization_currency = db.query(Organization.currency).filter_by(id=membership.organization_id).scalar()
    if invoice.currency != "KES" or organization_currency != "KES":
        raise HTTPException(422, "Student M-Pesa payments require KES invoice and organisation currency")
    if invoice.branch_id is None:
        raise HTTPException(422, "The student invoice must be assigned to a branch before M-Pesa payment")
    if payload.payment_date != date.today() or payload.payment_date < invoice.issue_date.date():
        raise HTTPException(422, "Student M-Pesa STK requests must use today's date, on or after the invoice issue date")
    from app.core.mpesa_accounting_models import MpesaAccountingMapping
    mapping = db.query(MpesaAccountingMapping).filter_by(organization_id=membership.organization_id).first()
    if not mapping:
        raise HTTPException(409, "M-Pesa collection clearing account is not configured")
    account = _accounting_get_accounts(db, membership.organization_id, {mapping.collection_clearing_account_id})[mapping.collection_clearing_account_id]
    if account.account_type != "asset" or not account.allow_posting:
        raise HTTPException(409, "Configured M-Pesa clearing account is not an active posting asset")
    duplicate = db.query(EducationFeePayment).filter_by(
        organization_id=membership.organization_id, idempotency_key=payload.idempotency_key
    ).first()
    reference = "STK-PENDING-" + hashlib.sha256(payload.idempotency_key.encode()).hexdigest()[:20]
    if duplicate:
        if (duplicate.student_id == student.id and duplicate.invoice_id == invoice.id
                and duplicate.amount == payload.amount and duplicate.method == "mpesa"
                and duplicate.payment_account_id == account.id and duplicate.reference == reference):
            return {**_student_payment_out(duplicate), "already_recorded": True}
        raise HTTPException(409, "Payment idempotency key was already used for another instruction")
    balance = Decimal(invoice.total) - Decimal(invoice.amount_paid)
    if payload.amount > balance:
        raise HTTPException(422, "Payment amount exceeds the outstanding student balance")
    if payload.amount != payload.amount.quantize(Decimal("1")):
        raise HTTPException(422, "Daraja STK Push accepts whole KES amounts only")
    payment = EducationFeePayment(
        organization_id=membership.organization_id, branch_id=invoice.branch_id,
        student_id=student.id, invoice_id=invoice.id, amount=payload.amount.quantize(CENT),
        method="mpesa", reference=reference, idempotency_key=payload.idempotency_key,
        payment_date=datetime.combine(payload.payment_date, time.min, tzinfo=timezone.utc),
        status="pending_provider", payment_account_id=account.id, created_by=user.id,
    )
    db.add(payment)
    db.flush()
    _audit(db, membership, user, "education.student_fee.stk_payment_created",
           "education_fee_payment", payment.id, f"invoice_id={invoice.id};amount={payload.amount}")
    _commit(db)
    db.refresh(payment)
    return {**_student_payment_out(payment), "already_recorded": False}


@router.post("/students/me/payments/{payment_id}/mpesa-stk-push", status_code=202)
def initiate_my_student_fee_stk_payment(payment_id: int, payload: EducationFeeSTKPushIn,
                                        membership=Depends(active_membership), user: User = Depends(current_user),
                                        db: Session = Depends(get_db)):
    require_permission(membership, "read")
    student = _current_student(db, membership, user)
    payment = db.query(EducationFeePayment).filter_by(
        id=payment_id, organization_id=membership.organization_id, student_id=student.id, method="mpesa"
    ).first()
    if not payment:
        raise HTTPException(404, "Student M-Pesa payment instruction not found")
    return initiate_student_fee_mpesa(payment_id, payload, membership, user, db)


@router.get("/students/me/statement")
def my_student_fee_statement(membership=Depends(active_membership), user: User = Depends(current_user),
                             db: Session = Depends(get_db)):
    student = _current_student(db, membership, user)
    return student_fee_statement(student.id, membership, user, db)


@router.get("/students/me/payments")
def my_student_fee_payments(membership=Depends(active_membership), user: User = Depends(current_user),
                            db: Session = Depends(get_db)):
    student = _current_student(db, membership, user)
    return list_student_payments(student.id, membership, user, db)


@router.get("/students/me/payments/{payment_id}/receipt")
def my_student_fee_receipt(payment_id: int, membership=Depends(active_membership),
                           user: User = Depends(current_user), db: Session = Depends(get_db)):
    student = _current_student(db, membership, user)
    return get_student_portal_fee_receipt(student.id, payment_id, membership, user, db)


@router.get("/students/{student_id}/statement")
def student_fee_statement(student_id: int, membership=Depends(active_membership),
                          user: User = Depends(current_user), db: Session = Depends(get_db)):
    student = _student(db, membership, user, student_id)
    if _role(membership) != "student":
        _finance(membership, "read")
    invoice_q = db.query(AccountingInvoice).filter_by(
        organization_id=membership.organization_id, education_student_id=student.id,
        invoice_type="receivable",
    ).filter(AccountingInvoice.status.in_(("posted", "partially_paid", "paid")))
    payment_q = db.query(EducationFeePayment).filter(
        EducationFeePayment.organization_id == membership.organization_id,
        EducationFeePayment.student_id == student.id,
    )
    allowed_branches = branch_scope_ids(membership)
    if allowed_branches is not None:
        invoice_q = invoice_q.filter(AccountingInvoice.branch_id.is_(None) | AccountingInvoice.branch_id.in_(allowed_branches))
        payment_q = payment_q.filter(EducationFeePayment.branch_id.is_(None) | EducationFeePayment.branch_id.in_(allowed_branches))
    invoices = invoice_q.order_by(AccountingInvoice.issue_date, AccountingInvoice.id).all()
    payments = payment_q.order_by(EducationFeePayment.created_at).all()
    billed = sum((Decimal(x.total) for x in invoices), Decimal("0.00"))
    paid = sum((Decimal(x.amount_paid) for x in invoices), Decimal("0.00"))
    outstanding = sum((Decimal(x.total) - Decimal(x.amount_paid) for x in invoices), Decimal("0.00"))
    pending = sum((Decimal(x.amount) for x in payments if x.status in {"pending_provider", "pending_verification", "verified"}), Decimal("0.00"))
    return {
        "student_id": student.id, "student_number": student.student_number,
        "student_name": " ".join(x for x in [student.first_name, student.middle_name, student.last_name] if x),
        "currency": db.query(Organization.currency).filter_by(id=membership.organization_id).scalar() or "KES",
        "total_billed": str(billed), "total_paid": str(paid), "outstanding": str(outstanding),
        "pending_receipts": str(pending),
        "invoices": [_student_invoice_out(x) if _role(membership) == "student" else _invoice_out(x) for x in invoices],
        "payments": [_student_payment_out(x) if _role(membership) == "student" else _payment_out(x) for x in payments],
        "overdue": [_student_invoice_out(x) if _role(membership) == "student" else _invoice_out(x) for x in invoices if x.due_date.date() < date.today() and Decimal(x.total) > Decimal(x.amount_paid) and x.status in {"posted", "partially_paid"}],
    }


@router.get("/students/{student_id}/payments")
def list_student_payments(student_id: int, membership=Depends(active_membership),
                          user: User = Depends(current_user), db: Session = Depends(get_db)):
    student = _student(db, membership, user, student_id)
    if _role(membership) != "student":
        _finance(membership, "read")
    q = db.query(EducationFeePayment).filter_by(
        organization_id=membership.organization_id, student_id=student.id
    )
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        q = q.filter(EducationFeePayment.branch_id.is_(None) | EducationFeePayment.branch_id.in_(allowed))
    rows = q.order_by(EducationFeePayment.created_at.desc()).limit(500).all()
    return [_student_payment_out(x) if _role(membership) == "student" else _payment_out(x) for x in rows]


@router.get("/students/{student_id}/payments/{payment_id}/receipt")
def get_student_portal_fee_receipt(student_id: int, payment_id: int,
                                   membership=Depends(active_membership), user: User = Depends(current_user),
                                   db: Session = Depends(get_db)):
    student = _student(db, membership, user, student_id)
    if _role(membership) != "student":
        _finance(membership, "read")
    payment = db.query(EducationFeePayment).filter_by(
        id=payment_id, organization_id=membership.organization_id,
        student_id=student.id, status="posted",
    ).first()
    if not payment:
        raise HTTPException(404, "Posted student fee receipt not found")
    invoice = _invoice(db, membership, payment.invoice_id)
    organization = db.query(Organization).filter_by(id=membership.organization_id).first()
    return {
        "receipt_number": f"EDU-RCPT-{payment.id:08d}",
        "organization_name": organization.name if organization else "OneCore organisation",
        "student_number": student.student_number,
        "student_name": " ".join(x for x in [student.first_name, student.middle_name, student.last_name] if x),
        "invoice_number": invoice.invoice_number, "amount": str(payment.amount),
        "currency": invoice.currency, "method": payment.method,
        "payment_reference": payment.provider_receipt if payment.method == "mpesa" else payment.reference,
        "provider_receipt": payment.provider_receipt,
        "payment_date": payment.payment_date.date().isoformat(),
        "posted_at": payment.posted_at.isoformat() if payment.posted_at else None,
    }


@router.post("/payments", status_code=201)
def create_student_fee_payment(payload: FeePaymentCreate, membership=Depends(active_membership),
                               user: User = Depends(current_user), db: Session = Depends(get_db)):
    _finance(membership, "create")
    invoice = _invoice(db, membership, payload.invoice_id, lock=True)
    duplicate = db.query(EducationFeePayment).filter_by(
        organization_id=membership.organization_id, idempotency_key=payload.idempotency_key
    ).first()
    if duplicate:
        if (duplicate.invoice_id == invoice.id and duplicate.amount == payload.amount
                and duplicate.method == payload.method and duplicate.payment_account_id == payload.payment_account_id
                and duplicate.reference == payload.reference.strip()):
            return {**_payment_out(duplicate), "already_recorded": True}
        raise HTTPException(409, "Payment idempotency key was already used for another instruction")
    if invoice.status not in {"posted", "partially_paid"}:
        raise HTTPException(409, "Only approved and posted student invoices can receive payments")
    balance = Decimal(invoice.total) - Decimal(invoice.amount_paid)
    if payload.amount > balance:
        raise HTTPException(422, "Payment amount exceeds the outstanding student balance")
    if payload.payment_date < invoice.issue_date.date() or payload.payment_date > date.today():
        raise HTTPException(422, "Payment date must be between the invoice issue date and today")
    if payload.method == "mpesa" and payload.payment_date != date.today():
        raise HTTPException(422, "M-Pesa STK requests must use today's date")
    account = _accounting_get_accounts(db, membership.organization_id, {payload.payment_account_id})[payload.payment_account_id]
    if account.account_type != "asset" or not account.allow_posting:
        raise HTTPException(422, "Payment account must be an active posting asset account")
    if payload.method == "mpesa":
        organization_currency = db.query(Organization.currency).filter_by(id=membership.organization_id).scalar()
        if invoice.currency != "KES" or organization_currency != "KES":
            raise HTTPException(422, "Safaricom Daraja payments require KES invoice and organisation currency")
        from app.core.mpesa_accounting_models import MpesaAccountingMapping
        mapping = db.query(MpesaAccountingMapping).filter_by(organization_id=membership.organization_id).first()
        if not mapping or mapping.collection_clearing_account_id != account.id:
            raise HTTPException(409, "Configure the OneCore M-Pesa collection clearing account before recording an STK payment")
    payment = EducationFeePayment(
        organization_id=membership.organization_id, branch_id=invoice.branch_id,
        student_id=invoice.education_student_id, invoice_id=invoice.id,
        amount=payload.amount.quantize(CENT), method=payload.method,
        reference=payload.reference.strip(), idempotency_key=payload.idempotency_key,
        payment_date=datetime.combine(payload.payment_date, time.min, tzinfo=timezone.utc),
        status="pending_provider" if payload.method == "mpesa" else "pending_verification",
        payment_account_id=account.id, created_by=user.id,
    )
    db.add(payment)
    db.flush()
    _audit(db, membership, user, "education.fee_payment.recorded",
           "education_fee_payment", payment.id, f"invoice_id={invoice.id};amount={payload.amount};method={payload.method}")
    _commit(db)
    db.refresh(payment)
    return {**_payment_out(payment), "already_recorded": False}


@router.post("/payments/{payment_id}/mpesa-stk-push", status_code=202)
def initiate_student_fee_mpesa(payment_id: int, payload: EducationFeeSTKPushIn,
                               membership=Depends(active_membership), user: User = Depends(current_user),
                               db: Session = Depends(get_db)):
    from app.api.mpesa import _callback_url, _enabled, _post, _timestamp, normalize_phone, stk_password

    payment = db.query(EducationFeePayment).filter_by(
        id=payment_id, organization_id=membership.organization_id, method="mpesa"
    ).with_for_update().first()
    if not payment:
        raise HTTPException(404, "Pending M-Pesa student fee payment not found")
    if _role(membership) == "student":
        _student(db, membership, user, payment.student_id)
    else:
        _finance(membership, "create")
    if payment.status not in {"pending_provider", "failed"}:
        raise HTTPException(404, "Pending M-Pesa student fee payment not found")
    invoice = _invoice(db, membership, payment.invoice_id, lock=True)
    if invoice.status not in {"posted", "partially_paid"}:
        raise HTTPException(409, "Student invoice is not open for payment")
    organization_currency = db.query(Organization.currency).filter_by(id=membership.organization_id).scalar()
    if invoice.currency != "KES" or organization_currency != "KES":
        raise HTTPException(422, "Safaricom Daraja payments require KES invoice and organisation currency")
    from app.core.mpesa_accounting_models import MpesaAccountingMapping
    mapping = db.query(MpesaAccountingMapping).filter_by(organization_id=membership.organization_id).first()
    if not mapping or mapping.collection_clearing_account_id != payment.payment_account_id:
        raise HTTPException(409, "M-Pesa collection clearing account changed; create a new payment instruction")
    if payment.branch_id is None:
        raise HTTPException(422, "Assign the student invoice to a branch before requesting M-Pesa payment")
    runtime = _enabled(db, membership.organization_id)
    try:
        phone = normalize_phone(payload.phone_number)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    if payment.amount != payment.amount.quantize(Decimal("1")):
        raise HTTPException(422, "Daraja STK Push accepts whole KES amounts only")
    active = db.query(MpesaPaymentIntent).filter(
        MpesaPaymentIntent.organization_id == membership.organization_id,
        MpesaPaymentIntent.education_fee_payment_id == payment.id,
        MpesaPaymentIntent.status.in_(("initiating", "pending", "unknown")),
    ).order_by(MpesaPaymentIntent.id.desc()).with_for_update().first()
    if active:
        return {"payment_id": payment.id, "intent_id": active.id, "status": active.status,
                "checkout_request_id": active.checkout_request_id}
    token = secrets.token_urlsafe(32)
    intent = MpesaPaymentIntent(
        organization_id=membership.organization_id, branch_id=payment.branch_id,
        education_fee_payment_id=payment.id, payment_id=None, healthcare_invoice_id=None,
        sacco_loan_application_id=None, sacco_financial_transaction_id=None, school_fee_payment_id=None,
        requested_by=user.id, phone_number=phone, amount=payment.amount,
        callback_token_hash=hashlib.sha256(token.encode()).hexdigest(), status="initiating",
    )
    db.add(intent)
    db.flush()
    payment.status = "pending_provider"
    _commit(db)
    shortcode = runtime.credentials["shortcode"]
    timestamp = _timestamp()
    try:
        response = _post("mpesa/stkpush/v1/processrequest", {
            "BusinessShortCode": shortcode,
            "Password": stk_password(shortcode, runtime.credentials["passkey"], timestamp),
            "Timestamp": timestamp,
            "TransactionType": str(runtime.config.get("transaction_type") or "CustomerPayBillOnline"),
            "Amount": int(payment.amount), "PartyA": phone, "PartyB": shortcode,
            "PhoneNumber": phone, "CallBackURL": _callback_url(runtime, "stk", token),
            "AccountReference": f"OC-E{invoice.id}"[:12],
            "TransactionDesc": f"Education fee {invoice.invoice_number}"[:13],
        }, runtime)
    except HTTPException as exc:
        intent.status = "unknown" if exc.status_code == 503 else "failed"
        intent.result_description = str(exc.detail)[:500]
        payment.status = "pending_provider" if intent.status == "unknown" else "failed"
        _commit(db)
        raise
    if response.get("ResponseCode") != "0" or not response.get("CheckoutRequestID"):
        intent.status = "failed"
        intent.result_description = str(response.get("ResponseDescription") or response.get("errorMessage") or "Daraja did not accept STK request")[:500]
        payment.status = "failed"
        _commit(db)
        raise HTTPException(502, intent.result_description)
    intent.checkout_request_id = str(response["CheckoutRequestID"])[:100]
    intent.merchant_request_id = str(response.get("MerchantRequestID") or "")[:100]
    if intent.status == "initiating":
        intent.status = "pending"
    _audit(db, membership, user, "education.fee_payment.mpesa_stk_initiated",
           "education_fee_payment", payment.id, f"intent_id={intent.id};amount={payment.amount};phone_suffix={phone[-4:]}")
    _commit(db)
    return {"payment_id": payment.id, "intent_id": intent.id, "status": intent.status,
            "checkout_request_id": intent.checkout_request_id,
            "customer_message": response.get("CustomerMessage", "Check your phone to complete M-Pesa payment")}


@router.get("/payments")
def list_student_fee_payments(membership=Depends(active_membership), user: User = Depends(current_user),
                              db: Session = Depends(get_db), student_id: int | None = Query(default=None, gt=0),
                              status: str | None = Query(default=None, max_length=24)):
    if _role(membership) == "student":
        own = db.query(EducationStudent).filter_by(
            organization_id=membership.organization_id, user_id=user.id
        ).first()
        if not own:
            return []
        student_id = own.id
    else:
        _finance(membership, "read")
    q = db.query(EducationFeePayment).filter_by(organization_id=membership.organization_id)
    if student_id:
        _student(db, membership, user, student_id)
        q = q.filter_by(student_id=student_id)
    if status:
        q = q.filter_by(status=status)
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        if not allowed:
            return []
        q = q.filter(EducationFeePayment.branch_id.is_(None) | EducationFeePayment.branch_id.in_(allowed))
    return [_payment_out(x) for x in q.order_by(EducationFeePayment.created_at.desc()).limit(500).all()]


@router.post("/payments/{payment_id}/verify")
def verify_student_fee_payment(payment_id: int, payload: FeePaymentVerify,
                               membership=Depends(active_membership), user: User = Depends(current_user),
                               db: Session = Depends(get_db)):
    _finance(membership, "update")
    payment = db.query(EducationFeePayment).filter_by(
        id=payment_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not payment:
        raise HTTPException(404, "Unverified student fee payment not found")
    if payment.status in {"verified", "posted"}:
        return {**_payment_out(payment), "already_verified": True}
    if payment.status not in {"pending_verification", "pending_provider"}:
        raise HTTPException(404, "Unverified student fee payment not found")
    if payment.created_by == user.id:
        raise HTTPException(409, "Payment creator cannot independently verify the receipt")
    invoice = _invoice(db, membership, payment.invoice_id, lock=True)
    if payload.payment_date < invoice.issue_date.date() or payload.payment_date > date.today():
        raise HTTPException(422, "Payment date must be between the invoice issue date and today")
    if payment.method == "mpesa":
        intent = db.query(MpesaPaymentIntent).filter_by(
            organization_id=membership.organization_id,
            education_fee_payment_id=payment.id, status="success",
        ).order_by(MpesaPaymentIntent.id.desc()).with_for_update().first()
        if not intent or not intent.mpesa_receipt_number:
            raise HTTPException(409, "M-Pesa receipt requires a successful token-bound Daraja callback")
        settlement = db.query(MpesaSettlementLine).filter_by(
            organization_id=membership.organization_id, receipt_number=intent.mpesa_receipt_number,
            transaction_type="collection", matched_type="collection", matched_id=intent.id,
            status="matched",
        ).with_for_update().first()
        if not settlement or Decimal(str(settlement.amount)).quantize(CENT) != Decimal(payment.amount).quantize(CENT):
            raise HTTPException(409, "M-Pesa receipt must match a reconciled Safaricom settlement statement")
        payment.provider_receipt = intent.mpesa_receipt_number
        payment.mpesa_settlement_line_id = settlement.id
        if settlement.transaction_at.date() != payload.payment_date:
            raise HTTPException(409, "Payment date does not match the Safaricom settlement statement")
        payment.verification_reference = intent.mpesa_receipt_number
    elif payment.method in {"bank", "card", "other"}:
        if not payload.bank_statement_line_id:
            raise HTTPException(409, "Bank, card and other electronic receipts require imported bank-statement evidence")
        line = db.query(AccountingBankStatementLine).filter_by(
            id=payload.bank_statement_line_id, organization_id=membership.organization_id
        ).with_for_update().first()
        statement = db.query(AccountingBankStatement).filter_by(
            id=line.statement_id if line else -1, organization_id=membership.organization_id
        ).with_for_update().first()
        if not line or not statement:
            raise HTTPException(404, "Imported bank statement evidence not found")
        if line.bank_account_id != payment.payment_account_id or statement.bank_account_id != payment.payment_account_id:
            raise HTTPException(422, "Payment account must match the imported bank statement account")
        if line.matched_journal_line_id is not None:
            raise HTTPException(409, "Bank statement line has already been reconciled")
        if Decimal(line.amount) != Decimal(payment.amount):
            raise HTTPException(409, "Bank statement amount does not match the student receipt")
        if line.transaction_date.date() != payload.payment_date:
            raise HTTPException(409, "Payment date does not match the bank statement line")
        if line.reference.strip().upper() != payment.reference.strip().upper():
            raise HTTPException(409, "Payment reference must match the imported bank statement reference")
        allowed_statement_branches = branch_scope_ids(membership)
        if allowed_statement_branches is not None and (statement.branch_id is None or statement.branch_id not in allowed_statement_branches):
            raise HTTPException(404, "Bank statement evidence not found")
        if statement.branch_id and not can_access_branch(membership, statement.branch_id):
            raise HTTPException(404, "Bank statement evidence not found")
        if statement.branch_id and statement.branch_id != payment.branch_id:
            raise HTTPException(409, "Bank statement and student fee payment must belong to the same branch")
        payment.bank_statement_line_id = line.id
        payment.verification_reference = line.reference
    else:
        if not payload.verification_reference.strip():
            raise HTTPException(422, "Cash receipt verification requires a physical receipt or evidence reference")
        payment.verification_reference = payload.verification_reference.strip()
    payment.payment_date = datetime.combine(payload.payment_date, time.min, tzinfo=timezone.utc)
    payment.verification_note = payload.note.strip()
    payment.verified_by = user.id
    payment.verified_at = datetime.now(timezone.utc)
    payment.status = "verified"
    _audit(db, membership, user, "education.fee_payment.verified",
           "education_fee_payment", payment.id, f"method={payment.method};reference={payment.verification_reference}")
    _commit(db)
    return _payment_out(payment)


@router.post("/payments/{payment_id}/post")
def post_student_fee_payment(payment_id: int, payload: FeePaymentPost,
                             membership=Depends(active_membership), user: User = Depends(current_user),
                             db: Session = Depends(get_db)):
    _finance(membership, "update", approver=True)
    payment = db.query(EducationFeePayment).filter_by(
        id=payment_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not payment:
        raise HTTPException(404, "Student fee payment not found")
    if payment.status == "posted" and payment.journal_id:
        return {**_payment_out(payment), "already_posted": True}
    if payment.status != "verified":
        raise HTTPException(409, "Payment must be independently verified before posting")
    if payment.created_by == user.id or payment.verified_by == user.id:
        raise HTTPException(409, "Payment creator and verifier cannot approve the accounting posting")
    invoice = _invoice(db, membership, payment.invoice_id, lock=True)
    if invoice.status not in {"posted", "partially_paid"}:
        raise HTTPException(409, "Student invoice must be posted before receipt allocation")
    amount = Decimal(payment.amount).quantize(CENT)
    balance = Decimal(invoice.total) - Decimal(invoice.amount_paid)
    if amount <= 0 or amount > balance:
        raise HTTPException(409, "Payment no longer fits the invoice outstanding balance")
    account = _accounting_get_accounts(db, membership.organization_id, {payment.payment_account_id})[payment.payment_account_id]
    if account.account_type != "asset" or not account.allow_posting:
        raise HTTPException(422, "Receipt account must remain an active posting asset account")
    if payment.method == "mpesa":
        intent = db.query(MpesaPaymentIntent).filter_by(
            organization_id=membership.organization_id,
            education_fee_payment_id=payment.id, status="success",
        ).order_by(MpesaPaymentIntent.id.desc()).first()
        settlement = db.query(MpesaSettlementLine).filter_by(
            id=payment.mpesa_settlement_line_id, organization_id=membership.organization_id,
            receipt_number=payment.provider_receipt, transaction_type="collection",
            matched_type="collection", matched_id=intent.id if intent else -1, status="matched",
        ).first()
        if not intent or not settlement or Decimal(str(settlement.amount)).quantize(CENT) != amount:
            raise HTTPException(409, "Safaricom settlement evidence is missing or no longer reconciled")
    if payment.bank_statement_line_id:
        bank_line = db.query(AccountingBankStatementLine).filter_by(
            id=payment.bank_statement_line_id, organization_id=membership.organization_id
        ).with_for_update().first()
        if not bank_line or bank_line.matched_journal_line_id is not None:
            raise HTTPException(409, "Bank evidence has already been reconciled or is unavailable")
    receipt_reference = payment.provider_receipt if payment.method == "mpesa" else payment.reference
    reference = f"EDU-FEE-PAY-{payment.id}"
    journal = _accounting_make_journal(
        db, membership, user, payload.posting_date, reference,
        f"University fee receipt {receipt_reference}",
        [
            {"account_id": account.id, "description": "University fee receipt " + receipt_reference, "debit": amount, "credit": Decimal("0.00")},
            {"account_id": invoice.control_account_id, "description": "Settle student receivable " + invoice.invoice_number, "debit": Decimal("0.00"), "credit": amount},
        ], invoice.branch_id,
    )
    if payment.bank_statement_line_id:
        journal_line = db.query(AccountingJournalLine).filter_by(
            organization_id=membership.organization_id, journal_id=journal.id,
            account_id=account.id, debit=amount,
        ).first()
        if not journal_line:
            raise HTTPException(500, "Could not link the posted receipt to its bank evidence")
        bank_line.matched_journal_line_id = journal_line.id
        bank_line.matched_by = user.id
        bank_line.matched_at = datetime.now(timezone.utc)
    accounting_key = "EDU-" + hashlib.sha256(payment.idempotency_key.encode()).hexdigest()[:64]
    accounting_payment = AccountingInvoicePayment(
        organization_id=membership.organization_id, invoice_id=invoice.id,
        payment_account_id=account.id, journal_id=journal.id,
        bank_statement_line_id=payment.bank_statement_line_id,
        amount=amount, payment_date=payment.payment_date, reference=receipt_reference,
        idempotency_key=accounting_key, created_by=user.id,
    )
    db.add(accounting_payment)
    db.flush()
    invoice.amount_paid = Decimal(invoice.amount_paid) + amount
    invoice.status = "paid" if invoice.amount_paid == invoice.total else "partially_paid"
    payment.accounting_invoice_payment_id = accounting_payment.id
    payment.journal_id = journal.id
    payment.status = "posted"
    payment.posted_at = datetime.now(timezone.utc)
    _audit(db, membership, user, "education.fee_payment.posted",
           "education_fee_payment", payment.id, f"invoice_id={invoice.id};journal_id={journal.id};amount={amount}")
    _commit(db)
    db.refresh(payment)
    return {**_payment_out(payment), "already_posted": False}


@router.get("/payments/{payment_id}/receipt")
def get_student_fee_receipt(payment_id: int, membership=Depends(active_membership),
                            user: User = Depends(current_user), db: Session = Depends(get_db)):
    payment = db.query(EducationFeePayment).filter_by(
        id=payment_id, organization_id=membership.organization_id, status="posted"
    ).first()
    if not payment:
        raise HTTPException(404, "Posted student fee receipt not found")
    if _role(membership) == "student":
        _student(db, membership, user, payment.student_id)
    else:
        _finance(membership, "read")
    invoice = _invoice(db, membership, payment.invoice_id)
    student = _student(db, membership, user, payment.student_id)
    organization = db.query(Organization).filter_by(id=membership.organization_id).first()
    return {
        "receipt_number": f"EDU-RCPT-{payment.id:08d}",
        "organization_name": organization.name if organization else "OneCore organisation",
        "student_number": student.student_number,
        "student_name": " ".join(x for x in [student.first_name, student.middle_name, student.last_name] if x),
        "invoice_number": invoice.invoice_number, "amount": str(payment.amount),
        "currency": invoice.currency, "method": payment.method,
        "payment_reference": payment.provider_receipt if payment.method == "mpesa" else payment.reference,
        "provider_receipt": payment.provider_receipt,
        "payment_date": payment.payment_date.date().isoformat(),
        "posted_at": payment.posted_at.isoformat() if payment.posted_at else None,
        "journal_id": payment.journal_id,
    }


@router.get("/reports/summary")
def education_finance_summary(membership=Depends(active_membership), user: User = Depends(current_user),
                              db: Session = Depends(get_db), programme_id: int | None = Query(default=None, gt=0),
                              academic_year_id: int | None = Query(default=None, gt=0)):
    _finance(membership, "read")
    q = db.query(AccountingInvoice).filter(
        AccountingInvoice.organization_id == membership.organization_id,
        AccountingInvoice.education_student_id.is_not(None),
        AccountingInvoice.status.in_(("posted", "partially_paid", "paid")),
    )
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        if not allowed:
            return {"currency": "KES", "billed": "0.00", "received": "0.00", "outstanding": "0.00", "overdue": "0.00", "pending_receipts": "0.00", "by_programme": []}
        q = q.filter(AccountingInvoice.branch_id.is_(None) | AccountingInvoice.branch_id.in_(allowed))
    invoices = q.all()
    by_programme: dict[int, dict[str, Any]] = {}
    billed = received = outstanding = overdue = Decimal("0.00")
    invoice_count = 0
    today = date.today()
    for invoice in invoices:
        student = db.query(EducationStudent).filter_by(
            id=invoice.education_student_id, organization_id=membership.organization_id
        ).first()
        if not student or (programme_id and student.programme_id != programme_id):
            continue
        structure = db.query(EducationFeeStructure).filter_by(
            id=invoice.education_fee_structure_id, organization_id=membership.organization_id
        ).first()
        if academic_year_id and (not structure or structure.academic_year_id != academic_year_id):
            continue
        invoice_count += 1
        total = Decimal(invoice.total)
        paid = Decimal(invoice.amount_paid)
        balance = total - paid
        billed += total
        received += paid
        outstanding += balance
        if invoice.due_date.date() < today and balance > 0 and invoice.status in {"posted", "partially_paid"}:
            overdue += balance
        entry = by_programme.setdefault(student.programme_id, {
            "programme_id": student.programme_id, "invoices": 0,
            "billed": Decimal("0.00"), "received": Decimal("0.00"), "outstanding": Decimal("0.00"),
        })
        entry["invoices"] += 1
        entry["billed"] += total
        entry["received"] += paid
        entry["outstanding"] += balance
    pending = db.query(EducationFeePayment).filter(
        EducationFeePayment.organization_id == membership.organization_id,
        EducationFeePayment.status.in_(("pending_provider", "pending_verification", "verified")),
    ).all()
    pending_total = sum((Decimal(x.amount) for x in pending if allowed is None or x.branch_id is None or x.branch_id in allowed), Decimal("0.00"))
    return {
        "currency": db.query(Organization.currency).filter_by(id=membership.organization_id).scalar() or "KES",
        "billed": str(billed), "received": str(received), "outstanding": str(outstanding),
        "overdue": str(overdue), "pending_receipts": str(pending_total),
        "invoice_count": invoice_count,
        "by_programme": [
            {**row, "billed": str(row["billed"]), "received": str(row["received"]), "outstanding": str(row["outstanding"])}
            for row in by_programme.values()
        ],
    }
