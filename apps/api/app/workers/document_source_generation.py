"""Generate draft Document Centre records from registered BOS source workflows.

The worker only processes published, explicitly automated templates and tenant Record
sources that pass the category adapter registry. Generated documents remain drafts
until the organisation's normal review and publication workflow completes.
"""
import hashlib
import json
import logging
import re
from datetime import datetime, timezone

from sqlalchemy import text

from app.core.database import SessionLocal, engine
from app.core.models import Organization, Record
from app.core.security import set_verified_organization_context, set_verified_branch_scope
from app.services.document_source_registry import CATEGORY_SOURCES, nested_value, source_is_allowed

logger = logging.getLogger("onecore.document_source_generation")
LOCK_KEY = 0x4F4E45434447454E
MODULE = "document_center"
TEMPLATE_TYPE = "document.template"
DOCUMENT_TYPE = "document"
CURSOR_TYPE = "document_generation_cursor"
PLACEHOLDER = re.compile(r"{{\\s*([a-zA-Z][a-zA-Z0-9_]*)\\s*}}")


def _utc():
    return datetime.now(timezone.utc)


def _source_hash(data):
    return hashlib.sha256(json.dumps(data or {}, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def _render_title(template, values):
    return PLACEHOLDER.sub(lambda match: str(values.get(match.group(1), "")), template)


def run_document_source_generation(limit_per_organization=500):
    """Generate one draft per new source revision and configured published template."""
    if engine.dialect.name != "postgresql":
        return 0
    generated = 0
    with engine.connect() as lock_connection:
        acquired = lock_connection.execute(
            text("SELECT pg_try_advisory_lock(:key)"), {"key": LOCK_KEY}
        ).scalar_one()
        if not acquired:
            return 0
        try:
            with SessionLocal() as db:
                organization_ids = [row[0] for row in db.query(Organization.id).order_by(Organization.id)]
            for organization_id in organization_ids:
                try:
                    with SessionLocal() as db:
                        set_verified_organization_context(db, organization_id)
                        set_verified_branch_scope(db, "*")
                        templates = db.query(Record).filter_by(
                            organization_id=organization_id, module_key=MODULE,
                            record_type=TEMPLATE_TYPE,
                        ).all()
                        cursors = db.query(Record).filter_by(
                            organization_id=organization_id, module_key=MODULE,
                            record_type=CURSOR_TYPE,
                        ).all()
                        cursor_map = {
                            (int((item.data or {}).get("template_id", 0)),
                             int((item.data or {}).get("source_record_id", 0))): item
                            for item in cursors
                        }
                        for template in templates:
                            template_data = template.data or {}
                            automation = template_data.get("automation") or {}
                            if template_data.get("status") != "published" or not automation.get("enabled"):
                                continue
                            category = automation.get("solution_category")
                            module_key = automation.get("source_module_key")
                            record_types = set(automation.get("source_record_types") or [])
                            field_map = automation.get("field_map") or {}
                            if category not in CATEGORY_SOURCES or not record_types or not field_map:
                                continue
                            if set(field_map) != set(template_data.get("placeholders") or []):
                                logger.error("Document automation placeholder map mismatch template=%s", template.id)
                                continue
                            source_candidates = []
                            direct_records = db.query(Record).filter_by(
                                organization_id=organization_id, module_key=module_key,
                            ).order_by(Record.id.asc()).limit(
                                max(1, min(int(limit_per_organization), 2000))
                            ).all()
                            source_candidates.extend(
                                (item, item.record_type, item.data or {}, item.module_key)
                                for item in direct_records
                            )
                            event_records = db.query(Record).filter_by(
                                organization_id=organization_id,
                                module_key="document_source_events", record_type="source_event",
                            ).order_by(Record.id.asc()).limit(
                                max(1, min(int(limit_per_organization), 2000))
                            ).all()
                            for event_record in event_records:
                                event_data = event_record.data or {}
                                if event_data.get("source_module_key") != module_key:
                                    continue
                                event_type = str(event_data.get("source_record_type") or "")
                                if event_type not in record_types:
                                    continue
                                snapshot = dict(event_data.get("source_snapshot") or {})
                                snapshot["source_model_id"] = event_data.get("source_model_id")
                                snapshot["source_model"] = event_data.get("source_model")
                                snapshot["source_hash"] = event_data.get("source_hash")
                                source_candidates.append((event_record, event_type, snapshot, module_key))
                            for source, source_type, source_data, source_module_key in source_candidates:
                                if source_type not in record_types or not source_is_allowed(
                                    category, source_module_key, source_type
                                ):
                                    continue
                                allowed_statuses = set(automation.get("allowed_statuses") or [])
                                if allowed_statuses and str(source_data.get("status", "")) not in allowed_statuses:
                                    continue
                                patient_value = source_data.get("patient")
                                patient_id = source_data.get("patient_id") or (
                                    patient_value.get("id") if isinstance(patient_value, dict) else None
                                )
                                if category == "healthcare_management" and not patient_id:
                                    # Clinical documents must always retain a patient-level access boundary.
                                    continue
                                cursor_key = (template.id, source.id)
                                cursor = cursor_map.get(cursor_key)
                                source_updated = source.updated_at or source.created_at or _utc()
                                if source_updated.tzinfo is None:
                                    source_updated = source_updated.replace(tzinfo=timezone.utc)
                                digest = _source_hash(source_data)
                                cursor_data = dict(cursor.data or {}) if cursor else {}
                                if (cursor_data.get("source_hash") == digest
                                        and cursor_data.get("source_updated_at") == source_updated.isoformat()):
                                    continue
                                values = {}
                                valid = True
                                for placeholder, source_path in field_map.items():
                                    value = nested_value(source_data, source_path)
                                    if value is None:
                                        valid = False
                                        break
                                    values[placeholder] = value
                                if not valid:
                                    continue
                                title = _render_title(str(automation.get("title_template") or template_data.get("name")),
                                                      values).strip()
                                if not title:
                                    continue
                                document_data = {
                                    "document_key": hashlib.sha256(
                                        f"{organization_id}:{template.id}:{source.id}:{digest}".encode()
                                    ).hexdigest(),
                                    "version": 1, "template_id": template.id,
                                    "template_version": template_data.get("version", 1),
                                    "title": title[:180], "category": category,
                                    "template_body": template_data.get("body", ""),
                                    "values": values, "status": "draft",
                                    "created_by_user_id": source.created_by,
                                    "created_at": _utc().isoformat(),
                                    "auto_generated": True,
                                    "source_category": category,
                                    "source_module_key": source_module_key,
                                    "source_record_type": source_type,
                                    "source_record_id": source.id,
                                    "source_record_updated_at": source_updated.isoformat(),
                                    "source_record_hash": digest,
                                }
                                if category == "healthcare_management":
                                    document_data["source_patient_id"] = patient_id
                                    document_data["clinical_access_required"] = True
                                document = Record(
                                    organization_id=organization_id, module_key=MODULE,
                                    record_type=DOCUMENT_TYPE, data=document_data,
                                    branch_id=source.branch_id, created_by=source.created_by,
                                )
                                db.add(document)
                                db.flush()
                                if cursor is None:
                                    cursor = Record(
                                        organization_id=organization_id, module_key=MODULE,
                                        record_type=CURSOR_TYPE,
                                        data={"template_id": template.id, "source_record_id": source.id},
                                        branch_id=source.branch_id, created_by=source.created_by,
                                    )
                                    db.add(cursor)
                                    cursor_map[cursor_key] = cursor
                                cursor_data.update({
                                    "source_hash": digest,
                                    "source_updated_at": source_updated.isoformat(),
                                    "last_generated_document_id": document.id,
                                    "generated_document_ids": (
                                        list(cursor_data.get("generated_document_ids") or []) + [document.id]
                                    )[-100:],
                                    "updated_at": _utc().isoformat(),
                                })
                                cursor.data = cursor_data
                                db.commit()
                                generated += 1
                except Exception:
                    logger.exception("Document generation failed for organization=%s", organization_id)
            return generated
        finally:
            lock_connection.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": LOCK_KEY})
