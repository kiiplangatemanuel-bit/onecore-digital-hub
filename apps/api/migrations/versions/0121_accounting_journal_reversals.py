"""Add immutable journal reversal linkage.

Revision ID: 0121_accounting_journal_reversals
Revises: 0120_bank_statement_reference_integrity
"""
import sqlalchemy as sa
from alembic import op

revision = "0121_accounting_journal_reversals"
down_revision = "0120_bank_statement_reference_integrity"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "accounting_journals",
        sa.Column("reversal_of_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_accounting_journal_reversal_of",
        "accounting_journals", "accounting_journals",
        ["reversal_of_id"], ["id"],
    )
    op.create_index(
        "ix_accounting_journals_reversal_of_id",
        "accounting_journals", ["reversal_of_id"],
    )
    op.create_unique_constraint(
        "uq_accounting_journal_reversal_per_original",
        "accounting_journals", ["organization_id", "reversal_of_id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_accounting_journal_reversal_per_original",
        "accounting_journals",
        type_="unique",
    )
    op.drop_index("ix_accounting_journals_reversal_of_id", table_name="accounting_journals")
    op.drop_constraint(
        "fk_accounting_journal_reversal_of",
        "accounting_journals",
        type_="foreignkey",
    )
    op.drop_column("accounting_journals", "reversal_of_id")
