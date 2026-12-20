"""Superadmin-managed legal documents with immutable version history.

Uses the existing global portal_workflow_records and audit_events tables.
Only published versions are exposed through the public read endpoint.
"""
from datetime import datetime, timezone
import hashlib
import json
import uuid
from typing import Literal
from io import BytesIO
from xml.sax.saxutils import escape

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import AuditEvent, PortalWorkflowRecord, User
from app.core.platform_catalog_models import PlatformGlobalConfig
from app.core.security import current_user, require_platform_permission, platform_permissions_for_role
from app.core.platform_catalog_models import PlatformDocumentSignature
from app.services.document_security import (
    activate_signing_key, require_ceo_mfa, require_active_signing_key,
    sign_document_bytes, signature_summary, verify_document_bytes,
)

router = APIRouter(tags=["legal documents"])
COMPANY_SIGNATURE_CONFIG_KEY = "legal_company_ceo_signature"
PUBLIC_CONTACT_CONFIG_KEY = "onecore_public_contact"
DOCUMENT_TYPES = {
    "terms": "Terms & Conditions",
    "privacy": "Privacy Policy",
    "cookies": "Cookie Policy",
    "refund": "Refund & Cancellation Policy",
    "dpa": "Data Processing Agreement",
    "contract": "Contract",
    "agreement": "Agreement",
    "notice": "Official Notice",
    "policy": "Company Policy",
    "master_plan": "Company Master Plan",
}
MAX_BODY_LENGTH = 200_000
MAX_SIGNATURE_BYTES = 2 * 1024 * 1024
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

STARTER_DRAFTS = (
    {
        "document_type": "terms",
        "title": "OneCore Terms & Conditions (Draft)",
        "slug": "terms",
        "summary": "Starter outline only. Complete and obtain Kenyan legal counsel review before approval or publication.",
        "body": (
            "# DRAFT — LEGAL COUNSEL REVIEW REQUIRED\n\n"
            "This is a drafting outline, not approved legal advice or final contractual language.\n\n"
            "## Parties and scope\n[Identify OneCore Solutions Ltd, the contracting customer, covered products and services, and commencement date.]\n\n"
            "## Accounts and authorised users\n[Set account ownership, user responsibilities, access controls, and administrator obligations.]\n\n"
            "## Fees, subscriptions, and payment\n[Specify applicable pricing, taxes, billing cycles, payment methods, and changes.]\n\n"
            "## Customer data and privacy\n[Describe data roles and link to the approved Privacy Policy and Data Processing Agreement.]\n\n"
            "## Availability, support, and security\n[Describe service commitments, support channels, security responsibilities, and exclusions.]\n\n"
            "## Intellectual property and permitted use\n[Define ownership, licences, restrictions, and third-party materials.]\n\n"
            "## Suspension, termination, and data export\n[Set grounds, notice, effects, retention, and export arrangements.]\n\n"
            "## Liability, warranties, and indemnities\n[Insert counsel-approved provisions consistent with Kenyan law and the service.]\n\n"
            "## Governing law, disputes, and notices\n[Confirm governing law, dispute process, notice contacts, and effective date.]\n"
        ),
    },
    {
        "document_type": "privacy",
        "title": "OneCore Privacy Policy (Draft)",
        "slug": "privacy",
        "summary": "Starter outline only. Confirm actual processing and obtain Kenyan legal counsel review before publication.",
        "body": (
            "# DRAFT — LEGAL COUNSEL REVIEW REQUIRED\n\n"
            "This is a drafting outline. Verify every statement against OneCore's actual data practices.\n\n"
            "## Who we are\n[Insert verified company details and privacy contact.]\n\n"
            "## Data we collect and why\n[Inventory account, organisation, usage, support, billing, and other data; state each purpose and lawful basis.]\n\n"
            "## Customer and end-user data\n[Explain customer-controller and OneCore-processor roles where applicable; link to the DPA.]\n\n"
            "## Sharing, subprocessors, and transfers\n[List actual recipients, subprocessors, locations, and safeguards.]\n\n"
            "## Retention and security\n[Document actual retention periods, deletion processes, and safeguards without overstating guarantees.]\n\n"
            "## Individual rights and complaints\n[Explain applicable rights, request channels, response process, and regulator contact.]\n\n"
            "## Cookies and contact\n[Link to the Cookie Policy and provide verified contact details.]\n"
        ),
    },
    {
        "document_type": "cookies",
        "title": "OneCore Cookie Policy (Draft)",
        "slug": "cookie-policy",
        "summary": "Starter outline only. Inventory deployed cookies and obtain Kenyan legal counsel review before publication.",
        "body": (
            "# DRAFT — LEGAL COUNSEL REVIEW REQUIRED\n\n"
            "## Technologies in use\n[Inventory cookies and similar technologies actually deployed on each OneCore surface.]\n\n"
            "## Purposes and providers\n[For each technology, identify provider, purpose, duration, and whether it is essential or optional.]\n\n"
            "## Consent and preferences\n[Describe the actual consent controls and how users can change preferences.]\n\n"
            "## Contact\n[Insert the verified OneCore privacy contact and link to the Privacy Policy.]\n"
        ),
    },
    {
        "document_type": "refund",
        "title": "OneCore Refund & Cancellation Policy (Draft)",
        "slug": "refund-policy",
        "summary": "Starter outline only. Confirm product billing practices and obtain Kenyan legal counsel review before publication.",
        "body": (
            "# DRAFT — LEGAL COUNSEL REVIEW REQUIRED\n\n"
            "## Scope and subscription types\n[Identify covered plans, one-time purchases, and any exclusions.]\n\n"
            "## Cancellation process and timing\n[State how customers cancel, when cancellation takes effect, and any notice requirements.]\n\n"
            "## Refund eligibility and process\n[Define eligibility, calculation, processing timelines, and payment-method limitations.]\n\n"
            "## Statutory rights and exceptions\n[Confirm applicable consumer rights and exceptions with Kenyan legal counsel.]\n\n"
            "## Support and disputes\n[Insert the verified support contact and complaint process.]\n"
        ),
    },
    {
        "document_type": "dpa",
        "title": "OneCore Data Processing Agreement (Draft)",
        "slug": "data-processing-agreement",
        "summary": "Starter outline only. Complete the technical and subprocessor schedules and obtain Kenyan legal counsel review.",
        "body": (
            "# DRAFT — LEGAL COUNSEL REVIEW REQUIRED\n\n"
            "## Parties, roles, and processing instructions\n[Identify parties, controller/processor roles, processing subject matter, duration, purposes, and data categories.]\n\n"
            "## Confidentiality and security measures\n[Attach verified technical and organisational measures; do not claim controls that are not implemented.]\n\n"
            "## Subprocessors and international transfers\n[List actual subprocessors, locations, notification process, and transfer safeguards.]\n\n"
            "## Data subject requests and incident support\n[Specify assistance, escalation, and notification timelines for review by counsel.]\n\n"
            "## Retention, deletion, and audit evidence\n[Define return/deletion at termination, backup handling, and proportionate audit evidence.]\n\n"
            "## Schedules and precedence\n[Complete schedules, document precedence, governing law, and execution details.]\n"
        ),
    },
)


