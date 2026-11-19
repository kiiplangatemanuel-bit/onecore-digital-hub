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
    duplicates = op.get_bind().execute(sa.text("""
        SELECT organization_id, bank_account_id, transaction_date, lower(trim(reference)), COUNT(*)
        FROM accounting_bank_statement_lines
        WHERE reference IS NOT NULL AND trim(reference) <> ''
        GROUP BY organization_id, bank_account_id, transaction_date, lower(trim(reference))
        HAVING COUNT(*) > 1
        LIMIT 1
    """)).first()
    if duplicates:
        raise RuntimeError(
            "Cannot add bank reference uniqueness: existing duplicate reference/date rows "
            "must be reviewed and reconciled before migration."
        )
    op.create_index(
        "uq_accounting_bank_reference_day",
        "accounting_bank_statement_lines",
        ["organization_id", "bank_account_id", "transaction_date", "reference"],
        unique=True,
        postgresql_where=sa.text("trim(reference) <> ''"),
        sqlite_where=sa.text("trim(reference) <> ''"),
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
