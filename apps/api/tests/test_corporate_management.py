from pathlib import Path

from app.core.corporate_management_models import (
    CorporateStaff, CorporateLead, CorporateCustomer, CorporateContract,
    CorporateProject, CorporateProjectAssignment, CorporateFollowUp, CorporateDocument,
)
from app.main import app


def test_corporate_management_tables_are_registered():
    assert CorporateStaff.__tablename__ == "corporate_staff"
    assert CorporateLead.__tablename__ == "corporate_leads"
    assert CorporateCustomer.__tablename__ == "corporate_customers"
    assert CorporateContract.__tablename__ == "corporate_contracts"
    assert CorporateProject.__tablename__ == "corporate_projects"
    assert CorporateProjectAssignment.__tablename__ == "corporate_project_assignments"
    assert CorporateFollowUp.__tablename__ == "corporate_followups"
    assert CorporateDocument.__tablename__ == "corporate_documents"


def test_corporate_management_routes_are_registered():
    paths = set(app.openapi()["paths"])
    assert "/api/v1/corporate/dashboard" in paths
    assert "/api/v1/corporate/ceo/dashboard" in paths
    assert "/api/v1/corporate/leads" in paths
    assert "/api/v1/corporate/leads/{lead_id}/convert-to-customer" in paths
    assert "/api/v1/corporate/customers" in paths
    assert "/api/v1/corporate/contracts" in paths
    assert "/api/v1/corporate/projects" in paths
    assert "/api/v1/corporate/projects/{project_id}/assignments" in paths
    assert "/api/v1/corporate/staff" in paths
    assert "/api/v1/corporate/followups" in paths
    assert "/api/v1/corporate/documents" in paths
    assert "/api/v1/corporate/support-tickets" in paths
    assert "/api/v1/corporate/reports" in paths


def test_corporate_management_migration_is_additive_and_platform_restricted():
    migration = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0071_corporate_management_suite.py"
    source = migration.read_text(encoding="utf-8")
    assert 'down_revision = ("0151_versioned_price_approval", "0164_document_lifecycle_email_purpose")' in source
    assert "ENABLE ROW LEVEL SECURITY" in source
    assert "FORCE ROW LEVEL SECURITY" in source
    assert "root_superadmin" in source and "platform_admin" in source
    assert "op.drop_table(table)" in source
