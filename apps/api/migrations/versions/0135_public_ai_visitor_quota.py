"""Persist anonymous public AI visitor message allowances.

Revision ID: 0135_public_ai_visitor_quota
Revises: 0134_merge_support_runtime_grant_heads
"""
import sqlalchemy as sa
from alembic import op

revision = "0135_public_ai_visitor_quota"
down_revision = "0134_merge_support_runtime_grant_heads"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "public_ai_visitors",
        sa.Column("visitor_hash", sa.String(length=64), primary_key=True),
        sa.Column("messages_used", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("messages_used >= 0 AND messages_used <= 2", name="ck_public_ai_visitors_messages_used"),
    )
    op.create_index("ix_public_ai_visitors_updated_at", "public_ai_visitors", ["updated_at"])
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        roles = set(bind.execute(sa.text("""
            SELECT rolname FROM pg_roles
            WHERE rolname IN ('onecore_api', 'onecore_ci_runtime')
        """)).scalars().all())
        if "onecore_api" not in roles:
            raise RuntimeError("onecore_api role must exist before public AI visitor quota migration")
        policy_roles = ", ".join('"' + role.replace('"', '""') + '"' for role in sorted(roles))
        op.execute(f"GRANT SELECT, INSERT, UPDATE ON TABLE public.public_ai_visitors TO {policy_roles}")
        # This table contains only pseudonymous quota counters; no tenant or user data.
        op.execute("ALTER TABLE public_ai_visitors ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE public_ai_visitors FORCE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY public_ai_visitors_api_access ON public_ai_visitors
            FOR ALL TO {policy_roles}
            USING (true)
            WITH CHECK (true)
        """)


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS public_ai_visitors_api_access ON public_ai_visitors")
        op.execute("ALTER TABLE public_ai_visitors NO FORCE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE public_ai_visitors DISABLE ROW LEVEL SECURITY")
    op.drop_index("ix_public_ai_visitors_updated_at", table_name="public_ai_visitors")
    op.drop_table("public_ai_visitors")
