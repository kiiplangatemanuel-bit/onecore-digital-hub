"""Tenant-owned Kenya tax and eTIMS records. Provider secrets never live here."""
from datetime import datetime, timezone
from decimal import Decimal
from sqlalchemy import (
    Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, JSON,
    Numeric, String, Text, UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base


def now():
    return datetime.now(timezone.utc)


class TaxRegistration(Base):
    __tablename__ = "tax_registrations"
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), nullable=False, unique=True, index=True)
    kra_pin: Mapped[str] = mapped_column(String(16), nullable=False)
    legal_name: Mapped[str] = mapped_column(String(200), nullable=False)
    trade_name: Mapped[str] = mapped_column(String(20), nullable=False)
    vat_registered: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    integration_mode: Mapped[str] = mapped_column(String(8), nullable=False, default="oscu")
    vat_registration_number: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    updated_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=now, onupdate=now)
    __table_args__ = (
        CheckConstraint("status IN ('draft','pending_review','approved_internal','suspended')", name="ck_tax_registration_status"),
        CheckConstraint("integration_mode IN ('oscu','vscu')", name="ck_tax_registration_integration_mode"),
    )


class TaxBranchRegistration(Base):
    __tablename__ = "tax_branch_registrations"
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), nullable=False, index=True)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), nullable=False, index=True)
    kra_branch_code: Mapped[str] = mapped_column(String(40), nullable=False)
    device_serial: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    kra_device_id: Mapped[str] = mapped_column(String(20), nullable=False, default="")
    kra_scu_id: Mapped[str] = mapped_column(String(18), nullable=False, default="")
    kra_mrc_number: Mapped[str] = mapped_column(String(11), nullable=False, default="")
    cmc_key_ciphertext: Mapped[str] = mapped_column(Text, nullable=False, default="")
    device_initialized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    updated_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=now)
    __table_args__ = (
        UniqueConstraint("organization_id", "branch_id", name="uq_tax_branch_registration"),
        CheckConstraint("status IN ('draft','pending_review','approved_internal','suspended')", name="ck_tax_branch_registration_status"),
    )


class TaxCode(Base):
    __tablename__ = "tax_codes"
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    kra_tax_category: Mapped[str] = mapped_column(String(80), nullable=False)
    kra_tax_type: Mapped[str] = mapped_column(String(1), nullable=False)
    treatment: Mapped[str] = mapped_column(String(24), nullable=False)
    rate: Mapped[Decimal] = mapped_column(Numeric(7, 4), nullable=False)
    calculation_mode: Mapped[str] = mapped_column(String(16), nullable=False, default="exclusive")
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    effective_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    exemption_reason: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    output_tax_account_id: Mapped[int | None] = mapped_column(ForeignKey("accounting_accounts.id"), nullable=True)
    input_tax_account_id: Mapped[int | None] = mapped_column(ForeignKey("accounting_accounts.id"), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=now)
    __table_args__ = (
        UniqueConstraint("organization_id", "code", "effective_from", name="uq_tax_code_effective_version"),
        CheckConstraint("treatment IN ('standard_rated','zero_rated','exempt','out_of_scope')", name="ck_tax_code_treatment"),
        CheckConstraint("kra_tax_type IN ('A','B','C','D','E')", name="ck_tax_code_kra_tax_type"),
        CheckConstraint("calculation_mode IN ('exclusive','inclusive')", name="ck_tax_code_calculation_mode"),
        CheckConstraint("rate >= 0 AND rate <= 100", name="ck_tax_code_rate_range"),
        CheckConstraint("effective_to IS NULL OR effective_to > effective_from", name="ck_tax_code_effective_window"),
        CheckConstraint("(treatment='standard_rated' AND rate > 0) OR (treatment<>'standard_rated' AND rate=0)", name="ck_tax_code_treatment_rate"),
    )


