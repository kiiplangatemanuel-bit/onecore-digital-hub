"""Persist bank account identity on statement lines for cross-import deduplication.

Revision ID: 0114_bank_statement_reference_integrity
Revises: 0113_accounting_chart_of_accounts
"""
import sqlalchemy as sa
from alembic import op

revision = "0114_bank_statement_reference_integrity"
down_revision = "0113_accounting_chart_of_accounts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "accounting_bank_statement_lines",
        sa.Column("bank_account_id", sa.Integer(), nullable=True),
    )
    op.execute("""
        UPDATE accounting_bank_statement_lines
        SET bank_account_id = (
            SELECT accounting_bank_statements.bank_account_id
            FROM accounting_bank_statements
            WHERE accounting_bank_statements.id = accounting_bank_statement_lines.statement_id
        )
    """)
    op.alter_column("accounting_bank_statement_lines", "bank_account_id", nullable=False)
    op.create_foreign_key(
        "fk_accounting_bank_statement_line_bank_account",
        "accounting_bank_statement_lines", "accounting_accounts",
        ["bank_account_id"], ["id"],
    )
    op.create_index(
        "ix_accounting_bank_statement_lines_bank_account_id",
        "accounting_bank_statement_lines", ["bank_account_id"],
    )
    op.create_index(
        "uq_accounting_bank_reference_day",
        "accounting_bank_statement_lines",
        ["organization_id", "bank_account_id", "transaction_date", "reference"],
        unique=True,
        postgresql_where=sa.text("reference <> ''"),
        sqlite_where=sa.text("reference <> ''"),
    )


def downgrade() -> None:
    op.drop_index("uq_accounting_bank_reference_day", table_name="accounting_bank_statement_lines")
    op.drop_index(
        "ix_accounting_bank_statement_lines_bank_account_id",
        table_name="accounting_bank_statement_lines",
    )
    op.drop_constraint(
        "fk_accounting_bank_statement_line_bank_account",
        "accounting_bank_statement_lines",
        type_="foreignkey",
    )
    op.drop_column("accounting_bank_statement_lines", "bank_account_id")
