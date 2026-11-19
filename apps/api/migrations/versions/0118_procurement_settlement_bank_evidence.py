"""Persist verified bank evidence for supplier settlement instructions.

Revision ID: 0118_procurement_settlement_bank_evidence
Revises: 0117_invoice_payment_bank_evidence
"""
import sqlalchemy as sa
from alembic import op

revision = "0118_procurement_settlement_bank_evidence"
down_revision = "0117_invoice_payment_bank_evidence"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "procurement_settlements",
        sa.Column("bank_statement_line_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_procurement_settlement_bank_statement_line",
        "procurement_settlements", "accounting_bank_statement_lines",
        ["bank_statement_line_id"], ["id"],
    )
    op.create_index(
        "uq_procurement_settlement_bank_line",
        "procurement_settlements",
        ["organization_id", "bank_statement_line_id"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("uq_procurement_settlement_bank_line", table_name="procurement_settlements")
    op.drop_constraint(
        "fk_procurement_settlement_bank_statement_line",
        "procurement_settlements",
        type_="foreignkey",
    )
    op.drop_column("procurement_settlements", "bank_statement_line_id")
