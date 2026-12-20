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
    assert "/api/v1/corporate/staffs/me/calendar/{schedule_id}" in paths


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


def test_client_invitation_activation_and_second_representative_acceptance_unlock_shared_progress(monkeypatch):
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace
    import hashlib
    import pytest
    from fastapi import HTTPException
    from app.core.models import User
    from app.core.corporate_management_models import (
        CorporateProjectClientContact, CorporateProjectMilestone, CorporateProjectProgressUpdate,
    )
    from app.api.corporate_management import (
        ClientInvitationActivateIn, ClientInvitationAcceptIn,
        activate_project_client_invitation, accept_project_client_invitation,
        _client_project_access, list_client_projects, get_client_project_progress,
    )

    now = datetime.now(timezone.utc)
    first_token = "first-representative-invitation-token-0001"
    second_token = "second-representative-invitation-token-0002"
    first = SimpleNamespace(
        id=1, project_id=71, full_name="First Representative", email="first@example.test",
        phone="", user_id=101, status="invited",
        invitation_token_hash=hashlib.sha256(first_token.encode()).hexdigest(),
        invitation_expires_at=now + timedelta(days=2),
    )
    second = SimpleNamespace(
        id=2, project_id=71, full_name="Second Representative", email="second@example.test",
        phone="", user_id=102, status="invited",
        invitation_token_hash=hashlib.sha256(second_token.encode()).hexdigest(),
        invitation_expires_at=now + timedelta(days=2),
    )
    first_account = SimpleNamespace(
        id=101, email=first.email, platform_role="client_pending", is_active=False,
        password_hash="random-placeholder", auth_version=0,
    )
    second_account = SimpleNamespace(
        id=102, email=second.email, platform_role="customer", is_active=True,
    )
    project = SimpleNamespace(
        id=71, name="Shared client project", status="in_progress",
        start_date=None, due_date=None,
    )
    milestone = SimpleNamespace(
        id=5, title="Build", description="Approved scope", status="in_progress",
        progress_percent=50, starts_at=None, due_at=None, completed_at=None, sort_order=1,
    )
    approved_update = SimpleNamespace(
        id=8, title="Sprint update", message="Halfway complete", progress_percent=50,
        published_at=now,
    )
    internal_update = SimpleNamespace(
        id=9, title="Internal note", message="Not for clients", progress_percent=55,
        published_at=None,
    )

    class Query:
        def __init__(self, db, model):
            self.db, self.model, self.filters = db, model, {}
        def filter_by(self, **kwargs):
            self.filters.update(kwargs)
            return self
        def filter(self, *_args):
            return self
        def with_for_update(self):
            return self
        def first(self):
            if self.model is CorporateProjectClientContact:
                row = next((item for item in self.db.contacts
                    if all(getattr(item, key, None) == value for key, value in self.filters.items())), None)
                if row is not None:
                    self.db.current_contact = row
                return row
            if self.model is User:
                return next((item for item in self.db.accounts
                    if item.email == self.db.current_contact.email), None)
            return None
        def order_by(self, *_args):
            return self
        def limit(self, *_args):
            return self
        def all(self):
            if self.model is CorporateProjectMilestone:
                return self.db.milestones
            if self.model is CorporateProjectProgressUpdate:
                return [item for item in self.db.updates
                    if all(getattr(item, key, None) == value for key, value in self.filters.items())]
            return [item for item in self.db.contacts
                if all(getattr(item, key, None) == value for key, value in self.filters.items())]
        def scalar(self):
            return len({item.user_id for item in self.db.contacts
                if item.project_id == self.filters.get("project_id")
                and item.status == self.filters.get("status")})
    class Db:
        def __init__(self):
            self.contacts = [first, second]
            self.accounts = [first_account, second_account]
            self.milestones = [milestone]
            self.updates = [approved_update, internal_update]
            self.current_contact = None
        def query(self, model):
            return Query(self, model)
        def add(self, _row):
            pass
        def commit(self):
            pass
        def get(self, model, identity):
            return project if identity == 71 else None

    db = Db()
    monkeypatch.setattr("app.core.security.hash_password", lambda value: "hashed:" + value)

    # The first invitee creates their individual account; the invitation is one-use.
    activated = activate_project_client_invitation(
        ClientInvitationActivateIn(token=first_token, password="FirstSecurePass123"),
        db=db,
    )
    assert activated["activated"] is True
    assert first.status == "active"
    assert first_account.is_active is True
    assert first_account.platform_role == "customer"
    assert first.invitation_token_hash is None
    assert _client_project_access(db, first_account, 71) is None

    with pytest.raises(HTTPException) as reused:
        activate_project_client_invitation(
            ClientInvitationActivateIn(token=first_token, password="FirstSecurePass123"),
            db=db,
        )
    assert reused.value.status_code == 410

    # The second, already-authenticated representative accepts their own email-bound token.
    accepted = accept_project_client_invitation(
        ClientInvitationAcceptIn(token=second_token),
        user=second_account,
        db=db,
    )
    assert accepted["accepted"] is True
    assert second.status == "active"
    assert second.invitation_token_hash is None

    # Both distinct identities now see the same project; neither can see an unrelated project.
    assert _client_project_access(db, first_account, 71) is first
    assert _client_project_access(db, second_account, 71) is second
    first_projects = list_client_projects(user=first_account, db=db)
    second_projects = list_client_projects(user=second_account, db=db)
    assert [item["id"] for item in first_projects] == [71]
    assert [item["id"] for item in second_projects] == [71]
    first_progress = get_client_project_progress(71, user=first_account, db=db)
    second_progress = get_client_project_progress(71, user=second_account, db=db)
    assert first_progress == second_progress
    assert [item["id"] for item in first_progress["milestones"]] == [5]
    assert [item["id"] for item in first_progress["updates"]] == [8]
    assert first_progress["project"]["progress_percent"] == 50


