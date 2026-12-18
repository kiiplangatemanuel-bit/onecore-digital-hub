import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.api.document_center_exports import BulkExportIn, MAX_BULK_EXPORT_BYTES, _check_bulk_export_size


def test_bulk_export_is_bounded_to_twenty_five_documents():
    assert len(BulkExportIn(document_ids=list(range(1, 26))).document_ids) == 25
    with pytest.raises(ValidationError):
        BulkExportIn(document_ids=list(range(1, 27)))


def test_bulk_export_requires_at_least_one_document():
    with pytest.raises(ValidationError):
        BulkExportIn(document_ids=[])


def test_document_search_preview_and_bulk_export_routes_are_mounted():
    from app.main import app

    paths = set(app.openapi()["paths"])
    assert "/api/v1/workspace/documents/search" in paths
    assert "/api/v1/workspace/documents/{document_id}/preview" in paths
    assert "/api/v1/workspace/documents/{document_id}/download" in paths
    assert "/api/v1/workspace/documents/bulk-export" in paths


def test_document_search_route_uses_shared_documents_entitlement():
    from app.core.authorization import module_for_request_path, request_module_action

    assert module_for_request_path("/api/v1/workspace/documents/search") == "documents"
    assert request_module_action("/api/v1/workspace/documents/bulk-export", "POST") == ("documents", "read")


def test_bulk_export_rejects_more_than_fifty_megabytes():
    _check_bulk_export_size(MAX_BULK_EXPORT_BYTES)
    with pytest.raises(HTTPException) as exc:
        _check_bulk_export_size(MAX_BULK_EXPORT_BYTES + 1)
    assert exc.value.status_code == 413
