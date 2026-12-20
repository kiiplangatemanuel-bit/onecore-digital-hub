from pathlib import Path

from app.core.platform_catalog_models import PlatformDocumentSignature
from app.core.corporate_management_models import (
    CorporateStaff, CorporateLead, CorporateCustomer, CorporateContract,
    CorporateProject, CorporateProjectAssignment, CorporateFollowUp, CorporateDocument, CorporateQuotation,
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
    assert hasattr(CorporateDocument, "branding_snapshot")
    assert hasattr(CorporateDocument, "approved_by_user_id")
    assert hasattr(CorporateDocument, "content_sha256")
    assert hasattr(CorporateContract, "branding_snapshot")
    assert hasattr(CorporateContract, "customer_snapshot")
    assert hasattr(CorporateContract, "approved_by_user_id")
    assert CorporateQuotation.__tablename__ == "corporate_quotations"
    assert PlatformDocumentSignature.__tablename__ == "platform_document_signatures"
    assert hasattr(PlatformDocumentSignature, "file_sha256")


def test_corporate_management_routes_are_registered():
    paths = set(app.openapi()["paths"])
    assert "/api/v1/corporate/dashboard" in paths
    assert "/api/v1/corporate/ceo/dashboard" in paths
    assert "/api/v1/corporate/ceo/trends" in paths
    assert "/api/v1/corporate/public/quotations" in paths
    assert "/api/v1/corporate/ceo/quotations" in paths
    assert "/api/v1/corporate/ceo/quotations/{quotation_id}/call" in paths
    assert "/api/v1/corporate/leads" in paths
    assert "/api/v1/corporate/leads/{lead_id}/convert-to-customer" in paths
    assert "/api/v1/corporate/customers" in paths
    assert "/api/v1/corporate/contracts" in paths
    assert "/api/v1/corporate/contracts/{contract_id}/approve" in paths
    assert "/api/v1/corporate/contracts/{contract_id}/sign" in paths
    assert "/api/v1/corporate/contracts/{contract_id}/verify" in paths
    assert "/api/v1/corporate/contracts/{contract_id}/pdf" in paths
    assert "/api/v1/corporate/documents/{document_id}/approve" in paths
    assert "/api/v1/corporate/documents/{document_id}/sign" in paths
    assert "/api/v1/corporate/documents/{document_id}/verify" in paths
    assert "/api/v1/corporate/documents/{document_id}/download" in paths
    assert "/api/v1/corporate/projects" in paths
    assert "/api/v1/corporate/projects/{project_id}/assignments" in paths
    assert "/api/v1/corporate/staff" in paths
    assert "/api/v1/corporate/followups" in paths
    assert "/api/v1/corporate/documents" in paths
    assert "/api/v1/corporate/support-tickets" in paths
    assert "/api/v1/corporate/reports" in paths
    assert "/api/v1/corporate/ceo/reports/export" in paths
    assert "/api/v1/corporate/staffs/me/profile" in paths
    assert "/api/v1/corporate/staffs/me/calendar" in paths


def test_corporate_management_migration_is_additive_and_platform_restricted():
    migration = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0071_corporate_management_suite.py"
    source = migration.read_text(encoding="utf-8")
    assert 'down_revision = ("0151_versioned_price_approval", "0164_document_lifecycle_email_purpose")' in source
    assert "ENABLE ROW LEVEL SECURITY" in source
    assert "FORCE ROW LEVEL SECURITY" in source
    assert "root_superadmin" in source and "platform_admin" in source
    assert "op.drop_table(table)" in source



def test_ceo_dashboard_rejects_non_ceo_roles_before_querying_data():
    from types import SimpleNamespace

    import pytest
    from fastapi import HTTPException

    from app.api.corporate_management import ceo_executive_dashboard

    with pytest.raises(HTTPException) as error:
        ceo_executive_dashboard(
            user=SimpleNamespace(platform_role="product_developer"),
            db=None,
        )
    assert error.value.status_code == 403


def test_ceo_dashboard_allows_ceo_identity_to_pass_role_gate():
    from types import SimpleNamespace

    from app.api.corporate_management import ceo_executive_dashboard

    # The role check runs before any database access. A sentinel DB confirms
    # the CEO identity passes that guard and reaches the aggregation layer.
    class QuerySentinel:
        def query(self, *args, **kwargs):
            raise RuntimeError("CEO role gate passed; aggregation requires a database fixture")

    try:
        ceo_executive_dashboard(user=SimpleNamespace(platform_role="ceo"), db=QuerySentinel())
    except RuntimeError as error:
        assert "role gate passed" in str(error)
    else:
        raise AssertionError("Expected the aggregation layer to be reached")


def test_quotation_inbox_rejects_non_privileged_roles_before_database_access():
    from types import SimpleNamespace
    import pytest
    from fastapi import HTTPException
    from app.api.corporate_management import list_ceo_quotations, update_quotation_call

    with pytest.raises(HTTPException) as error:
        list_ceo_quotations(user=SimpleNamespace(platform_role="product_developer"), db=None)
    assert error.value.status_code == 403

    with pytest.raises(HTTPException) as error:
        update_quotation_call(1, payload=SimpleNamespace(call_status="called", call_notes="", next_call_at=None),
                              user=SimpleNamespace(platform_role="platform_admin"), db=None)
    assert error.value.status_code == 403


def test_quotation_inbox_allows_ceo_and_root_superadmin_to_reach_database():
    from types import SimpleNamespace
    from app.api.corporate_management import list_ceo_quotations

    class QuerySentinel:
        def query(self, *args, **kwargs):
            raise RuntimeError("privileged quotation inbox reached database query")

    for role in ("ceo", "root_superadmin"):
        try:
            list_ceo_quotations(user=SimpleNamespace(platform_role=role), db=QuerySentinel())
        except RuntimeError as error:
            assert "reached database query" in str(error)
        else:
            raise AssertionError("Expected privileged role to reach the query")


def test_public_quotation_contact_validation_accepts_real_email_and_international_phone():
    from app.api.corporate_management import _normalize_public_quotation_contact

    assert _normalize_public_quotation_contact(
        " Client.Name+Project@example.co.ke ",
        "+254 (712) 345-678",
    ) == ("client.name+project@example.co.ke", "+254712345678")


def test_public_quotation_contact_validation_rejects_malformed_email_and_phone():
    import pytest
    from fastapi import HTTPException
    from app.api.corporate_management import _normalize_public_quotation_contact

    with pytest.raises(HTTPException) as invalid_email:
        _normalize_public_quotation_contact("client@invalid", "+254712345678")
    assert invalid_email.value.status_code == 422

    with pytest.raises(HTTPException) as invalid_phone:
        _normalize_public_quotation_contact("client@example.co.ke", "call-me-please")
    assert invalid_phone.value.status_code == 422


def test_client_project_portal_models_and_routes_are_registered():
    from app.core.corporate_management_models import (
        CorporateProjectClientContact, CorporateProjectMilestone, CorporateProjectProgressUpdate,
    )
    assert CorporateProjectClientContact.__tablename__ == "corporate_project_client_contacts"
    assert CorporateProjectMilestone.__tablename__ == "corporate_project_milestones"
    assert CorporateProjectProgressUpdate.__tablename__ == "corporate_project_progress_updates"
    assert hasattr(CorporateProjectClientContact, "invitation_email_delivery_id")
    paths = set(app.openapi()["paths"])
    assert "/api/v1/corporate/projects/{project_id}/client-representatives" in paths
    assert "/api/v1/corporate/projects/{project_id}/client-representatives/{contact_id}" in paths
    assert "/api/v1/corporate/projects/{project_id}/client-representatives/{contact_id}/resend" in paths
    assert "/api/v1/corporate/client/invitations/accept" in paths
    assert "/api/v1/corporate/client/invitations/activate" in paths
    assert "/api/v1/corporate/projects/client-portal" in paths
    assert "/api/v1/corporate/projects/{project_id}/milestones" in paths
    assert "/api/v1/corporate/projects/{project_id}/milestones/{milestone_id}" in paths
    assert "/api/v1/corporate/staff/project-delivery/projects" in paths
    assert "/api/v1/corporate/projects/{project_id}/progress-updates" in paths
    assert "/api/v1/corporate/client/projects" in paths
    assert "/api/v1/corporate/client/projects/{project_id}/progress" in paths
    assert "/api/v1/corporate/projects/{project_id}/milestones" in paths
    assert "/api/v1/corporate/projects/{project_id}/progress-updates" in paths


def test_client_invitation_resend_rejects_non_ceo_roles_before_database_access():
    from types import SimpleNamespace
    import pytest
    from fastapi import HTTPException
    from app.api.corporate_management import resend_project_client_representative_invitation
    with pytest.raises(HTTPException) as error:
        resend_project_client_representative_invitation(
            1, 1, user=SimpleNamespace(platform_role="product_developer"), db=None
        )
    assert error.value.status_code == 403


def test_client_invitation_delivery_migration_is_private_and_additive():
    migration = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0192_client_invitation_delivery_tracking.py"
    source = migration.read_text(encoding="utf-8")
    assert 'down_revision = "0191_merge_onecore_security_and_corporate_heads"' in source
    assert "invitation_email_delivery_id" in source
    assert "identity_email_client_invitation_admin_select" in source
    assert "identity_email_client_invitation_admin_cancel" in source
    assert "identity_email_provider_callback_select" in source
    assert "identity_email_provider_callback_update" in source
    assert "GRANT UPDATE (provider_delivery_status, delivered_at)" in source
    assert "client_project_invitation" in source


def test_client_portal_admin_gate_rejects_non_ceo_roles():
    from types import SimpleNamespace
    import pytest
    from fastapi import HTTPException
    from app.api.corporate_management import _require_project_admin
    with pytest.raises(HTTPException) as error:
        _require_project_admin(SimpleNamespace(platform_role="client_delivery_manager"))
    assert error.value.status_code == 403


def test_client_project_progress_requires_project_specific_active_contact():
    from types import SimpleNamespace
    import pytest
    from fastapi import HTTPException
    from app.api.corporate_management import get_client_project_progress
    class NoAccessDb:
        def query(self, model):
            class Query:
                def filter_by(self, **kwargs): return self
                def first(self): return None
                def count(self): return 0
            return Query()
    with pytest.raises(HTTPException) as error:
        get_client_project_progress(999, user=SimpleNamespace(id=123), db=NoAccessDb())
    assert error.value.status_code == 404


def test_client_portal_migration_is_additive_and_has_scoped_constraints():
    from pathlib import Path
    migration = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0163_client_project_portal.py"
    source = migration.read_text(encoding="utf-8")
    assert 'down_revision = "0162_staff_solution_groups"' in source
    assert "uq_corporate_project_client_email" in source
    assert "invitation_token_hash" in source
    assert "visibility IN ('internal','approved')" in source
    assert "ondelete='CASCADE'" in source or 'ondelete="CASCADE"' in source


def test_ceo_report_export_accepts_csv_pdf_and_xlsx_with_month_window():
    from app.main import app
    schema = app.openapi()["paths"]["/api/v1/corporate/ceo/reports/export"]["get"]
    params = {item["name"]: item for item in schema["parameters"]}
    assert params["format"]["schema"]["pattern"] == "^(csv|pdf|xlsx)$"
    assert params["months"]["schema"]["minimum"] == 1
    assert params["months"]["schema"]["maximum"] == 36


def test_corporate_document_signing_requires_ceo_mfa_and_immutable_file_hash():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / "app" / "api" / "corporate_management.py").read_text(encoding="utf-8")
    assert "require_ceo_mfa(db, user)" in source
    assert "The stored corporate document bytes do not match the approved SHA-256 hash" in source
    assert "The document author cannot approve their own document" in source
    assert "The contract author cannot approve their own contract" in source
    assert "_corporate_document_signing_bytes(row)" in source
    assert "file_sha256=row.content_sha256.lower()" in source
    assert "_build_corporate_contract_pdf(row, db, signing_at)" in source


