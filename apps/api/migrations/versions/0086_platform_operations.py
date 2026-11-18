"""Create platform maintenance windows and incident records."""
from alembic import op
import sqlalchemy as sa

revision = "0086_platform_operations"
down_revision = "0085_platform_feature_flags"
branch_labels = None
depends_on = None


def _rls(table: str, policy: str, roles: str):
    op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE public.{table} FORCE ROW LEVEL SECURITY")
    op.execute(f"""
        CREATE POLICY {policy} ON public.{table}
        FOR ALL
        USING (EXISTS (
            SELECT 1 FROM public.users actor
            WHERE actor.id = NULLIF(current_setting('app.user_id', true), '')::integer
              AND actor.is_active = true
              AND actor.platform_role IN ({roles})
        ))
        WITH CHECK (EXISTS (
            SELECT 1 FROM public.users actor
            WHERE actor.id = NULLIF(current_setting('app.user_id', true), '')::integer
              AND actor.is_active = true
              AND actor.platform_role IN ({roles})
        ))
    """)
    op.execute(f"""
        DO $platform_operations_grants$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'onecore_api') THEN
                GRANT SELECT, INSERT, UPDATE ON TABLE public.{table} TO onecore_api;
                GRANT USAGE, SELECT ON SEQUENCE public.{table}_id_seq TO onecore_api;
            END IF;
        END
        $platform_operations_grants$
    """)


def upgrade():
    op.create_table(
        "platform_maintenance_windows",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(180), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("mode", sa.String(32), nullable=False, server_default="announcement_only"),
        sa.Column("status", sa.String(24), nullable=False, server_default="draft"),
        sa.Column("scope", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("timezone", sa.String(80), nullable=False, server_default="Africa/Nairobi"),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("requires_approval", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("approved_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("mode IN ('announcement_only','partial_restriction','read_only','api_maintenance','worker_maintenance','database_maintenance','full_restriction')", name="ck_platform_maintenance_mode"),
        sa.CheckConstraint("status IN ('draft','pending_approval','scheduled','active','completed','cancelled')", name="ck_platform_maintenance_status"),
        sa.CheckConstraint("ends_at > starts_at", name="ck_platform_maintenance_time_range"),
    )
    op.create_index("ix_platform_maintenance_status_start", "platform_maintenance_windows", ["status", "starts_at"])

    op.create_table(
        "platform_incidents",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("incident_key", sa.String(32), nullable=False, unique=True),
        sa.Column("title", sa.String(180), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("severity", sa.String(8), nullable=False, server_default="SEV-3"),
        sa.Column("status", sa.String(20), nullable=False, server_default="open"),
        sa.Column("impact", sa.Text(), nullable=False, server_default=""),
        sa.Column("affected_services", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("incident_commander_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("technical_owner_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("communications_owner_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("timeline", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("root_cause", sa.Text(), nullable=False, server_default=""),
        sa.Column("resolution", sa.Text(), nullable=False, server_default=""),
        sa.Column("corrective_actions", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("created_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("severity IN ('SEV-1','SEV-2','SEV-3','SEV-4')", name="ck_platform_incident_severity"),
        sa.CheckConstraint("status IN ('open','investigating','mitigated','resolved','closed')", name="ck_platform_incident_status"),
    )
    op.create_index("ix_platform_incident_status_severity", "platform_incidents", ["status", "severity"])
    op.create_index("ix_platform_incident_opened", "platform_incidents", ["opened_at"])

    if op.get_bind().dialect.name == "postgresql":
        _rls("platform_maintenance_windows", "platform_maintenance_admin_access", "'root_superadmin', 'platform_admin', 'maintenance_admin'")
        _rls("platform_incidents", "platform_incident_admin_access", "'root_superadmin', 'platform_admin', 'incident_commander'")


def downgrade():
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS platform_incident_admin_access ON public.platform_incidents")
        op.execute("ALTER TABLE public.platform_incidents NO FORCE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE public.platform_incidents DISABLE ROW LEVEL SECURITY")
        op.execute("DROP POLICY IF EXISTS platform_maintenance_admin_access ON public.platform_maintenance_windows")
        op.execute("ALTER TABLE public.platform_maintenance_windows NO FORCE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE public.platform_maintenance_windows DISABLE ROW LEVEL SECURITY")
    op.drop_index("ix_platform_incident_opened", table_name="platform_incidents")
    op.drop_index("ix_platform_incident_status_severity", table_name="platform_incidents")
    op.drop_table("platform_incidents")
    op.drop_index("ix_platform_maintenance_status_start", table_name="platform_maintenance_windows")
    op.drop_table("platform_maintenance_windows")
