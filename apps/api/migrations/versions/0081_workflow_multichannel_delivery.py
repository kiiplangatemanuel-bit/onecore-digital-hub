"""Add durable SMS/WhatsApp workflow notification delivery and receipts."""
from alembic import op
import sqlalchemy as sa

revision = "0081_workflow_multichannel_delivery"
down_revision = "0080_sacco_disbursement_general_ledger_link"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "memberships",
        sa.Column(
            "notification_preferences",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("""'{"email": true, "sms": false, "whatsapp": false}'"""),
        ),
    )
    op.create_table(
        "workflow_notification_deliveries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("branch_id", sa.String(100), nullable=True),
        sa.Column("recipient_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("channel", sa.String(16), nullable=False),
        sa.Column("event_key", sa.String(64), nullable=False),
        sa.Column("callback_token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("payload_ciphertext", sa.Text(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="pending"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("provider_message_id", sa.String(255), nullable=False, server_default=""),
        sa.Column("provider_status", sa.String(40), nullable=False, server_default=""),
        sa.Column("provider_updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.String(120), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint(
            "organization_id", "recipient_user_id", "channel", "event_key",
            name="uq_workflow_delivery_org_recipient_channel_event",
        ),
        sa.CheckConstraint("channel IN ('sms', 'whatsapp')", name="ck_workflow_delivery_channel"),
        sa.CheckConstraint(
            "status IN ('pending', 'sending', 'accepted', 'delivered', 'failed', 'cancelled')",
            name="ck_workflow_delivery_status",
        ),
    )
    op.create_index(
        "ix_workflow_delivery_due", "workflow_notification_deliveries",
        ["status", "next_attempt_at", "id"],
    )
    op.create_index(
        "ix_workflow_delivery_org_status", "workflow_notification_deliveries",
        ["organization_id", "status"],
    )
    op.create_index(
        "ix_workflow_notification_deliveries_organization_id",
        "workflow_notification_deliveries", ["organization_id"],
    )
    op.create_index(
        "ix_workflow_notification_deliveries_branch_id",
        "workflow_notification_deliveries", ["branch_id"],
    )
    op.create_index(
        "ix_workflow_notification_deliveries_recipient_user_id",
        "workflow_notification_deliveries", ["recipient_user_id"],
    )

    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    table = "workflow_notification_deliveries"
    op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE public.{table} FORCE ROW LEVEL SECURITY")
    op.execute(f"""
        CREATE POLICY workflow_delivery_api_insert ON public.{table}
        FOR INSERT TO onecore_api
        WITH CHECK (
            organization_id = NULLIF(current_setting('app.organization_id', true), '')::integer
            AND EXISTS (
                SELECT 1 FROM public.memberships m
                WHERE m.organization_id = workflow_notification_deliveries.organization_id
                  AND m.user_id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND m.is_active = true
            )
        )
    """)
    op.execute(f"""
        CREATE POLICY workflow_delivery_api_read ON public.{table}
        FOR SELECT TO onecore_api
        USING (
            organization_id = NULLIF(current_setting('app.organization_id', true), '')::integer
            AND EXISTS (
                SELECT 1 FROM public.memberships m
                WHERE m.organization_id = workflow_notification_deliveries.organization_id
                  AND m.user_id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND m.is_active = true
            )
        )
    """)
    op.execute(f"""
        CREATE POLICY workflow_delivery_callback_read ON public.{table}
        FOR SELECT TO onecore_api
        USING (
            callback_token_hash = NULLIF(current_setting('app.provider_callback_token_hash', true), '')
        )
    """)
    op.execute(f"""
        CREATE POLICY workflow_delivery_callback_update ON public.{table}
        FOR UPDATE TO onecore_api
        USING (
            callback_token_hash = NULLIF(current_setting('app.provider_callback_token_hash', true), '')
        )
        WITH CHECK (
            callback_token_hash = NULLIF(current_setting('app.provider_callback_token_hash', true), '')
        )
    """)
    op.execute(f"""
        CREATE POLICY workflow_delivery_worker_access ON public.{table}
        FOR ALL TO onecore_identity_email_worker
        USING (true)
        WITH CHECK (true)
    """)
    ci_runtime_role = bind.execute(
        sa.text("SELECT 1 FROM pg_roles WHERE rolname = 'onecore_ci_runtime'")
    ).first()
    if ci_runtime_role:
        op.execute(f"""
            CREATE POLICY workflow_delivery_ci_access ON public.{table}
            FOR ALL TO onecore_ci_runtime
            USING (
                organization_id = NULLIF(current_setting('app.organization_id', true), '')::integer
                AND EXISTS (
                    SELECT 1 FROM public.memberships m
                    WHERE m.organization_id = workflow_notification_deliveries.organization_id
                      AND m.user_id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND m.is_active = true
                )
            )
            WITH CHECK (
                organization_id = NULLIF(current_setting('app.organization_id', true), '')::integer
                AND EXISTS (
                    SELECT 1 FROM public.memberships m
                    WHERE m.organization_id = workflow_notification_deliveries.organization_id
                      AND m.user_id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND m.is_active = true
                )
            )
        """)
        op.execute(f"""
            CREATE POLICY workflow_delivery_ci_callback_read ON public.{table}
            FOR SELECT TO onecore_ci_runtime
            USING (
                callback_token_hash = NULLIF(current_setting('app.provider_callback_token_hash', true), '')
            )
        """)
        op.execute(f"""
            CREATE POLICY workflow_delivery_ci_callback_update ON public.{table}
            FOR UPDATE TO onecore_ci_runtime
            USING (
                callback_token_hash = NULLIF(current_setting('app.provider_callback_token_hash', true), '')
            )
            WITH CHECK (
                callback_token_hash = NULLIF(current_setting('app.provider_callback_token_hash', true), '')
            )
        """)
        op.execute(f"GRANT SELECT, INSERT, UPDATE ON TABLE public.{table} TO onecore_ci_runtime")
        op.execute(
            "GRANT USAGE, SELECT ON SEQUENCE public.workflow_notification_deliveries_id_seq "
            "TO onecore_ci_runtime"
        )
    policy_roles = ["onecore_api", "onecore_identity_email_worker"]
    if ci_runtime_role:
        policy_roles.append("onecore_ci_runtime")
    policy_role_sql = ", ".join(policy_roles)
    op.execute(f"""
        CREATE POLICY onecore_branch_scope_restrictive ON public.{table}
        AS RESTRICTIVE FOR ALL TO {policy_role_sql}
        USING (
            branch_id IS NULL
            OR NULLIF(current_setting('app.branch_scope', true), '') = '*'
            OR (
                NULLIF(current_setting('app.branch_scope', true), '') IS NOT NULL
                AND branch_id::text = ANY(string_to_array(current_setting('app.branch_scope', true), ','))
            )
            OR callback_token_hash = NULLIF(current_setting('app.provider_callback_token_hash', true), '')
        )
        WITH CHECK (
            branch_id IS NULL
            OR NULLIF(current_setting('app.branch_scope', true), '') = '*'
            OR (
                NULLIF(current_setting('app.branch_scope', true), '') IS NOT NULL
                AND branch_id::text = ANY(string_to_array(current_setting('app.branch_scope', true), ','))
            )
            OR callback_token_hash = NULLIF(current_setting('app.provider_callback_token_hash', true), '')
        )
    """)
    op.execute(f"""
        GRANT SELECT, INSERT ON TABLE public.{table} TO onecore_api
    """)
    op.execute(f"""
        GRANT UPDATE (provider_message_id, provider_status, provider_updated_at,
                      delivered_at, status, last_error, updated_at)
        ON TABLE public.{table} TO onecore_api
    """)
    op.execute(f"""
        GRANT SELECT ON TABLE public.{table} TO onecore_identity_email_worker
    """)
    op.execute(f"""
        GRANT UPDATE (status, attempts, next_attempt_at, provider_message_id,
                      provider_status, provider_updated_at, delivered_at, last_error, updated_at)
        ON TABLE public.{table} TO onecore_identity_email_worker
    """)
    op.execute(
        "GRANT USAGE, SELECT ON SEQUENCE public.workflow_notification_deliveries_id_seq TO onecore_api"
    )


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for policy in (
            "onecore_branch_scope_restrictive",
            "workflow_delivery_worker_access",
            "workflow_delivery_callback_update",
            "workflow_delivery_callback_read",
            "workflow_delivery_api_read",
            "workflow_delivery_ci_callback_update",
            "workflow_delivery_ci_callback_read",
            "workflow_delivery_ci_access",
            "workflow_delivery_api_insert",
        ):
            op.execute(
                f"DROP POLICY IF EXISTS {policy} ON public.workflow_notification_deliveries"
            )
        op.execute(
            "ALTER TABLE public.workflow_notification_deliveries "
            "NO FORCE ROW LEVEL SECURITY"
        )
        op.execute(
            "ALTER TABLE public.workflow_notification_deliveries "
            "DISABLE ROW LEVEL SECURITY"
        )
        op.execute(
            "REVOKE ALL ON TABLE public.workflow_notification_deliveries "
            "FROM onecore_api, onecore_identity_email_worker"
        )
    op.drop_table("workflow_notification_deliveries")
    op.drop_column("memberships", "notification_preferences")
