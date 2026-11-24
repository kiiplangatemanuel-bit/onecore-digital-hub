"""Add governed provider catalogue and tenant integration configuration."""
from alembic import op
import sqlalchemy as sa

revision = "0086_integration_registry"
down_revision = "0085_platform_feature_flags"
branch_labels = None
depends_on = None

PROVIDERS = [
    ("mpesa_daraja", "M-Pesa Daraja", "payments", ["collections", "callbacks", "settlements"]),
    ("card_terminal", "Card terminal", "payments", ["terminal_transactions", "refunds"]),
    ("bank_transfer", "Bank transfer", "payments", ["payouts", "collections"]),
    ("bank_statement_api", "Generic bank integration", "banking", ["statement_import", "statement_sync", "reconciliation", "camt053", "mt940", "csv"]),
    ("cooperative_bank", "Co-operative Bank", "banking", ["statement_import", "reconciliation"]),
    ("kra_etims", "KRA eTIMS", "tax", ["invoice_submission", "fiscal_receipts"]),
    ("sha", "Social Health Authority", "statutory", ["member_validation", "remittance"]),
    ("email_provider", "Email provider", "communications", ["transactional_email"]),
    ("sms_provider", "SMS provider", "communications", ["transactional_sms"]),
    ("whatsapp_cloud", "WhatsApp Cloud", "communications", ["messaging", "webhooks"]),
    ("s3_storage", "S3-compatible storage", "storage", ["object_storage"]),
    ("receipt_printer", "Receipt printer bridge", "hardware", ["receipt_printing"]),
    ("barcode_scanner", "Barcode scanner", "hardware", ["barcode_input"]),
    ("pos_peripheral", "POS peripheral bridge", "hardware", ["device_polling"]),
    ("external_api", "External API", "developer", ["outbound_api"]),
    ("outbound_webhooks", "Outbound webhooks", "developer", ["event_delivery"]),
    ("ai_provider", "AI model provider", "ai", ["text_generation", "tool_execution"]),
]


