"""Link shared Daraja STK intents to SACCO loan applications."""
from alembic import op
import sqlalchemy as sa

revision = "0082_sacco_mpesa_loan_intents"
down_revision = "0081_healthcare_mpesa_invoice_intents"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("mpesa_payment_intents") as batch:
        batch.drop_constraint("ck_mpesa_payment_intent_one_source", type_="check")
        batch.add_column(
            sa.Column(
                "sacco_loan_application_id", sa.Integer(),
                sa.ForeignKey("sacco_loan_applications.id", ondelete="RESTRICT"),
                nullable=True,
            )
        )
        batch.create_check_constraint(
            "ck_mpesa_payment_intent_one_source",
            "((CASE WHEN payment_id IS NOT NULL THEN 1 ELSE 0 END) + "
            "(CASE WHEN healthcare_invoice_id IS NOT NULL THEN 1 ELSE 0 END) + "
            "(CASE WHEN sacco_loan_application_id IS NOT NULL THEN 1 ELSE 0 END)) = 1",
        )
    op.create_index(
        "ix_mpesa_payment_intents_sacco_loan_application_id",
        "mpesa_payment_intents", ["sacco_loan_application_id"],
    )
    op.create_index(
        "ix_mpesa_payment_intents_sacco_loan_application_id",
        "mpesa_payment_intents", ["sacco_loan_application_id"],
    )
    op.create_index(
        "uq_mpesa_sacco_active_intent",
        "mpesa_payment_intents", ["organization_id", "sacco_loan_application_id"],
        unique=True,
        postgresql_where=sa.text("sacco_loan_application_id IS NOT NULL AND status IN ('initiating', 'pending', 'unknown')"),
        sqlite_where=sa.text("sacco_loan_application_id IS NOT NULL AND status IN ('initiating', 'pending', 'unknown')"),
    )
    op.create_index(
        "ix_mpesa_sacco_application_status",
        "mpesa_payment_intents", ["sacco_loan_application_id", "status"],
    )
    op.create_index(
        "uq_mpesa_sacco_active_intent", "mpesa_payment_intents",
        ["organization_id", "sacco_loan_application_id"], unique=True,
        postgresql_where=sa.text("sacco_loan_application_id IS NOT NULL AND status IN ('initiating', 'pending', 'unknown')"),
        sqlite_where=sa.text("sacco_loan_application_id IS NOT NULL AND status IN ('initiating', 'pending', 'unknown')"),
    )


def downgrade():
    op.drop_index("uq_mpesa_sacco_active_intent", table_name="mpesa_payment_intents")
    op.drop_index("ix_mpesa_sacco_application_status", table_name="mpesa_payment_intents")
    op.drop_index("uq_mpesa_sacco_active_intent", table_name="mpesa_payment_intents")
    op.drop_index("ix_mpesa_payment_intents_sacco_loan_application_id", table_name="mpesa_payment_intents")
    op.drop_index("ix_mpesa_payment_intents_sacco_loan_application_id", table_name="mpesa_payment_intents")
    with op.batch_alter_table("mpesa_payment_intents") as batch:
        batch.drop_constraint("ck_mpesa_payment_intent_one_source", type_="check")
        batch.drop_column("sacco_loan_application_id")
        batch.create_check_constraint(
            "ck_mpesa_payment_intent_one_source",
            "(payment_id IS NOT NULL) <> (healthcare_invoice_id IS NOT NULL)",
        )
