"""Track and expose safe delivery metadata for project invitations.

The encrypted message payload remains private to the recipient and delivery
worker. CEO/Root Superadmin can inspect only delivery metadata for this
purpose and can cancel a stale pending invitation before issuing a new token.
"""
from alembic import op
import sqlalchemy as sa

revision = "0192_client_invitation_delivery_tracking"
down_revision = "0191_merge_onecore_security_and_corporate_heads"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("corporate_project_client_contacts") as batch:
        batch.add_column(sa.Column("invitation_email_delivery_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_corporate_client_invitation_email_delivery",
            "identity_email_deliveries",
            ["invitation_email_delivery_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch.create_index(
            "ix_corporate_project_client_contacts_invitation_email_delivery_id",
            ["invitation_email_delivery_id"],
        )

    with op.batch_alter_table("identity_email_deliveries") as batch:
        batch.drop_constraint("ck_identity_email_purpose", type_="check")
        batch.create_check_constraint(
            "ck_identity_email_purpose",
            "purpose IN ('email_verification', 'password_reset', 'workflow_assignment', "
            "'workflow_escalation', 'organization_registration', 'payroll_payslip', "
            "'document_lifecycle_reminder', 'client_project_invitation')",
        )

    if op.get_bind().dialect.name == "postgresql":
        # The API role may update provider receipt columns only when the
        # transaction-local verified webhook policy is active.
        op.execute("GRANT UPDATE (provider_delivery_status, delivered_at) ON public.identity_email_deliveries TO onecore_api")
        op.execute("""
            CREATE POLICY identity_email_client_invitation_admin_select
            ON public.identity_email_deliveries
            FOR SELECT TO onecore_api
            USING (
                purpose = 'client_project_invitation'
                AND EXISTS (
                    SELECT 1 FROM public.users u
                    WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND u.platform_role IN ('ceo', 'root_superadmin')
                      AND u.is_active = true
                )
            )
        """)
        op.execute("""
            CREATE POLICY identity_email_client_invitation_admin_cancel
            ON public.identity_email_deliveries
            FOR UPDATE TO onecore_api
            USING (
                purpose = 'client_project_invitation'
                AND status IN ('pending', 'sending')
                AND EXISTS (
                    SELECT 1 FROM public.users u
                    WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND u.platform_role IN ('ceo', 'root_superadmin')
                      AND u.is_active = true
                )
            )
            WITH CHECK (
                purpose = 'client_project_invitation'
                AND status = 'cancelled'
                AND EXISTS (
                    SELECT 1 FROM public.users u
                    WHERE u.id = NULLIF(current_setting('app.user_id', true), '')::integer
                      AND u.platform_role IN ('ceo', 'root_superadmin')
                      AND u.is_active = true
                )
            )
        """)
        # The Resend/Svix signature is verified in the API before it sets this
        # transaction-local flag. It grants callback access only to provider
        # receipt fields for supported transactional-email purposes.
        op.execute("""
            CREATE POLICY identity_email_provider_callback_select
            ON public.identity_email_deliveries
            FOR SELECT TO onecore_api
            USING (
                current_setting('app.identity_email_provider_callback_verified', true) = 'true'
                AND purpose IN ('payroll_payslip', 'workflow_assignment', 'workflow_escalation',
                                'document_lifecycle_reminder', 'client_project_invitation')
            )
        """)
        op.execute("""
            CREATE POLICY identity_email_provider_callback_update
            ON public.identity_email_deliveries
            FOR UPDATE TO onecore_api
            USING (
                current_setting('app.identity_email_provider_callback_verified', true) = 'true'
                AND purpose IN ('payroll_payslip', 'workflow_assignment', 'workflow_escalation',
                                'document_lifecycle_reminder', 'client_project_invitation')
            )
            WITH CHECK (
                current_setting('app.identity_email_provider_callback_verified', true) = 'true'
                AND purpose IN ('payroll_payslip', 'workflow_assignment', 'workflow_escalation',
                                'document_lifecycle_reminder', 'client_project_invitation')
            )
        """)


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("REVOKE UPDATE (provider_delivery_status, delivered_at) ON public.identity_email_deliveries FROM onecore_api")
        op.execute("DROP POLICY IF EXISTS identity_email_provider_callback_update ON public.identity_email_deliveries")
        op.execute("DROP POLICY IF EXISTS identity_email_provider_callback_select ON public.identity_email_deliveries")
        op.execute("DROP POLICY IF EXISTS identity_email_client_invitation_admin_cancel ON public.identity_email_deliveries")
        op.execute("DROP POLICY IF EXISTS identity_email_client_invitation_admin_select ON public.identity_email_deliveries")
    with op.batch_alter_table("identity_email_deliveries") as batch:
        batch.drop_constraint("ck_identity_email_purpose", type_="check")
        batch.create_check_constraint(
            "ck_identity_email_purpose",
            "purpose IN ('email_verification', 'password_reset', 'workflow_assignment', "
            "'workflow_escalation', 'organization_registration', 'payroll_payslip', "
            "'document_lifecycle_reminder')",
        )
    with op.batch_alter_table("corporate_project_client_contacts") as batch:
        batch.drop_index("ix_corporate_project_client_contacts_invitation_email_delivery_id")
        batch.drop_constraint("fk_corporate_client_invitation_email_delivery", type_="foreignkey")
        batch.drop_column("invitation_email_delivery_id")
