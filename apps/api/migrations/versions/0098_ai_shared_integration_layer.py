"""Retire standalone OneCore AI product/module in favour of shared integration.

Revision ID: 0098_ai_shared_integration_layer
Revises: 0097_pos_refund_branch_scope
"""
from alembic import op
import sqlalchemy as sa

revision = "0098_ai_shared_integration_layer"
down_revision = "0097_pos_refund_branch_scope"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    # Preserve AI sessions, knowledge, usage, agent jobs and audit history.
    # Only remove the commercial catalogue representation of AI as a product.
    bind.execute(sa.text(
        "DELETE FROM platform_modules WHERE module_key = 'ai' "
        "OR module_key IN ('ai_assistant','ai_business_intelligence','ai_agents',"
        "'ai_customer_support','ai_document_intelligence','ai_superadmin','ai_api_integrations')"
    ))
    bind.execute(sa.text(
        "DELETE FROM platform_products WHERE product_key = 'onecore-ai'"
    ))
    # These legacy keys no longer grant or deny AI access. Existing business
    # module subscriptions and Superadmin controls remain authoritative.
    bind.execute(sa.text(
        "DELETE FROM tenant_entitlements WHERE entitlement_key IN ('ai','onecore-ai')"
    ))


def downgrade():
    # Intentionally do not recreate a separately billable AI product/module.
    # Reintroducing the old commercial model requires a deliberate new release.
    pass