def test_project_invitation_email_uses_encrypted_outbox_and_fragment_token(monkeypatch):
    from datetime import datetime, timedelta, timezone
    from app.services import identity_email

    captured = {}
    monkeypatch.setattr(identity_email, "_enqueue", lambda db, **kwargs: captured.update(kwargs) or kwargs)
    expires = datetime.now(timezone.utc) + timedelta(days=7)
    result = identity_email.queue_project_client_invitation_email(
        object(), user_id=77, email="client@example.co.ke", full_name="Client Contact",
        project_name="Client Product", token="one-time-secret", token_hash="a" * 64,
        expires_at=expires,
    )
    assert result["purpose"] == "client_project_invitation"
    assert result["user_id"] == 77
    assert "client@example.co.ke" not in result["body"]
    assert "/client/accept-invitation#token=one-time-secret" in result["body"]
    assert "at least two authorised representatives" in result["body"]


def test_ceo_report_series_uses_event_dates_and_operational_delivery_metrics():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / "app" / "api" / "corporate_management.py").read_text(encoding="utf-8")
    for metric in (
        "lead_wins", "lead_losses", "customers", "contract_value_kes",
        "project_budget_kes", "milestones_completed", "client_updates_published",
        "followups_completed", "non_kes_contracts", "non_kes_projects",
    ):
        assert f'"{metric}"' in source
    assert 'f"from={previous_stage};to={payload.stage}"' in source
    assert "if previous_stage != payload.stage:" in source
    assert '"corporate.lead.notes_updated"' in source
    assert "AuditEvent.action == \"corporate.lead.stage_changed\"" in source
    assert "Older audit rows without from/to detail are" in source
    assert "colWidths=[18*mm] + [18*mm]*14" in source
    assert 'workbook.create_sheet("Currency Breakdown")' in source
    assert "amounts are not converted" in source
    assert 'func.upper(CorporateContract.currency) == "KES"' in source


