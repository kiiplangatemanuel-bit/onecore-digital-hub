"""Add restrictive branch-scope policies to inventory cost allocation tables."""
from alembic import op
import sqlalchemy as sa

revision = "0149_inventory_cost_allocations_branch_scope"
down_revision = "0148_merge_workflow_inventory_cost_heads"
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
        raise RuntimeError("onecore_api role must exist before inventory branch RLS migration")
    policy_roles = ", ".join(
        '"' + role.replace('"', '""') + '"' for role in sorted(runtime_roles)
    )

    for table in ("inventory_cost_allocations", "inventory_adjustment_cost_allocations"):
        op.execute(f"""
            CREATE POLICY onecore_branch_scope_restrictive
            ON public.{table}
            AS RESTRICTIVE
            FOR ALL TO {policy_roles}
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
    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute(
        "; ".join(f"DROP POLICY IF EXISTS onecore_branch_scope_restrictive ON public.{table}" for table in ("
        "inventory_cost_allocations", "inventory_adjustment_cost_allocations"))
    )
