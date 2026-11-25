"""Shared retention, archive-manifest and legal-hold primitives.

All lookups are tenant-scoped by callers. This module never deletes objects; disposal
is performed only by the separately approved retention worker.
"""
from __future__ import annotations

from datetime import datetime, timezone


FILE_REFERENCE_KEYS = {
    "signed_file_id", "managed_file_id", "file_id", "evidence_file_id",
    "attachment_file_id", "document_file_id", "source_file_id",
}
FILE_REFERENCE_LIST_KEYS = {
    "linked_file_ids", "managed_file_ids", "file_ids", "attachment_file_ids",
}


def referenced_file_ids(value) -> set[int]:
    """Find explicit managed-file references recursively without guessing arbitrary IDs."""
    found: set[int] = set()
    if isinstance(value, dict):
        for key, child in value.items():
            if key in FILE_REFERENCE_KEYS:
                try:
                    found.add(int(child))
                except (TypeError, ValueError):
                    pass
            elif key in FILE_REFERENCE_LIST_KEYS and isinstance(child, list):
                for item in child:
                    try:
                        found.add(int(item))
                    except (TypeError, ValueError):
                        continue
            found.update(referenced_file_ids(child))
    elif isinstance(value, list):
        for child in value:
            found.update(referenced_file_ids(child))
    return found


def record_places_hold(value) -> bool:
    """Recognise active hold flags on source records and Document Centre records."""
    if not isinstance(value, dict):
        return False
    if value.get("retention_hold") is True or value.get("legal_hold") is True:
        return True
    hold = value.get("legal_hold")
    return isinstance(hold, dict) and hold.get("active") is True


def file_is_under_legal_hold(db, organization_id: int, file_id: int) -> bool:
    """Check every tenant Record, not only Document Centre documents."""
    from app.core.models import Record
    rows = db.query(Record).filter(Record.organization_id == organization_id).all()
    for row in rows:
        data = row.data or {}
        if record_places_hold(data) and int(file_id) in referenced_file_ids(data):
            return True
        # A held source record may link a Document Centre document which then links
        # the file. Resolve that chain within this tenant before allowing disposal.
        if record_places_hold(data):
            linked_documents = data.get("linked_document_ids") or data.get("document_ids") or []
            try:
                document_ids = {int(item) for item in linked_documents}
            except (TypeError, ValueError):
                document_ids = set()
            if document_ids:
                docs = db.query(Record).filter(
                    Record.organization_id == organization_id,
                    Record.module_key == "document_center",
                    Record.record_type == "document",
                    Record.id.in_(document_ids),
                ).all()
                if any(int(file_id) in referenced_file_ids(doc.data or {}) for doc in docs):
                    return True
    return False


def retention_expiry(created_at, retention_days: int, now=None):
    now = now or datetime.now(timezone.utc)
    if created_at is None:
        return None
    value = created_at
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.replace() if (now - value).days >= int(retention_days) else None


def resolve_referenced_file_ids(db, organization_id: int, value) -> set[int]:
    """Resolve direct file IDs, version IDs and explicit private object keys to file IDs."""
    from app.core.platform_commerce_models import ManagedFile, ManagedFileVersion
    file_ids = referenced_file_ids(value)
    version_ids = referenced_file_version_ids(value)
    object_keys = referenced_object_keys(value)
    if version_ids:
        file_ids.update(
            int(item[0]) for item in db.query(ManagedFileVersion.file_id).filter(
                ManagedFileVersion.organization_id == organization_id,
                ManagedFileVersion.id.in_(version_ids),
            ).all()
        )
    if object_keys:
        file_ids.update(
            int(item[0]) for item in db.query(ManagedFile.id).filter(
                ManagedFile.organization_id == organization_id,
                ManagedFile.object_key.in_(object_keys),
            ).all()
        )
        file_ids.update(
            int(item[0]) for item in db.query(ManagedFileVersion.file_id).filter(
                ManagedFileVersion.organization_id == organization_id,
                ManagedFileVersion.object_key.in_(object_keys),
            ).all()
        )
    return file_ids


def healthcare_branch_retention_policy(db, organization_id: int, branch_id: str | None) -> dict:
    """Read the existing encrypted Healthcare retention policy; fail closed when absent."""
    if not branch_id:
        return {"legal_hold": True, "clinical_record_years": 100}
    from app.core.models import HealthcareResource
    from app.api.healthcare_hospital import _payload
    row = db.query(HealthcareResource).filter_by(
        organization_id=organization_id, branch_id=branch_id,
        resource_type="retention_policy", external_key=f"policy:{branch_id}",
    ).first()
    if not row:
        return {"legal_hold": True, "clinical_record_years": 100}
    try:
        value = _payload(row)
    except Exception:
        return {"legal_hold": True, "clinical_record_years": 100}
    return value if isinstance(value, dict) else {"legal_hold": True, "clinical_record_years": 100}


def document_has_active_legal_hold(db, organization_id: int, document_data: dict,
                                   branch_id: str | None, file_ids: set[int]) -> bool:
    if (document_data or {}).get("retention_hold") is True:
        return True
    if ((document_data or {}).get("source_category") == "healthcare_management"
            or (document_data or {}).get("category") in {
                "patient_discharge_summary", "clinical_note", "lab_report", "prescription", "insurance_claim"
            }):
        if healthcare_branch_retention_policy(db, organization_id, branch_id).get("legal_hold", True):
            return True
    return any(file_is_under_legal_hold(db, organization_id, file_id) for file_id in file_ids)


def effective_retention_days(db, organization_id: int, category: str,
                              branch_id: str | None, configured_days: int) -> int:
    days = int(configured_days)
    if category in {"patient_discharge_summary", "clinical_note", "lab_report",
                    "prescription", "insurance_claim"}:
        policy = healthcare_branch_retention_policy(db, organization_id, branch_id)
        days = max(days, int(policy.get("clinical_record_years", 100)) * 365)
    return days
