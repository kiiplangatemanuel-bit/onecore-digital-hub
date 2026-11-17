"""Enforce unique external refund settlement references per organization.

Revision ID: 0096_pos_refund_provider_reference_unique
Revises: 0095_organization_registration_orders
Create Date: 2026-11-17
"""
from alembic import op

revision = "0096_pos_refund_provider_reference_unique"
down_revision = "0095_organization_registration_orders"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_pos_refund_org_provider_reference
        ON pos_refunds (organization_id, provider_reference)
        WHERE provider_reference IS NOT NULL AND btrim(provider_reference) <> ''
    """)


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_pos_refund_org_provider_reference")