def upgrade():
    op.create_table(
        "integration_providers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("provider_key", sa.String(100), nullable=False, unique=True),
        sa.Column("name", sa.String(180), nullable=False),
        sa.Column("category", sa.String(60), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("capabilities", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("status", sa.String(24), nullable=False, server_default="draft"),
        sa.Column("is_available", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("certification_reference", sa.String(500), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('draft','sandbox','certified','active','deprecated','disabled')", name="ck_integration_provider_status"),
    )
    op.create_index("ix_integration_providers_category", "integration_providers", ["category"])
    op.create_table(
        "organization_integration_assignments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider_id", sa.Integer(), sa.ForeignKey("integration_providers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="assigned"),
        sa.Column("branch_scope", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("assigned_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", "provider_id", name="uq_org_integration_assignment"),
        sa.CheckConstraint("status IN ('assigned','suspended','revoked')", name="ck_org_integration_assignment_status"),
    )
    op.create_index("ix_org_integration_assignments_org", "organization_integration_assignments", ["organization_id"])
    op.create_table(
        "organization_integrations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider_id", sa.Integer(), sa.ForeignKey("integration_providers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("environment", sa.String(16), nullable=False, server_default="sandbox"),
        sa.Column("status", sa.String(24), nullable=False, server_default="draft"),
        sa.Column("config", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("secret_manager_ref", sa.String(500), nullable=False, server_default=""),
        sa.Column("configured_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", "provider_id", name="uq_org_integration_config"),
        sa.CheckConstraint("environment IN ('sandbox','production')", name="ck_org_integration_environment"),
        sa.CheckConstraint("status IN ('draft','configured','verification_pending','verified','production_requested','active','disabled')", name="ck_org_integration_status"),
    )
    op.create_index("ix_org_integrations_org", "organization_integrations", ["organization_id"])
    op.create_table(
        "integration_verification_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("integration_id", sa.Integer(), sa.ForeignKey("organization_integrations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("environment", sa.String(16), nullable=False),
        sa.Column("outcome", sa.String(24), nullable=False),
        sa.Column("summary", sa.String(500), nullable=False, server_default=""),
        sa.Column("actor_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("environment IN ('sandbox','production')", name="ck_integration_verification_environment"),
        sa.CheckConstraint("outcome IN ('passed','failed','not_run')", name="ck_integration_verification_outcome"),
    )
    op.create_index("ix_integration_verification_org_created", "integration_verification_events", ["organization_id", "created_at"])
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("ALTER TABLE public.integration_providers ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE public.integration_providers FORCE ROW LEVEL SECURITY")
        op.execute("""
            CREATE POLICY integration_providers_read ON public.integration_providers
            FOR SELECT USING (
              EXISTS (SELECT 1 FROM public.users u
                WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND u.is_active = true)
            )
        """)
        op.execute("""
            CREATE POLICY integration_providers_admin_write ON public.integration_providers
            FOR ALL USING (
              EXISTS (SELECT 1 FROM public.users u
                WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND u.is_active = true AND u.platform_role IN ('root_superadmin','platform_admin','developer_api_admin'))
            ) WITH CHECK (
              EXISTS (SELECT 1 FROM public.users u
                WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND u.is_active = true AND u.platform_role IN ('root_superadmin','developer_api_admin'))
            )
        """)
        op.execute("""
            CREATE POLICY integration_assignments_platform_admin ON public.organization_integration_assignments
            FOR ALL USING (
              EXISTS (SELECT 1 FROM public.users u
                WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND u.is_active = true AND u.platform_role IN ('root_superadmin','developer_api_admin'))
            ) WITH CHECK (
              EXISTS (SELECT 1 FROM public.users u
                WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND u.is_active = true AND u.platform_role IN ('root_superadmin','developer_api_admin'))
            )
        """)
        for table in ("organization_integration_assignments", "organization_integrations", "integration_verification_events"):
            op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE public.{table} FORCE ROW LEVEL SECURITY")
            op.execute(f"""
                CREATE POLICY {table}_tenant_access ON public.{table}
                FOR ALL USING (
                  organization_id = NULLIF(current_setting('app.organization_id', true), '')::integer
                  AND EXISTS (SELECT 1 FROM public.memberships m
                    WHERE m.organization_id = {table}.organization_id
                      AND m.user_id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND m.is_active = true)
                ) WITH CHECK (
                  organization_id = NULLIF(current_setting('app.organization_id', true), '')::integer
                  AND EXISTS (SELECT 1 FROM public.memberships m
                    WHERE m.organization_id = {table}.organization_id
                      AND m.user_id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND m.is_active = true)
                )
            """)
        op.execute("""
          DO $registry_grants$ BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'onecore_api') THEN
              GRANT SELECT, INSERT, UPDATE, DELETE ON integration_providers,
                organization_integration_assignments, organization_integrations,
                integration_verification_events TO onecore_api;
              GRANT USAGE, SELECT ON SEQUENCE public.integration_providers_id_seq, public.organization_integration_assignments_id_seq, public.organization_integrations_id_seq, public.integration_verification_events_id_seq TO onecore_api;
            END IF;
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'onecore_ci_runtime') THEN
              GRANT SELECT, INSERT, UPDATE, DELETE ON integration_providers,
                organization_integration_assignments, organization_integrations,
                integration_verification_events TO onecore_ci_runtime;
              GRANT USAGE, SELECT ON SEQUENCE public.integration_providers_id_seq,
                public.organization_integration_assignments_id_seq,
                public.organization_integrations_id_seq,
                public.integration_verification_events_id_seq TO onecore_ci_runtime;
            END IF;
          END $registry_grants$
        """)
    op.bulk_insert(
        sa.table("integration_providers",
            sa.column("provider_key", sa.String), sa.column("name", sa.String),
            sa.column("category", sa.String), sa.column("capabilities", sa.JSON),
            sa.column("description", sa.Text), sa.column("status", sa.String),
            sa.column("is_available", sa.Boolean), sa.column("certification_reference", sa.String)),
        [{"provider_key": key, "name": name, "category": category, "capabilities": caps,
          "description": "Provider catalogue entry; configure credentials through an approved secret manager.",
          "status": "draft", "is_available": False, "certification_reference": ""} for key, name, category, caps in PROVIDERS],
    )


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS integration_assignments_platform_admin ON public.organization_integration_assignments")
        for table in ("integration_verification_events", "organization_integrations", "organization_integration_assignments"):
            op.execute(f"DROP POLICY IF EXISTS {table}_tenant_access ON public.{table}")
            op.execute(f"ALTER TABLE public.{table} NO FORCE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE public.{table} DISABLE ROW LEVEL SECURITY")
        op.execute("DROP POLICY IF EXISTS integration_providers_admin_write ON public.integration_providers")
        op.execute("DROP POLICY IF EXISTS integration_providers_read ON public.integration_providers")
        op.execute("ALTER TABLE public.integration_providers NO FORCE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE public.integration_providers DISABLE ROW LEVEL SECURITY")
    op.drop_index("ix_integration_verification_org_created", table_name="integration_verification_events")
    op.drop_table("integration_verification_events")
    op.drop_index("ix_org_integrations_org", table_name="organization_integrations")
    op.drop_table("organization_integrations")
    op.drop_index("ix_org_integration_assignments_org", table_name="organization_integration_assignments")
    op.drop_table("organization_integration_assignments")
    op.drop_index("ix_integration_providers_category", table_name="integration_providers")
    op.drop_table("integration_providers")
