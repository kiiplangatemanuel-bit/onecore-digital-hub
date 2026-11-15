"""Link Daraja STK intents to hospital invoices and protect receipts."""
from alembic import op
import sqlalchemy as sa

revision = "0081_healthcare_mpesa_invoice_intents"
down_revision = "0080_mpesa_accounting_posting"
branch_labels = None
depends_on = None


def upgrade():
    # Batch mode keeps the migration executable on SQLite development/test
    # databases while emitting ordinary ALTER statements on PostgreSQL.
    with op.batch_alter_table("mpesa_payment_intents") as batch:
        batch.alter_column("payment_id", existing_type=sa.Integer(), nullable=True)
        batch.add_column(
            sa.Column("healthcare_invoice_id", sa.Integer(),
                      sa.ForeignKey("healthcare_resources.id", ondelete="RESTRICT"),
                      nullable=True),
        )
        batch.add_column(
            sa.Column("requested_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        )
        batch.create_check_constraint(
            "ck_mpesa_payment_intent_one_source",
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
    op.drop_index("ix_mpesa_healthcare_invoice_status", table_name="mpesa_payment_intents")
    op.drop_index("ix_mpesa_payment_intents_healthcare_invoice_id", table_name="mpesa_payment_intents")
    with op.batch_alter_table("mpesa_payment_intents") as batch:
        batch.drop_constraint("ck_mpesa_payment_intent_one_source", type_="check")
        batch.drop_column("requested_by")
        batch.drop_column("healthcare_invoice_id")
        batch.alter_column("payment_id", existing_type=sa.Integer(), nullable=False)
