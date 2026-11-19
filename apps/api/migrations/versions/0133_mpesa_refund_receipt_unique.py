"""Enforce unique non-empty M-Pesa B2C refund receipts.

Revision ID: 0133_mpesa_refund_receipt_unique
Revises: 0132_organization_mfa_policy
"""
from alembic import op
import sqlalchemy as sa

revision = "0133_mpesa_refund_receipt_unique"
down_revision = "0132_organization_mfa_policy"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    duplicate = bind.execute(sa.text(
        """
        SELECT mpesa_receipt_number, COUNT(*)
        FROM mpesa_refund_intents
        WHERE mpesa_receipt_number <> ''
        GROUP BY mpesa_receipt_number
        HAVING COUNT(*) > 1
        LIMIT 1
        """
    )).first()
    if duplicate:
        raise RuntimeError(
            "Cannot enforce unique M-Pesa refund receipts: duplicate receipt "
            f"{duplicate[0]!r} exists; reconcile the duplicate payout records first"
        )
    op.create_index(
        "uq_mpesa_refund_receipt_nonempty",
        "mpesa_refund_intents",
        ["mpesa_receipt_number"],
        unique=True,
        postgresql_where=sa.text("mpesa_receipt_number <> ''"),
        sqlite_where=sa.text("mpesa_receipt_number <> ''"),
    )


def downgrade() -> None:
    op.drop_index("uq_mpesa_refund_receipt_nonempty", table_name="mpesa_refund_intents")
