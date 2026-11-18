"""Tenant-scoped M-Pesa settlement to general-ledger controls."""
from datetime import datetime, timezone
from sqlalchemy import DateTime, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base


def now():
    return datetime.now(timezone.utc)


class MpesaAccountingMapping(Base):
    __tablename__ = "mpesa_accounting_mappings"
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), unique=True, index=True)
    collection_clearing_account_id: Mapped[int] = mapped_column(ForeignKey("accounting_accounts.id", ondelete="RESTRICT"))
    collection_counter_account_id: Mapped[int] = mapped_column(ForeignKey("accounting_accounts.id", ondelete="RESTRICT"))
    payout_clearing_account_id: Mapped[int] = mapped_column(ForeignKey("accounting_accounts.id", ondelete="RESTRICT"))
    payout_counter_account_id: Mapped[int] = mapped_column(ForeignKey("accounting_accounts.id", ondelete="RESTRICT"))
    refund_clearing_account_id: Mapped[int] = mapped_column(ForeignKey("accounting_accounts.id", ondelete="RESTRICT"))
    refund_debit_account_id: Mapped[int] = mapped_column(ForeignKey("accounting_accounts.id", ondelete="RESTRICT"))
    updated_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class MpesaAccountingPosting(Base):
    __tablename__ = "mpesa_accounting_postings"
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("mpesa_settlement_batches.id", ondelete="RESTRICT"))
    journal_id: Mapped[int | None] = mapped_column(ForeignKey("accounting_journals.id", ondelete="RESTRICT"), nullable=True)
    reversal_journal_id: Mapped[int | None] = mapped_column(ForeignKey("accounting_journals.id", ondelete="RESTRICT"), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="pending")
    submitted_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    reversed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    reversal_reason: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reversed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (
        UniqueConstraint("organization_id", "batch_id", name="uq_mpesa_accounting_posting_batch"),
        Index("uq_mpesa_accounting_posting_journal", "journal_id", unique=True),
        Index("uq_mpesa_accounting_reversal_journal", "reversal_journal_id", unique=True),
    )