def test_second_representative_cannot_accept_an_invitation_sent_to_another_email():
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace
    import hashlib
    import pytest
    from fastapi import HTTPException
    from app.api.corporate_management import ClientInvitationAcceptIn, accept_project_client_invitation
    from app.core.corporate_management_models import CorporateProjectClientContact

    token = "email-bound-client-invitation-token-0001"
    contact = SimpleNamespace(
        id=9, project_id=71, email="intended@example.test", status="invited",
        invitation_token_hash=hashlib.sha256(token.encode()).hexdigest(),
        invitation_expires_at=datetime.now(timezone.utc) + timedelta(days=1),
    )
    class Query:
        def filter_by(self, **_kwargs): return self
        def with_for_update(self): return self
        def first(self): return contact
    class Db:
        def query(self, _model): return Query()
    with pytest.raises(HTTPException) as denied:
        accept_project_client_invitation(
            ClientInvitationAcceptIn(token=token),
            user=SimpleNamespace(id=404, email="attacker@example.test", is_active=True),
            db=Db(),
        )
    assert denied.value.status_code == 403
    assert contact.status == "invited"


def test_ceo_contract_and_document_approvals_enforce_maker_checker_separation():
    from types import SimpleNamespace
    import pytest
    from fastapi import HTTPException
    from app.api.corporate_management import approve_corporate_contract, approve_corporate_document
    from app.core.corporate_management_models import CorporateContract, CorporateDocument

    class Query:
        def __init__(self, row): self.row = row
        def filter_by(self, **_kwargs): return self
        def with_for_update(self): return self
        def first(self): return self.row
    class Db:
        def __init__(self, row): self.row = row
        def query(self, _model): return Query(self.row)
        def add(self, _event): pass
        def commit(self): pass
        def refresh(self, _row): pass

    ceo = SimpleNamespace(id=900, platform_role="ceo")
    contract = SimpleNamespace(
        id=31, status="draft", created_by=900, approved_by_user_id=None,
        approved_at=None, branding_snapshot={"schema_version": 1},
    )
    with pytest.raises(HTTPException) as self_contract:
        approve_corporate_contract(31, reason="Independent review", user=ceo, db=Db(contract))
    assert self_contract.value.status_code == 403
    contract.created_by = 700
    contract_result = approve_corporate_contract(
        31, reason="Independent review", user=ceo, db=Db(contract),
    )
    assert contract_result["status"] == "approved"
    assert contract_result["approved_by_user_id"] == ceo.id

    document = SimpleNamespace(
        id=41, status="draft", uploaded_by=900, content_sha256="a" * 64,
        approved_by_user_id=None, approved_at=None, version=2,
        branding_snapshot={"schema_version": 1},
    )
    with pytest.raises(HTTPException) as self_document:
        approve_corporate_document(41, reason="Independent review", user=ceo, db=Db(document))
    assert self_document.value.status_code == 403
    document.uploaded_by = 700
    document_result = approve_corporate_document(
        41, reason="Independent review", user=ceo, db=Db(document),
    )
    assert document_result["status"] == "approved"
    assert document_result["approved_by_user_id"] == ceo.id


def test_ceo_report_export_is_role_gated_before_data_access():
    from types import SimpleNamespace
    import pytest
    from fastapi import HTTPException
    from app.api.corporate_management import export_ceo_report

    with pytest.raises(HTTPException) as denied:
        export_ceo_report(format="csv", months=3,
            user=SimpleNamespace(id=22, platform_role="product_developer"), db=None)
    assert denied.value.status_code == 403


