"""Create tenant-scoped developer API access approval requests."""
from alembic import op
import sqlalchemy as sa

revision = "0100_developer_access_approval"
down_revision = "0099_merge_current_feature_heads"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "developer_access_requests",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("requested_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("requested_scopes", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("requested_environment", sa.String(20), nullable=False, server_default="sandbox"),
        sa.Column("business_justification", sa.Text(), nullable=False, server_default=""),
        sa.Column("review_reason", sa.String(500), nullable=False, server_default=""),
        sa.Column("reviewed_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('pending','approved','rejected','suspended','revoked')", name="ck_developer_access_status"),
        sa.CheckConstraint("requested_environment IN ('sandbox','production')", name="ck_developer_access_environment"),
    )
    op.create_index("ix_developer_access_requests_organization_id", "developer_access_requests", ["organization_id"])
    op.create_index("ix_developer_access_requests_requested_by_user_id", "developer_access_requests", ["requested_by_user_id"])
    op.create_index("ix_developer_access_requests_status", "developer_access_requests", ["status"])
    op.create_index("ix_developer_access_org_created", "developer_access_requests", ["organization_id", "created_at"])
    pending_predicate = sa.text("status = " + chr(39) + "pending" + chr(39))
    op.create_index("uq_developer_access_pending_org", "developer_access_requests", ["organization_id"], unique=True, postgresql_where=pending_predicate, sqlite_where=pending_predicate)
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("""
            DO $developer_access_grants$
            BEGIN
              IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'onecore_api') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.developer_access_requests TO onecore_api;
                GRANT USAGE, SELECT ON SEQUENCE public.developer_access_requests_id_seq TO onecore_api;
              END IF;
            END
            $developer_access_grants$
        """)
        op.execute("ALTER TABLE public.developer_access_requests ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE public.developer_access_requests FORCE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE public.tenant_entitlements ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE public.tenant_entitlements FORCE ROW LEVEL SECURITY")
        op.execute("""
            CREATE POLICY developer_api_entitlement_admin_access
            ON public.tenant_entitlements FOR ALL
            USING (
                entitlement_key = 'developer'
                AND EXISTS (
                    SELECT 1 FROM public.users u
                    WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND u.is_active = true
                      AND u.platform_role IN ('root_superadmin','developer_api_admin')
                )
            )
            WITH CHECK (
                entitlement_key = 'developer'
                AND EXISTS (
                    SELECT 1 FROM public.users u
                    WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND u.is_active = true
                      AND u.platform_role IN ('root_superadmin','developer_api_admin')
                )
            )
        """)

        op.execute("""
            CREATE POLICY developer_access_tenant_select ON public.developer_access_requests
            FOR SELECT USING (
                organization_id = NULLIF(current_setting('app.organization_id', true), '')::integer
                AND EXISTS (
                    SELECT 1 FROM public.memberships m
                    WHERE m.organization_id = developer_access_requests.organization_id
                      AND m.user_id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND m.is_active = true
                )
            )
        """)
        op.execute("""
            CREATE POLICY developer_access_tenant_insert ON public.developer_access_requests
            FOR INSERT WITH CHECK (
                organization_id = NULLIF(current_setting('app.organization_id', true), '')::integer
                AND requested_by_user_id = NULLIF(current_setting('app.user_id', true), '')::integer
                AND EXISTS (
                    SELECT 1 FROM public.memberships m
                    WHERE m.organization_id = developer_access_requests.organization_id
                      AND m.user_id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND m.is_active = true
                      AND m.role IN ('org_admin','owner','developer')
                )
            )
        """)
        op.execute("""
            CREATE POLICY developer_access_platform_admin ON public.developer_access_requests
            FOR ALL USING (
                EXISTS (
                    SELECT 1 FROM public.users u
                    WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND u.is_active = true
                      AND u.platform_role IN ('root_superadmin','developer_api_admin')
                )
            ) WITH CHECK (
                EXISTS (
                    SELECT 1 FROM public.users u
                    WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND u.is_active = true
                      AND u.platform_role IN ('root_superadmin','developer_api_admin')
                )
            )
        """)


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS developer_api_entitlement_admin_access ON public.tenant_entitlements")
        op.execute("DROP POLICY IF EXISTS developer_access_platform_admin ON public.developer_access_requests")
        op.execute("DROP POLICY IF EXISTS developer_access_tenant_insert ON public.developer_access_requests")
        op.execute("DROP POLICY IF EXISTS developer_access_tenant_select ON public.developer_access_requests")
    op.drop_index("uq_developer_access_pending_org", table_name="developer_access_requests")
    op.drop_table("developer_access_requests")
