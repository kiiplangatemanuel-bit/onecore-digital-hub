import pytest
from types import SimpleNamespace


@pytest.fixture(autouse=True)
def _runtime_role_settings(monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setenv("ONECORE_DATABASE_RUNTIME_ROLE", "onecore_api")


class _Result:
    def __init__(self, row=None, rows=None, scalar=None):
        self.row = row
        self.rows = rows or []
        self.scalar = scalar

    def scalar_one(self):
        return self.scalar

    def mappings(self):
        return self

    def one_or_none(self):
        return self.row

    def all(self):
        return self.rows


class _Connection:
    def __init__(self, role, tables, audit_insert_policy=True, audit_immutability_trigger=True,
                 audit_trigger_mode="O", branch_policy_gaps=None):
        self.role = role
        self.tables = tables
        self.audit_insert_policy = audit_insert_policy
        self.audit_immutability_trigger = audit_immutability_trigger
        self.audit_trigger_mode = audit_trigger_mode
        self.branch_policy_gaps = branch_policy_gaps or []
        self.dialect = SimpleNamespace(name="postgresql")

    def execute(self, statement):
        sql = str(statement)
        if "SET LOCAL ROLE" in sql:
            return _Result()
        if "SELECT current_user" in sql and "FROM pg_roles" not in sql:
            return _Result(scalar="onecore_api")
        if "audit_event_insert" in sql:
            return _Result(scalar=self.audit_insert_policy)
        if "trg_audit_events_immutable" in sql:
            return _Result(scalar=(self.audit_immutability_trigger and self.audit_trigger_mode in {"O", "A"}))
        if "FROM pg_roles" in sql:
            return _Result(row=self.role)
        if "onecore_branch_scope_restrictive" in sql:
            return _Result(rows=self.branch_policy_gaps)
        return _Result(rows=self.tables)


def _tables():
    names = (
        "portal_workflow_records", "support_tickets", "support_messages",
        "support_attachments", "support_ticket_verifications", "support_ticket_events", "support_notifications", "support_email_outbox", "workflow_notification_deliveries", "developer_api_keys", "developer_api_key_usages",
        "memberships", "audit_events", "mpesa_payment_intents",
        "mpesa_refund_intents", "mpesa_settlement_batches", "mpesa_settlement_lines",
        "procurement_settlements", "crm_campaign_deliveries",
        "developer_webhook_endpoints", "developer_webhook_deliveries",
        "records", "branches", "inventory_products", "inventory_stock_movements",
        "accounting_accounts", "accounting_journals", "accounting_journal_lines",
        "crm_contacts", "crm_leads", "procurement_suppliers",
        "procurement_purchase_orders", "pos_shifts", "pos_sales",
        "school_classes", "school_learners", "education_academic_years", "education_semesters", "education_units", "education_curricula", "education_curriculum_units", "education_unit_prerequisites", "education_lecturer_assignments", "education_course_registrations", "education_attendance_sessions", "education_attendance_records", "education_progression_records", "education_fee_structures", "education_fee_structure_lines", "education_fee_payments",  "education_departments", "education_programmes", "education_applicants", "education_students", "education_applicant_documents", "accounting_invoices", "sacco_members",
        "sacco_financial_transactions", "sacco_ledger_entries", "sacco_loan_products",
        "sacco_loan_applications", "sacco_loan_guarantors", "sacco_loan_collateral",
        "sacco_loan_installments", "sacco_loan_repayments",
        "sacco_loan_repayment_allocations", "sacco_loan_repayment_journal_lines",
        "status_alert_deliveries",
        "education_departments", "education_programmes", "education_applicants", "education_students",
    "education_academic_years", "education_semesters", "education_units", "education_curricula", "education_curriculum_units", "education_unit_prerequisites", "education_lecturer_assignments", "education_course_registrations", "education_attendance_sessions", "education_attendance_records", "education_progression_records", "education_fee_structures", "education_fee_structure_lines", "education_fee_payments", 
    "hr_employees", "hr_leave_requests", "hr_attendance_records", "hr_job_offers", "hr_workforce_records",
        "hr_interviews", "hr_interview_panelists", "hr_interview_evaluations",
        "hr_interview_evaluation_scores", "hr_onboarding_tasks", "hr_job_offers",
        "payroll_rule_sets", "payroll_runs", "payroll_payslips",
        "payroll_accounting_mappings", "payroll_accounting_links",
        "payroll_adjustments", "payroll_payment_batches",
        "payroll_payment_batch_items", "payroll_bank_statement_lines",
        "accounting_fx_rates", "accounting_fx_postings",
        "accounting_fx_revaluations", "accounting_fx_settlements",
        "payroll_statutory_batches", "user_sessions", "portal_authorization_assurance",
        "platform_products", "platform_modules", "platform_global_configs", "tenant_entitlements",
        "subscription_plans", "organization_subscriptions", "subscription_payments", "subscription_change_requests", "organization_registration_orders", "managed_files", "managed_file_shares", "managed_file_versions",
        "organization_role_permissions", "membership_permission_overrides",
        "users", "organizations", "notice_dismissals", "email_verifications",
        "portal_authorization_codes", "password_reset_tokens", "user_mfa_factors",
        "mfa_recovery_codes", "mfa_challenges", "identity_email_deliveries",
    )
    from app.core.database import Base
    names = tuple(sorted(set(names) | {
        table_name for table_name, table in Base.metadata.tables.items()
        if "organization_id" in table.c
    }))
    return [
        {"relname": name, "rls_enabled": True, "rls_forced": True, "has_policy": True}
        for name in names
    ]


def test_production_database_boundary_accepts_nobypassrls_role_and_forced_policies():
    from app.main import _verify_rls_database_boundary
    _verify_rls_database_boundary(_Connection(
        {"role_name": "onecore_api", "is_superuser": False, "bypasses_rls": False}, _tables()
    ))


def test_production_readiness_rejects_branch_owned_tables_without_restrictive_scope_policy():
    from app.main import _verify_rls_database_boundary

    with pytest.raises(RuntimeError, match="Branch RLS policies are missing"):
        _verify_rls_database_boundary(_Connection(
            {"role_name": "onecore_api", "is_superuser": False, "bypasses_rls": False},
            _tables(),
            branch_policy_gaps=[{"relname": "payroll_runs"}],
        ))


def test_production_readiness_rejects_missing_audit_insert_policy():
    from app.main import _verify_rls_database_boundary
    with pytest.raises(RuntimeError, match="audit_events INSERT RLS policy"):
        _verify_rls_database_boundary(_Connection(
            {"role_name": "onecore_api", "is_superuser": False, "bypasses_rls": False},
            _tables(), audit_insert_policy=False,
        ))


def test_production_readiness_rejects_missing_audit_immutability_trigger():
    from app.main import _verify_rls_database_boundary
    with pytest.raises(RuntimeError, match="immutability trigger"):
        _verify_rls_database_boundary(_Connection(
            {"role_name": "onecore_api", "is_superuser": False, "bypasses_rls": False},
            _tables(), audit_immutability_trigger=False,
        ))


def test_production_readiness_rejects_replica_only_audit_immutability_trigger():
    from app.main import _verify_rls_database_boundary
    with pytest.raises(RuntimeError, match="immutability trigger"):
        _verify_rls_database_boundary(_Connection(
            {"role_name": "onecore_api", "is_superuser": False, "bypasses_rls": False},
            _tables(), audit_trigger_mode="R",
        ))


@pytest.mark.parametrize("role", [
    {"role_name": "postgres", "is_superuser": True, "bypasses_rls": True},
    {"role_name": "unsafe_runtime", "is_superuser": False, "bypasses_rls": True},
])
def test_production_database_boundary_rejects_privileged_roles(role):
    from app.main import _verify_rls_database_boundary
    with pytest.raises(RuntimeError, match="NOBYPASSRLS"):
        _verify_rls_database_boundary(_Connection(role, _tables()))


def test_production_database_boundary_rejects_tables_without_forced_rls():
    from app.main import _verify_rls_database_boundary
    tables = _tables()
    tables[0]["rls_forced"] = False
    with pytest.raises(RuntimeError, match="RLS schema"):
        _verify_rls_database_boundary(_Connection(
            {"role_name": "onecore_api", "is_superuser": False, "bypasses_rls": False}, tables
        ))


def test_production_database_boundary_rejects_missing_critical_rls_table():
    from app.main import _verify_rls_database_boundary
    tables = [row for row in _tables() if row["relname"] != "sacco_members"]
    with pytest.raises(RuntimeError, match="RLS schema"):
        _verify_rls_database_boundary(_Connection(
            {"role_name": "onecore_api", "is_superuser": False, "bypasses_rls": False}, tables
        ))


@pytest.mark.parametrize("table_name", [
    "education_academic_years", "education_semesters", "education_units", "education_curricula", "education_curriculum_units", "education_unit_prerequisites", "education_lecturer_assignments", "education_course_registrations", "education_attendance_sessions", "education_attendance_records", "education_progression_records", "education_fee_structures", "education_fee_structure_lines", "education_fee_payments", 
    "hr_employees", "hr_leave_requests", "hr_attendance_records",
    "payroll_rule_sets", "payroll_runs", "payroll_payslips",
    "payroll_accounting_mappings", "payroll_accounting_links",
    "payroll_adjustments", "payroll_payment_batches",
    "payroll_payment_batch_items", "payroll_bank_statement_lines",
    "accounting_fx_rates", "accounting_fx_postings",
    "accounting_fx_revaluations", "accounting_fx_settlements",
    "payroll_statutory_batches", "user_sessions", "portal_authorization_assurance",
    "subscription_plans", "organization_subscriptions", "subscription_payments", "managed_files", "managed_file_shares",
    "sacco_financial_transactions", "sacco_ledger_entries", "sacco_loan_products",
    "sacco_loan_applications", "sacco_loan_guarantors", "sacco_loan_collateral",
    "sacco_loan_installments", "sacco_loan_repayments",
    "sacco_loan_repayment_allocations", "sacco_loan_repayment_journal_lines",
])
def test_production_readiness_rejects_each_missing_critical_tenant_rls_table(table_name):
    from app.main import _verify_rls_database_boundary
    tables = [row for row in _tables() if row["relname"] != table_name]
    with pytest.raises(RuntimeError, match="RLS schema"):
        _verify_rls_database_boundary(_Connection(
            {"role_name": "onecore_api", "is_superuser": False, "bypasses_rls": False}, tables
        ))


@pytest.mark.parametrize("table_name", [
    "users", "organizations", "notice_dismissals", "email_verifications",
    "portal_authorization_codes", "password_reset_tokens", "user_mfa_factors",
    "mfa_recovery_codes", "mfa_challenges", "identity_email_deliveries",
])
def test_production_readiness_rejects_missing_identity_or_mfa_rls(table_name):
    from app.main import _verify_rls_database_boundary
    tables = [row for row in _tables() if row["relname"] != table_name]
    with pytest.raises(RuntimeError, match="RLS schema"):
        _verify_rls_database_boundary(_Connection(
            {"role_name": "onecore_api", "is_superuser": False, "bypasses_rls": False}, tables
        ))


def test_branch_rls_readiness_checks_using_and_with_check_scope_predicates():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / "app" / "main.py").read_text(encoding="utf-8")
    assert "pg_get_expr(p.polqual, p.polrelid) LIKE '%branch_id%'" in source
    assert "pg_get_expr(p.polqual, p.polrelid) LIKE '%app.branch_scope%'" in source
    assert "pg_get_expr(p.polwithcheck, p.polrelid) LIKE '%branch_id%'" in source
    assert "pg_get_expr(p.polwithcheck, p.polrelid) LIKE '%app.branch_scope%'" in source