def test_ceo_report_export_renders_csv_xlsx_and_pdf(monkeypatch):
    import asyncio
    from io import BytesIO
    from types import SimpleNamespace
    from openpyxl import load_workbook
    from app.api.corporate_management import export_ceo_report

    class Query:
        def filter(self, *_args): return self
        def filter_by(self, **_kwargs): return self
        def group_by(self, *_args): return self
        def all(self): return []
        def scalar(self): return 0
    class Db:
        def query(self, *_args): return Query()
        def add(self, _event): pass
        def commit(self): pass

    user = SimpleNamespace(id=900, platform_role="ceo")

    async def body_bytes(response):
        chunks = []
        async for chunk in response.body_iterator:
            chunks.append(chunk.encode("utf-8") if isinstance(chunk, str) else chunk)
        return b"".join(chunks)

    csv_response = export_ceo_report(format="csv", months=3, user=user, db=Db())
    csv_bytes = asyncio.run(body_bytes(csv_response))
    csv_text = csv_bytes.decode("utf-8")
    assert "OneCore Executive Report" in csv_text
    assert "Executive summary" in csv_text
    assert "Monthly time series" in csv_text
    assert "Currency breakdown (amounts are not converted)" in csv_text
    assert csv_response.headers["cache-control"] == "private, no-store"

    xlsx_response = export_ceo_report(format="xlsx", months=3, user=user, db=Db())
    xlsx_bytes = asyncio.run(body_bytes(xlsx_response))
    workbook = load_workbook(BytesIO(xlsx_bytes), read_only=True)
    assert workbook.sheetnames == ["Executive Summary", "Monthly Trends", "Currency Breakdown"]
    assert workbook["Monthly Trends"].max_row == 4
    workbook.close()

    pdf_response = export_ceo_report(format="pdf", months=3, user=user, db=Db())
    pdf_bytes = asyncio.run(body_bytes(pdf_response))
    assert pdf_bytes.startswith(b"%PDF-")
    assert pdf_response.headers["cache-control"] == "private, no-store"


def test_ceo_lead_stage_decision_is_audited_and_closed_leads_cannot_reopen():
    from datetime import datetime, timezone
    from decimal import Decimal
    from types import SimpleNamespace
    import pytest
    from fastapi import HTTPException
    from app.api.corporate_management import update_lead

    row = SimpleNamespace(
        id=55, company_name="Decision Test Ltd", contact_name="Client Contact",
        email="contact@example.test", phone="", service_interest="ICT",
        source="manual", stage="qualified", estimated_value=Decimal("125000"),
        currency="KES", assigned_to=None, next_follow_up_at=None, notes="",
        created_at=datetime.now(timezone.utc),
    )
    class Db:
        def __init__(self): self.events = []
        def get(self, _model, identity): return row if identity == 55 else None
        def add(self, event): self.events.append(event)
        def commit(self): pass
        def refresh(self, _row): pass

    db = Db()
    result = update_lead(
        55, payload=SimpleNamespace(stage="won", notes="Board-approved"),
        user=SimpleNamespace(id=900), db=db,
    )
    assert result["stage"] == "won"
    assert row.notes == "Board-approved"
    assert any(
        event.action == "corporate.lead.stage_changed"
        and "from=qualified;to=won" in event.detail
        for event in db.events
    )

    with pytest.raises(HTTPException) as reopened:
        update_lead(
            55, payload=SimpleNamespace(stage="qualified", notes=None),
            user=SimpleNamespace(id=900), db=db,
        )
    assert reopened.value.status_code == 409


def test_project_delivery_portal_rejects_unassigned_staff_and_non_delivery_roles():
    from types import SimpleNamespace
    import pytest
    from fastapi import HTTPException
    from app.api.corporate_management import _require_project_delivery_editor, list_staff_delivery_projects
    from app.core.corporate_management_models import CorporateProjectAssignment

    class Query:
        def __init__(self, assigned): self.assigned = assigned
        def filter_by(self, **_kwargs): return self
        def first(self): return self.assigned
    class Db:
        def __init__(self, assigned): self.assigned = assigned
        def query(self, _model): return Query(self.assigned)

    developer = SimpleNamespace(id=77, platform_role="product_developer")
    with pytest.raises(HTTPException) as unassigned:
        _require_project_delivery_editor(developer, Db(None), 71)
    assert unassigned.value.status_code == 403

    _require_project_delivery_editor(
        developer, Db(SimpleNamespace(project_id=71, staff_user_id=77, status="active")), 71,
    )
    _require_project_delivery_editor(
        SimpleNamespace(id=900, platform_role="client_delivery_manager"), Db(None), 71,
    )

    with pytest.raises(HTTPException) as denied:
        list_staff_delivery_projects(
            user=SimpleNamespace(id=88, platform_role="customer"), db=None,
        )
    assert denied.value.status_code == 403
