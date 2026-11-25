import pytest
from fastapi import HTTPException

from app.api.document_center import (
    TemplateIn,
    _template_placeholders,
    _validate_template,
    _workflow_approved,
)


def test_template_placeholder_extraction_and_declaration_validation():
    body = "Employment agreement between {{ employer_name }} and {{ employee_name }}. Salary: {{ salary }}"
    assert _template_placeholders(body) == ["employer_name", "employee_name", "salary"]
    payload = TemplateIn(
        name="Employment contract", category="employment_contract", body=body,
        placeholders=["salary", "employee_name", "employer_name"],
    )
    assert _validate_template(payload) == ["employer_name", "employee_name", "salary"]


def test_template_rejects_undeclared_or_missing_placeholders():
    payload = TemplateIn(
        name="Employment contract", category="employment_contract",
        body="This contract is for {{ employee_name }}.",
        placeholders=["employer_name"],
    )
    with pytest.raises(HTTPException) as exc:
        _validate_template(payload)
    assert exc.value.status_code == 422


def test_template_rejects_unknown_document_categories():
    payload = TemplateIn(
        name="Custom contract", category="unknown_document_type",
        body="No placeholders", placeholders=[],
    )
    with pytest.raises(HTTPException) as exc:
        _validate_template(payload)
    assert exc.value.status_code == 422


def test_workflow_approval_is_bound_to_same_tenant_and_resource():
    class Query:
        def __init__(self, row): self.row = row
        def filter_by(self, **kwargs):
            assert kwargs["organization_id"] == 44
            return self
        def first(self): return self.row
    class DB:
        def __init__(self, row): self.row = row
        def query(self, model): return Query(self.row)
    membership = type("Membership", (), {"organization_id": 44})()
    approved = type("Workflow", (), {"data": {
        "status": "approved", "module_key": "document_center",
        "resource_type": "document", "resource_id": "91",
    }})()
    assert _workflow_approved(DB(approved), membership, 12, "document", 91) is approved
    with pytest.raises(HTTPException) as exc:
        _workflow_approved(DB(approved), membership, 12, "document_template", 91)
    assert exc.value.status_code == 409


def test_document_centre_and_logo_routes_are_mounted():
    from app.main import app

    paths = set(app.openapi()["paths"])
    assert "/api/v1/workspace/documents/identity" in paths
    assert "/api/v1/workspace/documents/templates" in paths
    assert "/api/v1/workspace/documents/{document_id}/submit-review" in paths
    assert "/api/v1/workspace/documents/{document_id}/publish" in paths
    assert "/api/v1/workspace/documents/{document_id}/signed-file/upload" in paths
    assert "/api/v1/workspace/documents/{document_id}/signed-file" in paths
    assert "/api/v1/workspace/documents/{document_id}/pdf" in paths
    assert "/api/v1/workspace/communication/brand/logo" in paths


def test_document_routes_are_gated_by_the_shared_documents_entitlement():
    from app.core.authorization import module_for_request_path, request_module_action

    assert module_for_request_path("/api/v1/workspace/documents") == "documents"
    assert request_module_action(
        "/api/v1/workspace/documents/12/signed-file/upload", "POST"
    ) == ("documents", "update")


def test_contract_acknowledgement_hash_is_stable_and_version_bound():
    from app.api.document_center import _contract_content_hash

    data = {
        "version": 1, "title": "Employment agreement",
        "category": "employment_contract", "template_version": 2,
        "template_body": "Agreement for {{ employee_name }}",
        "values": {"employee_name": "A. Employee"},
    }
    first = _contract_content_hash(data)
    assert first == _contract_content_hash(dict(data))
    assert len(first) == 64
    changed = {**data, "version": 2}
    assert _contract_content_hash(changed) != first


def test_contract_lifecycle_routes_are_mounted():
    from app.main import app

    paths = set(app.openapi()["paths"])
    assert "/api/v1/workspace/documents/recipients" in paths
    assert "/api/v1/workspace/documents/my-assignments" in paths
    assert "/api/v1/workspace/documents/{document_id}/assign" in paths
    assert "/api/v1/workspace/documents/{document_id}/mark-viewed" in paths
    assert "/api/v1/workspace/documents/{document_id}/acknowledge" in paths


def test_contract_lifecycle_uses_shared_document_permissions():
    from app.core.authorization import request_module_action

    assert request_module_action("/api/v1/workspace/documents/10/assign", "POST") == ("documents", "update")
    assert request_module_action("/api/v1/workspace/documents/10/mark-viewed", "POST") == ("documents", "read")
    assert request_module_action("/api/v1/workspace/documents/10/acknowledge", "POST") == ("documents", "read")


def test_retention_and_lifecycle_routes_are_registered():
    from app.main import app

    paths = set(app.openapi()["paths"])
    assert "/api/v1/workspace/documents/{document_id}/lifecycle" in paths
    assert "/api/v1/workspace/documents/{document_id}/retention-hold" in paths
    assert "/api/v1/workspace/documents/retention-policy" in paths


def test_document_retention_policy_validates_supported_category_and_period():
    from app.api.document_center import DocumentRetentionPolicyIn

    valid = DocumentRetentionPolicyIn(
        category="employment_contract", retention_days=2555, archive_on_expiry=True
    )
    assert valid.retention_days == 2555
    with pytest.raises(Exception):
        DocumentRetentionPolicyIn(category="employment_contract", retention_days=0)

def test_document_delivery_status_and_retry_routes_are_registered():
    from app.main import app
    paths = app.openapi()["paths"]
    assert "get" in paths["/api/v1/workspace/documents/{document_id}/deliveries"]
    assert "post" in paths["/api/v1/workspace/documents/{document_id}/deliveries/{delivery_id}/retry"]


def test_document_lifecycle_delivery_keys_match_outbox_material():
    import hashlib
    from app.api.document_center import _lifecycle_reminder_event_key
    material = "document:42:contract_expired:2026-11-20"
    expected = "document_lifecycle_reminder:" + hashlib.sha256(material.encode("utf-8")).hexdigest()
    assert _lifecycle_reminder_event_key(42, "contract_expired", "2026-11-20") == expected


def test_retention_disposal_and_source_adapter_routes_are_registered():
    from app.main import app
    paths = app.openapi()["paths"]
    assert "post" in paths["/api/v1/workspace/documents/{document_id}/disposal-request"]
    assert "post" in paths["/api/v1/workspace/documents/{document_id}/disposal-request/{request_id}/approve"]
    assert "get" in paths["/api/v1/workspace/documents/source-adapters"]
    assert "put" in paths["/api/v1/workspace/documents/templates/{template_id}/automation"]


def test_retention_scheduler_and_generation_scheduler_are_registered_in_lifespan_source():
    from pathlib import Path
    main_source = Path("app/main.py").read_text()
    assert "_document_retention_maintenance_loop" in main_source
    assert "_document_source_generation_loop" in main_source
