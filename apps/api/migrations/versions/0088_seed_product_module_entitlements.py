"""Seed the OneCore catalogue and allow tenant-side entitlement reads.

Revision ID: 0088_seed_product_module_entitlements
Revises: 0087_platform_catalog_entitlements
"""
from alembic import op
import sqlalchemy as sa

revision = "0088_seed_product_module_entitlements"
down_revision = "0087_platform_catalog_entitlements"
branch_labels = None
depends_on = None

PRODUCTS = (
    ("onecore-business-suite", "OneCore Business Suite", "business"),
    ("onecore-school", "OneCore School Management", "education"),
    ("onecore-healthcare", "OneCore Healthcare", "healthcare"),
    ("onecore-sacco", "OneCore SACCO", "financial-services"),
    ("onecore-property", "OneCore Property Management", "property"),
    ("onecore-hospitality", "OneCore Hospitality", "hospitality"),
    ("onecore-industry", "OneCore Industry Operations", "industry"),
    ("onecore-developer", "OneCore Developer Platform", "developer"),
)

MODULES = (
    ("crm", "Customer Relationship Management", "onecore-business-suite"),
    ("billing", "Billing and Invoicing", "onecore-business-suite"),
    ("finance", "Finance and Accounting", "onecore-business-suite"),
    ("hr", "Human Resources and Payroll", "onecore-business-suite"),
    ("inventory", "Inventory Management", "onecore-business-suite"),
    ("procurement", "Procurement Management", "onecore-business-suite"),
    ("pos", "Point of Sale", "onecore-business-suite"),
    ("customer-admin", "Organization Administration", "onecore-business-suite"),
    ("documents", "Document Management", "onecore-business-suite"),
    ("reports", "Reporting and Analytics", "onecore-business-suite"),
    ("workflows", "Workflow Automation", "onecore-business-suite"),
    ("ai", "AI Services", "onecore-business-suite"),
    ("school", "School Management", "onecore-school"),
    ("hospital", "Hospital Management", "onecore-healthcare"),
    ("pharmacy", "Pharmacy Management", "onecore-healthcare"),
    ("laboratory", "Laboratory Management", "onecore-healthcare"),
    ("sacco", "SACCO Management", "onecore-sacco"),
    ("property", "Property Management", "onecore-property"),
    ("hotel", "Hotel Management", "onecore-hospitality"),
    ("restaurant", "Restaurant Management", "onecore-hospitality"),
    ("industry", "Industry Operations", "onecore-industry"),
    ("developer", "Developer API Platform", "onecore-developer"),
)


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        # This migration seeds trusted catalogue defaults. The tables were
        # created with FORCE RLS in 0087, whose admin-only write policy is
        # intended for runtime requests, not this deployment-time seed.
        # Temporarily disable RLS inside this migration transaction, then
        # restore it before the migration commits.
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
    op.bulk_insert(products, [
        {"product_key": key, "name": name, "description": name,
         "category": category, "status": "active", "current_version": "1.0.0",
         "metadata": {"managed_by": "onecore_catalog_seed"}}
        for key, name, category in PRODUCTS
    ])
    product_ids = {product_key: product_id for product_id, product_key in bind.execute(sa.select(products.c.id, products.c.product_key)).all()}
    op.bulk_insert(modules, [
        {"product_id": product_ids[product_key], "module_key": key, "name": name,
         "description": name, "status": "active", "version": "1.0.0",
         "dependencies": [], "metadata": {"managed_by": "onecore_catalog_seed"}}
        for key, name, product_key in MODULES
    ])

    if bind.dialect.name == "postgresql":
        op.execute("ALTER TABLE public.platform_products ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE public.platform_products FORCE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE public.platform_modules ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE public.platform_modules FORCE ROW LEVEL SECURITY")
        # The runtime reads the catalogue and the current tenant's override
        # during active_membership. These are SELECT-only policies; writes
        # remain restricted to platform administrators by revision 0087.
        op.execute("""
            CREATE POLICY platform_products_tenant_catalog_read
            ON public.platform_products FOR SELECT
            USING (true)
        """)
        op.execute("""
            CREATE POLICY platform_modules_tenant_catalog_read
            ON public.platform_modules FOR SELECT
            USING (true)
        """)
        op.execute("""
            CREATE POLICY tenant_entitlements_own_tenant_read
            ON public.tenant_entitlements FOR SELECT
            USING (
                organization_id = NULLIF(current_setting('app.organization_id', true), '')::integer
            )
        """)


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS tenant_entitlements_own_tenant_read ON public.tenant_entitlements")
        op.execute("DROP POLICY IF EXISTS platform_modules_tenant_catalog_read ON public.platform_modules")
        op.execute("DROP POLICY IF EXISTS platform_products_tenant_catalog_read ON public.platform_products")
    bind.execute(sa.text("DELETE FROM platform_modules WHERE module_key IN :keys").bindparams(
        sa.bindparam("keys", expanding=True)), {"keys": [item[0] for item in MODULES]})
    bind.execute(sa.text("DELETE FROM platform_products WHERE product_key IN :keys").bindparams(
        sa.bindparam("keys", expanding=True)), {"keys": [item[0] for item in PRODUCTS]})
