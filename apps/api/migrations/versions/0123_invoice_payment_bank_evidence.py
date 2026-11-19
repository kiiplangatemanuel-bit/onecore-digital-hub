"""Require bank evidence linkage for supplier invoice settlement records.

Revision ID: 0123_invoice_payment_bank_evidence
Revises: 0122_support_worker_permissions
"""
import sqlalchemy as sa
from alembic import op

revision = "0123_invoice_payment_bank_evidence"
down_revision = "0122_support_worker_permissions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "accounting_invoice_payments",
        sa.Column("bank_statement_line_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_accounting_invoice_payment_bank_statement_line",
        "accounting_invoice_payments", "accounting_bank_statement_lines",
        ["bank_statement_line_id"], ["id"],
    )
    op.create_unique_constraint(
        "uq_accounting_invoice_payment_bank_line",
        "accounting_invoice_payments",
        ["organization_id", "bank_statement_line_id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_accounting_invoice_payment_bank_line",
        "accounting_invoice_payments",
        type_="unique",
    )
    op.drop_constraint(
        "fk_accounting_invoice_payment_bank_statement_line",
        "accounting_invoice_payments",
        type_="foreignkey",
    )
    op.drop_column("accounting_invoice_payments", "bank_statement_line_id")