def test_corporate_contract_pdf_is_downloadable_only_after_cryptographic_verification():
    from pathlib import Path
    from app.main import app
    paths = app.openapi()["paths"]
    assert "/api/v1/corporate/contracts/{contract_id}/pdf" in paths
    assert "/api/v1/corporate/contracts/{contract_id}/verify" in paths
    source = (Path(__file__).resolve().parents[1] / "app" / "api" / "corporate_management.py").read_text(encoding="utf-8")
    assert "Signed contract PDF or its immutable contract manifest failed cryptographic integrity verification" in source


def test_ceo_report_xlsx_writer_dependency_is_available():
    import openpyxl
    from app.api.corporate_management import export_ceo_report
    assert openpyxl.Workbook is not None
    assert callable(export_ceo_report)



def test_client_invitation_activation_enforces_minimum_password_length():
    from pydantic import ValidationError
    from app.api.corporate_management import ClientInvitationActivateIn

    with pytest.raises(ValidationError):
        ClientInvitationActivateIn(token="t" * 48, password="short123")

    valid = ClientInvitationActivateIn(token="t" * 48, password="clientPassword123")
    assert valid.password == "clientPassword123"


def test_client_project_access_requires_two_distinct_active_user_accounts():
    from types import SimpleNamespace
    from app.api.corporate_management import _client_project_access

    class Query:
        def __init__(self, db):
            self.db = db
            self.filters = {}
        def filter_by(self, **kwargs):
            self.filters.update(kwargs)
            return self
        def scalar(self):
            return self.db.distinct_active_users
        def first(self):
            return self.db.contact if self.filters.get("user_id") == 42 else None

    class Db:
        def __init__(self, distinct_active_users):
            self.distinct_active_users = distinct_active_users
            self.contact = SimpleNamespace(id=7, user_id=42)
        def query(self, *args):
            return Query(self)

    user = SimpleNamespace(id=42)
    assert _client_project_access(Db(1), user, 9) is None
    assert _client_project_access(Db(2), user, 9).id == 7


def test_client_project_listing_deduplicates_projects_and_counts_distinct_users():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / "app" / "api" / "corporate_management.py").read_text(encoding="utf-8")
    assert "func.count(func.distinct(CorporateProjectClientContact.user_id))" in source
    assert "seen_project_ids = set()" in source
