import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.database import Base
from app.core.models import AuditEvent, Organization, PortalWorkflowRecord, User
from app.core.platform_catalog_models import PlatformGlobalConfig
from app.api.legal_documents import (
    LegalDocumentAction, LegalDocumentIn, LegalDocumentPatch,
    create_legal_document, edit_legal_document, approve_legal_document,
    publish_legal_document, unpublish_legal_document,
    legal_document_versions, get_published_legal_document, download_legal_document_pdf,
)


def _db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(
        engine,
        tables=[User.__table__, Organization.__table__, AuditEvent.__table__, PortalWorkflowRecord.__table__, PlatformGlobalConfig.__table__],
    )
    return engine


def _admin(db):
    user = User(email="root@example.test", full_name="Root Superadmin", password_hash="unused", platform_role="root_superadmin")
    db.add(user)
    db.commit()
    return user


def _terms():
    return LegalDocumentIn(
        document_type="terms",
        title="OneCore Terms & Conditions",
        slug="terms",
        summary="Terms governing use of OneCore.",
        body="# OneCore Terms\n\nInitial legal text.",
    )


def test_superadmin_can_create_approve_publish_and_unpublish_document():
    engine = _db()
    with Session(engine) as db:
        admin = _admin(db)
        draft = create_legal_document(_terms(), admin, db)
        assert draft["status"] == "draft"
        assert draft["version"] == 1

        approved = approve_legal_document(draft["id"], LegalDocumentAction(reason="Reviewed by Superadmin"), admin, db)
        assert approved["status"] == "approved"
        assert approved["approved_by_user_id"] == admin.id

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


def test_editing_published_document_creates_new_version_without_replacing_live_copy():
    engine = _db()
    with Session(engine) as db:
        admin = _admin(db)
        first = create_legal_document(_terms(), admin, db)
        approve_legal_document(first["id"], LegalDocumentAction(reason="Approve v1"), admin, db)
        publish_legal_document(first["id"], LegalDocumentAction(reason="Publish v1"), admin, db)

        second = edit_legal_document(
            first["document_key"],
            LegalDocumentPatch(body="# OneCore Terms\n\nRevised legal text."),
            admin,
            db,
        )
        assert second["version"] == 2
        assert second["status"] == "draft"
        assert get_published_legal_document("terms", db)["version"] == 1

        approve_legal_document(second["id"], LegalDocumentAction(reason="Approve v2"), admin, db)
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



def test_publishing_snapshots_current_logo_and_stamp_for_immutable_pdf_branding():
    engine = _db()
    with Session(engine) as db:
        admin = _admin(db)
        signature = PlatformGlobalConfig(
            config_key="legal_company_ceo_signature",
            version=3,
            value={
                "object_key": "platform/legal/company-signatures/sig-v3",
                "sha256": "signature-hash",
                "signer_name": "Authorised CEO",
                "signer_title": "Chief Executive Officer",
                "authorization_reference": "BOARD-RESOLUTION-2026-01",
            },
            reason="Authorised signature",
            is_current=True,
            created_by_user_id=admin.id,
        )
        logo_id, stamp_id = "11" * 16, "22" * 16
        db.add_all([
            signature,
            PlatformGlobalConfig(
                config_key="public_site_media:" + logo_id, version=1,
                value={"object_key": "platform/public-site/media/" + logo_id,
                       "content_type": "image/png", "sha256": "logo-hash"},
                reason="Logo asset", is_current=True, created_by_user_id=admin.id,
            ),
            PlatformGlobalConfig(
                config_key="public_site_media:" + stamp_id, version=1,
                value={"object_key": "platform/public-site/media/" + stamp_id,
                       "content_type": "image/png", "sha256": "stamp-hash"},
                reason="Stamp asset", is_current=True, created_by_user_id=admin.id,
            ),
            PlatformGlobalConfig(
                config_key="onecore_public_site_appearance", version=7,
                value={"logo_media_id": logo_id, "stamp_media_id": stamp_id},
                reason="Approved brand release", is_current=True, created_by_user_id=admin.id,
            ),
        ])
        db.commit()

        draft = create_legal_document(_terms(), admin, db)
        approve_legal_document(draft["id"], LegalDocumentAction(reason="Reviewed"), admin, db)
        published = publish_legal_document(draft["id"], LegalDocumentAction(reason="Publish"), admin, db)
        row = db.query(PortalWorkflowRecord).filter_by(id=draft["id"]).one()
        snapshot = row.payload["corporate_stamp"]
        assert published["status"] == "published"
        assert snapshot["logo"]["media_id"] == logo_id
        assert snapshot["logo"]["sha256"] == "logo-hash"
        assert snapshot["corporate_stamp"]["media_id"] == stamp_id
        assert snapshot["corporate_stamp"]["sha256"] == "stamp-hash"
        assert snapshot["appearance_version"] == 7

        # A later brand replacement cannot rewrite the published document snapshot.
        appearance = db.query(PlatformGlobalConfig).filter_by(
            config_key="onecore_public_site_appearance", is_current=True,
        ).one()
        appearance.is_current = False
        db.add(PlatformGlobalConfig(
            config_key="onecore_public_site_appearance", version=8,
            value={"logo_media_id": None, "stamp_media_id": None},
            reason="Brand replacement", is_current=True, created_by_user_id=admin.id,
        ))
        db.commit()
        assert row.payload["corporate_stamp"]["logo"]["media_id"] == logo_id
        assert row.payload["corporate_stamp"]["corporate_stamp"]["media_id"] == stamp_id
    engine.dispose()
