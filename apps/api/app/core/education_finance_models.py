"""Higher-education fee structures and receipt workflow linked to OneCore accounting."""
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint, DateTime, ForeignKey, Index, Numeric, String,
    Text, UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def now():
    return datetime.now(timezone.utc)


class EducationFeeStructure(Base):
    __tablename__ = "education_fee_structures"
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    branch_id: Mapped[str | None] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=True, index=True)
    programme_id: Mapped[int] = mapped_column(ForeignKey("education_programmes.id", ondelete="RESTRICT"), index=True)
    academic_year_id: Mapped[int] = mapped_column(ForeignKey("education_academic_years.id", ondelete="RESTRICT"), index=True)
    semester_id: Mapped[int | None] = mapped_column(ForeignKey("education_semesters.id", ondelete="RESTRICT"), nullable=True, index=True)
    code: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(180))
    currency: Mapped[str] = mapped_column(String(3), default="KES")
    status: Mapped[str] = mapped_column(String(24), default="draft")
    submitted_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decision_note: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_education_fee_structure_org_code"),
        CheckConstraint("status IN ('draft','pending_approval','active','rejected','archived')", name="ck_education_fee_structure_status"),
    )


class EducationFeeStructureLine(Base):
    __tablename__ = "education_fee_structure_lines"
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    branch_id: Mapped[str | None] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=True, index=True)
    fee_structure_id: Mapped[int] = mapped_column(ForeignKey("education_fee_structures.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(40))
    description: Mapped[str] = mapped_column(String(180))
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    revenue_account_id: Mapped[int] = mapped_column(ForeignKey("accounting_accounts.id", ondelete="RESTRICT"))
    sort_order: Mapped[int] = mapped_column(default=100)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        UniqueConstraint("organization_id", "fee_structure_id", "code", name="uq_education_fee_structure_line_code"),
        CheckConstraint("amount > 0", name="ck_education_fee_structure_line_amount"),
        Index("ix_education_fee_structure_line_order", "organization_id", "fee_structure_id", "sort_order"),
    )


class EducationFeePayment(Base):
    __tablename__ = "education_fee_payments"
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    branch_id: Mapped[str | None] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=True, index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("education_students.id", ondelete="RESTRICT"), index=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("accounting_invoices.id", ondelete="RESTRICT"), index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    payment_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    method: Mapped[str] = mapped_column(String(16))
    reference: Mapped[str] = mapped_column(String(120))
    idempotency_key: Mapped[str] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(24), default="pending_verification")
    payment_account_id: Mapped[int] = mapped_column(ForeignKey("accounting_accounts.id", ondelete="RESTRICT"))
    bank_statement_line_id: Mapped[int | None] = mapped_column(ForeignKey("accounting_bank_statement_lines.id", ondelete="RESTRICT"), nullable=True)
    mpesa_intent_id: Mapped[int | None] = mapped_column(ForeignKey("mpesa_payment_intents.id", ondelete="RESTRICT"), nullable=True)
    mpesa_settlement_line_id: Mapped[int | None] = mapped_column(ForeignKey("mpesa_settlement_lines.id", ondelete="RESTRICT"), nullable=True, index=True)
    provider_receipt: Mapped[str] = mapped_column(String(40), default="")
    verification_reference: Mapped[str] = mapped_column(String(180), default="")
    verification_note: Mapped[str] = mapped_column(Text, default="")
    verified_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    accounting_invoice_payment_id: Mapped[int | None] = mapped_column(ForeignKey("accounting_invoice_payments.id", ondelete="RESTRICT"), nullable=True)
    journal_id: Mapped[int | None] = mapped_column(ForeignKey("accounting_journals.id", ondelete="RESTRICT"), nullable=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (
        UniqueConstraint("organization_id", "idempotency_key", name="uq_education_fee_payment_org_idempotency"),
        UniqueConstraint("organization_id", "reference", name="uq_education_fee_payment_org_reference"),
        UniqueConstraint("organization_id", "bank_statement_line_id", name="uq_education_fee_payment_bank_line"),
        UniqueConstraint("organization_id", "mpesa_intent_id", name="uq_education_fee_payment_mpesa_intent"),
        UniqueConstraint("organization_id", "mpesa_settlement_line_id", name="uq_education_fee_payment_mpesa_settlement_line"),
        UniqueConstraint("accounting_invoice_payment_id", name="uq_education_fee_payment_accounting_payment"),
        CheckConstraint("amount > 0", name="ck_education_fee_payment_amount"),
        CheckConstraint("method IN ('mpesa','bank','cash','card','other')", name="ck_education_fee_payment_method"),
        CheckConstraint("status IN ('pending_provider','pending_verification','verified','posted','failed','reversed')", name="ck_education_fee_payment_status"),
        Index("ix_education_fee_payment_org_status", "organization_id", "status"),
    )
