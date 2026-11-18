"""Create encrypted retryable support email delivery outbox.

Revision ID: 0112_support_email_outbox
Revises: 0111_support_sla_alerts
"""
import sqlalchemy as sa
from alembic import op

revision = "0112_support_email_outbox"
down_revision = "0111_support_sla_alerts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "support_email_outbox",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("ticket_id", sa.Integer(), sa.ForeignKey("support_tickets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("branch_id", sa.String(length=36), sa.ForeignKey("branches.id"), nullable=True),
        sa.Column("verification_id", sa.Integer(), sa.ForeignKey("support_ticket_verifications.id", ondelete="SET NULL"), nullable=True),
        sa.Column("recipient_email", sa.String(length=320), nullable=False),
        sa.Column("encrypted_payload", sa.Text(), nullable=False),
        sa.Column("event_key", sa.String(length=160), nullable=False, unique=True),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="queued"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("last_error", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("provider_message_id", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_support_email_outbox_ticket_id", "support_email_outbox", ["ticket_id"])
    op.create_index("ix_support_email_outbox_branch_id", "support_email_outbox", ["branch_id"])
    op.create_index("ix_support_email_outbox_verification_id", "support_email_outbox", ["verification_id"])
    op.create_index("ix_support_email_outbox_status", "support_email_outbox", ["status"])
    op.create_index("ix_support_email_outbox_next_attempt_at", "support_email_outbox", ["next_attempt_at"])
    op.create_index("ix_support_email_outbox_status_next_attempt", "support_email_outbox", ["status", "next_attempt_at"])
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        roles = set(bind.execute(sa.text("""
            SELECT rolname FROM pg_roles
            WHERE rolname IN ('onecore_api', 'onecore_ci_runtime')
        """)).scalars().all())
        if "onecore_api" not in roles:
            raise RuntimeError("onecore_api role must exist before support email outbox migration")
        policy_roles = ", ".join('"' + role.replace('"', '""') + '"' for role in sorted(roles))
        op.execute(f"GRANT SELECT, INSERT, UPDATE ON TABLE public.support_email_outbox TO {policy_roles}")
        op.execute(f"GRANT USAGE, SELECT ON SEQUENCE public.support_email_outbox_id_seq TO {policy_roles}")
        op.execute("ALTER TABLE support_email_outbox ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE support_email_outbox FORCE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY support_email_outbox_select ON support_email_outbox
            FOR SELECT TO {policy_roles} USING (
                EXISTS (SELECT 1 FROM users u WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                        AND u.is_active = true AND u.platform_role IN ('root_superadmin','platform_admin'))
            )
        """)
        op.execute(f"""
            CREATE POLICY support_email_outbox_update ON support_email_outbox
            FOR UPDATE TO {policy_roles} USING (
                EXISTS (SELECT 1 FROM users u WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                        AND u.is_active = true AND u.platform_role IN ('root_superadmin','platform_admin'))
            ) WITH CHECK (true)
        """)
        op.execute(f"""
            CREATE POLICY support_email_outbox_insert ON support_email_outbox
            FOR INSERT TO {policy_roles} WITH CHECK (
                EXISTS (SELECT 1 FROM support_tickets t WHERE t.id = support_email_outbox.ticket_id
                    AND (t.guest_token_hash = NULLIF(current_setting('app.support_guest_token_hash', true), '')
                         OR t.created_by_user_id = NULLIF(current_setting('app.user_id', true), '')::integer
                         OR EXISTS (SELECT 1 FROM users u WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                                    AND u.is_active = true AND u.platform_role IN ('root_superadmin','platform_admin'))))
            )
        """)
        op.execute(f"""
            CREATE POLICY onecore_branch_scope_restrictive ON support_email_outbox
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


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        for policy in ("onecore_branch_scope_restrictive", "support_email_outbox_insert",
                       "support_email_outbox_update", "support_email_outbox_select"):
            op.execute(f"DROP POLICY IF EXISTS {policy} ON support_email_outbox")
        op.execute("ALTER TABLE support_email_outbox NO FORCE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE support_email_outbox DISABLE ROW LEVEL SECURITY")
    for name in ("ix_support_email_outbox_status_next_attempt", "ix_support_email_outbox_next_attempt_at",
                 "ix_support_email_outbox_status", "ix_support_email_outbox_verification_id",
                 "ix_support_email_outbox_branch_id", "ix_support_email_outbox_ticket_id"):
        op.drop_index(name, table_name="support_email_outbox")
    op.drop_table("support_email_outbox")
