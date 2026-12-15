"""Restrict AI agent queue rows to verified tenants or trusted worker context.

Revision ID: 0094_ai_agent_job_tenant_rls
Revises: 0093_merge_onecore_release_heads
"""
from alembic import op
import sqlalchemy as sa

revision = "0094_ai_agent_job_tenant_rls"
down_revision = "0093_merge_onecore_release_heads"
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
    role_list = ", ".join('"' + role.replace('"', '""') + '"' for role in sorted(roles))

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
    # This migration replaced a permissive policy with a tenant-scoped policy.
    # Keep the stricter policy in place during downgrade rather than restoring
    # the unsafe predecessor. The upgrade is idempotent and will reassert the
    # same reviewed policy if the revision is applied again.
    if op.get_bind().dialect.name != "postgresql":
        return
    return
