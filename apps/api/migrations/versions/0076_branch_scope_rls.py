"""Enforce verified membership branch scope with restrictive PostgreSQL RLS policies."""
from alembic import op
import sqlalchemy as sa

revision = "0076_branch_scope_rls"
down_revision = "0075_tenant_permission_matrix"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    runtime_roles = set(bind.execute(sa.text("""
        SELECT rolname FROM pg_roles
        WHERE rolname IN ('onecore_api', 'onecore_ci_runtime')
    """)).scalars().all())
    if "onecore_api" not in runtime_roles:
        raise RuntimeError("onecore_api role must exist before branch RLS migration")
    # CI provisions its NOBYPASSRLS test role before migrations. Production
    # contains only onecore_api, so the production policy stays least-privilege.
    policy_roles = ", ".join('"' + role.replace('"', '""') + '"' for role in sorted(runtime_roles))

    tables = bind.execute(sa.text("""
        SELECT c.relname
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        JOIN pg_attribute a ON a.attrelid = c.oid
        WHERE n.nspname = 'public'
          AND c.relkind IN ('r', 'p')
          AND a.attname = 'branch_id'
          AND a.attnum > 0
          AND NOT a.attisdropped
        ORDER BY c.relname
    """)).scalars().all()

    for table in tables:
        quoted = '"' + table.replace('"', '""') + '"'
        policy = "onecore_branch_scope_restrictive"
        op.execute(f"""
            CREATE POLICY {policy} ON public.{quoted}
            AS RESTRICTIVE FOR ALL TO {policy_roles}
            USING (
                branch_id IS NULL
                OR NULLIF(current_setting('app.branch_scope', true), '') = '*'
                OR (
                    NULLIF(current_setting('app.branch_scope', true), '') IS NOT NULL
                    AND branch_id::text = ANY(
                        string_to_array(current_setting('app.branch_scope', true), ',')
                    )
                )
            )
            WITH CHECK (
                branch_id IS NULL
                OR NULLIF(current_setting('app.branch_scope', true), '') = '*'
                OR (
                    NULLIF(current_setting('app.branch_scope', true), '') IS NOT NULL
                    AND branch_id::text = ANY(
                        string_to_array(current_setting('app.branch_scope', true), ',')
                    )
                )
            )
        """)


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    tables = bind.execute(sa.text("""
        SELECT c.relname
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        JOIN pg_attribute a ON a.attrelid = c.oid
        WHERE n.nspname = 'public'
          AND c.relkind IN ('r', 'p')
          AND a.attname = 'branch_id'
          AND a.attnum > 0
          AND NOT a.attisdropped
    """)).scalars().all()
    for table in tables:
        quoted = '"' + table.replace('"', '""') + '"'
        op.execute(f'DROP POLICY IF EXISTS onecore_branch_scope_restrictive ON public.{quoted}')
