from datetime import date, timedelta
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api.portal_workflows import _validate_recruitment_application_patch
from app.api.internal_delivery import (
    KINDS,
    STATUSES,
    TRANSITIONS,
    _reject_secrets,
    _validate_status_readiness,
    _validate_delivery_scope_immutable,
)
from app.core.security import platform_permissions_for_role, platform_role_requires_mfa
from app.api.platform_admin import PLATFORM_ROLE_CATALOG
from app.main import app


def test_internal_workflow_routes_are_registered():
    paths = app.openapi()["paths"]
    assert "/api/v1/admin/internal-delivery" in paths
    assert "/api/v1/admin/internal-delivery/{record_id}" in paths
    assert "/api/v1/admin/internal-delivery/staff" in paths
    assert "/api/v1/admin/internal-delivery/assigned" in paths
    assert "/api/v1/admin/internal-delivery/{record_id}/assigned" in paths
    assert "/api/v1/portals/admin/careers/applications" in paths
    assert "/api/v1/portals/admin/careers/interviewers" in paths
    assert "/api/v1/portals/admin/careers/vacancies" in paths
    assert "/api/v1/portals/admin/careers/vacancies/{vacancy_id}" in paths


def test_internal_workflow_has_client_product_quote_and_delivery_records():
    assert KINDS == {"client", "product", "quotation", "delivery", "activity"}
    assert set(STATUSES) == KINDS
    assert "accepted" in STATUSES["quotation"]
    assert "ready_for_deployment" in STATUSES["delivery"]
    assert STATUSES["activity"] == {"logged"}


def test_internal_client_permissions_are_separate_from_tenant_permissions():
    grants = platform_permissions_for_role("platform_admin")
    assert {"internal_clients.read", "internal_clients.manage"}.issubset(grants)
    assert "*" in platform_permissions_for_role("root_superadmin")


def test_workflow_transitions_require_quote_acceptance_before_delivery():
    assert "accepted" in TRANSITIONS["quotation"]["submitted"]
    assert TRANSITIONS["quotation"]["received"] == {"reviewing", "cancelled"}
    assert "deployed" in TRANSITIONS["delivery"]["ready_for_deployment"]


def test_ceo_role_is_executive_not_platform_security_authority():
    grants = platform_permissions_for_role("ceo")
    assert {
        "internal_clients.read", "internal_clients.manage",
        "careers.read", "careers.manage", "global_config.manage",
        "legal_documents.manage", "audit.read",
    }.issubset(grants)
    assert "identity.roles.manage" not in grants
    assert "security.manage" not in grants
    assert "legal_signature.manage" not in grants
    assert any(role["code"] == "ceo" for role in PLATFORM_ROLE_CATALOG)
    assert platform_role_requires_mfa("ceo") is True


def test_nested_secrets_are_rejected_from_internal_records():
    with pytest.raises(HTTPException) as exc:
        _reject_secrets({"release": {"deployment_token": "do-not-store"}})
    assert exc.value.status_code == 422
    with pytest.raises(HTTPException) as value_exc:
        _reject_secrets({"notes": "Authorization: Bearer abcdefghijklmnopqrstuvwxyz012345"})
    assert value_exc.value.status_code == 422


def test_delivery_cannot_be_marked_ready_without_release_evidence():
    row = SimpleNamespace(record_type="delivery", status="testing", payload={})
    with pytest.raises(HTTPException) as exc:
        _validate_status_readiness(row, "ready_for_deployment")
    assert exc.value.status_code == 409


def test_deployed_delivery_requires_independent_deployment_url():
    row = SimpleNamespace(
        record_type="delivery",
        status="ready_for_deployment",
        payload={
            "assigned_developer_user_id": 7,
            "version": "1.0.0",
            "environment": "production",
            "acceptance_reference": "UAT-001",
        },
    )
    with pytest.raises(HTTPException) as exc:
        _validate_status_readiness(row, "deployed")
    assert exc.value.status_code == 409


def test_internal_delivery_storage_key_fits_existing_schema():
    from app.api.internal_delivery import PORTAL
    assert len(PORTAL) <= 24
    assert PORTAL == "onecore_delivery"


def test_internal_workflow_rls_migration_is_linked_and_role_restricted():
    from pathlib import Path
    path = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0185_onecore_internal_workflow_rls.py"
    source = path.read_text(encoding="utf-8")
    assert 'revision = "0185_onecore_internal_workflow_rls"' in source
    assert 'down_revision = "0184_client_implementation_workflow"' in source
    assert "portal_workflow_onecore_admin_select" in source
    assert "portal_workflow_onecore_admin_insert" in source
    assert "portal_workflow_onecore_admin_update" in source
    assert "portal_workflow_recruitment_publish" in source
    assert "portal_workflow_assigned_developer_select" in source
    assert "portal_workflow_assigned_developer_update" in source
    assert "visibility = 'private'" in source
    assert "status = 'draft'" in source
    assert "u.platform_role IN ('root_superadmin', 'ceo', 'recruitment_admin')" in source
    assert "'client_delivery_manager'" in source
    assert "'root_superadmin', 'platform_admin', 'ceo'" in source
    assert "def downgrade()" in source


