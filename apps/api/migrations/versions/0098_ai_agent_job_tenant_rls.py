"""Restrict AI agent job rows to the verified tenant or trusted worker context.

Revision ID: 0098_ai_agent_job_tenant_rls
Revises: 0097_pos_refund_branch_scope
"""
from alembic import op
import sqlalchemy as sa

revision = "0098_ai_agent_job_tenant_rls"
down_revision = "0097_pos_refund_branch_scope"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    roles = {"onecore_api"}
    if bind.execute(sa.text(
        "SELECT 1 FROM pg_roles WHERE rolname = 'onecore_ci_runtime'"
    )).first():
        roles.add("onecore_ci_runtime")
    role_list = ", ".join(sorted(roles))

    op.execute(
        "DROP POLICY IF EXISTS onecore_ai_worker_api_only "
        "ON public.onecore_ai_agent_jobs"
    )
    op.execute(f"""
        CREATE POLICY onecore_ai_worker_api_only
        ON public.onecore_ai_agent_jobs
        FOR ALL TO {role_list}
        USING (
            current_setting('app.ai_worker', true) = 'true'
            OR organization_id =
               NULLIF(current_setting('app.organization_id', true), '')::integer
        )
        WITH CHECK (
            current_setting('app.ai_worker', true) = 'true'
            OR organization_id =
               NULLIF(current_setting('app.organization_id', true), '')::integer
        )
    """)


def downgrade():
    # Deliberately refuse to restore the former USING (true) / WITH CHECK (true)
    # policy. That policy grants broad access to every AI job row and would
    # undo the tenant-isolation security fix during rollback.
    raise RuntimeError(
        "Refusing to downgrade AI job RLS to a permissive policy; "
        "restore a reviewed tenant-scoped policy manually instead."
    )
