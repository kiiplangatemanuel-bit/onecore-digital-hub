"""Scheduled document archival, recovery verification and approved disposal.

Runs inside the existing OneCore API process and uses the existing tenant-scoped
PostgreSQL models plus private S3-compatible object storage.
"""
import hashlib
import json
import logging
import uuid
from datetime import datetime, timezone

from botocore.exceptions import ClientError
from sqlalchemy import text

from app.core.config import settings
from app.core.database import SessionLocal, engine
from app.core.models import AuditEvent, Organization, Record
from app.core.platform_commerce_models import ManagedFile, ManagedFileVersion
from app.core.security import set_verified_organization_context, set_verified_branch_scope
from app.services.document_retention import document_has_active_legal_hold, effective_retention_days, resolve_referenced_file_ids

logger = logging.getLogger("onecore.document_retention")
LOCK_KEY = 0x4F4E45524554454E
MODULE = "document_center"
DOC_TYPE = "document"
ARCHIVE_TYPE = "retention_archive"
DISPOSAL_TYPE = "retention_disposal_request"


def _utc():
    return datetime.now(timezone.utc)


def _s3():
    from app.api.platform_commerce import _s3 as shared_s3
    return shared_s3()


def _sha256_object(client, key):
    response = client.get_object(Bucket=settings.s3_bucket, Key=key)
    body = response["Body"]
    digest = hashlib.sha256()
    size = 0
    while True:
        chunk = body.read(1024 * 1024)
        if not chunk:
            break
        size += len(chunk)
        digest.update(chunk)
    return digest.hexdigest(), size


def _object_missing(exc):
    if not isinstance(exc, ClientError):
        return False
    code = str(exc.response.get("Error", {}).get("Code", ""))
    return code in {"404", "NoSuchKey", "NotFound"}


def _copy_and_verify(client, source_key, target_key, expected_sha, organization_id):
    client.copy_object(
        Bucket=settings.s3_bucket,
        Key=target_key,
        CopySource={"Bucket": settings.s3_bucket, "Key": source_key},
        MetadataDirective="REPLACE",
        Metadata={"sha256": expected_sha, "organization_id": str(organization_id),
                  "archive_verified": "pending"},
    )
    actual_sha, size = _sha256_object(client, target_key)
    if actual_sha != expected_sha:
        raise RuntimeError(f"Archive checksum mismatch for object {source_key}")
    client.copy_object(
        Bucket=settings.s3_bucket,
        Key=target_key,
        CopySource={"Bucket": settings.s3_bucket, "Key": target_key},
        MetadataDirective="REPLACE",
        Metadata={"sha256": expected_sha, "organization_id": str(organization_id),
                  "archive_verified": "true"},
    )
    return {"archive_key": target_key, "sha256": actual_sha, "size_bytes": size}


def _file_manifest(db, organization_id, document_data):
    file_ids = resolve_referenced_file_ids(db, organization_id, document_data)
    manifest = []
    files = db.query(ManagedFile).filter(
        ManagedFile.organization_id == organization_id,
        ManagedFile.id.in_(sorted(file_ids)),
        ManagedFile.is_folder.is_(False),
    ).with_for_update().all() if file_ids else []
    for file_row in files:
        versions = db.query(ManagedFileVersion).filter_by(
            organization_id=organization_id, file_id=file_row.id
        ).order_by(ManagedFileVersion.version_number.asc()).with_for_update().all()
        entries = [{
            "version_id": version.id,
            "version_number": version.version_number,
            "object_key": version.object_key,
            "sha256": version.sha256,
            "size_bytes": version.size_bytes,
            "content_type": version.content_type,
        } for version in versions]
        if not entries:
            entries.append({
                "version_id": None, "version_number": 1, "object_key": file_row.object_key,
                "sha256": file_row.sha256, "size_bytes": file_row.size_bytes,
                "content_type": file_row.content_type,
            })
        elif file_row.object_key and file_row.object_key not in {item["object_key"] for item in entries}:
            entries.append({
                "version_id": None,
                "version_number": max(item["version_number"] for item in entries) + 1,
                "object_key": file_row.object_key, "sha256": file_row.sha256,
                "size_bytes": file_row.size_bytes, "content_type": file_row.content_type,
            })
        manifest.append({
            "file_id": file_row.id, "name": file_row.name,
            "classification": file_row.classification, "versions": entries,
        })
    missing_ids = file_ids - {item["file_id"] for item in manifest}
    if missing_ids:
        raise RuntimeError(f"Linked managed files are missing or outside tenant: {sorted(missing_ids)}")
    return manifest


