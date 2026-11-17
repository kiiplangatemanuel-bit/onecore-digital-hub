"""Enforce branch scope for POS refunds through their parent return.

Revision ID: 0097_pos_refund_branch_scope
Revises: 0096_pos_refund_provider_reference_unique
Create Date: 2026-11-17
"""
from alembic import op
import sqlalchemy as sa

revision = "0097_pos_refund_branch_scope"
down_revision = "0096_pos_refund_provider_reference_unique"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    roles = set(bind.execute(sa.text("""
        SELECT rolname FROM pg_roles
        WHERE rolname IN ('onecore_api', 'onecore_ci_runtime')
    """)).scalars().all())
    if "onecore_api" not in roles:
        raise RuntimeError("onecore_api role must exist before POS refund branch RLS migration")
    policy_roles = ", ".join('"' + role.replace('"', '""') + '"' for role in sorted(roles))
    op.execute(f"""
        CREATE POLICY onecore_pos_refund_branch_scope
        ON public.pos_refunds AS RESTRICTIVE
        FOR ALL TO {policy_roles}
        USING (
            EXISTS (
                SELECT 1
                FROM public.pos_returns r
                WHERE r.id = pos_refunds.return_id
                  AND r.organization_id = pos_refunds.organization_id
                  AND (
                    NULLIF(current_setting('app.branch_scope', true), '') = '*'
                    OR (
                      NULLIF(current_setting('app.branch_scope', true), '') IS NOT NULL
                      AND r.branch_id::text = ANY (
                        string_to_array(current_setting('app.branch_scope', true), ',')
                      )
                    )
                  )
            )
        )
        WITH CHECK (
            EXISTS (
                SELECT 1
                FROM pos_returns r
                WHERE r.id = pos_refunds.return_id
                  AND r.organization_id = pos_refunds.organization_id
                  AND (
                    NULLIF(current_setting('app.branch_scope', true), '') = '*'
                    OR (
                      NULLIF(current_setting('app.branch_scope', true), '') IS NOT NULL
                      AND r.branch_id::text = ANY (
                        string_to_array(current_setting('app.branch_scope', true), ',')
                      )
                    )
                  )
            )
        )
    """)


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS onecore_pos_refund_branch_scope ON pos_refunds")
