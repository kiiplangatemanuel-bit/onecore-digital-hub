"""Durable approved AI action queue and organisation support-agent replies."""
from alembic import op
import sqlalchemy as sa

revision = "0092_ai_agent_execution_and_support_ai"
down_revision = "0091_onecore_ai_product_controls"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "onecore_ai_agent_jobs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("agent_run_id", sa.Integer(), nullable=False),
        sa.Column("actor_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("actions", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("status", sa.String(24), nullable=False, server_default="queued"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("result", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("last_error", sa.String(500), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    for name, columns in (
        ("ix_onecore_ai_agent_jobs_org", ["organization_id"]),
        ("ix_onecore_ai_agent_jobs_run", ["agent_run_id"]),
        ("ix_onecore_ai_agent_jobs_actor", ["actor_user_id"]),
        ("ix_onecore_ai_agent_jobs_status", ["status", "available_at"]),
    ):
        op.create_index(name, "onecore_ai_agent_jobs", columns)

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        roles = {"onecore_api"}
        if bind.execute(sa.text("SELECT 1 FROM pg_roles WHERE rolname = 'onecore_ci_runtime'")).first():
            roles.add("onecore_ci_runtime")
        role_list = ", ".join(roles)
        op.execute("ALTER TABLE public.onecore_ai_agent_jobs ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE public.onecore_ai_agent_jobs FORCE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY onecore_ai_worker_api_only ON public.onecore_ai_agent_jobs
            FOR ALL TO {role_list} USING (true) WITH CHECK (true)
        """)
        op.execute(f"GRANT SELECT, INSERT, UPDATE ON TABLE public.onecore_ai_agent_jobs TO {role_list}")
        op.execute(f"GRANT USAGE, SELECT ON SEQUENCE public.onecore_ai_agent_jobs_id_seq TO {role_list}")
        op.execute(f"GRANT SELECT, INSERT, UPDATE ON TABLE public.support_tickets, public.support_messages TO {role_list}")
        op.execute(f"GRANT USAGE, SELECT ON SEQUENCE public.support_tickets_id_seq, public.support_messages_id_seq TO {role_list}")
        op.execute(f"""
            CREATE POLICY support_org_staff_reply ON public.support_messages
            FOR INSERT TO {role_list}
            WITH CHECK (
                is_staff = true
                AND author_user_id = NULLIF(current_setting('app.user_id', true), '')::integer
                AND EXISTS (
                    SELECT 1 FROM public.support_tickets t
                    JOIN public.memberships m
                      ON m.organization_id = t.organization_id
                     AND m.user_id = NULLIF(current_setting('app.user_id', true), '')::integer
                     AND m.is_active = true AND m.role = 'org_admin'
                    WHERE t.id = support_messages.ticket_id
                )
            )
        """)


def downgrade():
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS support_org_staff_reply ON public.support_messages")
        op.execute("DROP POLICY IF EXISTS onecore_ai_worker_api_only ON public.onecore_ai_agent_jobs")
    for name in (
        "ix_onecore_ai_agent_jobs_status", "ix_onecore_ai_agent_jobs_actor",
        "ix_onecore_ai_agent_jobs_run", "ix_onecore_ai_agent_jobs_org",
    ):
        op.drop_index(name, table_name="onecore_ai_agent_jobs")
    op.drop_table("onecore_ai_agent_jobs")
