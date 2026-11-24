"""Link provider-confirmed M-Pesa collections to SACCO savings transactions.

Revision ID: 0151_sacco_mpesa_savings
Revises: 0150_bos_commercial_catalogue
"""
from alembic import op
import sqlalchemy as sa

revision = "0151_sacco_mpesa_savings"
down_revision = "0150_bos_commercial_catalogue"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "mpesa_payment_intents",
        sa.Column("sacco_financial_transaction_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_mpesa_intent_sacco_financial_transaction",
        "mpesa_payment_intents", "sacco_financial_transactions",
        ["sacco_financial_transaction_id"], ["id"], ondelete="RESTRICT",
    )
    op.drop_constraint(
        "ck_mpesa_payment_intent_one_source", "mpesa_payment_intents",
        type_="check",
    )
    op.create_check_constraint(
        "ck_mpesa_payment_intent_one_source", "mpesa_payment_intents",
        "((CASE WHEN payment_id IS NOT NULL THEN 1 ELSE 0 END) + "
        "(CASE WHEN healthcare_invoice_id IS NOT NULL THEN 1 ELSE 0 END) + "
        "(CASE WHEN sacco_loan_application_id IS NOT NULL THEN 1 ELSE 0 END) + "
        "(CASE WHEN sacco_financial_transaction_id IS NOT NULL THEN 1 ELSE 0 END)) = 1",
    )
    op.create_index(
        "ix_mpesa_payment_intents_sacco_financial_transaction_id",
        "mpesa_payment_intents", ["sacco_financial_transaction_id"],
    )
    op.create_index(
        "uq_mpesa_sacco_financial_active_intent",
        "mpesa_payment_intents",
        ["organization_id", "sacco_financial_transaction_id"],
        unique=True,
        postgresql_where=sa.text(
            "sacco_financial_transaction_id IS NOT NULL "
            "AND status IN ('initiating', 'pending', 'unknown')"
        ),
        sqlite_where=sa.text(
            "sacco_financial_transaction_id IS NOT NULL "
            "AND status IN ('initiating', 'pending', 'unknown')"
        ),
    )


def downgrade():
    op.drop_index("uq_mpesa_sacco_financial_active_intent", table_name="mpesa_payment_intents")
    op.drop_index(
        "ix_mpesa_payment_intents_sacco_financial_transaction_id",
        table_name="mpesa_payment_intents",
    )
    op.drop_constraint("ck_mpesa_payment_intent_one_source", "mpesa_payment_intents", type_="check")
    op.create_check_constraint(
        "ck_mpesa_payment_intent_one_source", "mpesa_payment_intents",
        "((CASE WHEN payment_id IS NOT NULL THEN 1 ELSE 0 END) + "
        "(CASE WHEN healthcare_invoice_id IS NOT NULL THEN 1 ELSE 0 END) + "
        "(CASE WHEN sacco_loan_application_id IS NOT NULL THEN 1 ELSE 0 END)) = 1",
    )
    op.drop_constraint(
        "fk_mpesa_intent_sacco_financial_transaction",
        "mpesa_payment_intents", type_="foreignkey",
    )
    op.drop_column("mpesa_payment_intents", "sacco_financial_transaction_id")