def _has_any_hold(db, organization_id, document, manifest):
    return document_has_active_legal_hold(
        db, organization_id, document.data or {}, document.branch_id,
        {int(item["file_id"]) for item in manifest},
    )


def run_document_archival(limit_per_organization=250):
    """Copy eligible documents and every known linked version to a verified archive."""
    if engine.dialect.name != "postgresql":
        return 0
    processed = 0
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
                        policies_row = db.query(Record).filter_by(
                            organization_id=organization_id, module_key=MODULE,
                            record_type="retention_policy",
                        ).first()
                        policies = (policies_row.data or {}).get("policies", {}) if policies_row else {}
                        docs = db.query(Record).filter_by(
                            organization_id=organization_id, module_key=MODULE, record_type=DOC_TYPE,
                        ).order_by(Record.id.asc()).with_for_update(skip_locked=True).limit(
                            max(1, min(int(limit_per_organization), 1000))
                        ).all()
                        for document in docs:
                            data = dict(document.data or {})
                            if data.get("status") != "published" or data.get("retention_archive_record_id"):
                                continue
                            policy = policies.get(data.get("category"), {})
                            if not policy.get("archive_on_expiry"):
                                continue
                            created = document.created_at
                            if created is None:
                                continue
                            if created.tzinfo is None:
                                created = created.replace(tzinfo=timezone.utc)
                            retention_days = effective_retention_days(
                                db, organization_id, data.get("category"), document.branch_id,
                                int(policy.get("retention_days", 36500)),
                            )
                            if (_utc() - created).days < retention_days:
                                continue
                            try:
                                manifest = _file_manifest(db, organization_id, data)
                                if _has_any_hold(db, organization_id, document, manifest):
                                    continue
                            except Exception:
                                logger.exception(
                                    "Document retention preflight failed; organization=%s document=%s",
                                    organization_id, document.id,
                                )
                                continue
                            client = _s3()
                            archive_manifest = []
                            try:
                                for file_item in manifest:
                                    archived_versions = []
                                    for version in file_item["versions"]:
                                        source_key = version["object_key"]
                                        archive_key = (
                                            f"organizations/{organization_id}/document-archives/"
                                            f"{document.id}/{file_item['file_id']}/"
                                            f"{version['version_number']}-{hashlib.sha256(source_key.encode()).hexdigest()[:16]}"
                                        )
                                        archived = _copy_and_verify(
                                            client, source_key, archive_key, version["sha256"], organization_id
                                        )
                                        archived_versions.append({**version, **archived})
                                    archive_manifest.append({
                                        "file_id": file_item["file_id"], "name": file_item["name"],
                                        "versions": archived_versions,
                                    })
                            except Exception:
                                logger.exception("Document archive failed; organization=%s document=%s",
                                                 organization_id, document.id)
                                continue
                            snapshot = {
                                key: data.get(key) for key in (
                                    "document_key", "title", "category", "version", "template_id",
                                    "template_version", "template_body", "values", "source_category",
                                    "source_module_key", "source_record_type", "source_record_id",
                                    "source_record_hash", "signed_file_id", "signed_file_version_id",
                                    "signer_name", "signed_at", "signature_reference",
                                ) if key in data
                            }
                            snapshot_hash = hashlib.sha256(
                                json.dumps(snapshot, sort_keys=True, separators=(",", ":"), default=str).encode()
                            ).hexdigest()
                            archive_data = {
                                "document_id": document.id, "category": data.get("category"),
                                "status": "verified", "manifest": archive_manifest,
                                "document_snapshot": snapshot, "document_snapshot_sha256": snapshot_hash,
                                "archived_at": _utc().isoformat(),
                                "source_created_at": created.isoformat(),
                                "checksum_algorithm": "sha256",
                                "recovery_verified_at": None,
                            }
                            archive_row = Record(
                                organization_id=organization_id, module_key=MODULE,
                                record_type=ARCHIVE_TYPE, data=archive_data,
                                branch_id=document.branch_id, created_by=document.created_by,
                            )
                            db.add(archive_row)
                            db.flush()
                            data["retention_archive_record_id"] = archive_row.id
                            data["retention_archived_at"] = archive_data["archived_at"]
                            document.data = data
                            db.add(AuditEvent(
                                actor_user_id=document.created_by, organization_id=organization_id,
                                action="document.retention_archived", resource_type="document",
                                resource_id=str(document.id),
                                detail=f"archive_record_id={archive_row.id};files={len(archive_manifest)}",
                            ))
                            db.commit()
                            processed += 1
                except Exception:
                    logger.exception("Document archival iteration failed for organization=%s", organization_id)
            return processed
        finally:
            lock_connection.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": LOCK_KEY})


