"""Track Resend provider acceptance and delivery outcomes for encrypted email outbox.

Revision ID: 0155_identity_email_provider_receipts
Revises: 0153_hr_leave_entitlement_ledger
"""
from alembic import op
import sqlalchemy as sa

revision = "0155_identity_email_provider_receipts"
down_revision = "0153_hr_leave_entitlement_ledger"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("identity_email_deliveries", sa.Column("provider_message_id", sa.String(120), nullable=True))
    op.add_column("identity_email_deliveries", sa.Column(
        "provider_delivery_status", sa.String(24), nullable=False, server_default="pending"
    ))
    op.create_index(
        "uq_identity_email_provider_message_id",
        "identity_email_deliveries", ["provider_message_id"], unique=True,
        postgresql_where=sa.text("provider_message_id IS NOT NULL"),
        sqlite_where=sa.text("provider_message_id IS NOT NULL"),
    )
    with op.batch_alter_table("identity_email_deliveries") as batch:
        batch.create_check_constraint(
            "ck_identity_email_provider_delivery_status",
            "provider_delivery_status IN ('pending','accepted','delivered','bounced','complained','delayed','failed')",
        )


def downgrade():
    with op.batch_alter_table("identity_email_deliveries") as batch:
        batch.drop_constraint("ck_identity_email_provider_delivery_status", type_="check")
    op.drop_index("uq_identity_email_provider_message_id", table_name="identity_email_deliveries")
    op.drop_column("identity_email_deliveries", "provider_delivery_status")
    op.drop_column("identity_email_deliveries", "provider_message_id")
