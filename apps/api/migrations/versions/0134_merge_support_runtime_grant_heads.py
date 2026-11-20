"""Merge the parallel support runtime-grant migration branches.

Revision ID: 0134_merge_support_runtime_grant_heads
Revises: 0133_mpesa_refund_receipt_unique, 0131_support_verification_runtime_grants

This is an Alembic merge revision only. Both parent migrations have already
applied their narrowly scoped grants; no schema or data operation is needed.
"""
revision = "0134_merge_support_runtime_grant_heads"
down_revision = (
    "0133_mpesa_refund_receipt_unique",
    "0131_support_verification_runtime_grants",
)
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
