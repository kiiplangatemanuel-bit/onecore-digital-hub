"""Add school fee source links to provider-bound M-Pesa intents.

Revision ID: 0151_school_fee_mpesa_intents
Revises: 0150_bos_commercial_catalogue
"""
from alembic import op
import sqlalchemy as sa

revision = "0151_school_fee_mpesa_intents"
down_revision = "0150_bos_commercial_catalogue"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint("ck_mpesa_payment_intent_one_source", "mpesa_payment_intents", type_="check")
    op.add_column("mpesa_payment_intents", sa.Column(
        "school_fee_payment_id", sa.Integer(),
        sa.ForeignKey("records.id", ondelete="RESTRICT"), nullable=True,
    ))
    op.create_index("ix_mpesa_payment_intents_school_fee_payment_id",
        "mpesa_payment_intents", ["school_fee_payment_id"])
    op.create_index("uq_mpesa_school_fee_active_intent",
        "mpesa_payment_intents", ["organization_id", "school_fee_payment_id"],
        unique=True,
        postgresql_where=sa.text("school_fee_payment_id IS NOT NULL AND status IN ('initiating', 'pending', 'unknown')"),
        sqlite_where=sa.text("school_fee_payment_id IS NOT NULL AND status IN ('initiating', 'pending', 'unknown')"))
    op.create_check_constraint("ck_mpesa_payment_intent_one_source", "mpesa_payment_intents",
        "((CASE WHEN payment_id IS NOT NULL THEN 1 ELSE 0 END) + "
        "(CASE WHEN healthcare_invoice_id IS NOT NULL THEN 1 ELSE 0 END) + "
        "(CASE WHEN sacco_loan_application_id IS NOT NULL THEN 1 ELSE 0 END) + "
        "(CASE WHEN school_fee_payment_id IS NOT NULL THEN 1 ELSE 0 END)) = 1")

    op.alter_column("mpesa_refund_intents", "refund_id", existing_type=sa.Integer(), nullable=True)
    op.add_column("mpesa_refund_intents", sa.Column(
        "school_fee_refund_id", sa.Integer(),
        sa.ForeignKey("records.id", ondelete="RESTRICT"), nullable=True,
    ))
    op.create_index("ix_mpesa_refund_intents_school_fee_refund_id",
        "mpesa_refund_intents", ["school_fee_refund_id"], unique=True)
    op.create_check_constraint("ck_mpesa_refund_intent_one_source", "mpesa_refund_intents",
        "((CASE WHEN refund_id IS NOT NULL THEN 1 ELSE 0 END) + "
        "(CASE WHEN school_fee_refund_id IS NOT NULL THEN 1 ELSE 0 END)) = 1")


def downgrade():
    op.drop_constraint("ck_mpesa_refund_intent_one_source", "mpesa_refund_intents", type_="check")
    op.drop_index("ix_mpesa_refund_intents_school_fee_refund_id", table_name="mpesa_refund_intents")
    op.drop_column("mpesa_refund_intents", "school_fee_refund_id")
    op.alter_column("mpesa_refund_intents", "refund_id", existing_type=sa.Integer(), nullable=False)

    op.drop_constraint("ck_mpesa_payment_intent_one_source", "mpesa_payment_intents", type_="check")
    op.drop_index("uq_mpesa_school_fee_active_intent", table_name="mpesa_payment_intents")
    op.drop_index("ix_mpesa_payment_intents_school_fee_payment_id", table_name="mpesa_payment_intents")
    op.drop_column("mpesa_payment_intents", "school_fee_payment_id")
    op.create_check_constraint("ck_mpesa_payment_intent_one_source", "mpesa_payment_intents",
        "((CASE WHEN payment_id IS NOT NULL THEN 1 ELSE 0 END) + "
        "(CASE WHEN healthcare_invoice_id IS NOT NULL THEN 1 ELSE 0 END) + "
        "(CASE WHEN sacco_loan_application_id IS NOT NULL THEN 1 ELSE 0 END)) = 1")
