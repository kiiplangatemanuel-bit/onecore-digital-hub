"""Link provider-confirmed M-Pesa collections to SACCO savings transactions.

Revision ID: 0152_sacco_mpesa_savings
Revises: 0151_school_fee_mpesa_intents
"""
from alembic import op
import sqlalchemy as sa

revision = "0152_sacco_mpesa_savings"
down_revision = "0151_school_fee_mpesa_intents"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("mpesa_payment_intents") as batch:
        batch.add_column(sa.Column("sacco_financial_transaction_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_mpesa_intent_sacco_financial_transaction",
            "sacco_financial_transactions",
            ["sacco_financial_transaction_id"], ["id"], ondelete="RESTRICT",
        )
        batch.drop_constraint("ck_mpesa_payment_intent_one_source", type_="check")
        batch.create_check_constraint(
            "ck_mpesa_payment_intent_one_source",
            "((CASE WHEN payment_id IS NOT NULL THEN 1 ELSE 0 END) + "
            "(CASE WHEN healthcare_invoice_id IS NOT NULL THEN 1 ELSE 0 END) + "
            "(CASE WHEN sacco_loan_application_id IS NOT NULL THEN 1 ELSE 0 END) + "
            "(CASE WHEN sacco_financial_transaction_id IS NOT NULL THEN 1 ELSE 0 END) + (CASE WHEN school_fee_payment_id IS NOT NULL THEN 1 ELSE 0 END)) = 1",
        )
    op.create_index(
        "ix_mpesa_payment_intents_sacco_financial_transaction_id",
        "mpesa_payment_intents", ["sacco_financial_transaction_id"],
    )
    op.create_index(
        "ix_mpesa_sacco_financial_transaction_status",
        "mpesa_payment_intents",
        ["sacco_financial_transaction_id", "status"],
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
        "ix_mpesa_sacco_financial_transaction_status",
        table_name="mpesa_payment_intents",
    )
    op.drop_index(
        "ix_mpesa_payment_intents_sacco_financial_transaction_id",
        table_name="mpesa_payment_intents",
    )
    with op.batch_alter_table("mpesa_payment_intents") as batch:
        batch.drop_constraint("ck_mpesa_payment_intent_one_source", type_="check")
        batch.create_check_constraint(
            "ck_mpesa_payment_intent_one_source",
            "((CASE WHEN payment_id IS NOT NULL THEN 1 ELSE 0 END) + "
            "(CASE WHEN healthcare_invoice_id IS NOT NULL THEN 1 ELSE 0 END) + "
            "(CASE WHEN sacco_loan_application_id IS NOT NULL THEN 1 ELSE 0 END) + (CASE WHEN school_fee_payment_id IS NOT NULL THEN 1 ELSE 0 END)) = 1",
        )
        batch.drop_constraint(
            "fk_mpesa_intent_sacco_financial_transaction", type_="foreignkey",
        )
        batch.drop_column("sacco_financial_transaction_id")
