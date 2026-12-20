import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from datetime import datetime, timezone

from app.core.database import Base
from app.core.models import AuditEvent, Organization, PortalWorkflowRecord, User
from app.core.platform_catalog_models import PlatformGlobalConfig, PlatformDocumentSignature
from app.core.config import settings
from cryptography.fernet import Fernet
from app.api.legal_documents import (
    LegalDocumentAction, LegalDocumentIn, LegalDocumentPatch,
    create_legal_document, edit_legal_document, approve_legal_document,
    _published_brand_asset_snapshot,
    publish_legal_document, unpublish_legal_document,
    legal_document_versions, get_published_legal_document, download_legal_document_pdf,
    SignatureActivationIn, activate_company_signature, revoke_company_signature, sign_legal_document, verify_published_legal_document,
)


def _db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(
        engine,
        tables=[User.__table__, Organization.__table__, AuditEvent.__table__, PortalWorkflowRecord.__table__, PlatformGlobalConfig.__table__, PlatformDocumentSignature.__table__],
    )
    return engine


def _admin(db):
    user = User(email="root@example.test", full_name="Root Superadmin", password_hash="unused", platform_role="root_superadmin")
    db.add(user)
    db.flush()
    db.add(PlatformGlobalConfig(
        config_key="legal_company_ceo_signature",
        version=1,
        value={
            "object_key": "platform/legal/company-signatures/test-signature",
            "sha256": "b" * 64,
            "signer_name": "Authorised CEO",
            "signer_title": "Chief Executive Officer",
            "authorization_reference": "BOARD-RESOLUTION-001",
        },
        reason="Test fixture: authorised CEO signature",
        is_current=True,
        created_by_user_id=user.id,
    ))
    db.commit()
    return user


def _reviewer(db):
    reviewer = User(
        email="ceo-reviewer@example.test",
        full_name="Independent CEO Reviewer",
        password_hash="unused",
        platform_role="ceo",
    )
    db.add(reviewer)
    db.commit()
    return reviewer


def _signed_fixture(db, row, signer):
    payload = dict(row.payload)
    payload["corporate_stamp"] = {
        "signature_version": 2,
        "signature_object_key": "platform/legal/company-signatures/test-signature",
        "signature_sha256": "b" * 64,
        "signer_name": "Authorised CEO",
        "signer_title": "Chief Executive Officer",
        "authorization_reference": "BOARD-RESOLUTION-001",
        "signature_activated_at": "2026-12-19T00:00:00+00:00",
        "signature_activation_key_id": "test-key",
        "logo": None, "company_stamp": None, "contact": {},
    }
    row.payload = payload
    db.add(PlatformDocumentSignature(
        document_type="legal", document_id=str(row.id),
        document_version=int(payload.get("version") or 1),
        document_sha256="a" * 64, signature_b64="AA==",
        public_key_b64="AA==", key_id="test-key", algorithm="Ed25519",
        signer_user_id=signer.id, signed_at=datetime.now(timezone.utc),
        storage_key="platform/legal/signed-documents/test.pdf",
    ))
    db.flush()


def _terms():
    return LegalDocumentIn(
        document_type="terms",
        title="OneCore Terms & Conditions",
        slug="terms",
        summary="Terms governing use of OneCore.",
        body="# OneCore Terms\n\nInitial legal text.",
    )


def test_superadmin_can_create_approve_publish_and_unpublish_document(monkeypatch):
    engine = _db()
    with Session(engine) as db:
        admin = _admin(db)
        reviewer = _reviewer(db)
        draft = create_legal_document(_terms(), admin, db)
        assert draft["status"] == "draft"
        assert draft["version"] == 1

        approved = approve_legal_document(draft["id"], LegalDocumentAction(reason="Independent CEO review"), reviewer, db)
        assert approved["status"] == "approved"
        _signed_fixture(db, db.get(PortalWorkflowRecord, draft["id"]), reviewer)
        monkeypatch.setattr("app.api.legal_documents._signed_pdf_bytes", lambda _db, _signature, _row: b"%PDF signed test bytes")
        monkeypatch.setattr("app.api.legal_documents.require_active_signing_key", lambda _db, key_id: "test-key")
        assert approved["approved_by_user_id"] == reviewer.id

        published = publish_legal_document(draft["id"], LegalDocumentAction(reason="Publish official terms"), admin, db)
        assert published["status"] == "published"
        assert get_published_legal_document("terms", db)["body"] == _terms().body

        unpublished = unpublish_legal_document(draft["id"], LegalDocumentAction(reason="Withdraw pending legal review"), admin, db)
        assert unpublished["status"] == "unpublished"
        with pytest.raises(HTTPException) as missing:
            get_published_legal_document("terms", db)
        assert missing.value.status_code == 404

        actions = {row.action for row in db.query(AuditEvent).all()}
        assert {"legal_document.created", "legal_document.approved", "legal_document.published", "legal_document.unpublished"}.issubset(actions)
    engine.dispose()