class TaxInvoiceSnapshot(Base):
    """Immutable tax snapshot linked to an existing posted accounting invoice or POS sale."""
    __tablename__ = "tax_invoice_snapshots"
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), nullable=False, index=True)
    branch_id: Mapped[str | None] = mapped_column(ForeignKey("branches.id"), nullable=True, index=True)
    source_type: Mapped[str] = mapped_column(String(24), nullable=False)
    source_id: Mapped[int] = mapped_column(nullable=False)
    source_revision: Mapped[int] = mapped_column(nullable=False, default=1)
    tax_direction: Mapped[str] = mapped_column(String(8), nullable=False, default="output")
    invoice_reference: Mapped[str] = mapped_column(String(80), nullable=False)
    issue_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="KES")
    customer_pin: Mapped[str] = mapped_column(String(16), nullable=False, default="")
    customer_name: Mapped[str] = mapped_column(String(60), nullable=False, default="")
    payment_type_code: Mapped[str] = mapped_column(String(5), nullable=False, default="")
    lines: Mapped[list] = mapped_column(JSON, nullable=False)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    tax_total: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    total: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    snapshot_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    etims_status: Mapped[str] = mapped_column(String(24), nullable=False, default="not_submitted")
    kra_invoice_number: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    kra_receipt_number: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    kra_qr_payload: Mapped[str] = mapped_column(Text, nullable=False, default="")
    kra_current_receipt_number: Mapped[str] = mapped_column(String(20), nullable=False, default="")
    kra_total_receipt_number: Mapped[str] = mapped_column(String(20), nullable=False, default="")
    kra_internal_data: Mapped[str] = mapped_column(String(26), nullable=False, default="")
    kra_receipt_signature: Mapped[str] = mapped_column(String(16), nullable=False, default="")
    kra_sdc_datetime: Mapped[str] = mapped_column(String(14), nullable=False, default="")
    kra_scu_id: Mapped[str] = mapped_column(String(18), nullable=False, default="")
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=now)
    __table_args__ = (
        UniqueConstraint("organization_id", "source_type", "source_id", "source_revision", name="uq_tax_invoice_source_revision"),
        CheckConstraint("source_type IN ('accounting_invoice','pos_sale')", name="ck_tax_invoice_source_type"),
        CheckConstraint("tax_direction IN ('output','input')", name="ck_tax_invoice_direction"),
        CheckConstraint("etims_status IN ('not_submitted','pending_purchase_confirmation','purchase_confirmed','queued','unknown','accepted','rejected')", name="ck_tax_invoice_etims_status"),
        CheckConstraint("subtotal >= 0 AND tax_total >= 0 AND total >= 0 AND total = subtotal + tax_total", name="ck_tax_invoice_totals"),
    )


class TaxTransmission(Base):
    """Durable outbox. Unknown outcomes are never blindly retried."""
    __tablename__ = "tax_transmissions"
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), nullable=False, index=True)
    invoice_snapshot_id: Mapped[int] = mapped_column(ForeignKey("tax_invoice_snapshots.id"), nullable=False, index=True)
    idempotency_key: Mapped[str] = mapped_column(String(100), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="queued", index=True)
    attempts: Mapped[int] = mapped_column(nullable=False, default=0)
    provider_correlation_id: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=now)
    last_error: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=now, onupdate=now)
    __table_args__ = (
        UniqueConstraint("organization_id", "idempotency_key", name="uq_tax_transmission_idempotency"),
        UniqueConstraint("organization_id", "invoice_snapshot_id", name="uq_tax_transmission_invoice"),
        CheckConstraint("status IN ('queued','dispatching','unknown','accepted','rejected','blocked')", name="ck_tax_transmission_status"),
    )


class TaxTransmissionAttempt(Base):
    __tablename__ = "tax_transmission_attempts"
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), nullable=False, index=True)
    transmission_id: Mapped[int] = mapped_column(ForeignKey("tax_transmissions.id"), nullable=False, index=True)
    attempt_number: Mapped[int] = mapped_column(nullable=False)
    outcome: Mapped[str] = mapped_column(String(24), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    response_digest: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    provider_reference: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    detail: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=now)
    __table_args__ = (
        UniqueConstraint("transmission_id", "attempt_number", name="uq_tax_transmission_attempt_number"),
        CheckConstraint("outcome IN ('prepared','accepted','rejected','unknown','blocked')", name="ck_tax_transmission_attempt_outcome"),
    )


