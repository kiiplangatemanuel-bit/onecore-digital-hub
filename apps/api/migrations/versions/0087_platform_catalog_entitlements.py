"""Add central product/module catalogue, versioned global config and tenant entitlements."""
from alembic import op
import sqlalchemy as sa

revision = "0087_platform_catalog_entitlements"
down_revision = "0086_platform_operations"
branch_labels = None
depends_on = None


def _admin_rls(table, policy, allowed_roles):
    roles = ", ".join("'" + role + "'" for role in allowed_roles)
    op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE public.{table} FORCE ROW LEVEL SECURITY")
    op.execute(f"""
        CREATE POLICY {policy} ON public.{table}
        FOR ALL
        USING (EXISTS (
            SELECT 1 FROM public.users actor
            WHERE actor.id = NULLIF(current_setting('app.user_id', true), '')::integer
              AND actor.is_active = true AND actor.platform_role IN ({roles})
        ))
        WITH CHECK (EXISTS (
            SELECT 1 FROM public.users actor
            WHERE actor.id = NULLIF(current_setting('app.user_id', true), '')::integer
              AND actor.is_active = true AND actor.platform_role IN ({roles})
        ))
    """)
    op.execute(f"""
        DO $catalog_grants$
        BEGIN
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'onecore_api') THEN
            GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.{table} TO onecore_api;
            GRANT USAGE, SELECT ON SEQUENCE public.{table}_id_seq TO onecore_api;
          END IF;
        END
        $catalog_grants$
    """)


def upgrade():
    op.create_table(
        "platform_products",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("product_key", sa.String(100), nullable=False, unique=True),
        sa.Column("name", sa.String(180), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("category", sa.String(80), nullable=False, server_default="business"),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("current_version", sa.String(40), nullable=False, server_default="1.0.0"),
        sa.Column("metadata", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('draft','active','beta','deprecated','disabled')", name="ck_platform_product_status"),
    )
    op.create_index("ix_platform_products_product_key", "platform_products", ["product_key"])
    op.create_index("ix_platform_product_status", "platform_products", ["status"])
    op.create_table(
        "platform_modules",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("platform_products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("module_key", sa.String(120), nullable=False, unique=True),
        sa.Column("name", sa.String(180), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("version", sa.String(40), nullable=False, server_default="1.0.0"),
        sa.Column("dependencies", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("metadata", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('draft','active','beta','deprecated','disabled')", name="ck_platform_module_status"),
    )
    op.create_index("ix_platform_modules_module_key", "platform_modules", ["module_key"])
    op.create_index("ix_platform_module_product_status", "platform_modules", ["product_id", "status"])
    op.create_table(
        "platform_global_configs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("config_key", sa.String(120), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("value", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("is_current", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("config_key", "version", name="uq_platform_config_key_version"),
    )
    op.create_index("ix_platform_global_configs_config_key", "platform_global_configs", ["config_key"])
    op.create_index("ix_platform_config_current", "platform_global_configs", ["config_key", "is_current"])
    op.create_table(
        "tenant_entitlements",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("entitlement_key", sa.String(140), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("limit_value", sa.Integer(), nullable=True),
        sa.Column("source", sa.String(24), nullable=False, server_default="manual"),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", "entitlement_key", name="uq_tenant_entitlement_key"),
        sa.CheckConstraint("source IN ('plan','manual','contract')", name="ck_tenant_entitlement_source"),
        sa.CheckConstraint("limit_value IS NULL OR limit_value >= 0", name="ck_tenant_entitlement_limit"),
    )
    op.create_index("ix_tenant_entitlements_organization_id", "tenant_entitlements", ["organization_id"])
    op.create_index("ix_tenant_entitlement_org_enabled", "tenant_entitlements", ["organization_id", "enabled"])
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        _admin_rls("platform_products", "platform_products_admin_access", ["root_superadmin", "platform_admin"])
        _admin_rls("platform_modules", "platform_modules_admin_access", ["root_superadmin", "platform_admin"])
        _admin_rls("platform_global_configs", "platform_global_configs_admin_access", ["root_superadmin"])
        _admin_rls("tenant_entitlements", "tenant_entitlements_admin_access", ["root_superadmin", "platform_admin"])


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for table, policy in [
            ("tenant_entitlements", "tenant_entitlements_admin_access"),
            ("platform_global_configs", "platform_global_configs_admin_access"),
            ("platform_modules", "platform_modules_admin_access"),
            ("platform_products", "platform_products_admin_access"),
        ]:
            op.execute(f"DROP POLICY IF EXISTS {policy} ON public.{table}")
            op.execute(f"ALTER TABLE public.{table} NO FORCE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE public.{table} DISABLE ROW LEVEL SECURITY")
    op.drop_table("tenant_entitlements")
    op.drop_table("platform_global_configs")
    op.drop_table("platform_modules")
    op.drop_table("platform_products")