def test_editing_published_document_creates_new_version_without_replacing_live_copy(monkeypatch):
    engine = _db()
    with Session(engine) as db:
        admin = _admin(db)
        reviewer = _reviewer(db)
        first = create_legal_document(_terms(), admin, db)
        approve_legal_document(first["id"], LegalDocumentAction(reason="Independent CEO review v1"), reviewer, db)
        _signed_fixture(db, db.get(PortalWorkflowRecord, first["id"]), reviewer)
        monkeypatch.setattr("app.api.legal_documents._signed_pdf_bytes", lambda _db, _signature: b"%PDF signed test bytes")
        publish_legal_document(first["id"], LegalDocumentAction(reason="Publish v1"), admin, db)

        second = edit_legal_document(
            first["document_key"],
            LegalDocumentPatch(body="# OneCore Terms\n\nRevised legal text."),
            admin,
            db,
        )
        assert second["version"] == 2
        assert second["status"] == "draft"
        assert second.get("signed_at") is None
        assert second.get("signed_pdf_sha256") is None
        assert get_published_legal_document("terms", db)["version"] == 1

        approve_legal_document(second["id"], LegalDocumentAction(reason="Independent CEO review v2"), reviewer, db)
        _signed_fixture(db, db.get(PortalWorkflowRecord, second["id"]), reviewer)
        publish_legal_document(second["id"], LegalDocumentAction(reason="Publish v2"), admin, db)
        assert get_published_legal_document("terms", db)["version"] == 2

        history = legal_document_versions(first["document_key"], admin, db)
        assert [row["version"] for row in history] == [2, 1]
        assert history[1]["status"] == "superseded"
    engine.dispose()


def test_unapproved_versions_cannot_be_published_and_public_read_is_published_only():
    engine = _db()
    with Session(engine) as db:
        admin = _admin(db)
        reviewer = _reviewer(db)
        draft = create_legal_document(_terms(), admin, db)
        with pytest.raises(HTTPException) as denied:
            publish_legal_document(draft["id"], LegalDocumentAction(reason="Attempt early publication"), admin, db)
        assert denied.value.status_code == 409
        with pytest.raises(HTTPException) as hidden:
            get_published_legal_document("terms", db)
        assert hidden.value.status_code == 404
    engine.dispose()


def test_legal_document_slug_cannot_be_reused_while_document_exists():
    engine = _db()
    with Session(engine) as db:
        admin = _admin(db)
        reviewer = _reviewer(db)
        create_legal_document(_terms(), admin, db)
        duplicate = _terms().model_copy(update={"title": "Replacement terms"})
        with pytest.raises(HTTPException) as conflict:
            create_legal_document(duplicate, admin, db)
        assert conflict.value.status_code == 409
    engine.dispose()


def test_superadmin_legal_pdf_uses_platform_download_response():
    engine = _db()
    with Session(engine) as db:
        admin = _admin(db)
        reviewer = _reviewer(db)
        draft = create_legal_document(_terms(), admin, db)
        response = download_legal_document_pdf(draft["id"], admin, db)
        assert response.media_type == "application/pdf"
        assert "onecore-terms-v1.pdf" in response.headers["Content-Disposition"]
        assert response.headers["Cache-Control"] == "private, no-store"
        assert {row.action for row in db.query(AuditEvent).all()} >= {
            "legal_document.created", "legal_document.pdf_exported",
        }
    engine.dispose()


def test_superadmin_legal_pdf_route_is_mounted():
    from app.main import app

    path = "/api/v1/admin/legal-documents/{document_id}/pdf"
    assert path in app.openapi()["paths"]
    assert "get" in app.openapi()["paths"][path]


