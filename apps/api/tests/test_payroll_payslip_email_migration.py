from pathlib import Path


def test_payroll_payslip_email_migration_extends_encrypted_outbox_safely():
    migration = Path(__file__).parents[1] / "migrations" / "versions" / "0131_payroll_payslip_email.py"
    source = migration.read_text()

    assert 'revision = "0131_payroll_payslip_email"' in source
    assert 'down_revision = "0130_public_support_audit_rls"' in source
    assert "identity_email_payroll_hr_select" in source
    assert "identity_email_payroll_hr_insert" in source
    assert "purpose = 'payroll_payslip'" in source
    assert "hr_membership.is_active = true" in source
    assert "employee_membership.is_active = true" in source
