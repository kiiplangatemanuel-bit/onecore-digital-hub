"""Allow HR to queue and inspect encrypted employee payslip email deliveries.

Revision ID: 0131_payroll_payslip_email
Revises: 0130_public_support_audit_rls
"""
from alembic import op


revision = "0131_payroll_payslip_email"
down_revision = "0136_ai_usage_control_read_policies"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    op.drop_constraint("ck_identity_email_purpose", "identity_email_deliveries", type_="check")
    op.create_check_constraint(
        "ck_identity_email_purpose",
        "identity_email_deliveries",
        "purpose IN ('email_verification', 'password_reset', 'workflow_assignment', 'workflow_escalation', 'organization_registration', 'payroll_payslip')",
    )
    op.execute("""
        CREATE POLICY identity_email_payroll_hr_select
        ON public.identity_email_deliveries
        FOR SELECT TO onecore_api
        USING (
            purpose = 'payroll_payslip'
            AND EXISTS (
                SELECT 1
                FROM public.memberships hr_membership
                JOIN public.users hr_user ON hr_user.id = hr_membership.user_id
                JOIN public.users employee_user ON employee_user.id = identity_email_deliveries.user_id
                JOIN public.memberships employee_membership
                  ON employee_membership.user_id = employee_user.id
                 AND employee_membership.organization_id = hr_membership.organization_id
                 AND employee_membership.is_active = true
                JOIN public.hr_employees employee
                  ON employee.organization_id = hr_membership.organization_id
                 AND lower(employee.email) = lower(employee_user.email)
                WHERE hr_membership.user_id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND hr_membership.is_active = true
                  AND lower(hr_membership.role) IN ('org_admin', 'hr_admin', 'hr_manager', 'payroll_manager')
                  AND hr_user.is_active = true
            )
        )
    """)
    op.execute("""
        CREATE POLICY identity_email_payroll_hr_insert
        ON public.identity_email_deliveries
        FOR INSERT TO onecore_api
        WITH CHECK (
            purpose = 'payroll_payslip'
            AND EXISTS (
                SELECT 1
                FROM public.memberships hr_membership
                JOIN public.users hr_user ON hr_user.id = hr_membership.user_id
                JOIN public.users employee_user ON employee_user.id = identity_email_deliveries.user_id
                JOIN public.memberships employee_membership
                  ON employee_membership.user_id = employee_user.id
                 AND employee_membership.organization_id = hr_membership.organization_id
                 AND employee_membership.is_active = true
                JOIN public.hr_employees employee
                  ON employee.organization_id = hr_membership.organization_id
                 AND lower(employee.email) = lower(employee_user.email)
                WHERE hr_membership.user_id = NULLIF(current_setting('app.user_id', true), '')::integer
                  AND hr_membership.is_active = true
                  AND lower(hr_membership.role) IN ('org_admin', 'hr_admin', 'hr_manager', 'payroll_manager')
                  AND hr_user.is_active = true
            )
        )
    """)


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute("DROP POLICY IF EXISTS identity_email_payroll_hr_insert ON public.identity_email_deliveries")
    op.execute("DROP POLICY IF EXISTS identity_email_payroll_hr_select ON public.identity_email_deliveries")
    op.drop_constraint("ck_identity_email_purpose", "identity_email_deliveries", type_="check")
    op.create_check_constraint(
        "ck_identity_email_purpose",
        "identity_email_deliveries",
        "purpose IN ('email_verification', 'password_reset', 'workflow_assignment', 'workflow_escalation', 'organization_registration')",
    )
