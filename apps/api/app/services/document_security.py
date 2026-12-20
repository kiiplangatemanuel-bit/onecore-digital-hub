"""CEO-controlled Ed25519 document signing and immutable brand snapshots."""
from __future__ import annotations

import base64
import hashlib
import json
import string
from datetime import datetime, timezone

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.platform_catalog_models import PlatformGlobalConfig, PlatformDocumentSignature

SIGNING_KEY_CONFIG = "onecore_document_signing_key"


def capture_branding_snapshot(db: Session) -> dict:
    """Capture the exact published OneCore logo, stamp and contact versions."""
    appearance = db.query(PlatformGlobalConfig).filter_by(
        config_key="onecore_public_site_appearance", is_current=True
    ).first()
    appearance_value = appearance.value if appearance and isinstance(appearance.value, dict) else {}
    contact_row = db.query(PlatformGlobalConfig).filter_by(
        config_key="onecore_public_contact", is_current=True
    ).first()
    contact = contact_row.value if contact_row and isinstance(contact_row.value, dict) else {}

    def asset(media_id):
        if not media_id:
            return None
        if not isinstance(media_id, str) or not media_id or len(media_id) > 64 or any(ch not in string.hexdigits for ch in media_id):
            raise HTTPException(409, "Published brand asset reference is invalid")
        row = db.query(PlatformGlobalConfig).filter_by(
            config_key="public_site_media:" + media_id, is_current=True
        ).first()
        value = row.value if row and isinstance(row.value, dict) else {}
        object_key = value.get("object_key")
        digest = value.get("sha256")
        if (value.get("media_id") != media_id or value.get("content_type") != "image/png"
                or not isinstance(object_key, str)
                or not object_key.startswith("platform/public-site/media/")
                or not isinstance(digest, str) or len(digest) != 64 or any(ch not in string.hexdigits for ch in digest)):
            raise HTTPException(409, "Published logo or stamp is missing or invalid")
        return {
            "media_id": media_id, "media_version": row.version,
            "object_key": object_key, "sha256": digest,
            "content_type": "image/png", "filename": str(value.get("filename") or "")[:180],
        }

    offices = contact.get("offices") if isinstance(contact.get("offices"), list) else []
    logo = asset(appearance_value.get("logo_media_id"))
    company_stamp = asset(appearance_value.get("stamp_media_id"))
    safe_offices = [
        {key: str(office.get(key) or "")[:500] for key in ("name", "address", "city", "country")}
        for office in offices[:10] if isinstance(office, dict)
    ]
    address = str(contact.get("address") or "").strip()
    if not address:
        for office in safe_offices:
            address = ", ".join(office.get(key, "") for key in ("address", "city", "country") if office.get(key))
            if address:
                break
    phone = str(contact.get("phone") or "").strip()
    email = str(contact.get("email") or "").strip()
    if logo is None or company_stamp is None:
        raise HTTPException(409, "Publish the company logo and official stamp before creating corporate documents")
    if not phone or not email or not address:
        raise HTTPException(409, "Configure the official company phone, email and postal address before creating corporate documents")
    return {
        "schema_version": 1,
        "company_name": "OneCore Solutions Ltd",
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "appearance_version": appearance.version if appearance else None,
        "logo": logo,
        "company_stamp": company_stamp,
        "contact": {
            "phone": phone[:40],
            "email": email[:254],
            "address": address[:500],
            "website": str(contact.get("website") or "")[:180],
            "offices": safe_offices,
            "version": contact_row.version if contact_row else None,
        },
    }


def require_ceo_mfa(db: Session, user) -> None:
    if str(getattr(user, "platform_role", "") or "").strip().lower() != "ceo":
        raise HTTPException(403, "Only the CEO may activate or apply the company digital signature")
    if db.info.get("onecore_mfa_verified") is not True:
        raise HTTPException(403, "A currently MFA-verified CEO session is required for this action")


def _fernet() -> Fernet:
    key = str(getattr(settings, "document_signing_encryption_key", "") or "").strip()
    if not key:
        raise HTTPException(503, "Document signing is not configured: set DOCUMENT_SIGNING_ENCRYPTION_KEY")
    try:
        return Fernet(key.encode("ascii"))
    except (ValueError, UnicodeEncodeError) as exc:
        raise HTTPException(503, "Document signing encryption key is invalid") from exc


def activate_signing_key(db: Session, user, reason: str) -> dict:
    """Create or reuse a versioned Ed25519 key; private bytes are Fernet-encrypted at rest."""
    require_ceo_mfa(db, user)
    # Every activation rotates the signing key. Historical signatures retain their own public key.
    versions = db.query(PlatformGlobalConfig).filter_by(config_key=SIGNING_KEY_CONFIG).with_for_update().all()
    version = max((item.version for item in versions), default=0) + 1
    private = Ed25519PrivateKey.generate()
    private_raw = private.private_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PrivateFormat.Raw,
        encryption_algorithm=serialization.NoEncryption(),
    )
    public_raw = private.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    key_id = hashlib.sha256(public_raw).hexdigest()[:32]
    now = datetime.now(timezone.utc).isoformat()
    for item in versions:
        item.is_current = False
    row = PlatformGlobalConfig(
        config_key=SIGNING_KEY_CONFIG, version=version,
        value={
            "algorithm": "Ed25519", "key_id": key_id,
            "public_key_b64": base64.b64encode(public_raw).decode("ascii"),
            "private_key_encrypted": _fernet().encrypt(private_raw).decode("ascii"),
            "activated_by_user_id": user.id, "activated_at": now,
        },
        reason=reason[:500], is_current=True, created_by_user_id=user.id,
    )
    db.add(row)
    db.flush()
    return {"key_id": key_id, "version": version, "algorithm": "Ed25519", "activated_at": now}


