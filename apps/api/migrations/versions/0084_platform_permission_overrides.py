"""Persist audited per-user platform permission overrides."""
from alembic import op
import sqlalchemy as sa

revision = "0084_platform_permission_overrides"
down_revision = "0083_merge_workflow_sacco"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "platform_permission_overrides",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("permission", sa.String(length=120), nullable=False),
        sa.Column("effect", sa.String(length=12), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("granted_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", "permission", name="uq_platform_permission_override_user_permission"),
        sa.CheckConstraint("effect IN ('grant', 'revoke')", name="ck_platform_permission_override_effect"),
    )
    op.create_index("ix_platform_permission_override_user", "platform_permission_overrides", ["user_id"])

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("ALTER TABLE public.platform_permission_overrides ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE public.platform_permission_overrides FORCE ROW LEVEL SECURITY")
        op.execute("""
            CREATE POLICY platform_permission_override_read
            ON public.platform_permission_overrides
            FOR SELECT
            USING (
                user_id = NULLIF(current_setting('app.user_id', true), '')::integer
                OR EXISTS (
                    SELECT 1 FROM public.users actor
                    WHERE actor.id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND actor.platform_role = 'root_superadmin'
                      AND actor.is_active = true
                )
            )
        """)
        op.execute("""
            CREATE POLICY platform_permission_override_root_write
            ON public.platform_permission_overrides
            FOR ALL
            USING (
                EXISTS (
                    SELECT 1 FROM public.users actor
                    WHERE actor.id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND actor.platform_role = 'root_superadmin'
                      AND actor.is_active = true
                )
            )
            WITH CHECK (
                EXISTS (
                    SELECT 1 FROM public.users actor
                    WHERE actor.id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND actor.platform_role = 'root_superadmin'
                      AND actor.is_active = true
                )
            )
        """)
        op.execute("""
            DO $permission_grants$
            BEGIN
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'onecore_api') THEN
                    GRANT SELECT, INSERT, UPDATE, DELETE
                        ON TABLE public.platform_permission_overrides TO onecore_api;
                    GRANT USAGE, SELECT
                        ON SEQUENCE public.platform_permission_overrides_id_seq TO onecore_api;
                END IF;
            END
            $permission_grants$
        """)


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS platform_permission_override_root_write ON public.platform_permission_overrides")
        op.execute("DROP POLICY IF EXISTS platform_permission_override_read ON public.platform_permission_overrides")
        op.execute("ALTER TABLE public.platform_permission_overrides NO FORCE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE public.platform_permission_overrides DISABLE ROW LEVEL SECURITY")
    op.drop_index("ix_platform_permission_override_user", table_name="platform_permission_overrides")
    op.drop_table("platform_permission_overrides")
