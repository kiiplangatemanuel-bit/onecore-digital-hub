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
    op.add_column(
        "corporate_project_client_contacts",
        sa.Column("invitation_email_delivery_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_corporate_client_invitation_email_delivery",
        "corporate_project_client_contacts",
        "identity_email_deliveries",
        ["invitation_email_delivery_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_corporate_project_client_contacts_invitation_email_delivery_id",
        "corporate_project_client_contacts",
        ["invitation_email_delivery_id"],
    )

    op.drop_constraint("ck_identity_email_purpose", "identity_email_deliveries", type_="check")
    op.create_check_constraint(
        "ck_identity_email_purpose",
        "identity_email_deliveries",
        "purpose IN ('email_verification', 'password_reset', 'workflow_assignment', "
        "'workflow_escalation', 'organization_registration', 'payroll_payslip', "
        "'document_lifecycle_reminder', 'client_project_invitation')",
    )

    if op.get_bind().dialect.name == "postgresql":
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


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS identity_email_client_invitation_admin_cancel ON public.identity_email_deliveries")
        op.execute("DROP POLICY IF EXISTS identity_email_client_invitation_admin_select ON public.identity_email_deliveries")
    op.drop_constraint("ck_identity_email_purpose", "identity_email_deliveries", type_="check")
    op.create_check_constraint(
        "ck_identity_email_purpose",
        "identity_email_deliveries",
        "purpose IN ('email_verification', 'password_reset', 'workflow_assignment', "
        "'workflow_escalation', 'organization_registration', 'payroll_payslip', "
        "'document_lifecycle_reminder')",
    )
    op.drop_index(
        "ix_corporate_project_client_contacts_invitation_email_delivery_id",
        table_name="corporate_project_client_contacts",
    )
    op.drop_constraint(
        "fk_corporate_client_invitation_email_delivery",
        "corporate_project_client_contacts",
        type_="foreignkey",
    )
    op.drop_column("corporate_project_client_contacts", "invitation_email_delivery_id")
