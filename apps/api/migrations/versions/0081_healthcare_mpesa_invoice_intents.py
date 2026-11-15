"""Link Daraja STK intents to hospital invoices and protect receipts."""
from alembic import op
import sqlalchemy as sa

revision = "0081_healthcare_mpesa_invoice_intents"
down_revision = "0080_mpesa_accounting_posting"
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column("mpesa_payment_intents", "payment_id",
                    existing_type=sa.Integer(), nullable=True)
    op.add_column(
        "mpesa_payment_intents",
        sa.Column("healthcare_invoice_id", sa.Integer(),
                  sa.ForeignKey("healthcare_resources.id", ondelete="RESTRICT"),
                  nullable=True),
    )
    op.add_column(
        "mpesa_payment_intents",
        sa.Column("requested_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
    )
    op.create_check_constraint(
        "ck_mpesa_payment_intent_one_source", "mpesa_payment_intents",
        "(payment_id IS NOT NULL) <> (healthcare_invoice_id IS NOT NULL)",
    )
    op.create_index(
        "ix_mpesa_payment_intents_healthcare_invoice_id",
        "mpesa_payment_intents", ["healthcare_invoice_id"],
    )
    op.create_index(
        "ix_mpesa_healthcare_invoice_status",
        "mpesa_payment_intents", ["healthcare_invoice_id", "status"],
    )
    op.create_index(
        "uq_mpesa_payment_receipt_nonempty",
        "mpesa_payment_intents", ["mpesa_receipt_number"], unique=True,
        postgresql_where=sa.text("mpesa_receipt_number <> ''"),
        sqlite_where=sa.text("mpesa_receipt_number <> ''"),
    )


def downgrade():
    op.drop_index("uq_mpesa_payment_receipt_nonempty", table_name="mpesa_payment_intents")
    op.drop_constraint("ck_mpesa_payment_intent_one_source", "mpesa_payment_intents", type_="check")
    op.drop_index("ix_mpesa_healthcare_invoice_status", table_name="mpesa_payment_intents")
    op.drop_index("ix_mpesa_payment_intents_healthcare_invoice_id", table_name="mpesa_payment_intents")
    op.drop_column("mpesa_payment_intents", "requested_by")
    op.drop_column("mpesa_payment_intents", "healthcare_invoice_id")
    op.alter_column("mpesa_payment_intents", "payment_id",
                    existing_type=sa.Integer(), nullable=False)
