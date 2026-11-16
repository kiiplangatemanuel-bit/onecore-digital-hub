"""Create the standalone OneCore AI product and feature catalogue.

Revision ID: 0091_onecore_ai_product_controls
Revises: 0090_invitation_token_lookup
"""
from alembic import op
import sqlalchemy as sa

revision = "0091_onecore_ai_product_controls"
down_revision = "0090_invitation_token_lookup"
branch_labels = None
depends_on = None

FEATURES = (
    ("ai_assistant", "OneCore AI Assistant"),
    ("ai_business_intelligence", "AI Business Intelligence"),
    ("ai_agents", "AI Agents and Automation"),
    ("ai_customer_support", "Customer Support AI"),
    ("ai_document_intelligence", "Document Intelligence"),
    ("ai_superadmin", "Superadmin AI"),
    ("ai_api_integrations", "AI API and Integrations"),
)


def upgrade():
    bind = op.get_bind()
    bind.execute(sa.text("""
        INSERT INTO platform_products
          (product_key, name, description, category, status, current_version, metadata)
        VALUES
          ('onecore-ai', 'OneCore AI',
           'Integrated organisation-aware artificial intelligence, analytics, agents and document intelligence.',
           'artificial-intelligence', 'active', '1.0.0',
           '{"managed_by":"onecore_ai_product","subscription_controlled":true}'::json)
        ON CONFLICT (product_key) DO UPDATE
          SET name = EXCLUDED.name, description = EXCLUDED.description,
              category = EXCLUDED.category, status = 'active'
    """))
    # The existing AI API module becomes the entry point to the standalone AI
    # product. Legacy plans naming the module key "ai" remain compatible.
    bind.execute(sa.text("""
        UPDATE platform_modules
           SET product_id = (SELECT id FROM platform_products WHERE product_key='onecore-ai'),
               name = 'OneCore AI Platform',
               description = 'Subscription-controlled AI platform and shared AI gateway',
               status = 'active'
         WHERE module_key = 'ai'
    """))
    for key, name in FEATURES:
        bind.execute(sa.text("""
            INSERT INTO platform_modules
              (product_id, module_key, name, description, status, version, dependencies, metadata)
            SELECT id, :key, :name, :description, 'active', '1.0.0', '["ai"]'::json,
                   '{"managed_by":"onecore_ai_product","feature_entitlement":true}'::json
              FROM platform_products WHERE product_key='onecore-ai'
            ON CONFLICT (module_key) DO UPDATE
              SET product_id=EXCLUDED.product_id, name=EXCLUDED.name,
                  description=EXCLUDED.description, status='active'
        """), {"key": key, "name": name, "description": name + " capability"})
    if bind.dialect.name == "postgresql":
        # The catalogue is already RLS protected by migrations 0087/0088.
        # Tenant entitlement writes remain restricted to platform administrators.


def downgrade():
    bind = op.get_bind()
    bind.execute(sa.text("DELETE FROM platform_modules WHERE module_key IN :keys").bindparams(
        sa.bindparam("keys", expanding=True)),
        {"keys": [key for key, _ in FEATURES]})
    # Preserve the AI module and product if organisations have subscriptions.
    # Downgrade intentionally does not delete a product referenced by plans.