def test_submitted_quotation_requires_commercial_details_before_acceptance():
    row = SimpleNamespace(
        record_type="quotation",
        status="submitted",
        payload={
            "quote_reference": "OC-Q-2026-001",
            "quoted_amount": "125000",
            "currency": "KES",
            "valid_until": (date.today() + timedelta(days=7)).isoformat(),
        },
    )
    _validate_status_readiness(row, "accepted")


def test_only_submitted_quotation_can_be_accepted():
    row = SimpleNamespace(record_type="quotation", status="drafting", payload={})
    with pytest.raises(HTTPException) as exc:
        _validate_status_readiness(row, "accepted")
    assert exc.value.status_code == 409


def test_recruitment_admin_cannot_edit_applicant_submitted_content():
    recruiter = SimpleNamespace(platform_role="recruitment_admin")
    _validate_recruitment_application_patch(
        {"interview_notes": "Panel notes", "interview_outcome": "passed"}, recruiter
    )
    with pytest.raises(HTTPException) as exc:
        _validate_recruitment_application_patch({"cover_letter": "changed"}, recruiter)
    assert exc.value.status_code == 403


def test_applicant_cannot_edit_interview_metadata():
    applicant = SimpleNamespace(platform_role=None)
    with pytest.raises(HTTPException) as exc:
        _validate_recruitment_application_patch({"interviewer_user_id": 12}, applicant)
    assert exc.value.status_code == 403


def test_recruitment_interview_outcome_is_validated():
    recruiter = SimpleNamespace(platform_role="ceo")
    with pytest.raises(HTTPException) as exc:
        _validate_recruitment_application_patch({"interview_outcome": "hire_immediately"}, recruiter)
    assert exc.value.status_code == 422


def test_root_only_signature_custody_and_approval_before_publication():
    from pathlib import Path
    api_dir = Path(__file__).resolve().parents[1] / "app" / "api"
    legal_source = (api_dir / "legal_documents.py").read_text(encoding="utf-8")
    assert 'require_platform_permission("legal_signature.manage")' in legal_source
    assert 'if row.status != "approved":' in legal_source
    assert "A document must be reviewed and approved before publication" in legal_source
    assert "legal_signature.manage" not in platform_permissions_for_role("ceo")
    assert "*" in platform_permissions_for_role("root_superadmin")


def test_product_developer_can_only_access_assigned_delivery_work():
    grants = platform_permissions_for_role("product_developer")
    assert {
        "internal_deliveries.assigned.read",
        "internal_deliveries.assigned.manage",
    }.issubset(grants)
    assert "dashboard.read" not in grants
    assert "internal_clients.read" not in grants
    assert platform_role_requires_mfa("product_developer") is True
    assert any(role["code"] == "product_developer" for role in PLATFORM_ROLE_CATALOG)
    assert any(role["code"] == "client_delivery_manager" for role in PLATFORM_ROLE_CATALOG)
    manager_grants = platform_permissions_for_role("client_delivery_manager")
    assert "internal_clients.manage" in manager_grants
    assert "dashboard.read" not in manager_grants
    assert "security.manage" not in manager_grants
    assert "identity.roles.manage" not in manager_grants
    assert "careers.manage" not in manager_grants
    assert "legal_documents.manage" not in manager_grants
    assert platform_role_requires_mfa("client_delivery_manager") is True


def test_vacancies_cannot_bypass_dedicated_draft_and_publish_lifecycle():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / "app" / "api" / "portal_workflows.py").read_text(encoding="utf-8")
    assert "Use the recruitment vacancy draft workflow to create vacancies" in source
    assert "Use the dedicated recruitment vacancy lifecycle to edit or publish vacancies" in source
    assert "A vacancy with a past closing date cannot be published or reopened" in source


def test_ceo_can_manage_recruitment_records():
    from app.api.portal_workflows import _can_manage, _can_read
    row = SimpleNamespace(portal_key="careers", record_type="application", organization_id=None, owner_user_id=99)
    ceo = SimpleNamespace(id=10, platform_role="ceo")
    assert _can_manage(row, ceo, None) is True
    assert _can_read(row, ceo, None) is True


def test_delivery_scope_and_product_repository_snapshots_are_immutable():
    row = SimpleNamespace(payload={
        "client_id": 1,
        "quotation_id": 2,
        "product_id": 3,
        "scope": "Approved scope",
        "frontend_repository": "https://github.com/example/frontend",
        "backend_repository": "https://github.com/example/backend",
        "milestones": "Sprint 1",
    })
    _validate_delivery_scope_immutable(row, {"milestones": "Sprint 1 complete"})
    with pytest.raises(HTTPException) as exc:
        _validate_delivery_scope_immutable(row, {"scope": "Unapproved extra features"})
    assert exc.value.status_code == 409
    with pytest.raises(HTTPException) as repository_exc:
        _validate_delivery_scope_immutable(row, {"backend_repository": "https://github.com/example/other"})
    assert repository_exc.value.status_code == 409
