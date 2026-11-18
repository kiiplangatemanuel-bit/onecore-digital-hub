"""Add priced organization registration orders and payment lifecycle."""
from alembic import op
import sqlalchemy as sa

revision = "0095_organization_registration_orders"
down_revision = "0094_ai_agent_job_tenant_rls"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.drop_constraint("ck_identity_email_purpose", "identity_email_deliveries", type_="check")
        op.create_check_constraint(
            "ck_identity_email_purpose",
            "identity_email_deliveries",
            "purpose IN ('email_verification', 'password_reset', 'workflow_assignment', 'workflow_escalation', 'organization_registration')",
        )
    op.create_table(
        "organization_registration_orders",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("subscription_id", sa.Integer(), sa.ForeignKey("organization_subscriptions.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("module_keys", sa.JSON(), nullable=False),
        sa.Column("billing_interval", sa.String(16), nullable=False, server_default="monthly"),
        sa.Column("amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="KES"),
        sa.Column("pricing_snapshot", sa.JSON(), nullable=False),
        sa.Column("payment_token_hash", sa.String(64), nullable=False),
        sa.Column("callback_token_hash", sa.String(64), nullable=True),
        sa.Column("phone_number", sa.String(16), nullable=False, server_default=""),
        sa.Column("checkout_request_id", sa.String(100), nullable=True),
        sa.Column("merchant_request_id", sa.String(100), nullable=False, server_default=""),
        sa.Column("payment_status", sa.String(24), nullable=False, server_default="pending"),
        sa.Column("result_description", sa.String(500), nullable=False, server_default=""),
        sa.Column("mpesa_receipt_number", sa.String(40), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", name="uq_registration_order_org"),
        sa.UniqueConstraint("subscription_id", name="uq_registration_order_subscription"),
        sa.UniqueConstraint("payment_token_hash", name="uq_registration_order_payment_token"),
        sa.UniqueConstraint("callback_token_hash", name="uq_registration_order_callback_token"),
        sa.UniqueConstraint("checkout_request_id", name="uq_registration_order_checkout"),
        sa.UniqueConstraint("mpesa_receipt_number", name="uq_registration_order_receipt"),
        sa.CheckConstraint("billing_interval IN ('monthly','annual')", name="ck_registration_order_interval"),
        sa.CheckConstraint("payment_status IN ('pending','initiating','pending_provider','paid','failed','exception','expired')", name="ck_registration_order_payment_status"),
    )
    op.create_index("ix_organization_registration_orders_user_id", "organization_registration_orders", ["user_id"])
    op.create_index("ix_registration_order_payment_status", "organization_registration_orders", ["payment_status", "expires_at"])
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("ALTER TABLE public.organization_registration_orders ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE public.organization_registration_orders FORCE ROW LEVEL SECURITY")
        op.execute("""
            CREATE POLICY registration_order_access ON public.organization_registration_orders
            FOR ALL
            USING (
                user_id = NULLIF(current_setting('app.user_id', true), '')::integer
                OR organization_id = NULLIF(current_setting('app.organization_id', true), '')::integer
                OR payment_token_hash = NULLIF(current_setting('app.registration_payment_hash', true), '')
                OR callback_token_hash = NULLIF(current_setting('app.registration_callback_hash', true), '')
                OR public.onecore_is_platform_admin()
            )
            WITH CHECK (
                user_id = NULLIF(current_setting('app.user_id', true), '')::integer
                OR organization_id = NULLIF(current_setting('app.organization_id', true), '')::integer
                OR public.onecore_is_platform_admin()
            )
        """)
        op.execute("""
            CREATE POLICY subscription_plan_registration_insert ON public.subscription_plans
            FOR INSERT WITH CHECK (
                code LIKE 'signup-%' AND amount > 0 AND currency = 'KES'
                AND interval IN ('monthly', 'annual')
                AND jsonb_typeof(entitlements::jsonb -> 'modules') = 'array'
            )
        """)
        op.execute("""
            DO $registration_orders$
            BEGIN
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'onecore_api') THEN
                    GRANT SELECT, INSERT, UPDATE ON TABLE public.organization_registration_orders TO onecore_api;
                    GRANT USAGE, SELECT ON SEQUENCE public.organization_registration_orders_id_seq TO onecore_api;
                END IF;
            END
            $registration_orders$
        """)


def downgrade():
    op.drop_index("ix_registration_order_payment_status", table_name="organization_registration_orders")
    op.drop_index("ix_organization_registration_orders_user_id", table_name="organization_registration_orders")
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS registration_order_access ON public.organization_registration_orders")
        op.execute("DROP POLICY IF EXISTS subscription_plan_registration_insert ON public.subscription_plans")
        op.execute("ALTER TABLE public.organization_registration_orders NO FORCE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE public.organization_registration_orders DISABLE ROW LEVEL SECURITY")
    op.drop_table("organization_registration_orders")
    # Keep the expanded outbox purpose constraint: queued registration emails
    # may already exist and must not be stranded by a schema downgrade.