def test_ceo_signature_activation_and_document_signing_routes_are_mounted():
    from app.main import app
    paths = app.openapi()["paths"]
    assert "/api/v1/admin/legal-documents/company-signature/activate" in paths
    assert "/api/v1/admin/legal-documents/company-signature/revoke" in paths
    assert "/api/v1/admin/legal-documents/{document_id}/sign" in paths
    assert "/api/v1/legal-documents/{slug}/verify" in paths


def test_published_brand_asset_snapshot_pins_uploaded_png_and_rejects_unpublished_asset():
    engine = _db()
    with Session(engine) as db:
        admin = _admin(db)
        reviewer = _reviewer(db)
        db.add(PlatformGlobalConfig(
            config_key="public_site_media:abc123",
            version=1,
            value={
                "media_id": "abc123",
                "object_key": "platform/public-site/media/abc123",
                "content_type": "image/png",
                "sha256": "a" * 64,
                "filename": "onecore-stamp.png",
            },
            reason="Uploaded brand artwork",
            is_current=True,
            created_by_user_id=admin.id,
        ))
        db.commit()
        snapshot = _published_brand_asset_snapshot(db, "abc123")
        assert snapshot == {
            "media_id": "abc123",
            "object_key": "platform/public-site/media/abc123",
            "sha256": "a" * 64,
            "content_type": "image/png",
            "filename": "onecore-stamp.png",
            "media_version": 1,
        }
        assert _published_brand_asset_snapshot(db, None) is None
        with pytest.raises(HTTPException) as missing:
            _published_brand_asset_snapshot(db, "def456")
        assert missing.value.status_code == 409
    engine.dispose()


def test_document_author_cannot_approve_their_own_draft():
    engine = _db()
    with Session(engine) as db:
        author = _admin(db)
        reviewer = _reviewer(db)
        draft = create_legal_document(_terms(), author, db)

        with pytest.raises(HTTPException) as denied:
            approve_legal_document(
                draft["id"],
                LegalDocumentAction(reason="Self-approval attempt"),
                author,
                db,
            )
        assert denied.value.status_code == 403

        approved = approve_legal_document(
            draft["id"],
            LegalDocumentAction(reason="Independent review"),
            reviewer,
            db,
        )
        assert approved["status"] == "approved"
        assert approved["approved_by_user_id"] == reviewer.id
    engine.dispose()


def test_ceo_signature_activation_requires_mfa_and_confirmation(monkeypatch):
    engine = _db()
    with Session(engine) as db:
        _admin(db)
        ceo = _reviewer(db)
        monkeypatch.setattr(settings, "document_signing_encryption_key", Fernet.generate_key().decode("ascii"))
        with pytest.raises(HTTPException) as no_mfa:
            activate_company_signature(
                SignatureActivationIn(reason="Board approval confirmed", confirm_authority=True), ceo, db,
            )
        assert no_mfa.value.status_code == 403

        db.info["onecore_mfa_verified"] = True
        with pytest.raises(HTTPException) as no_confirmation:
            activate_company_signature(
                SignatureActivationIn(reason="Board approval confirmed", confirm_authority=False), ceo, db,
            )
        assert no_confirmation.value.status_code == 422

        activated = activate_company_signature(
            SignatureActivationIn(reason="Board approval confirmed", confirm_authority=True), ceo, db,
        )
        assert activated["active"] is True
        assert activated["activated_by_user_id"] == ceo.id
        assert activated["signing_key"]["algorithm"] == "Ed25519"
        assert activated["signing_key"]["key_id"]
    engine.dispose()


