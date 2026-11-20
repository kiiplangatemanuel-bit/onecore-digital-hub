from datetime import datetime, timezone, timedelta
from io import BytesIO

import pytest
from fastapi import HTTPException
from starlette.datastructures import Headers, UploadFile
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.database import Base
from app.core.models import AuditEvent, Organization, PortalWorkflowRecord, User
from app.core.platform_catalog_models import PlatformGlobalConfig
from app.core.identity_models import PlatformPermissionOverride
from app.api import public_site_admin as cms
from app.core.security import require_platform_permission
from app.api.portal_workflows import list_public_portal_content
from app.api.public_site_admin import (
    ContentIn, create_content, submit_content, review_content,
    publish_content, withdraw_content, public_content, publish_due_scheduled_content, update_content,
)


def _db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[User.__table__, Organization.__table__, AuditEvent.__table__, PortalWorkflowRecord.__table__, PlatformGlobalConfig.__table__, PlatformPermissionOverride.__table__])
    return engine


def _users(db):
    author = User(email="author@example.test", full_name="Author", password_hash="unused")
    reviewer = User(email="reviewer@example.test", full_name="Reviewer", password_hash="unused")
    db.add_all([author, reviewer])
    db.commit()
    return author, reviewer


def test_public_site_content_requires_separate_review_before_publication():
    engine = _db()
    with Session(engine) as db:
        author, reviewer = _users(db)
        item = create_content(ContentIn(
            section="news", title="Launch", slug="launch", body="Launch details",
        ), author, db)
        assert item["status"] == "draft"

        submit_content(item["id"], author, db)
        stored = db.get(PortalWorkflowRecord, item["id"])
        assert stored.status == "pending_review"

        with pytest.raises(HTTPException) as denied:
            review_content(item["id"], "approve", "Author self approval", author, db)
        assert denied.value.status_code == 403

        approved = review_content(item["id"], "approve", "Reviewed independently", reviewer, db)
        assert approved["status"] == "approved"

        published = publish_content(item["id"], "Approved release", reviewer, db)
        assert published["status"] == "published"
        public_rows = public_content("news", db)
        assert len(public_rows) == 1
        assert public_rows[0]["title"] == "Launch"
        assert "owner_user_id" not in public_rows[0]
        assert "reviewer_user_id" not in public_rows[0]

        withdraw_content(item["id"], "Remove outdated announcement", reviewer, db)
        assert public_content("news", db) == []
    engine.dispose()


def test_public_site_feed_excludes_private_and_expired_content():
    engine = _db()
    with Session(engine) as db:
        author, reviewer = _users(db)
        private_item = create_content(ContentIn(
            section="community", title="Private draft", slug="private-draft", body="Not public",
        ), author, db)
        expired_item = create_content(ContentIn(
            section="community", title="Expired", slug="expired", body="Expired content",
            expires_at=datetime.now(timezone.utc) - timedelta(days=1),
        ), author, db)
        submit_content(expired_item["id"], author, db)
        review_content(expired_item["id"], "approve", "Approved", reviewer, db)
        publish_content(expired_item["id"], "Publish then expire", reviewer, db)

        assert private_item["status"] == "draft"
        assert public_content("community", db) == []
    engine.dispose()


def test_public_site_slug_is_unique_per_section():
    engine = _db()
    with Session(engine) as db:
        author, _ = _users(db)
        create_content(ContentIn(section="news", title="First", slug="same-slug", body="First"), author, db)
        with pytest.raises(HTTPException) as conflict:
            create_content(ContentIn(section="news", title="Second", slug="same-slug", body="Second"), author, db)
        assert conflict.value.status_code == 409
    engine.dispose()



