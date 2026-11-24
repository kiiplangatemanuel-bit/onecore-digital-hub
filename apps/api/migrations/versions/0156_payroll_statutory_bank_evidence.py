"""Persist imported bank statement evidence for statutory remittances.

Revision ID: 0156_payroll_statutory_bank_evidence
Revises: 0155_identity_email_provider_receipts
"""
from alembic import op
import sqlalchemy as sa

revision = "0156_payroll_statutory_bank_evidence"
down_revision = "0155_identity_email_provider_receipts"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "payroll_statutory_batches",
        sa.Column("bank_statement_line_id", sa.Integer(),
                  sa.ForeignKey("accounting_bank_statement_lines.id"), nullable=True),
    )
    op.create_index(
        "uq_payroll_statutory_bank_statement_line",
        "payroll_statutory_batches", ["bank_statement_line_id"], unique=True,
        postgresql_where=sa.text("bank_statement_line_id IS NOT NULL"),
        sqlite_where=sa.text("bank_statement_line_id IS NOT NULL"),
    )


def downgrade():
    op.drop_index("uq_payroll_statutory_bank_statement_line", table_name="payroll_statutory_batches")
    op.drop_column("payroll_statutory_batches", "bank_statement_line_id")
