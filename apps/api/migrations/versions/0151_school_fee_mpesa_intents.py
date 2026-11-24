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
    # Batch operations keep the migration portable to the SQLite test database
    # while preserving PostgreSQL foreign keys and check constraints.
    with op.batch_alter_table("mpesa_payment_intents") as batch:
        batch.drop_constraint("ck_mpesa_payment_intent_one_source", type_="check")
        batch.add_column(sa.Column(
            "school_fee_payment_id", sa.Integer(),
            sa.ForeignKey("records.id", ondelete="RESTRICT"), nullable=True,
        ))
        batch.create_check_constraint("ck_mpesa_payment_intent_one_source",
            "((CASE WHEN payment_id IS NOT NULL THEN 1 ELSE 0 END) + "
            "(CASE WHEN healthcare_invoice_id IS NOT NULL THEN 1 ELSE 0 END) + "
            "(CASE WHEN sacco_loan_application_id IS NOT NULL THEN 1 ELSE 0 END) + "
            "(CASE WHEN school_fee_payment_id IS NOT NULL THEN 1 ELSE 0 END)) = 1")
    op.create_index("ix_mpesa_payment_intents_school_fee_payment_id",
        "mpesa_payment_intents", ["school_fee_payment_id"])
    op.create_index("uq_mpesa_school_fee_active_intent",
        "mpesa_payment_intents", ["organization_id", "school_fee_payment_id"],
        unique=True,
        postgresql_where=sa.text("school_fee_payment_id IS NOT NULL AND status IN ('initiating', 'pending', 'unknown')"),
        sqlite_where=sa.text("school_fee_payment_id IS NOT NULL AND status IN ('initiating', 'pending', 'unknown')"))

    with op.batch_alter_table("mpesa_refund_intents") as batch:
        batch.alter_column("refund_id", existing_type=sa.Integer(), nullable=True)
        batch.add_column(sa.Column(
            "school_fee_refund_id", sa.Integer(),
            sa.ForeignKey("records.id", ondelete="RESTRICT"), nullable=True,
        ))
        batch.create_check_constraint("ck_mpesa_refund_intent_one_source",
            "((CASE WHEN refund_id IS NOT NULL THEN 1 ELSE 0 END) + "
            "(CASE WHEN school_fee_refund_id IS NOT NULL THEN 1 ELSE 0 END)) = 1")
    op.create_index("ix_mpesa_refund_intents_school_fee_refund_id",
        "mpesa_refund_intents", ["school_fee_refund_id"], unique=True)


def downgrade():
    op.drop_index("ix_mpesa_refund_intents_school_fee_refund_id", table_name="mpesa_refund_intents")
    with op.batch_alter_table("mpesa_refund_intents") as batch:
        batch.drop_constraint("ck_mpesa_refund_intent_one_source", type_="check")
        batch.drop_column("school_fee_refund_id")
        batch.alter_column("refund_id", existing_type=sa.Integer(), nullable=False)

    op.drop_index("uq_mpesa_school_fee_active_intent", table_name="mpesa_payment_intents")
    op.drop_index("ix_mpesa_payment_intents_school_fee_payment_id", table_name="mpesa_payment_intents")
    with op.batch_alter_table("mpesa_payment_intents") as batch:
        batch.drop_constraint("ck_mpesa_payment_intent_one_source", type_="check")
        batch.drop_column("school_fee_payment_id")
        batch.create_check_constraint("ck_mpesa_payment_intent_one_source",
            "((CASE WHEN payment_id IS NOT NULL THEN 1 ELSE 0 END) + "
            "(CASE WHEN healthcare_invoice_id IS NOT NULL THEN 1 ELSE 0 END) + "
            "(CASE WHEN sacco_loan_application_id IS NOT NULL THEN 1 ELSE 0 END)) = 1")
