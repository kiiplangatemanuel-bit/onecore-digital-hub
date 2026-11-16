"""Create scoped, auditable platform feature flags."""
from alembic import op
import sqlalchemy as sa

revision = "0085_platform_feature_flags"
down_revision = "0084_platform_permission_overrides"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "platform_feature_flags",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("flag_key", sa.String(120), nullable=False),
        sa.Column("name", sa.String(180), nullable=False),
        sa.Column("description", sa.String(1000), nullable=False, server_default=""),
        sa.Column("scope_type", sa.String(16), nullable=False, server_default="global"),
        sa.Column("scope_id", sa.String(120), nullable=False, server_default=""),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("rollout_percentage", sa.Integer(), nullable=False, server_default="100"),
        sa.Column("conditions", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("updated_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("flag_key", "scope_type", "scope_id", name="uq_platform_flag_scope"),
        sa.CheckConstraint("scope_type IN ('global','product','module','tenant','user','developer')", name="ck_platform_flag_scope_type"),
        sa.CheckConstraint("rollout_percentage >= 0 AND rollout_percentage <= 100", name="ck_platform_flag_rollout"),
    )
    op.create_index("ix_platform_flag_key_enabled", "platform_feature_flags", ["flag_key", "is_enabled"])
    op.create_index("ix_platform_flag_scope", "platform_feature_flags", ["scope_type", "scope_id"])
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("ALTER TABLE public.platform_feature_flags ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE public.platform_feature_flags FORCE ROW LEVEL SECURITY")
        op.execute("""
            CREATE POLICY platform_feature_flags_admin_access
            ON public.platform_feature_flags
            FOR ALL
            USING (
                EXISTS (
                    SELECT 1 FROM public.users actor
                    WHERE actor.id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND actor.is_active = true
                      AND actor.platform_role IN ('root_superadmin', 'platform_admin', 'release_manager')
                )
            )
            WITH CHECK (
                EXISTS (
                    SELECT 1 FROM public.users actor
                    WHERE actor.id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND actor.is_active = true
                      AND actor.platform_role IN ('root_superadmin', 'platform_admin')
                )
            )
        """)
        op.execute("""
            CREATE POLICY platform_feature_flags_runtime_read
            ON public.platform_feature_flags
            FOR SELECT
            USING (
                EXISTS (
                    SELECT 1 FROM public.users actor
                    WHERE actor.id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND actor.is_active = true
                )
            )
        """)
        op.execute("""
            DO $feature_flag_grants$
            BEGIN
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'onecore_api') THEN
                    GRANT SELECT, INSERT, UPDATE ON TABLE public.platform_feature_flags TO onecore_api;
                    GRANT USAGE, SELECT ON SEQUENCE public.platform_feature_flags_id_seq TO onecore_api;
                END IF;
            END
            $feature_flag_grants$
        """)


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS platform_feature_flags_runtime_read ON public.platform_feature_flags")
        op.execute("DROP POLICY IF EXISTS platform_feature_flags_admin_access ON public.platform_feature_flags")
        op.execute("ALTER TABLE public.platform_feature_flags NO FORCE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE public.platform_feature_flags DISABLE ROW LEVEL SECURITY")
    op.drop_index("ix_platform_flag_scope", table_name="platform_feature_flags")
    op.drop_index("ix_platform_flag_key_enabled", table_name="platform_feature_flags")
    op.drop_table("platform_feature_flags")