def verify_document_archive_recovery(limit=500):
    """Read archived objects back and verify SHA-256 before recording a restore-check result."""
    if engine.dialect.name != "postgresql":
        return 0
    verified = 0
    with SessionLocal() as db:
        organization_ids = [row[0] for row in db.query(Organization.id).order_by(Organization.id)]
    for organization_id in organization_ids:
        try:
            with SessionLocal() as db:
                set_verified_organization_context(db, organization_id)
                set_verified_branch_scope(db, "*")
                archives = db.query(Record).filter_by(
                    organization_id=organization_id, module_key=MODULE, record_type=ARCHIVE_TYPE,
                ).order_by(Record.id.asc()).with_for_update(skip_locked=True).limit(
                    max(1, min(int(limit), 2000))
                ).all()
                client = _s3()
                for archive in archives:
                    data = dict(archive.data or {})
                    if data.get("status") not in {"verified", "recovery_failed"}:
                        continue
                    ok = True
                    snapshot = data.get("document_snapshot") or {}
                    snapshot_hash = hashlib.sha256(
                        json.dumps(snapshot, sort_keys=True, separators=(",", ":"), default=str).encode()
                    ).hexdigest()
                    if snapshot_hash != data.get("document_snapshot_sha256"):
                        ok = False
                    for file_item in data.get("manifest", []):
                        for version in file_item.get("versions", []):
                            try:
                                restore_key = (
                                    f"organizations/{organization_id}/document-restore-check/"
                                    f"{archive.id}/{uuid.uuid4().hex}"
                                )
                                try:
                                    client.copy_object(
                                        Bucket=settings.s3_bucket, Key=restore_key,
                                        CopySource={"Bucket": settings.s3_bucket, "Key": version["archive_key"]},
                                        MetadataDirective="REPLACE",
                                        Metadata={"sha256": version["sha256"], "restore_check": "true"},
                                    )
                                    digest, size = _sha256_object(client, restore_key)
                                    if digest != version["sha256"] or size != version["size_bytes"]:
                                        ok = False
                                finally:
                                    client.delete_object(Bucket=settings.s3_bucket, Key=restore_key)
                            except Exception:
                                ok = False
                    data["recovery_verified_at"] = _utc().isoformat() if ok else None
                    data["recovery_verification_status"] = "passed" if ok else "failed"
                    data["status"] = "verified" if ok else "recovery_failed"
                    archive.data = data
                    document = db.query(Record).filter_by(
                        id=data.get("document_id"), organization_id=organization_id,
                        module_key=MODULE, record_type=DOC_TYPE,
                    ).with_for_update().first()
                    if document:
                        document_data = dict(document.data or {})
                        document_data["retention_recovery_verification_status"] = (
                            "passed" if ok else "failed"
                        )
                        document_data["retention_recovery_verified_at"] = (
                            data["recovery_verified_at"] if ok else None
                        )
                        document.data = document_data
                    db.add(AuditEvent(
                        actor_user_id=None, organization_id=organization_id,
                        action="document.archive_recovery_verified" if ok else "document.archive_recovery_failed",
                        resource_type="document_retention_archive", resource_id=str(archive.id),
                        detail=f"document_id={data.get('document_id')};status={data['recovery_verification_status']}",
                    ))
                    if ok:
                        verified += 1
                db.commit()
        except Exception:
            logger.exception("Archive recovery verification failed for organization=%s", organization_id)
    return verified


