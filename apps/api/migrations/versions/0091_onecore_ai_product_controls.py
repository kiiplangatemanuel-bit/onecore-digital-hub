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
    if bind.dialect.name == "postgresql":
        # Trusted migration seed/update: bypass catalogue RLS only for this
        # transaction, then restore the enforced runtime policies.
        op.execute("ALTER TABLE public.platform_products NO FORCE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE public.platform_products DISABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE public.platform_modules NO FORCE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE public.platform_modules DISABLE ROW LEVEL SECURITY")
    products = sa.table(
        "platform_products",
        sa.column("id", sa.Integer),
        sa.column("product_key", sa.String),
        sa.column("name", sa.String),
        sa.column("description", sa.Text),
        sa.column("category", sa.String),
        sa.column("status", sa.String),
        sa.column("current_version", sa.String),
        sa.column("metadata", sa.JSON),
    )
    modules = sa.table(
        "platform_modules",
        sa.column("product_id", sa.Integer),
        sa.column("module_key", sa.String),
        sa.column("name", sa.String),
        sa.column("description", sa.Text),
        sa.column("status", sa.String),
        sa.column("version", sa.String),
        sa.column("dependencies", sa.JSON),
        sa.column("metadata", sa.JSON),
    )
    op.bulk_insert(products, [{
        "product_key": "onecore-ai",
        "name": "OneCore AI",
        "description": "Integrated organisation-aware artificial intelligence, analytics, agents and document intelligence.",
        "category": "artificial-intelligence",
        "status": "active",
        "current_version": "1.0.0",
        "metadata": {"managed_by": "onecore_ai_product", "subscription_controlled": True},
    }])
    product_id = bind.execute(
        sa.select(products.c.id).where(products.c.product_key == "onecore-ai")
    ).scalar_one()

    # Move the existing AI module entry point under its own product. Existing
    # plans explicitly naming module key "ai" remain compatible with tenancy enforcement.
    bind.execute(
        sa.update(modules).where(modules.c.module_key == "ai").values(
            product_id=product_id,
            name="OneCore AI Platform",
            description="Subscription-controlled AI product and shared AI gateway",
            status="active",
        )
    )
    existing = set(bind.execute(
        sa.select(modules.c.module_key).where(modules.c.module_key.in_([key for key, _ in FEATURES]))
    ).scalars().all())
    op.bulk_insert(modules, [{
        "product_id": product_id,
        "module_key": key,
        "name": name,
        "description": name + " capability",
        "status": "active",
        "version": "1.0.0",
        "dependencies": ["ai"],
        "metadata": {"managed_by": "onecore_ai_product", "feature_entitlement": True},
    } for key, name in FEATURES if key not in existing])
    if bind.dialect.name == "postgresql":
        op.execute("ALTER TABLE public.platform_products ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE public.platform_products FORCE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE public.platform_modules ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE public.platform_modules FORCE ROW LEVEL SECURITY")


def downgrade():
    bind = op.get_bind()
    modules = sa.table("platform_modules", sa.column("module_key", sa.String))
    bind.execute(sa.delete(modules).where(
        modules.c.module_key.in_([key for key, _ in FEATURES])
    ))
    # Keep the OneCore AI product and the existing "ai" module: a live
    # subscription or tenant override may reference them.