class TaxCreditDebitNote(Base):
    __tablename__ = "tax_credit_debit_notes"
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), nullable=False, index=True)
    branch_id: Mapped[str | None] = mapped_column(ForeignKey("branches.id"), nullable=True, index=True)
    invoice_snapshot_id: Mapped[int] = mapped_column(ForeignKey("tax_invoice_snapshots.id"), nullable=False, index=True)
    note_type: Mapped[str] = mapped_column(String(12), nullable=False)
    note_number: Mapped[str] = mapped_column(String(80), nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    lines: Mapped[list] = mapped_column(JSON, nullable=False)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    tax_total: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    total: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="draft")
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=now)
    __table_args__ = (
        UniqueConstraint("organization_id", "note_number", name="uq_tax_note_number"),
        UniqueConstraint("organization_id", "idempotency_key", name="uq_tax_note_idempotency"),
        CheckConstraint("note_type IN ('credit','debit')", name="ck_tax_note_type"),
        CheckConstraint("status IN ('draft','pending_review','approved','queued','unknown','accepted','rejected')", name="ck_tax_note_status"),
        CheckConstraint("subtotal >= 0 AND tax_total >= 0 AND total = subtotal + tax_total", name="ck_tax_note_totals"),
    )


class TaxPeriod(Base):
    __tablename__ = "tax_periods"
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), nullable=False, index=True)
    period_code: Mapped[str] = mapped_column(String(20), nullable=False)
    start_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open")
    output_tax: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0"))
    input_tax: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0"))
    net_tax: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0"))
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    locked_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=now)
    __table_args__ = (
        UniqueConstraint("organization_id", "period_code", name="uq_tax_period_code"),
        CheckConstraint("end_date >= start_date", name="ck_tax_period_dates"),
        CheckConstraint("status IN ('open','reviewed','locked')", name="ck_tax_period_status"),
    )


class TaxItemMapping(Base):
    """Approved link from OneCore POS/GL source items to KRA eTIMS item master codes."""
    __tablename__ = "tax_item_mappings"
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), nullable=False, index=True)
    source_type: Mapped[str] = mapped_column(String(24), nullable=False)
    source_id: Mapped[int] = mapped_column(nullable=False)
    tax_code_id: Mapped[int] = mapped_column(ForeignKey("tax_codes.id"), nullable=False)
    kra_item_code: Mapped[str] = mapped_column(String(20), nullable=False)
    item_classification_code: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    item_name: Mapped[str] = mapped_column(String(200), nullable=False)
    product_type: Mapped[str] = mapped_column(String(12), nullable=False)
    packaging_unit_code: Mapped[str] = mapped_column(String(5), nullable=False)
    package_quantity: Mapped[Decimal] = mapped_column(Numeric(13, 2), nullable=False, default=Decimal("1"))
    quantity_unit_code: Mapped[str] = mapped_column(String(5), nullable=False)
    country_code: Mapped[str] = mapped_column(String(5), nullable=False, default="KE")
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    effective_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=now)
    __table_args__ = (
        UniqueConstraint("organization_id", "source_type", "source_id", "effective_from", name="uq_tax_item_mapping_version"),
        CheckConstraint("source_type IN ('pos_product','accounting_account')", name="ck_tax_item_mapping_source_type"),
        CheckConstraint("product_type IN ('goods','service')", name="ck_tax_item_mapping_product_type"),
        CheckConstraint("package_quantity > 0", name="ck_tax_item_mapping_package_quantity"),
        CheckConstraint("effective_to IS NULL OR effective_to > effective_from", name="ck_tax_item_mapping_effective_window"),
    )
