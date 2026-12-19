"""Add the tenant website builder module to the subscription catalogue.

Revision ID: 0090_white_label_website_module
Revises: 0089_qa_tenant_marker
"""
from alembic import op
import sqlalchemy as sa

revision = "0090_white_label_website_module"
down_revision = "0089_qa_tenant_marker"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        # This is a trusted deployment-time catalogue seed. Temporarily lift
        # FORCE RLS while adding the built-in website product/module, then
        # restore the runtime admin-only policies before commit.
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
    product_id = bind.execute(
        sa.select(products.c.id).where(products.c.product_key == "onecore-digital-presence")
    ).scalar()
    if product_id is None:
        result = bind.execute(products.insert().values(
            product_key="onecore-digital-presence",
            name="OneCore Website & Digital Presence",
            description="White-label websites, content management, SEO and custom domains.",
            category="digital-presence",
            status="active",
            current_version="1.0.0",
            metadata={"managed_by": "onecore_catalog_seed"},
        ).returning(products.c.id))
        product_id = result.scalar_one()
    existing = bind.execute(
        sa.select(modules.c.module_key).where(modules.c.module_key == "website")
    ).first()
    if existing is None:
        bind.execute(modules.insert().values(
            product_id=product_id,
            module_key="website",
            name="Website Builder & Digital Presence",
            description="Create branded public websites, manage pages and connect customer-owned domains.",
            status="active",
            version="1.0.0",
            dependencies=[],
            metadata={"managed_by": "onecore_catalog_seed", "tenant_scoped": True},
        ))
    if bind.dialect.name == "postgresql":
        op.execute("ALTER TABLE public.platform_products ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE public.platform_products FORCE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE public.platform_modules ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE public.platform_modules FORCE ROW LEVEL SECURITY")


def downgrade():
    bind = op.get_bind()
    bind.execute(sa.text("DELETE FROM platform_modules WHERE module_key = 'website'"))
    bind.execute(sa.text("DELETE FROM platform_products WHERE product_key = 'onecore-digital-presence'"))
