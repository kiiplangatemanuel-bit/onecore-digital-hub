"""Permit project-scoped client invitation emails in the identity outbox."""

from alembic import op

revision = "0164_project_client_email_purpose"
down_revision = "0163_client_project_portal"
branch_labels = None
depends_on = None

_ALLOWED_PURPOSES = (
    "'email_verification', 'password_reset', 'workflow_assignment', "
    "'workflow_escalation', 'organization_registration', "
    "'project_client_invitation', 'payroll_payslip', 'document_lifecycle_reminder'"
)


def upgrade():
    with op.batch_alter_table("identity_email_deliveries") as batch_op:
        batch_op.drop_constraint("ck_identity_email_purpose", type_="check")
        batch_op.create_check_constraint(
            "ck_identity_email_purpose",
            f"purpose IN ({_ALLOWED_PURPOSES})",
        )


def downgrade():
    with op.batch_alter_table("identity_email_deliveries") as batch_op:
        batch_op.drop_constraint("ck_identity_email_purpose", type_="check")
        batch_op.create_check_constraint(
            "ck_identity_email_purpose",
            "purpose IN ('email_verification', 'password_reset', 'workflow_assignment', "
            "'workflow_escalation', 'organization_registration', 'payroll_payslip', "
            "'document_lifecycle_reminder')",
        )