def require_active_signing_key(db: Session, expected_key_id: str | None = None) -> str:
    active = db.query(PlatformGlobalConfig).filter_by(
        config_key="legal_company_ceo_signature", is_current=True
    ).first()
    if (active is None or not isinstance(active.value, dict)
            or active.value.get("active") is not True
            or not active.value.get("activated_at")):
        raise HTTPException(409, "The CEO signature has been revoked or is not active")
    key_row = db.query(PlatformGlobalConfig).filter_by(
        config_key=SIGNING_KEY_CONFIG, is_current=True
    ).first()
    key_id = key_row.value.get("key_id") if key_row and isinstance(key_row.value, dict) else None
    if not key_id or active.value.get("activation_key_id") != key_id:
        raise HTTPException(409, "The active CEO signature is not bound to the current signing key")
    if expected_key_id and expected_key_id != key_id:
        raise HTTPException(409, "This document was signed under a superseded CEO signing key; reissue and sign a new version")
    return key_id


def current_signing_key(db: Session):
    row = db.query(PlatformGlobalConfig).filter_by(
        config_key=SIGNING_KEY_CONFIG, is_current=True
    ).first()
    if row is None or not isinstance(row.value, dict):
        raise HTTPException(409, "The CEO has not activated the OneCore digital signing key")
    value = row.value
    try:
        private_raw = _fernet().decrypt(str(value["private_key_encrypted"]).encode("ascii"))
        private = Ed25519PrivateKey.from_private_bytes(private_raw)
        public_raw = private.public_key().public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )
        if base64.b64encode(public_raw).decode("ascii") != value.get("public_key_b64"):
            raise ValueError("Signing key pair mismatch")
    except (KeyError, ValueError, InvalidToken, UnicodeEncodeError) as exc:
        raise HTTPException(503, "The active OneCore signing key failed integrity validation") from exc
    return row, private, public_raw


def sign_document_bytes(
    db: Session, user, *, document_type: str, document_id: str,
    document_version: int, raw: bytes, storage_key: str | None = None,
    file_sha256: str | None = None, signed_at: datetime | None = None,
) -> PlatformDocumentSignature:
    require_ceo_mfa(db, user)
    active_key_id = require_active_signing_key(db)
    if not raw:
        raise HTTPException(422, "An empty document cannot be signed")
    duplicate = db.query(PlatformDocumentSignature).filter_by(
        document_type=document_type, document_id=str(document_id),
        document_version=document_version,
    ).first()
    if duplicate:
        raise HTTPException(409, "This exact document version has already been digitally signed")
    key_row, private, public_raw = current_signing_key(db)
    if active_key_id != key_row.value.get("key_id"):
        raise HTTPException(409, "The active CEO signature is not bound to the current signing key")
    digest = hashlib.sha256(raw).hexdigest()
    source_digest = file_sha256 or digest
    if len(source_digest) != 64 or any(ch not in string.hexdigits for ch in source_digest):
        raise HTTPException(422, "The source document SHA-256 must be a 64-character hexadecimal digest")
    signature = private.sign(bytes.fromhex(digest))
    row = PlatformDocumentSignature(
        document_type=document_type, document_id=str(document_id),
        document_version=document_version, document_sha256=digest,
        file_sha256=source_digest.lower(),
        signature_b64=base64.b64encode(signature).decode("ascii"),
        public_key_b64=base64.b64encode(public_raw).decode("ascii"),
        key_id=key_row.value["key_id"], algorithm="Ed25519",
        signer_user_id=user.id, signed_at=signed_at or datetime.now(timezone.utc),
        storage_key=storage_key,
    )
    db.add(row)
    db.flush()
    return row


def verify_document_bytes(row: PlatformDocumentSignature, raw: bytes) -> bool:
    if not raw or hashlib.sha256(raw).hexdigest() != row.document_sha256:
        return False
    try:
        public_raw = base64.b64decode(row.public_key_b64, validate=True)
        signature = base64.b64decode(row.signature_b64, validate=True)
        Ed25519PublicKey.from_public_bytes(public_raw).verify(
            signature, bytes.fromhex(row.document_sha256)
        )
        return True
    except Exception:
        return False


def signature_summary(row: PlatformDocumentSignature | None) -> dict | None:
    if row is None:
        return None
    return {
        "document_type": row.document_type, "document_id": row.document_id,
        "document_version": row.document_version, "sha256": row.document_sha256,
        "document_sha256": row.document_sha256, "file_sha256": row.file_sha256,
        "algorithm": row.algorithm, "key_id": row.key_id,
        "public_key_b64": row.public_key_b64, "signature_b64": row.signature_b64,
        "signer_user_id": row.signer_user_id, "signed_at": row.signed_at.isoformat(),
    }
