"""Add tenant-scoped subscription plan change requests."""
from alembic import op
import sqlalchemy as sa

revision = "0106_subscription_change_requests"
down_revision = "0105_pos_peripheral_delivery_retry_lease"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "subscription_change_requests",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("subscription_id", sa.Integer(), sa.ForeignKey("organization_subscriptions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("current_plan_id", sa.Integer(), sa.ForeignKey("subscription_plans.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("requested_plan_id", sa.Integer(), sa.ForeignKey("subscription_plans.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("change_type", sa.String(12), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="pending_review"),
        sa.Column("request_reason", sa.String(500), nullable=False, server_default=""),
        sa.Column("decision_note", sa.String(500), nullable=False, server_default=""),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("decided_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("change_type IN ('upgrade','downgrade')", name="ck_subscription_change_type"),
        sa.CheckConstraint("status IN ('pending_review','approved','rejected','canceled')", name="ck_subscription_change_status"),
    )
    op.create_index("ix_subscription_change_requests_organization_id", "subscription_change_requests", ["organization_id"])
    op.create_index("ix_subscription_change_requests_subscription_id", "subscription_change_requests", ["subscription_id"])
    op.create_index("ix_subscription_change_requests_status", "subscription_change_requests", ["status"])
    op.create_index("ix_subscription_change_org_status", "subscription_change_requests", ["organization_id", "status"])
    op.create_index(
        "uq_subscription_change_pending_org", "subscription_change_requests",
        ["organization_id"], unique=True,
        postgresql_where=sa.text("status = 'pending_review'"),
        sqlite_where=sa.text("status = 'pending_review'"),
    )
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("ALTER TABLE public.subscription_change_requests ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE public.subscription_change_requests FORCE ROW LEVEL SECURITY")
        op.execute("""
            CREATE POLICY tenant_scope_access ON public.subscription_change_requests
            FOR ALL
            USING (
                EXISTS (
                    SELECT 1 FROM public.memberships m
                    WHERE m.organization_id = subscription_change_requests.organization_id
                      AND m.user_id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND m.is_active = true
                )
                OR subscription_change_requests.organization_id = NULLIF(current_setting('app.organization_id', true), '')::integer
                OR public.onecore_is_platform_admin()
            )
            WITH CHECK (
                EXISTS (
                    SELECT 1 FROM public.memberships m
                    WHERE m.organization_id = subscription_change_requests.organization_id
                      AND m.user_id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND m.is_active = true
                )
                OR subscription_change_requests.organization_id = NULLIF(current_setting('app.organization_id', true), '')::integer
                OR public.onecore_is_platform_admin()
            )
        """)
        op.execute("""
            DO $subscription_change$
            BEGIN
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'onecore_api') THEN
                    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.subscription_change_requests TO onecore_api;
                    GRANT USAGE, SELECT ON SEQUENCE public.subscription_change_requests_id_seq TO onecore_api;
                END IF;
            END
            $subscription_change$
        """)


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS tenant_scope_access ON public.subscription_change_requests")
        op.execute("ALTER TABLE public.subscription_change_requests NO FORCE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE public.subscription_change_requests DISABLE ROW LEVEL SECURITY")
    op.drop_table("subscription_change_requests")
