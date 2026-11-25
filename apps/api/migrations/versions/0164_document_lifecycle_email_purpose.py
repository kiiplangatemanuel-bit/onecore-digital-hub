"""Permit document lifecycle reminder deliveries in the encrypted identity outbox."""

from alembic import op

revision = "0164_document_lifecycle_email_purpose"
down_revision = "0163_hr_onboarding_document_rls"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("identity_email_deliveries") as batch:
        batch.drop_constraint("ck_identity_email_purpose", type_="check")
        batch.create_check_constraint(
            "ck_identity_email_purpose",
            "purpose IN ('email_verification', 'password_reset', 'workflow_assignment', "
            "'workflow_escalation', 'organization_registration', 'payroll_payslip', "
            "'document_lifecycle_reminder')",
        )


def downgrade():
    with op.batch_alter_table("identity_email_deliveries") as batch:
        batch.drop_constraint("ck_identity_email_purpose", type_="check")
        batch.create_check_constraint(
            "ck_identity_email_purpose",
            "purpose IN ('email_verification', 'password_reset', 'workflow_assignment', "
            "'workflow_escalation', 'organization_registration', 'payroll_payslip')",
        )
