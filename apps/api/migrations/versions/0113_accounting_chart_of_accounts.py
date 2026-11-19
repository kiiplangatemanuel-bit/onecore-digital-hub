"""Add chart-of-accounts hierarchy and posting metadata.

Revision ID: 0113_accounting_chart_of_accounts
Revises: 0112_support_email_outbox
"""
import sqlalchemy as sa
from alembic import op

revision = "0113_accounting_chart_of_accounts"
down_revision = "0112_support_email_outbox"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("accounting_accounts", sa.Column("category", sa.String(length=60), nullable=False, server_default="other"))
    op.add_column("accounting_accounts", sa.Column("description", sa.Text(), nullable=False, server_default=""))
    op.add_column("accounting_accounts", sa.Column("parent_account_id", sa.Integer(), nullable=True))
    op.add_column("accounting_accounts", sa.Column("normal_balance", sa.String(length=6), nullable=False, server_default="debit"))
    op.add_column("accounting_accounts", sa.Column("allow_posting", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column("accounting_accounts", sa.Column("is_control_account", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_foreign_key(
        "fk_accounting_accounts_parent_account_id",
        "accounting_accounts", "accounting_accounts",
        ["parent_account_id"], ["id"],
    )
    op.create_index("ix_accounting_accounts_parent_account_id", "accounting_accounts", ["parent_account_id"])
    op.create_check_constraint(
        "ck_accounting_account_normal_balance",
        "accounting_accounts",
        "normal_balance IN ('debit', 'credit')",
    )
    op.execute("""
        UPDATE accounting_accounts
        SET normal_balance = CASE
            WHEN account_type IN ('liability', 'equity', 'revenue') THEN 'credit'
            ELSE 'debit'
        END
    """)


def downgrade() -> None:
    op.drop_constraint("ck_accounting_account_normal_balance", "accounting_accounts", type_="check")
    op.drop_index("ix_accounting_accounts_parent_account_id", table_name="accounting_accounts")
    op.drop_constraint("fk_accounting_accounts_parent_account_id", "accounting_accounts", type_="foreignkey")
    op.drop_column("accounting_accounts", "is_control_account")
    op.drop_column("accounting_accounts", "allow_posting")
    op.drop_column("accounting_accounts", "normal_balance")
    op.drop_column("accounting_accounts", "parent_account_id")
    op.drop_column("accounting_accounts", "description")
    op.drop_column("accounting_accounts", "category")
