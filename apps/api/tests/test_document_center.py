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


def test_document_search_preview_download_and_bulk_export_routes_are_mounted():
    from app.main import app

    paths = app.openapi()["paths"]
    assert "/api/v1/workspace/documents/search" in paths
    assert "/api/v1/workspace/documents/{document_id}/preview" in paths
    assert "/api/v1/workspace/documents/{document_id}/download" in paths
    assert "/api/v1/workspace/documents/bulk-export" in paths
    assert "get" in paths["/api/v1/workspace/documents/{document_id}/preview"]
    assert "post" in paths["/api/v1/workspace/documents/bulk-export"]


def test_bulk_export_payload_is_bounded_and_rejects_empty_or_oversized_batches():
    from app.api.document_center import BulkExportIn
    from pydantic import ValidationError

    assert BulkExportIn(document_ids=[1, 2]).document_ids == [1, 2]
    with pytest.raises(ValidationError):
        BulkExportIn(document_ids=[])
    with pytest.raises(ValidationError):
        BulkExportIn(document_ids=list(range(1, 27)))


def test_document_search_route_uses_shared_documents_entitlement():
    from app.core.authorization import module_for_request_path, request_module_action

    assert module_for_request_path("/api/v1/workspace/documents/search") == "documents"
    assert module_for_request_path("/api/v1/workspace/documents/44/preview") == "documents"
    assert request_module_action("/api/v1/workspace/documents/bulk-export", "POST") == ("documents", "create")
