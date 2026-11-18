"""Add affected module/branch fields and enforce support branch isolation.

Revision ID: 0110_support_module_branch_scope
Revises: 0109_support_feedback_reopen
"""
import sqlalchemy as sa
from alembic import op

revision = "0110_support_module_branch_scope"
down_revision = "0109_support_feedback_reopen"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("support_tickets", sa.Column("branch_id", sa.String(length=36),
        sa.ForeignKey("branches.id"), nullable=True))
    op.add_column("support_tickets", sa.Column("module_key", sa.String(length=60), nullable=True))
    op.add_column("support_ticket_verifications", sa.Column("branch_id", sa.String(length=36), sa.ForeignKey("branches.id"), nullable=True))
    op.create_index("ix_support_ticket_verifications_branch_id", "support_ticket_verifications", ["branch_id"])
    op.create_index("ix_support_tickets_branch_id", "support_tickets", ["branch_id"])
    op.create_index("ix_support_tickets_module_key", "support_tickets", ["module_key"])
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        roles = set(bind.execute(sa.text("""
            SELECT rolname FROM pg_roles
            WHERE rolname IN ('onecore_api', 'onecore_ci_runtime')
        """)).scalars().all())
        if "onecore_api" not in roles:
            raise RuntimeError("onecore_api role must exist before support branch RLS migration")
        policy_roles = ", ".join('"' + role.replace('"', '""') + '"' for role in sorted(roles))
        branch_predicate = """
            branch_id IS NULL
            OR NULLIF(current_setting('app.branch_scope', true), '') = '*'
            OR (
                NULLIF(current_setting('app.branch_scope', true), '') IS NOT NULL
                AND branch_id::text = ANY(string_to_array(current_setting('app.branch_scope', true), ','))
            )
        """
        op.execute(f"""
            CREATE POLICY onecore_branch_scope_restrictive ON public.support_tickets
            AS RESTRICTIVE FOR ALL TO {policy_roles}
            USING ({branch_predicate})
            WITH CHECK ({branch_predicate})
        """)
        op.execute(f"""
            CREATE POLICY onecore_branch_scope_restrictive ON public.support_ticket_verifications
            AS RESTRICTIVE FOR ALL TO {policy_roles}
            USING (
                branch_id IS NULL
                OR NULLIF(current_setting('app.branch_scope', true), '') = '*'
                OR (NULLIF(current_setting('app.branch_scope', true), '') IS NOT NULL
                    AND branch_id::text = ANY(string_to_array(current_setting('app.branch_scope', true), ',')))
            )
            WITH CHECK (
                branch_id IS NULL
                OR NULLIF(current_setting('app.branch_scope', true), '') = '*'
                OR (NULLIF(current_setting('app.branch_scope', true), '') IS NOT NULL
                    AND branch_id::text = ANY(string_to_array(current_setting('app.branch_scope', true), ',')))
            )
        """)
        for table in ("support_ticket_events", "support_notifications"):
            op.execute(f"""
                CREATE POLICY onecore_branch_scope_restrictive ON public.{table}
                AS RESTRICTIVE FOR ALL TO {policy_roles}
                USING (
                    EXISTS (SELECT 1 FROM support_tickets t WHERE t.id = {table}.ticket_id
                        AND (t.branch_id IS NULL
                          OR NULLIF(current_setting('app.branch_scope', true), '') = '*'
                          OR (NULLIF(current_setting('app.branch_scope', true), '') IS NOT NULL
                              AND t.branch_id::text = ANY(string_to_array(current_setting('app.branch_scope', true), ',')))))
                )
                WITH CHECK (
                    EXISTS (SELECT 1 FROM support_tickets t WHERE t.id = {table}.ticket_id
                        AND (t.branch_id IS NULL
                          OR NULLIF(current_setting('app.branch_scope', true), '') = '*'
                          OR (NULLIF(current_setting('app.branch_scope', true), '') IS NOT NULL
                              AND t.branch_id::text = ANY(string_to_array(current_setting('app.branch_scope', true), ',')))))
                )
            """)


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        for table in ("support_ticket_events", "support_ticket_verifications", "support_notifications", "support_tickets"):
            op.execute(f"DROP POLICY IF EXISTS onecore_branch_scope_restrictive ON public.{table}")
    op.drop_index("ix_support_ticket_verifications_branch_id", table_name="support_ticket_verifications")
    op.drop_column("support_ticket_verifications", "branch_id")
    op.drop_index("ix_support_tickets_module_key", table_name="support_tickets")
    op.drop_index("ix_support_tickets_branch_id", table_name="support_tickets")
    op.drop_column("support_tickets", "module_key")
    op.drop_column("support_tickets", "branch_id")
