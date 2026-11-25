"""Add encrypted shared credentials and tenant-branded communication settings."""
from alembic import op
import sqlalchemy as sa

revision = "0161_shared_integrations_branding"
down_revision = "0159_bos_category_core_requirements"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("platform_integration_credentials",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("provider_key", sa.String(100), nullable=False, unique=True),
        sa.Column("environment", sa.String(16), nullable=False, server_default="production"),
        sa.Column("encrypted_payload", sa.Text(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("configured_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("environment IN ('sandbox','production')", name="ck_platform_integration_credential_environment"))
    op.create_index("ix_platform_integration_credentials_provider_key", "platform_integration_credentials", ["provider_key"])
    op.create_table("organization_integration_secrets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider_key", sa.String(100), nullable=False),
        sa.Column("environment", sa.String(16), nullable=False, server_default="sandbox"),
        sa.Column("encrypted_payload", sa.Text(), nullable=False),
        sa.Column("configured_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", "provider_key", name="uq_org_integration_secret"),
        sa.CheckConstraint("environment IN ('sandbox','production')", name="ck_org_integration_secret_environment"))
    op.create_index("ix_organization_integration_secrets_organization_id", "organization_integration_secrets", ["organization_id"])
    op.create_index("ix_organization_integration_secrets_provider_key", "organization_integration_secrets", ["provider_key"])
    op.create_table("organization_brand_profiles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("display_name", sa.String(180), nullable=False, server_default=""),
        sa.Column("logo_url", sa.String(1000), nullable=False, server_default=""),
        sa.Column("primary_color", sa.String(7), nullable=False, server_default="#1F4B99"),
        sa.Column("support_email", sa.String(320), nullable=False, server_default=""),
        sa.Column("support_phone", sa.String(32), nullable=False, server_default=""),
        sa.Column("sender_name", sa.String(120), nullable=False, server_default=""),
        sa.Column("sender_email", sa.String(320), nullable=False, server_default=""),
        sa.Column("website_url", sa.String(500), nullable=False, server_default=""),
        sa.Column("updated_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))
    op.create_index("ix_organization_brand_profiles_organization_id", "organization_brand_profiles", ["organization_id"])
    op.create_table("organization_message_templates",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("channel", sa.String(16), nullable=False),
        sa.Column("template_key", sa.String(100), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("subject", sa.String(250), nullable=False, server_default=""),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="draft"),
        sa.Column("variables", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("created_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", "channel", "template_key", "version", name="uq_org_message_template_version"),
        sa.CheckConstraint("channel IN ('email','sms','whatsapp')", name="ck_org_message_template_channel"),
        sa.CheckConstraint("status IN ('draft','published','retired')", name="ck_org_message_template_status"))
    op.create_index("ix_org_message_template_lookup", "organization_message_templates", ["organization_id", "channel", "template_key", "status"])
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("ALTER TABLE platform_integration_credentials ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE platform_integration_credentials FORCE ROW LEVEL SECURITY")
        op.execute("""CREATE POLICY platform_integration_credentials_admin ON platform_integration_credentials
          FOR ALL USING (EXISTS (SELECT 1 FROM users u WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
          AND u.is_active = true AND u.platform_role IN ('root_superadmin','platform_admin')))
          WITH CHECK (EXISTS (SELECT 1 FROM users u WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
          AND u.is_active = true AND u.platform_role IN ('root_superadmin','platform_admin')))""")
        op.execute("""CREATE POLICY platform_integration_credentials_worker ON platform_integration_credentials
          FOR SELECT USING (current_setting('app.integration_worker', true) = 'true')""")
        for table in ("organization_integration_secrets", "organization_brand_profiles", "organization_message_templates"):
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
            op.execute(f"""CREATE POLICY {table}_tenant_access ON {table}
              FOR ALL USING (organization_id = NULLIF(current_setting('app.organization_id', true), '')::integer
              AND EXISTS (SELECT 1 FROM memberships m WHERE m.organization_id = {table}.organization_id
              AND m.user_id = NULLIF(current_setting('app.user_id', true), '')::integer AND m.is_active = true))
              WITH CHECK (organization_id = NULLIF(current_setting('app.organization_id', true), '')::integer
              AND EXISTS (SELECT 1 FROM memberships m WHERE m.organization_id = {table}.organization_id
              AND m.user_id = NULLIF(current_setting('app.user_id', true), '')::integer AND m.is_active = true))""")
        op.execute("""
          DO $shared_integration_grants$ BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'onecore_api') THEN
              GRANT SELECT, INSERT, UPDATE, DELETE ON platform_integration_credentials,
                organization_integration_secrets, organization_brand_profiles, organization_message_templates TO onecore_api;
              GRANT USAGE, SELECT ON SEQUENCE public.platform_integration_credentials_id_seq,
                public.organization_integration_secrets_id_seq, public.organization_brand_profiles_id_seq,
                public.organization_message_templates_id_seq TO onecore_api;
            END IF;
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'onecore_ci_runtime') THEN
              GRANT SELECT, INSERT, UPDATE, DELETE ON platform_integration_credentials,
                organization_integration_secrets, organization_brand_profiles, organization_message_templates TO onecore_ci_runtime;
              GRANT USAGE, SELECT ON SEQUENCE public.platform_integration_credentials_id_seq,
                public.organization_integration_secrets_id_seq, public.organization_brand_profiles_id_seq,
                public.organization_message_templates_id_seq TO onecore_ci_runtime;
            END IF;
          END $shared_integration_grants$
        """)


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS platform_integration_credentials_worker ON platform_integration_credentials")
        op.execute("DROP POLICY IF EXISTS platform_integration_credentials_admin ON platform_integration_credentials")
        for table in ("organization_message_templates", "organization_brand_profiles", "organization_integration_secrets"):
            op.execute(f"DROP POLICY IF EXISTS {table}_tenant_access ON {table}")
            op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE platform_integration_credentials NO FORCE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE platform_integration_credentials DISABLE ROW LEVEL SECURITY")
    op.drop_index("ix_org_message_template_lookup", table_name="organization_message_templates")
    op.drop_table("organization_message_templates")
    op.drop_index("ix_organization_brand_profiles_organization_id", table_name="organization_brand_profiles")
    op.drop_table("organization_brand_profiles")
    op.drop_index("ix_organization_integration_secrets_provider_key", table_name="organization_integration_secrets")
    op.drop_index("ix_organization_integration_secrets_organization_id", table_name="organization_integration_secrets")
    op.drop_table("organization_integration_secrets")
    op.drop_index("ix_platform_integration_credentials_provider_key", table_name="platform_integration_credentials")
    op.drop_table("platform_integration_credentials")