class LegalDocumentIn(BaseModel):
    document_type: Literal["terms", "privacy", "cookies", "refund", "dpa", "contract", "agreement", "notice", "policy", "master_plan"]
    title: str = Field(min_length=3, max_length=200)
    slug: str = Field(min_length=2, max_length=100, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    summary: str = Field(default="", max_length=1000)
    body: str = Field(min_length=1, max_length=MAX_BODY_LENGTH)
    effective_at: datetime | None = None
    content_font: Literal["Helvetica", "Times-Roman", "Courier"] = "Helvetica"
    content_font_size: float = Field(default=9.5, ge=8, le=16)


class LegalDocumentAction(BaseModel):
    reason: str = Field(default="Approved by authorised OneCore Superadmin", min_length=3, max_length=500)


class LegalDocumentPatch(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=200)
    slug: str | None = Field(default=None, min_length=2, max_length=100, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    summary: str | None = Field(default=None, max_length=1000)
    body: str | None = Field(default=None, min_length=1, max_length=MAX_BODY_LENGTH)
    effective_at: datetime | None = None
    content_font: Literal["Helvetica", "Times-Roman", "Courier"] | None = None
    content_font_size: float | None = Field(default=None, ge=8, le=16)


def _pdf_escape(value):
    safe = str(value or "").encode("latin-1", "replace").decode("latin-1")
    return escape(safe)


def _query(db: Session):
    return db.query(PortalWorkflowRecord).filter_by(
        portal_key="legal", record_type="document_version", organization_id=None
    )


def _payload(row: PortalWorkflowRecord) -> dict:
    return row.payload if isinstance(row.payload, dict) else {}


def _out(row: PortalWorkflowRecord) -> dict:
    p = _payload(row)
    return {
        "id": row.id,
        "document_key": p.get("document_key"),
        "document_type": p.get("document_type"),
        "title": p.get("title"),
        "slug": p.get("slug"),
        "summary": p.get("summary", ""),
        "body": p.get("body", ""),
        "version": p.get("version", 1),
        "status": row.status,
        "effective_at": p.get("effective_at"),
        "created_at": row.created_at.isoformat(),
        "updated_at": row.updated_at.isoformat(),
        "created_by_user_id": row.owner_user_id,
        "approved_by_user_id": p.get("approved_by_user_id"),
        "approved_at": p.get("approved_at"),
        "published_by_user_id": p.get("published_by_user_id"),
        "published_at": p.get("published_at"),
        "unpublished_at": p.get("unpublished_at"),
        "signed_at": p.get("signed_at"),
        "signed_by_user_id": p.get("signed_by_user_id"),
        "signed_pdf_sha256": p.get("signed_pdf_sha256"),
        "signature_key_id": p.get("signature_key_id"),
        "signature_algorithm": p.get("signature_algorithm"),
    }


def _audit(db: Session, user: User, row: PortalWorkflowRecord, action: str, reason: str = ""):
    p = _payload(row)
    db.add(AuditEvent(
        organization_id=None,
        actor_user_id=user.id,
        action=action,
        resource_type="legal_document",
        resource_id=str(p.get("document_key", row.id)),
        detail=f"type={p.get('document_type')};version={p.get('version')};reason={reason[:400]}",
    ))


def _signature_row(db: Session) -> PlatformGlobalConfig | None:
    return db.query(PlatformGlobalConfig).filter_by(
        config_key=COMPANY_SIGNATURE_CONFIG_KEY, is_current=True
    ).first()


def _signature_out(row: PlatformGlobalConfig | None) -> dict | None:
    if row is None or not isinstance(row.value, dict):
        return None
    value = row.value
    return {
        "version": row.version,
        "filename": value.get("filename"),
        "content_type": value.get("content_type"),
        "sha256": value.get("sha256"),
        "signer_name": value.get("signer_name"),
        "signer_title": value.get("signer_title"),
        "authorization_reference": value.get("authorization_reference"),
        "created_at": row.created_at.isoformat(),
        "active": value.get("active") is True,
        "activated_by_user_id": value.get("activated_by_user_id"),
        "activated_at": value.get("activated_at"),
        "deactivated_at": value.get("deactivated_at"),
        "activation_key_id": value.get("activation_key_id"),
    }


def _public_contact_snapshot(db: Session) -> dict:
    row = db.query(PlatformGlobalConfig).filter_by(
        config_key=PUBLIC_CONTACT_CONFIG_KEY, is_current=True
    ).first()
    value = row.value if row is not None and isinstance(row.value, dict) else {}
    offices = value.get("offices", [])
    safe_offices = []
    if isinstance(offices, list):
        for office in offices[:10]:
            if not isinstance(office, dict):
                continue
            safe_offices.append({
                key: str(office.get(key) or "").strip()[:500]
                for key in ("name", "address", "city", "country")
            })
    return {
        "phone": str(value.get("phone") or "").strip()[:40],
        "email": str(value.get("email") or "").strip()[:254],
        "offices": safe_offices,
        "version": row.version if row is not None else None,
    }


def _published_brand_asset_snapshot(db: Session, media_id: str | None) -> dict | None:
    """Pin a currently published, scanned OneCore PNG asset to a legal document version."""
    if not media_id:
        return None
    if not isinstance(media_id, str) or len(media_id) > 64 or not all(ch in "0123456789abcdef" for ch in media_id.lower()):
        raise HTTPException(409, "The published OneCore brand asset reference is invalid")
    row = db.query(PlatformGlobalConfig).filter_by(
        config_key="public_site_media:" + media_id, is_current=True
    ).first()
    value = row.value if row is not None and isinstance(row.value, dict) else {}
    object_key = value.get("object_key")
    if (value.get("media_id") != media_id or value.get("content_type") != "image/png"
            or not isinstance(object_key, str)
            or not object_key.startswith("platform/public-site/media/")
            or not isinstance(value.get("sha256"), str)
            or len(value["sha256"]) != 64):
        raise HTTPException(409, "The published OneCore logo or stamp must be a valid PNG brand asset")
    return {
        "media_id": media_id,
        "object_key": object_key,
        "sha256": value["sha256"],
        "content_type": "image/png",
        "filename": str(value.get("filename") or "")[:180],
        "media_version": row.version,
    }


def _stamp_snapshot(db: Session) -> dict:
    row = _signature_row(db)
    if row is None or not isinstance(row.value, dict):
        raise HTTPException(
            409,
            "Upload the authorised CEO signature and record its written authorisation before publishing official legal documents",
        )
    signature = row.value
    if signature.get("active") is not True or not signature.get("activated_at") or not signature.get("activation_key_id"):
        raise HTTPException(409, "The CEO signature asset has not been activated by the CEO in an MFA-verified session")
    required = ("object_key", "sha256", "signer_name", "signer_title", "authorization_reference")
    if any(not signature.get(key) for key in required):
        raise HTTPException(409, "The current CEO signature record is incomplete; replace it before publishing")
    if (not isinstance(signature.get("object_key"), str)
            or not signature["object_key"].startswith("platform/legal/company-signatures/")
            or not isinstance(signature.get("sha256"), str)
            or len(signature["sha256"]) != 64
            or any(ch not in "0123456789abcdef" for ch in signature["sha256"].lower())):
        raise HTTPException(409, "The activated CEO signature asset reference or digest is invalid")
    appearance = db.query(PlatformGlobalConfig).filter_by(
        config_key="onecore_public_site_appearance", is_current=True
    ).first()
    appearance_value = appearance.value if appearance is not None and isinstance(appearance.value, dict) else {}
    logo = _published_brand_asset_snapshot(db, appearance_value.get("logo_media_id"))
    company_stamp = _published_brand_asset_snapshot(db, appearance_value.get("stamp_media_id"))
    return {
        "signature_version": row.version,
        "signature_object_key": signature["object_key"],
        "signature_sha256": signature["sha256"],
        "signer_name": signature["signer_name"],
        "signer_title": signature["signer_title"],
        "authorization_reference": signature["authorization_reference"],
        "signature_activated_by_user_id": signature.get("activated_by_user_id"),
        "signature_activated_at": signature.get("activated_at"),
        "signature_activation_key_id": signature.get("activation_key_id"),
        "appearance_version": appearance.version if appearance is not None else 0,
        "logo": logo,
        "company_stamp": company_stamp,
        "contact": _public_contact_snapshot(db),
    }


def _read_pinned_brand_png(snapshot: dict | None) -> bytes | None:
    if not isinstance(snapshot, dict):
        return None
    object_key = snapshot.get("object_key")
    expected_hash = snapshot.get("sha256")
    if (not isinstance(object_key, str)
            or not object_key.startswith("platform/public-site/media/")
            or not isinstance(expected_hash, str) or len(expected_hash) != 64):
        raise HTTPException(502, "The document's saved brand asset reference is invalid")
    from app.api.platform_commerce import _s3
    from app.core.config import settings
    try:
        remote = _s3().get_object(Bucket=settings.s3_bucket, Key=object_key)
        raw = remote["Body"].read(12 * 1024 * 1024 + 1)
    except Exception as exc:
        raise HTTPException(503, "A saved OneCore document brand asset is temporarily unavailable") from exc
    if (not raw.startswith(PNG_SIGNATURE) or len(raw) > 12 * 1024 * 1024
            or hashlib.sha256(raw).hexdigest() != expected_hash):
        raise HTTPException(502, "A saved OneCore document brand asset failed integrity validation")
    return raw


def _save_company_signature(
    raw: bytes,
    filename: str,
    signer_name: str,
    signer_title: str,
    authorization_reference: str,
    user: User,
    db: Session,
) -> dict:
    from app.api.platform_commerce import _scan, _s3
    from app.core.config import settings

    content_type = "image/png"
    if (not raw.startswith(PNG_SIGNATURE) or len(raw) < 24
            or raw[12:16] != b"IHDR"):
        raise HTTPException(415, "Signature image must be a valid PNG")
    width = int.from_bytes(raw[16:20], "big")
    height = int.from_bytes(raw[20:24], "big")
    if not width or not height or width > 6000 or height > 2000:
        raise HTTPException(422, "Signature image dimensions must be between 1×1 and 6000×2000 pixels")
    _scan(raw)
    digest = hashlib.sha256(raw).hexdigest()
    versions = db.query(PlatformGlobalConfig).filter_by(
        config_key=COMPANY_SIGNATURE_CONFIG_KEY
    ).with_for_update().all()
    version = max((item.version for item in versions), default=0) + 1
    signature_id = uuid.uuid4().hex
    object_key = f"platform/legal/company-signatures/{signature_id}"
    client = _s3()
    try:
        client.put_object(
            Bucket=settings.s3_bucket,
            Key=object_key,
            Body=raw,
            ContentType=content_type,
            Metadata={"sha256": digest, "purpose": "private-company-signature"},
        )
    except Exception as exc:
        raise HTTPException(502, "Private storage rejected the CEO signature image") from exc

    for existing in versions:
        existing.is_current = False
    row = PlatformGlobalConfig(
        config_key=COMPANY_SIGNATURE_CONFIG_KEY,
        version=version,
        value={
            "object_key": object_key,
            "filename": filename,
            "content_type": content_type,
            "sha256": digest,
            "signer_name": signer_name.strip(),
            "signer_title": signer_title.strip(),
            "authorization_reference": authorization_reference.strip(),
            "active": False,
            "uploaded_by_user_id": user.id,
        },
        reason="Superadmin uploaded the authorised OneCore representative signature",
        is_current=True,
        created_by_user_id=user.id,
    )
    db.add(row)
    db.add(AuditEvent(
        organization_id=None,
        actor_user_id=user.id,
        action="legal_document.company_signature_uploaded",
        resource_type="legal_company_signature",
        resource_id=str(version),
        detail=f"version={version};sha256={digest};authorization_reference={authorization_reference.strip()[:120]}",
    ))
    try:
        db.commit()
    except Exception:
        db.rollback()
        try:
            client.delete_object(Bucket=settings.s3_bucket, Key=object_key)
        except Exception:
            pass
        raise
    db.refresh(row)
    return _signature_out(row) or {}


@router.get("/api/v1/admin/legal-documents/company-signature")
def get_company_signature(
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    # CEO must be able to inspect the pending signature asset before activating it.
    # This read-only endpoint does not grant upload or generic signature-management rights.
    if str(user.platform_role or "").strip().lower() not in {"ceo", "root_superadmin"}:
        raise HTTPException(403, "CEO or Root Superadmin access required")
    return _signature_out(_signature_row(db))

class SignatureActivationIn(BaseModel):
    reason: str = Field(min_length=8, max_length=500)
    confirm_authority: bool


@router.post("/api/v1/admin/legal-documents/company-signature/activate")
def activate_company_signature(
    data: SignatureActivationIn,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    require_ceo_mfa(db, user)
    if data.confirm_authority is not True:
        raise HTTPException(422, "The CEO must explicitly confirm authority to activate the company signature")
    old = _signature_row(db)
    if old is None or not isinstance(old.value, dict):
        raise HTTPException(404, "Upload the CEO signature asset before activation")
    if old.value.get("active") is True:
        raise HTTPException(409, "The current CEO signature is already active")
    value = old.value
    required = ("object_key", "sha256", "signer_name", "signer_title", "authorization_reference")
    if any(not value.get(key) for key in required):
        raise HTTPException(409, "The uploaded CEO signature record is incomplete")
    key = activate_signing_key(db, user, data.reason)
    old.is_current = False
    row = PlatformGlobalConfig(
        config_key=COMPANY_SIGNATURE_CONFIG_KEY,
        version=old.version + 1,
        value={**value, "active": True, "activated_by_user_id": user.id,
               "activated_at": datetime.now(timezone.utc).isoformat(),
               "activation_key_id": key["key_id"]},
        reason=data.reason, is_current=True, created_by_user_id=user.id,
    )
    db.add(row)
    db.add(AuditEvent(organization_id=None, actor_user_id=user.id,
        action="legal_document.company_signature_activated",
        resource_type="legal_company_signature", resource_id=str(row.version),
        detail=f"key_id={key['key_id']};reason={data.reason[:300]}"))
    db.commit()
    db.refresh(row)
    return {**(_signature_out(row) or {}), "signing_key": key}


@router.post("/api/v1/admin/legal-documents/company-signature/revoke")
def revoke_company_signature(
    data: LegalDocumentAction,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    require_ceo_mfa(db, user)
    old = _signature_row(db)
    if old is None or not isinstance(old.value, dict) or old.value.get("active") is not True:
        raise HTTPException(409, "There is no active CEO signature to revoke")
    old.is_current = False
    value = {**old.value, "active": False, "deactivated_at": datetime.now(timezone.utc).isoformat(),
             "deactivated_by_user_id": user.id}
    row = PlatformGlobalConfig(config_key=COMPANY_SIGNATURE_CONFIG_KEY,
        version=old.version + 1, value=value, reason=data.reason,
        is_current=True, created_by_user_id=user.id)
    db.add(row)
    db.add(AuditEvent(organization_id=None, actor_user_id=user.id,
        action="legal_document.company_signature_revoked",
        resource_type="legal_company_signature", resource_id=str(row.version),
        detail=data.reason[:400]))
    db.commit()
    db.refresh(row)
    return _signature_out(row)


def _legal_document_signing_manifest(row: PortalWorkflowRecord, pdf_sha256: str) -> bytes:
    payload = dict(_payload(row))
    # The manifest binds the stored PDF hash to the exact database document version,
    # including its title, body, approval state and historical branding snapshot.
    payload.pop("signed_pdf_sha256", None)
    payload.pop("signature_key_id", None)
    payload.pop("signature_algorithm", None)
    # Publication/unpublication metadata is intentionally outside the signed content manifest.
    for workflow_field in ("published_by_user_id", "published_at", "unpublished_at", "unpublished_by_user_id"):
        payload.pop(workflow_field, None)
    manifest = {
        "document_type": "legal", "document_id": str(row.id),
        "document_version": int(payload.get("version") or 1),
        "created_by_user_id": row.owner_user_id,
        "pdf_sha256": pdf_sha256, "payload": payload,
    }
    return json.dumps(manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str).encode("utf-8")


def _signed_pdf_bytes(db: Session, signature: PlatformDocumentSignature, row: PortalWorkflowRecord) -> bytes:
    key = signature.storage_key
    if not isinstance(key, str) or not key.startswith("platform/legal/signed-documents/"):
        raise HTTPException(502, "Signed document storage reference is invalid")
    from app.api.platform_commerce import _s3
    from app.core.config import settings
    try:
        remote = _s3().get_object(Bucket=settings.s3_bucket, Key=key)
        raw = remote["Body"].read(30 * 1024 * 1024 + 1)
    except Exception as exc:
        raise HTTPException(503, "Signed document storage is temporarily unavailable") from exc
    file_digest = hashlib.sha256(raw).hexdigest() if len(raw) <= 30 * 1024 * 1024 else ""
    manifest = _legal_document_signing_manifest(row, file_digest)
    if (not file_digest or signature.file_sha256 != file_digest
            or not verify_document_bytes(signature, manifest)):
        raise HTTPException(502, "The signed PDF or its immutable document manifest failed cryptographic integrity verification")
    return raw


@router.post("/api/v1/admin/legal-documents/{document_id}/sign")
def sign_legal_document(
    document_id: int,
    data: LegalDocumentAction,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    require_ceo_mfa(db, user)
    row = _query(db).filter_by(id=document_id).with_for_update().first()
    if row is None:
        raise HTTPException(404, "Legal document version not found")
    if row.status != "approved":
        raise HTTPException(409, "Only independently approved document versions can be signed")
    stamp = _stamp_snapshot(db)
    signing_at_dt = datetime.now(timezone.utc)
    signing_at = signing_at_dt.isoformat()
    stamp["document_signed_at"] = signing_at
    row.payload = {**_payload(row), "corporate_stamp": stamp,
                   "signed_at": signing_at, "signed_by_user_id": user.id}
    db.flush()
    output = _build_legal_pdf(row, db)
    raw = output.getvalue()
    digest = hashlib.sha256(raw).hexdigest()
    manifest = _legal_document_signing_manifest(row, digest)
    document_key = str(_payload(row).get("document_key") or row.id)
    version = int(_payload(row).get("version") or 1)
    storage_key = f"platform/legal/signed-documents/{document_key}/v{version}-{digest}.pdf"
    from app.api.platform_commerce import _s3
    from app.core.config import settings
    try:
        _s3().put_object(Bucket=settings.s3_bucket, Key=storage_key, Body=raw,
            ContentType="application/pdf",
            Metadata={"sha256": digest, "document-type": "legal", "document-version": str(version)})
    except Exception as exc:
        db.rollback()
        raise HTTPException(502, "Private storage rejected the signed legal document") from exc
    try:
        signature = sign_document_bytes(db, user, document_type="legal",
            document_id=str(row.id), document_version=version, raw=manifest, storage_key=storage_key, file_sha256=digest, signed_at=signing_at_dt)
        row.payload = {**_payload(row), "signed_at": signature.signed_at.isoformat(),
                       "signed_by_user_id": user.id, "signed_pdf_sha256": digest,
                       "signature_key_id": signature.key_id, "signature_algorithm": signature.algorithm}
        _audit(db, user, row, "legal_document.cryptographically_signed", f"{data.reason};sha256={signature.document_sha256};key_id={signature.key_id};signed_at={signature.signed_at.isoformat()}")
        db.commit()
        db.refresh(row)
    except Exception:
        db.rollback()
        try:
            _s3().delete_object(Bucket=settings.s3_bucket, Key=storage_key)
        except Exception:
            pass
        raise
    return {"document": _out(row), "signature": signature_summary(signature),
            "verification": "The detached Ed25519 signature binds the exact PDF SHA-256, immutable document payload, version and branding snapshot."}




@router.post("/api/v1/admin/legal-documents/company-signature", status_code=201)
async def upload_company_signature(
    file: UploadFile = File(...),
    signer_name: str = Form(..., min_length=2, max_length=180),
    signer_title: str = Form(default="Chief Executive Officer", min_length=2, max_length=120),
    authorization_reference: str = Form(..., min_length=3, max_length=180),
    authorization_confirmed: bool = Form(...),
    user: User = Depends(require_platform_permission("legal_signature.manage")),
    db: Session = Depends(get_db),
):
    if not authorization_confirmed:
        raise HTTPException(422, "Confirm that written standing authorisation exists before uploading")
    filename = (file.filename or "ceo-signature.png").replace("\\", "/").split("/")[-1].strip()
    if not filename or len(filename) > 180 or any(ord(char) < 32 for char in filename):
        raise HTTPException(422, "Invalid signature image filename")
    if (file.content_type or "").lower().strip() != "image/png":
        raise HTTPException(415, "Upload the CEO signature as a PNG image")
    raw = await file.read(MAX_SIGNATURE_BYTES + 1)
    if not raw or len(raw) > MAX_SIGNATURE_BYTES:
        raise HTTPException(413, "Signature image must be between 1 byte and 2 MB")
    return _save_company_signature(
        raw,
        filename,
        signer_name,
        signer_title,
        authorization_reference,
        user,
        db,
    )


@router.get("/api/v1/admin/legal-documents/company-signature/preview")
def preview_company_signature(
    user: User = Depends(require_platform_permission("legal_signature.manage")),
    db: Session = Depends(get_db),
):
    row = _signature_row(db)
    if row is None or not isinstance(row.value, dict):
        raise HTTPException(404, "No CEO signature has been uploaded")
    from app.api.platform_commerce import _s3
    from app.core.config import settings

    object_key = row.value.get("object_key")
    if not isinstance(object_key, str) or not object_key.startswith("platform/legal/company-signatures/"):
        raise HTTPException(502, "Stored CEO signature reference is invalid")
    try:
        remote = _s3().get_object(Bucket=settings.s3_bucket, Key=object_key)
        raw = remote["Body"].read(MAX_SIGNATURE_BYTES + 1)
    except Exception as exc:
        raise HTTPException(503, "Private CEO signature storage is temporarily unavailable") from exc
    if (not raw.startswith(PNG_SIGNATURE) or len(raw) > MAX_SIGNATURE_BYTES
            or hashlib.sha256(raw).hexdigest() != row.value.get("sha256")):
        raise HTTPException(502, "Stored CEO signature failed image integrity validation")
    return Response(
        raw,
        media_type="image/png",
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.post("/api/v1/admin/legal-documents/starter-drafts", status_code=201)
def create_legal_starter_drafts(
    user: User = Depends(require_platform_permission("legal_documents.manage")),
    db: Session = Depends(get_db),
):
    existing_rows = _query(db).all()
    existing_slugs = {
        str(_payload(row).get("slug"))
        for row in existing_rows
        if row.status not in {"unpublished", "archived"}
    }
    created = []
    for template in STARTER_DRAFTS:
        if template["slug"] in existing_slugs:
            continue
        payload = {
            **template,
            "document_key": str(uuid.uuid4()),
            "version": 1,
        }
        row = PortalWorkflowRecord(
            portal_key="legal",
            record_type="document_version",
            organization_id=None,
            owner_user_id=user.id,
            visibility="private",
            status="draft",
            payload=payload,
        )
        db.add(row)
        db.flush()
        _audit(db, user, row, "legal_document.starter_draft_created")
        created.append(_out(row))
        existing_slugs.add(template["slug"])
    db.commit()
    return {"created": created, "created_count": len(created)}


@router.get("/api/v1/admin/legal-documents")
def list_legal_documents(
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    role = str(user.platform_role or "").strip().lower()
    if role not in {"ceo", "root_superadmin"} and "legal_documents.manage" not in platform_permissions_for_role(role):
        raise HTTPException(403, "Legal document read access required")
    rows = _query(db).order_by(PortalWorkflowRecord.updated_at.desc()).limit(1000).all()
    latest: dict[str, PortalWorkflowRecord] = {}
    published: dict[str, PortalWorkflowRecord] = {}
    for row in rows:
        key = str(_payload(row).get("document_key", ""))
        if not key:
            continue
        if key not in latest or int(_payload(row).get("version", 0)) > int(_payload(latest[key]).get("version", 0)):
            latest[key] = row
        if row.status == "published":
            published[key] = row
    result = []
    for key, row in sorted(latest.items(), key=lambda item: item[1].updated_at, reverse=True):
        item = _out(row)
        live = published.get(key)
        item["published_version"] = _out(live) if live else None
        result.append(item)
    return result


@router.post("/api/v1/admin/legal-documents", status_code=201)
def create_legal_document(
    data: LegalDocumentIn,
    user: User = Depends(require_platform_permission("legal_documents.manage")),
    db: Session = Depends(get_db),
):
    rows = _query(db).all()
    if any(_payload(row).get("slug") == data.slug and row.status not in {"unpublished", "archived"} for row in rows):
        raise HTTPException(409, "A legal document with this URL slug already exists")
    key = str(uuid.uuid4())
    payload = data.model_dump(mode="json")
    payload.update({"document_key": key, "version": 1, "document_type": data.document_type})
    row = PortalWorkflowRecord(
        portal_key="legal", record_type="document_version", organization_id=None,
        owner_user_id=user.id, visibility="private", status="draft", payload=payload,
    )
    db.add(row)
    db.flush()
    _audit(db, user, row, "legal_document.created")
    db.commit()
    db.refresh(row)
    return _out(row)


@router.patch("/api/v1/admin/legal-documents/{document_key}")
def edit_legal_document(
    document_key: str,
    data: LegalDocumentPatch,
    user: User = Depends(require_platform_permission("legal_documents.manage")),
    db: Session = Depends(get_db),
):
    versions = _query(db).filter(
        PortalWorkflowRecord.payload["document_key"].as_string() == document_key
    ).with_for_update().all()
    if not versions:
        raise HTTPException(404, "Legal document not found")
    current = max(versions, key=lambda item: int(_payload(item).get("version", 0)))
    current_payload = _payload(current)
    if current.status == "draft":
        # Draft edits stay in the draft version; approved/published history is immutable.
        current.payload = {**current_payload, **data.model_dump(exclude_unset=True, mode="json")}
        current.updated_at = datetime.now(timezone.utc)
        _audit(db, user, current, "legal_document.draft_updated")
        db.commit()
        db.refresh(current)
        return _out(current)
    if current.status not in {"approved", "published", "unpublished", "superseded"}:
        raise HTTPException(409, "This legal document cannot be edited in its current state")
    latest_version = max(
        int(_payload(row).get("version", 0))
        for row in _query(db).filter(PortalWorkflowRecord.payload["document_key"].as_string() == document_key).all()
    )
    new_payload = {**current_payload, **data.model_dump(exclude_unset=True, mode="json")}
    new_payload.update({
        "version": latest_version + 1,
        "approved_by_user_id": None, "approved_at": None,
        "published_by_user_id": None, "published_at": None,
        "unpublished_at": None, "unpublished_by_user_id": None,
    })
    # Every new version starts unsigned and captures the then-current brand only
    # when the CEO signs it; never inherit the prior version's signature or stamp.
    for signed_field in ("corporate_stamp", "signed_at", "signed_by_user_id",
                         "signed_pdf_sha256", "signature_key_id", "signature_algorithm"):
        new_payload.pop(signed_field, None)
    row = PortalWorkflowRecord(
        portal_key="legal", record_type="document_version", organization_id=None,
        owner_user_id=user.id, visibility="private", status="draft", payload=new_payload,
    )
    db.add(row)
    _audit(db, user, row, "legal_document.version_created")
    db.commit()
    db.refresh(row)
    return _out(row)


@router.get("/api/v1/admin/legal-documents/{document_key}/versions")
def legal_document_versions(
    document_key: str,
    user: User = Depends(require_platform_permission("legal_documents.manage")),
    db: Session = Depends(get_db),
):
    rows = _query(db).filter(PortalWorkflowRecord.payload["document_key"].as_string() == document_key).order_by(
        PortalWorkflowRecord.created_at.desc()
    ).all()
    if not rows:
        raise HTTPException(404, "Legal document not found")
    return [_out(row) for row in rows]


@router.post("/api/v1/admin/legal-documents/{document_id}/approve")
def approve_legal_document(
    document_id: int,
    data: LegalDocumentAction,
    user: User = Depends(require_platform_permission("legal_documents.manage")),
    db: Session = Depends(get_db),
):
    row = _query(db).filter_by(id=document_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Legal document version not found")
    if row.status != "draft":
        raise HTTPException(409, "Only draft versions can be approved")
    if row.owner_user_id == user.id:
        raise HTTPException(403, "The document author cannot approve their own version; an independent reviewer is required")
    p = _payload(row)
    row.status = "approved"
    row.payload = {**p, "approved_by_user_id": user.id, "approved_at": datetime.now(timezone.utc).isoformat(),
                   "approval_reason": data.reason}
    _audit(db, user, row, "legal_document.approved", data.reason)
    db.commit()
    db.refresh(row)
    return _out(row)


@router.post("/api/v1/admin/legal-documents/{document_id}/publish")
def publish_legal_document(
    document_id: int,
    data: LegalDocumentAction,
    user: User = Depends(require_platform_permission("legal_documents.manage")),
    db: Session = Depends(get_db),
):
    row = _query(db).filter_by(id=document_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Legal document version not found")
    if row.status != "approved":
        raise HTTPException(409, "A document must be reviewed and approved before publication")
    p = _payload(row)
    signature = db.query(PlatformDocumentSignature).filter_by(
        document_type="legal", document_id=str(row.id),
        document_version=int(p.get("version") or 1),
    ).first()
    if signature is None or not signature.storage_key:
        raise HTTPException(409, "The CEO must digitally sign this exact approved version before publication")
    require_active_signing_key(db, signature.key_id)
    _signed_pdf_bytes(db, signature, row)
    stamp = p.get("corporate_stamp")
    if not isinstance(stamp, dict) or not stamp.get("signature_activated_at"):
        raise HTTPException(409, "The signed version has no activated CEO branding snapshot")
    document_key = str(p.get("document_key"))
    # Retire the previous live version in the same transaction.
    previous = _query(db).filter(
        PortalWorkflowRecord.payload["document_key"].as_string() == document_key,
        PortalWorkflowRecord.status == "published",
    ).with_for_update().all()
    for old in previous:
        old.status = "superseded"
        old.visibility = "private"
        old.updated_at = datetime.now(timezone.utc)
        _audit(db, user, old, "legal_document.superseded", data.reason)
    row.status = "published"
    row.visibility = "public"
    row.payload = {
        **p,
        "published_by_user_id": user.id,
        "published_at": datetime.now(timezone.utc).isoformat(),
        "corporate_stamp": stamp,
    }
    _audit(db, user, row, "legal_document.published_directly", data.reason)
    db.commit()
    db.refresh(row)
    return _out(row)


@router.post("/api/v1/admin/legal-documents/{document_id}/unpublish")
def unpublish_legal_document(
    document_id: int,
    data: LegalDocumentAction,
    user: User = Depends(require_platform_permission("legal_documents.manage")),
    db: Session = Depends(get_db),
):
    row = _query(db).filter_by(id=document_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Legal document version not found")
    if row.status != "published":
        raise HTTPException(409, "Only published versions can be unpublished")
    row.status = "unpublished"
    row.visibility = "private"
    row.payload = {**_payload(row), "unpublished_at": datetime.now(timezone.utc).isoformat(),
                   "unpublished_by_user_id": user.id}
    _audit(db, user, row, "legal_document.unpublished", data.reason)
    db.commit()
    db.refresh(row)
    return _out(row)


@router.get("/api/v1/admin/legal-documents/{document_id}/pdf")
def download_legal_document_pdf(
    document_id: int,
    user: User = Depends(require_platform_permission("legal_documents.manage")),
    db: Session = Depends(get_db),
):
    """Download a Superadmin legal document with OneCore-only platform branding."""
    row = _query(db).filter_by(id=document_id).first()
    if not row:
        raise HTTPException(404, "Legal document version not found")
    signature = db.query(PlatformDocumentSignature).filter_by(document_type="legal", document_id=str(row.id), document_version=int(_payload(row).get("version") or 1)).first()
    output = BytesIO(_signed_pdf_bytes(db, signature, row)) if signature is not None else _build_legal_pdf(row, db)
    if row.status == "published" and signature is None:
        raise HTTPException(409, "Published document is missing its digital signature record")
    _audit(db, user, row, "legal_document.pdf_exported", "Cryptographically verified PDF export")
    db.commit()
    payload = _payload(row)
    return StreamingResponse(
        output,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="onecore-{payload.get("slug") or "legal-document"}-v{payload.get("version", 1)}.pdf"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


def _build_legal_pdf(row: PortalWorkflowRecord, db: Session) -> BytesIO:
    payload = _payload(row)
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
    from app.core.pdf_branding import draw_platform_pdf_header

    stamp = payload.get("corporate_stamp")
    if not isinstance(stamp, dict):
        stamp = {}
    contact = stamp.get("contact") if isinstance(stamp.get("contact"), dict) else _public_contact_snapshot(db)
    output = BytesIO()
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("OneCoreOfficialTitle", parent=styles["Title"], fontName="Helvetica-Bold", fontSize=18, leading=23, textColor="#172B4D", spaceAfter=5 * mm)
    meta_style = ParagraphStyle("OneCoreOfficialMeta", parent=styles["Normal"], fontSize=8, leading=11, textColor="#64748B", spaceAfter=2 * mm)
    content_font = payload.get("content_font", "Helvetica")
    if content_font not in {"Helvetica", "Times-Roman", "Courier"}:
        content_font = "Helvetica"
    content_font_size = payload.get("content_font_size", 9.5)
    try:
        content_font_size = min(16, max(8, float(content_font_size)))
    except (TypeError, ValueError):
        content_font_size = 9.5
    body_style = ParagraphStyle("OneCoreOfficialBody", parent=styles["BodyText"], fontName=content_font, fontSize=content_font_size, leading=content_font_size * 1.55, textColor="#243247", spaceAfter=2 * mm)
    h1_style = ParagraphStyle("OneCoreOfficialH1", parent=styles["Heading1"], fontName="Helvetica-Bold", fontSize=13, leading=17, textColor="#172B4D", spaceBefore=5 * mm, spaceAfter=2 * mm)
    h2_style = ParagraphStyle("OneCoreOfficialH2", parent=styles["Heading2"], fontName="Helvetica-Bold", fontSize=10.5, leading=14, textColor="#E87924", spaceBefore=3 * mm, spaceAfter=1.5 * mm)
    story = [
        Paragraph(_pdf_escape(payload.get("title") or "Legal Document"), title_style),
        Paragraph(
            _pdf_escape(f"ONECORE OFFICIAL DOCUMENT  |  REF {str(payload.get('slug') or payload.get('document_key') or 'DOCUMENT').upper()}-V{payload.get('version', 1)}  |  {DOCUMENT_TYPES.get(payload.get('document_type'), str(payload.get('document_type', 'DOCUMENT')).replace('_', ' ').upper())}"),
            meta_style,
        ),
    ]
    if payload.get("effective_at"):
        story.append(Paragraph(_pdf_escape(f"Effective: {payload['effective_at']}"), meta_style))
    if payload.get("summary"):
        story.extend([Spacer(1, 4 * mm), Paragraph(_pdf_escape(payload["summary"]), body_style)])
    story.append(Spacer(1, 6 * mm))
    for line in str(payload.get("body") or "").splitlines():
        if not line.strip():
            story.append(Spacer(1, 3 * mm))
        elif line.startswith("# "):
            story.append(Paragraph(_pdf_escape(line[2:].strip()), h1_style))
        elif line.startswith("## "):
            story.append(Paragraph(_pdf_escape(line[3:].strip()), h2_style))
        else:
            story.append(Paragraph(_pdf_escape(line), body_style))
            story.append(Spacer(1, 1.5 * mm))
    signature_bytes = None
    logo_bytes = _read_pinned_brand_png(stamp.get("logo"))
    company_stamp_bytes = _read_pinned_brand_png(stamp.get("company_stamp"))
    if stamp.get("signature_object_key"):
        from app.api.platform_commerce import _s3
        from app.core.config import settings

        try:
            remote = _s3().get_object(Bucket=settings.s3_bucket, Key=stamp["signature_object_key"])
            signature_bytes = remote["Body"].read(MAX_SIGNATURE_BYTES + 1)
        except Exception as exc:
            raise HTTPException(503, "The authorised CEO signature is temporarily unavailable") from exc
        if (not signature_bytes.startswith(PNG_SIGNATURE) or len(signature_bytes) > MAX_SIGNATURE_BYTES
                or hashlib.sha256(signature_bytes).hexdigest() != stamp.get("signature_sha256")):
            raise HTTPException(502, "The stored CEO signature failed image integrity validation")

    # Keep a compact official stamp in the lower-right corner on every page.
    # The document body remains clear and never flows underneath the stamp.
    def draw_page(pdf_canvas, page_document):
        draw_platform_pdf_header(pdf_canvas, page_document)
        from reportlab.lib import colors
        from reportlab.lib.utils import ImageReader
        page_width, page_height = page_document.pagesize
        # A published logo snapshot replaces the default vector mark without
        # changing the identity on previously issued document versions.
        if logo_bytes:
            pdf_canvas.saveState()
            pdf_canvas.drawImage(ImageReader(BytesIO(logo_bytes)), 18 * mm, page_height - 21 * mm,
                                 width=15 * mm, height=15 * mm, preserveAspectRatio=True,
                                 anchor="c", mask="auto")
            pdf_canvas.restoreState()
        pdf_canvas.saveState()
        pdf_canvas.setStrokeColor(colors.HexColor("#E2E8F0"))
        pdf_canvas.setLineWidth(0.5)
        pdf_canvas.line(18 * mm, 5 * mm, page_width - 18 * mm, 5 * mm)
        pdf_canvas.setFillColor(colors.HexColor("#64748B"))
        pdf_canvas.setFont("Helvetica", 6.5)
        pdf_canvas.drawString(18 * mm, 2.5 * mm, "ONECORE SOLUTIONS LTD - OFFICIAL DOCUMENT")
        pdf_canvas.drawRightString(page_width - 18 * mm, 2.5 * mm, f"Page {page_document.page}")
        pdf_canvas.restoreState()
        if not signature_bytes:
            return
        from reportlab.lib import colors
        from reportlab.lib.utils import ImageReader

        page_width, _ = page_document.pagesize
        box_width, box_height = 61 * mm, 29 * mm
        x, y = page_width - 18 * mm - box_width, 7 * mm
        pdf_canvas.saveState()
        pdf_canvas.setStrokeColor(colors.HexColor("#9AA8BA"))
        pdf_canvas.setLineWidth(0.6)
        pdf_canvas.roundRect(x, y, box_width, box_height, 2 * mm, stroke=1, fill=0)
        pdf_canvas.setFillColor(colors.HexColor("#172B4D"))
        pdf_canvas.roundRect(x + 2 * mm, y + box_height - 7 * mm, 4 * mm, 4 * mm, 0.8 * mm, stroke=0, fill=1)
        pdf_canvas.setFillColor(colors.HexColor("#F28C28"))
        pdf_canvas.circle(x + 4 * mm, y + box_height - 5 * mm, 0.8 * mm, stroke=0, fill=1)
        pdf_canvas.setFillColor(colors.HexColor("#172B4D"))
        pdf_canvas.setFont("Helvetica-Bold", 6.2)
        pdf_canvas.drawString(x + 8 * mm, y + box_height - 4.5 * mm, "ONECORE  |  OFFICIAL")
        pdf_canvas.setFillColor(colors.HexColor("#475569"))
        pdf_canvas.setFont("Helvetica", 5.5)
        pdf_canvas.drawString(x + 3 * mm, y + box_height - 8 * mm,
                              _pdf_escape(f"Generated: {datetime.fromisoformat(stamp.get("document_signed_at")).astimezone(timezone.utc).strftime('%d %b %Y %H:%M UTC') if stamp.get("document_signed_at") else datetime.now(timezone.utc).strftime('%d %b %Y %H:%M UTC')}"))
        if contact.get("phone"):
            pdf_canvas.drawString(x + 3 * mm, y + box_height - 11 * mm,
                                  _pdf_escape(f"Tel: {contact['phone']}")[:90])
        offices = contact.get("offices", [])
        address = ""
        if isinstance(offices, list):
            for office in offices:
                if isinstance(office, dict):
                    address = ", ".join(str(office.get(key) or "").strip()
                                        for key in ("address", "city", "country")
                                        if str(office.get(key) or "").strip())
                    if address:
                        break
        if address:
            pdf_canvas.drawString(x + 3 * mm, y + box_height - 14 * mm, _pdf_escape(address)[:90])
        if company_stamp_bytes:
            pdf_canvas.drawImage(ImageReader(BytesIO(company_stamp_bytes)),
                                 x + 3 * mm, y + 12 * mm, width=14 * mm, height=12 * mm,
                                 preserveAspectRatio=True, anchor="c", mask="auto")
        pdf_canvas.drawImage(ImageReader(BytesIO(signature_bytes)),
                             x + 3 * mm, y + 2 * mm, width=17 * mm, height=8 * mm,
                             preserveAspectRatio=True, anchor="c", mask="auto")
        pdf_canvas.setFont("Helvetica-Bold", 5.5)
        pdf_canvas.drawString(x + 22 * mm, y + 7 * mm,
                              _pdf_escape(stamp.get("signer_name", ""))[:55])
        pdf_canvas.setFont("Helvetica", 5)
        pdf_canvas.drawString(x + 22 * mm, y + 4 * mm,
                              _pdf_escape(stamp.get("signer_title", ""))[:65])
        pdf_canvas.restoreState()

    document = SimpleDocTemplate(
        output, pagesize=A4, rightMargin=20 * mm, leftMargin=20 * mm,
        topMargin=30 * mm, bottomMargin=42 * mm,
        title=str(payload.get("title") or "Legal Document"),
        author="OneCore Solutions Ltd",
    )
    document.build(story, onFirstPage=draw_page, onLaterPages=draw_page)
    output.seek(0)
    return output


@router.get("/api/v1/legal-documents/{slug}/pdf")
def download_published_legal_document_pdf(slug: str, db: Session = Depends(get_db)):
    row = _query(db).filter_by(status="published", visibility="public").filter(
        PortalWorkflowRecord.payload["slug"].as_string() == slug
    ).order_by(PortalWorkflowRecord.updated_at.desc()).first()
    if not row:
        raise HTTPException(404, "Published legal document not found")
    signature = db.query(PlatformDocumentSignature).filter_by(
        document_type="legal", document_id=str(row.id),
        document_version=int(_payload(row).get("version") or 1),
    ).first()
    if signature is None:
        raise HTTPException(409, "Published legal document has no verifiable digital signature")
    output = BytesIO(_signed_pdf_bytes(db, signature, row))
    return StreamingResponse(output, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="onecore-{slug}-v{_payload(row).get("version", 1)}.pdf"',
        "Cache-Control": "public, max-age=300", "X-Content-Type-Options": "nosniff",
    })


@router.get("/api/v1/legal-documents/{slug}/verify")
def verify_published_legal_document(slug: str, db: Session = Depends(get_db)):
    row = _query(db).filter_by(status="published", visibility="public").filter(
        PortalWorkflowRecord.payload["slug"].as_string() == slug
    ).order_by(PortalWorkflowRecord.updated_at.desc()).first()
    if not row:
        raise HTTPException(404, "Published legal document not found")
    signature = db.query(PlatformDocumentSignature).filter_by(
        document_type="legal", document_id=str(row.id),
        document_version=int(_payload(row).get("version") or 1),
    ).first()
    if signature is None:
        raise HTTPException(404, "Digital signature record not found")
    _signed_pdf_bytes(db, signature, row)
    return {"verified": True, "document_title": _payload(row).get("title"),
            "version": signature.document_version, "manifest_sha256": signature.document_sha256,
            "pdf_sha256": signature.file_sha256,
            "algorithm": signature.algorithm, "key_id": signature.key_id,
            "signer_user_id": signature.signer_user_id, "signed_at": signature.signed_at.isoformat(),
            "public_key_b64": signature.public_key_b64, "signature_b64": signature.signature_b64}


@router.get("/api/v1/legal-documents/{slug}")
def get_published_legal_document(slug: str, db: Session = Depends(get_db)):
    row = _query(db).filter_by(status="published", visibility="public").filter(
        PortalWorkflowRecord.payload["slug"].as_string() == slug
    ).order_by(PortalWorkflowRecord.updated_at.desc()).first()
    if not row:
        raise HTTPException(404, "Published legal document not found")
    return _out(row)