def run_approved_document_disposals(limit=100):
    """Execute only independently approved disposal requests after a final hold check."""
    if engine.dialect.name != "postgresql":
        return 0
    disposed = 0
    with SessionLocal() as db:
        organization_ids = [row[0] for row in db.query(Organization.id).order_by(Organization.id)]
    for organization_id in organization_ids:
        try:
            with SessionLocal() as db:
                set_verified_organization_context(db, organization_id)
                set_verified_branch_scope(db, "*")
                requests = db.query(Record).filter_by(
                    organization_id=organization_id, module_key=MODULE,
                    record_type=DISPOSAL_TYPE,
                ).order_by(Record.id.asc()).with_for_update(skip_locked=True).limit(
                    max(1, min(int(limit), 500))
                ).all()
                for request in requests:
                    request_data = dict(request.data or {})
                    if request_data.get("status") != "approved":
                        continue
                    document_id = int(request_data["document_id"])
                    document = db.query(Record).filter_by(
                        id=document_id, organization_id=organization_id,
                        module_key=MODULE, record_type=DOC_TYPE,
                    ).with_for_update().first()
                    archive = db.query(Record).filter_by(
                        id=int(request_data["archive_record_id"]), organization_id=organization_id,
                        module_key=MODULE, record_type=ARCHIVE_TYPE,
                    ).with_for_update().first()
                    archive_data = dict(archive.data or {}) if archive else {}
                    if (not document or not archive or archive_data.get("status") != "verified"
                            or archive_data.get("recovery_verification_status") != "passed"
                            or request_data.get("requested_by_user_id") == request_data.get("approved_by_user_id")):
                        request_data["status"] = "blocked"
                        request_data["failure_reason"] = "independent_approval_and_verified_archive_required"
                        request.data = request_data
                        db.commit()
                        continue
                    policy_row = db.query(Record).filter_by(
                        organization_id=organization_id, module_key=MODULE,
                        record_type="retention_policy",
                    ).first()
                    policy = ((policy_row.data or {}).get("policies") or {}).get(
                        (document.data or {}).get("category"), {}
                    ) if policy_row else {}
                    retention_days = effective_retention_days(
                        db, organization_id, (document.data or {}).get("category"),
                        document.branch_id, int(policy.get("retention_days", 36500)),
                    )
                    created_at = document.created_at or _utc()
                    if created_at.tzinfo is None:
                        created_at = created_at.replace(tzinfo=timezone.utc)
                    if (_utc() - created_at).days < retention_days:
                        request_data["status"] = "blocked"
                        request_data["failure_reason"] = "retention_period_not_elapsed"
                        request.data = request_data
                        db.commit()
                        continue
                    manifest = _file_manifest(db, organization_id, document.data or {})
                    if _has_any_hold(db, organization_id, document, manifest):
                        request_data["status"] = "blocked"
                        request_data["failure_reason"] = "active_legal_hold"
                        request.data = request_data
                        db.commit()
                        continue
                    client = _s3()
                    keys = set()
                    for file_item in manifest:
                        for version in file_item["versions"]:
                            keys.add(version["object_key"])
                    for file_item in (archive.data or {}).get("manifest", []):
                        for version in file_item.get("versions", []):
                            keys.add(version["archive_key"])
                    try:
                        for key in sorted(keys):
                            client.delete_object(Bucket=settings.s3_bucket, Key=key)
                            try:
                                client.head_object(Bucket=settings.s3_bucket, Key=key)
                                raise RuntimeError(f"Object still exists after disposal: {key}")
                            except Exception as exc:
                                if not _object_missing(exc):
                                    raise
                    except Exception as exc:
                        request_data["attempts"] = int(request_data.get("attempts", 0)) + 1
                        request_data["last_attempt_error"] = type(exc).__name__
                        request_data["last_attempt_at"] = _utc().isoformat()
                        # Keep the independent approval intact; the idempotent worker retries
                        # any objects left behind after a partial storage deletion.
                        request.data = request_data
                        db.commit()
                        continue
                    for file_id in resolve_referenced_file_ids(db, organization_id, document.data or {}):
                        file_row = db.query(ManagedFile).filter_by(
                            id=file_id, organization_id=organization_id
                        ).first()
                        if file_row:
                            file_row.deleted_at = _utc()
                    doc_data = dict(document.data or {})
                    if doc_data.get("signed_file_id"):
                        doc_data["disposed_signed_file_id"] = doc_data.pop("signed_file_id")
                        doc_data.pop("signed_file_version_id", None)
                        doc_data.pop("signed_file_version_number", None)
                    doc_data.update({
                        "status": "disposed", "disposed_at": _utc().isoformat(),
                        "disposal_request_id": request.id, "template_body": "",
                        "values": {}, "content_redacted": True,
                        "retention_recovery_verification_status": "disposed",
                    })
                    document.data = doc_data
                    request_data["status"] = "completed"
                    request_data["completed_at"] = _utc().isoformat()
                    request.data = request_data
                    archive_data = dict(archive.data or {})
                    archive_data["status"] = "disposed"
                    archive_data["document_snapshot"] = {}
                    archive.data = archive_data
                    db.add(AuditEvent(
                        actor_user_id=request_data.get("approved_by_user_id"),
                        organization_id=organization_id, action="document.retention_disposed",
                        resource_type="document", resource_id=str(document.id),
                        detail=f"disposal_request_id={request.id};files={len(keys)}",
                    ))
                    db.commit()
                    disposed += 1
        except Exception:
            logger.exception("Approved document disposal failed for organization=%s", organization_id)
    return disposed