def test_ceo_signs_exact_legal_pdf_and_signature_detects_tampering(monkeypatch):
    from io import BytesIO

    class FakeS3:
        objects = {}
        def put_object(self, Bucket, Key, Body, **kwargs):
            self.objects[Key] = Body
        def get_object(self, Bucket, Key):
            return {"Body": BytesIO(self.objects[Key])}
        def delete_object(self, Bucket, Key):
            self.objects.pop(Key, None)

    fake_s3 = FakeS3()
    engine = _db()
    with Session(engine) as db:
        author = _admin(db)
        ceo = _reviewer(db)
        monkeypatch.setattr(settings, "document_signing_encryption_key", Fernet.generate_key().decode("ascii"))
        monkeypatch.setattr("app.api.platform_commerce._s3", lambda: fake_s3)
        monkeypatch.setattr("app.api.legal_documents._build_legal_pdf", lambda _row, _db: BytesIO(b"%PDF-1.7 exact immutable bytes"))
        db.info["onecore_mfa_verified"] = True
        activate_company_signature(
            SignatureActivationIn(reason="CEO authority confirmed", confirm_authority=True), ceo, db,
        )
        draft = create_legal_document(_terms(), author, db)
        approve_legal_document(draft["id"], LegalDocumentAction(reason="Independent reviewer approval"), ceo, db)

        signed = sign_legal_document(
            draft["id"], LegalDocumentAction(reason="CEO digitally signed approved PDF"), ceo, db,
        )
        assert signed["signature"]["algorithm"] == "Ed25519"
        assert signed["signature"]["document_sha256"]
        assert signed["signature"]["signer_user_id"] == ceo.id

        signature = db.query(PlatformDocumentSignature).filter_by(
            document_type="legal", document_id=str(draft["id"]), document_version=1
        ).one()
        from app.services.document_security import verify_document_bytes
        from app.api.legal_documents import _legal_document_signing_manifest
        signed_row = db.get(PortalWorkflowRecord, draft["id"])
        manifest = _legal_document_signing_manifest(signed_row, signature.file_sha256)
        assert verify_document_bytes(signature, manifest) is True
        tampered_manifest = _legal_document_signing_manifest(signed_row, "0" * 64)
        assert verify_document_bytes(signature, tampered_manifest) is False
        assert signature.file_sha256 == __import__("hashlib").sha256(b"%PDF-1.7 exact immutable bytes").hexdigest()

        published = publish_legal_document(
            draft["id"], LegalDocumentAction(reason="Publish signed version"), author, db,
        )
        assert published["status"] == "published"
        verified = verify_published_legal_document("terms", db)
        assert verified["verified"] is True
        assert verified["signer_user_id"] == ceo.id
        revoked = revoke_company_signature(
            LegalDocumentAction(reason="CEO revoked the active signature key"),
            ceo, db,
        )
        assert revoked["active"] is False
        # Revocation blocks future signing/publication but preserves verification of issued bytes.
        verified_after_revoke = verify_published_legal_document("terms", db)
        assert verified_after_revoke["verified"] is True
    engine.dispose()


def test_legal_document_publication_requires_ceo_signature_for_exact_version():
    engine = _db()
    with Session(engine) as db:
        author = _admin(db)
        reviewer = _reviewer(db)
        draft = create_legal_document(_terms(), author, db)
        approve_legal_document(draft["id"], LegalDocumentAction(reason="Independent approval"), reviewer, db)
        with pytest.raises(HTTPException) as denied:
            publish_legal_document(
                draft["id"], LegalDocumentAction(reason="Attempt unsigned publication"), author, db,
            )
        assert denied.value.status_code == 409
    engine.dispose()


def test_ceo_signature_activation_is_ceo_mfa_gated_and_revocable():
    from pathlib import Path
    from app.main import app
    paths = app.openapi()["paths"]
    assert "/api/v1/admin/legal-documents/company-signature/activate" in paths
    assert "/api/v1/admin/legal-documents/company-signature/revoke" in paths
    source = (Path(__file__).resolve().parents[1] / "app" / "services" / "document_security.py").read_text(encoding="utf-8")
    assert "Only the CEO may activate or apply the company digital signature" in source
    assert "A currently MFA-verified CEO session is required" in source
    assert "private_key_encrypted" in source
    assert "Ed25519PrivateKey.generate()" in source


def test_signature_key_is_not_exposed_by_platform_global_config():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / "app" / "api" / "platform_admin.py").read_text(encoding="utf-8")
    assert 'config_key != "onecore_document_signing_key"' in source
    assert "The CEO signing key is managed only by the signature activation workflow" in source


def test_ceo_can_read_pending_signature_without_generic_signature_manage_permission():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / "app" / "api" / "legal_documents.py").read_text(encoding="utf-8")
    start = source.index('def get_company_signature(')
    end = source.index('class SignatureActivationIn', start)
    handler = source[start:end]
    assert "Depends(current_user)" in handler
    assert '{"ceo", "root_superadmin"}' in handler
    assert 'require_platform_permission("legal_signature.manage")' not in handler


def test_ceo_can_list_legal_documents_for_signing_without_edit_permission():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / "app" / "api" / "legal_documents.py").read_text(encoding="utf-8")
    start = source.index('def list_legal_documents(')
    end = source.index('@router.', start)
    handler = source[start:end]
    assert "Depends(current_user)" in handler
    assert 'role not in {"ceo", "root_superadmin"}' in handler
    assert "legal_documents.manage" in handler