def test_scheduled_content_is_promoted_by_api_worker(monkeypatch):
    from app.core import database
    from app.api.public_site_admin import schedule_content

    engine = _db()
    monkeypatch.setattr(database, "SessionLocal", lambda: Session(engine))
    with Session(engine) as db:
        author, reviewer = _users(db)
        item = create_content(ContentIn(
            section="events", title="Scheduled event", slug="scheduled-event", body="Details",
        ), author, db)
        submit_content(item["id"], author, db)
        review_content(item["id"], "approve", "Reviewed", reviewer, db)
        scheduled = datetime.now(timezone.utc) + timedelta(days=1)
        schedule_content(item["id"], scheduled, "Schedule event", reviewer, db)
        assert public_content("events", db) == []

        row = db.get(PortalWorkflowRecord, item["id"])
        row.payload = {**row.payload, "scheduled_at": (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()}
        db.commit()

        assert publish_due_scheduled_content() == 1
        db.refresh(row)
        assert row.status == "published"
        assert public_content("events", db)[0]["title"] == "Scheduled event"
        assert db.query(AuditEvent).filter_by(
            action="public_site.content.scheduled_published", resource_id=str(item["id"]),
        ).count() == 1
    engine.dispose()



def test_rejected_draft_can_be_edited_and_resubmitted():
    engine = _db()
    with Session(engine) as db:
        author, reviewer = _users(db)
        item = create_content(ContentIn(section="news", title="First title", slug="first-title", body="Draft body"), author, db)
        submit_content(item["id"], author, db)
        rejected = review_content(item["id"], "reject", "Please revise", reviewer, db)
        assert rejected["status"] == "draft"
        revised = update_content(item["id"], cms.ContentPatch(title="Revised title", slug="revised-title", body="Updated body"), author, db)
        assert revised["title"] == "Revised title"
        assert revised["slug"] == "revised-title"
        assert revised["status"] == "draft"
        submit_content(item["id"], author, db)
        assert db.get(PortalWorkflowRecord, item["id"]).status == "pending_review"
    engine.dispose()


def test_platform_role_permissions_for_cms_and_denied_roles():
    from app.core.security import platform_permissions_for_role
    cms_role = platform_permissions_for_role("cms_admin")
    root_role = platform_permissions_for_role("root_superadmin")
    recruitment_role = platform_permissions_for_role("recruitment_admin")
    unknown_role = platform_permissions_for_role("unknown_role")
    assert {"notices.read", "notices.create", "notices.publish"}.issubset(cms_role)
    assert "*" in root_role
    assert "notices.create" not in recruitment_role
    assert "notices.publish" not in recruitment_role
    assert unknown_role == set()


def test_backend_cms_permission_guard_allows_cms_and_root_but_denies_others():
    engine = _db()
    with Session(engine) as db:
        cms_user = User(email="cms@example.test", full_name="CMS", password_hash="unused", platform_role="cms_admin")
        root_user = User(email="root@example.test", full_name="Root", password_hash="unused", platform_role="root_superadmin")
        other_user = User(email="recruitment@example.test", full_name="Recruitment", password_hash="unused", platform_role="recruitment_admin")
        db.add_all([cms_user, root_user, other_user])
        db.commit()
        guard = require_platform_permission("notices.create")
        assert guard(cms_user, db).id == cms_user.id
        assert guard(root_user, db).id == root_user.id
        with pytest.raises(HTTPException) as denied:
            guard(other_user, db)
        assert denied.value.status_code == 403
    engine.dispose()


def test_public_careers_feed_never_returns_private_applications():
    engine = _db()
    with Session(engine) as db:
        author, reviewer = _users(db)
        db.add(PortalWorkflowRecord(
            portal_key="careers", record_type="application", organization_id=None,
            owner_user_id=author.id, visibility="private", status="submitted",
            payload={"applicant_email": "private@example.test", "cv_object_key": "private/cv.pdf"},
        ))
        db.add(PortalWorkflowRecord(
            portal_key="careers", record_type="vacancy", organization_id=None,
            owner_user_id=author.id, visibility="public", status="published",
            payload={"title": "Public role", "description": "Public vacancy"},
        ))
        db.commit()
        assert public_content("careers", db) == []
        public_vacancies = list_public_portal_content("careers", "vacancy", 50, db)
        assert len(public_vacancies) == 1
        assert public_vacancies[0]["payload"]["title"] == "Public role"
        assert "applicant_email" not in str(public_vacancies)
        assert "cv_object_key" not in str(public_vacancies)
    engine.dispose()


def test_media_is_private_until_linked_to_published_public_content(monkeypatch):
    class Body:
        def read(self, limit=-1):
            return b"\x89PNG\r\n\x1a\n" + b"image-data"
    class Storage:
        def get_object(self, **kwargs):
            return {"Body": Body()}
    monkeypatch.setattr(cms, "_s3", lambda: Storage())
    engine = _db()
    with Session(engine) as db:
        author, reviewer = _users(db)
        publisher = User(email="publisher@example.test", full_name="Publisher", password_hash="unused")
        db.add(publisher)
        db.commit()
        media_id = "ab" * 16
        db.add(PlatformGlobalConfig(
            config_key="public_site_media:" + media_id, version=1,
            value={"object_key":"platform/public-site/media/" + media_id,"content_type":"image/png","sha256":"abc"},
            reason="test", is_current=True, created_by_user_id=author.id,
        ))
        db.commit()
        with pytest.raises(HTTPException) as hidden:
            cms.public_site_media(media_id, db)
        assert hidden.value.status_code == 404
        item = create_content(ContentIn(
            section="homepage", title="Hero", slug="hero", body="Hero body", media_id=media_id,
        ), author, db)
        submit_content(item["id"], author, db)
        review_content(item["id"], "approve", "approved", reviewer, db)
        with pytest.raises(HTTPException) as same_reviewer:
            publish_content(item["id"], "published", reviewer, db)
        assert same_reviewer.value.status_code == 403
        publish_content(item["id"], "published", publisher, db)
        response = cms.public_site_media(media_id, db)
        assert response.media_type == "image/png"
        assert response.body.startswith(b"\x89PNG")
        assert public_content("homepage", db)[0]["image_url"] == "/api/v1/public-site/media/" + media_id
    engine.dispose()


def test_homepage_publication_requires_a_second_approver():
    engine = _db()
    with Session(engine) as db:
        author, reviewer = _users(db)
        publisher = User(email="publisher@example.test", full_name="Publisher", password_hash="unused")
        db.add(publisher)
        db.commit()
        item = create_content(ContentIn(
            section="homepage", title="Homepage hero", slug="homepage-hero", body="Hero content",
        ), author, db)
        submit_content(item["id"], author, db)
        review_content(item["id"], "approve", "First review complete", reviewer, db)
        with pytest.raises(HTTPException) as same_reviewer:
            publish_content(item["id"], "Publish attempt by reviewer", reviewer, db)
        assert same_reviewer.value.status_code == 403
        published = publish_content(item["id"], "Second approver published", publisher, db)
        assert published["status"] == "published"
    engine.dispose()


def test_media_upload_scans_and_stores_image_in_existing_object_storage(monkeypatch):
    class Storage:
        def __init__(self):
            self.objects = {}
        def put_object(self, **kwargs):
            self.objects[(kwargs["Bucket"], kwargs["Key"])] = kwargs
        def delete_object(self, **kwargs):
            self.objects.pop((kwargs["Bucket"], kwargs["Key"]), None)
    storage = Storage()
    monkeypatch.setattr(cms, "_s3", lambda: storage)
    monkeypatch.setattr(cms, "_scan", lambda data: None)
    monkeypatch.setattr(cms.settings, "s3_bucket", "onecore-test-media")
    engine = _db()
    with Session(engine) as db:
        author, _ = _users(db)
        image_bytes = b"\x89PNG\r\n\x1a\n" + b"safe-image-data"
        upload = UploadFile(
            filename="../homepage-hero.png",
            file=BytesIO(image_bytes),
            headers=Headers({"content-type": "image/png"}),
        )
        result = __import__("asyncio").run(cms.upload_public_site_media(upload, author, db))
        assert result["filename"] == "homepage-hero.png"
        assert result["media_id"]
        assert len(storage.objects) == 1
        stored = db.query(PlatformGlobalConfig).filter_by(
            config_key="public_site_media:" + result["media_id"], is_current=True,
        ).one()
        assert stored.value["content_type"] == "image/png"
        assert stored.value["sha256"]
        assert db.query(AuditEvent).filter_by(action="public_site.media.uploaded").count() == 1
    engine.dispose()
