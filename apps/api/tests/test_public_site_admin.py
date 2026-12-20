from datetime import datetime, timezone, timedelta
from io import BytesIO

import pytest
from fastapi import FastAPI, HTTPException, Response
from fastapi.testclient import TestClient
from starlette.datastructures import Headers, UploadFile
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.core.models import AuditEvent, Organization, PortalWorkflowRecord, User
from app.core.platform_catalog_models import PlatformGlobalConfig
from app.core.identity_models import PlatformPermissionOverride
from app.api import public_site_admin as cms
from app.core.security import current_user, require_platform_permission
from app.api.portal_workflows import list_public_portal_content
from app.api.public_site_admin import (
    ContentIn, ContentPatch, create_content, submit_content, review_content,
    publish_content, withdraw_content, public_content, publish_due_scheduled_content, update_content,
    archive_content, list_content_revisions, restore_content_revision,
)


def _db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine, tables=[User.__table__, Organization.__table__, AuditEvent.__table__, PortalWorkflowRecord.__table__, PlatformGlobalConfig.__table__, PlatformPermissionOverride.__table__])
    return engine


def _users(db):
    author = User(email="author@example.test", full_name="Author", password_hash="unused")
    reviewer = User(email="reviewer@example.test", full_name="Reviewer", password_hash="unused")
    db.add_all([author, reviewer])
    db.commit()
    return author, reviewer


def test_cms_accepts_managed_products_solutions_testimonials_awards_and_homepage_sections():
    engine = _db()
    with Session(engine) as db:
        author, reviewer = _users(db)
        for section in ("products", "solutions", "testimonials", "awards", "homepage", "faqs"):
            item = create_content(ContentIn(
                section=section, title=f"{section.title()} entry",
                slug=f"{section}-entry", body="Published website content",
            ), author, db)
            assert item["section"] == section
            assert item["status"] == "draft"
    engine.dispose()


def test_archive_content_removes_item_from_public_delivery():
    engine = _db()
    with Session(engine) as db:
        author, reviewer = _users(db)
        item = create_content(ContentIn(
            section="testimonials", title="Customer story", slug="customer-story",
            body="A public testimonial",
        ), author, db)
        submit_content(item["id"], author, db)
        review_content(item["id"], "approve", "Approved", reviewer, db)
        publish_content(item["id"], "Publish testimonial", reviewer, db)
        assert len(public_content("testimonials", db)) == 1
        archived = archive_content(item["id"], "Retired testimonial", reviewer, db)
        assert archived["status"] == "archived"
        assert public_content("testimonials", db) == []
        audit = db.query(AuditEvent).filter_by(
            action="public_site.content.archived", resource_id=str(item["id"]),
        ).one()
        assert "Retired testimonial" in audit.detail
    engine.dispose()


def test_cms_revision_history_can_restore_previous_content_as_private_draft():
    engine = _db()
    with Session(engine) as db:
        author, reviewer = _users(db)
        item = create_content(ContentIn(
            section="pages", title="Original title", slug="revision-example",
            summary="Original summary", body="Original body",
        ), author, db)
        update_content(item["id"], ContentPatch(title="Updated title", body="Updated body"), author, db)
        revisions = list_content_revisions(item["id"], author, db)
        assert [revision["version"] for revision in revisions] == [1, 2]
        assert revisions[0]["snapshot"]["title"] == "Original title"
        restored = restore_content_revision(item["id"], 1, "Restore approved wording", author, db)
        assert restored["title"] == "Original title"
        assert restored["status"] == "draft"
        row = db.query(PortalWorkflowRecord).filter_by(id=item["id"]).one()
        assert row.visibility == "private"
        assert row.payload["restored_from_version"] == 1
        assert len(row.payload["_revisions"]) == 3
        audit = db.query(AuditEvent).filter_by(
            action="public_site.content.revision_restored", resource_id=str(item["id"]),
        ).one()
        assert "Restore approved wording" in audit.detail
    engine.dispose()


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


def test_http_publishing_lifecycle_and_unauthorized_role(monkeypatch):
    from app.core import database
    engine = _db()
    with Session(engine) as db:
        author, reviewer = _users(db)
        publisher = User(email="http-publisher@example.test", full_name="Publisher", password_hash="unused", platform_role="cms_admin")
        denied_user = User(email="http-denied@example.test", full_name="Recruitment", password_hash="unused", platform_role="recruitment_admin")
        author.platform_role = "cms_admin"
        reviewer.platform_role = "cms_admin"
        db.add_all([publisher, denied_user])
        db.commit()
        app = FastAPI()
        app.include_router(cms.router)
        app.dependency_overrides[cms.get_db] = lambda: db
        active_user = {"value": author}
        app.dependency_overrides[current_user] = lambda: active_user["value"]
        client = TestClient(app)
        try:
            created = client.post("/api/v1/admin/public-site/content", json={
                "section": "events", "title": "Staging workflow event",
                "slug": "staging-workflow-event", "body": "Event details",
            })
            assert created.status_code == 201
            content_id = created.json()["id"]
            assert created.json()["status"] == "draft"

            submitted = client.post(f"/api/v1/admin/public-site/content/{content_id}/submit")
            assert submitted.status_code == 200
            assert submitted.json()["status"] == "pending_review"

            active_user["value"] = reviewer
            rejected = client.post(
                f"/api/v1/admin/public-site/content/{content_id}/review",
                params={"decision": "reject", "reason": "Needs more detail"},
            )
            assert rejected.status_code == 200
            assert rejected.json()["status"] == "draft"

            active_user["value"] = author
            revised = client.patch(f"/api/v1/admin/public-site/content/{content_id}", json={
                "summary": "Revised event summary", "body": "Revised event details",
            })
            assert revised.status_code == 200
            assert revised.json()["status"] == "draft"

            resubmitted = client.post(f"/api/v1/admin/public-site/content/{content_id}/submit")
            assert resubmitted.json()["status"] == "pending_review"
            active_user["value"] = reviewer
            approved = client.post(
                f"/api/v1/admin/public-site/content/{content_id}/review",
                params={"decision": "approve", "reason": "Approved for staging"},
            )
            assert approved.json()["status"] == "approved"

            scheduled_at = datetime.now(timezone.utc) + timedelta(days=1)
            scheduled = client.post(
                f"/api/v1/admin/public-site/content/{content_id}/schedule",
                params={"scheduled_at": scheduled_at.isoformat(), "reason": "Scheduled staging publication"},
            )
            assert scheduled.status_code == 200
            assert scheduled.json()["status"] == "scheduled"
            assert client.get("/api/v1/public-site/events?slug=staging-workflow-event").json() == []

            row = db.get(PortalWorkflowRecord, content_id)
            row.payload = {**row.payload, "scheduled_at": (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()}
            db.commit()
            monkeypatch.setattr(database, "SessionLocal", lambda: Session(engine))
            assert publish_due_scheduled_content() == 1
            public = client.get("/api/v1/public-site/events?slug=staging-workflow-event")
            assert public.status_code == 200
            assert public.json()[0]["title"] == "Staging workflow event"

            active_user["value"] = publisher
            withdrawn = client.post(
                f"/api/v1/admin/public-site/content/{content_id}/withdraw",
                params={"reason": "Withdraw staging test content"},
            )
            assert withdrawn.status_code == 200
            assert withdrawn.json()["status"] == "draft"
            assert client.get("/api/v1/public-site/events?slug=staging-workflow-event").json() == []

            active_user["value"] = denied_user
            forbidden = client.get("/api/v1/admin/public-site/content")
            assert forbidden.status_code == 403
        finally:
            app.dependency_overrides.clear()
            client.close()
    engine.dispose()


def test_removed_developers_and_status_cms_sections_are_rejected():
    engine = _db()
    with Session(engine) as db:
        author, _ = _users(db)
        for removed_section in ("developers", "status"):
            with pytest.raises(HTTPException) as exc:
                create_content(
                    ContentIn(
                        section=removed_section,
                        title=f"Legacy {removed_section}",
                        slug=f"legacy-{removed_section}",
                        body="Should be rejected",
                    ),
                    author,
                    db,
                )
            assert exc.value.status_code == 422

            with pytest.raises(HTTPException) as public_exc:
                public_content(removed_section, db)
            assert public_exc.value.status_code == 404

        maintenance_item = create_content(
            ContentIn(
                section="maintenance",
                title="Planned DB upgrade",
                slug="planned-db-upgrade",
                body="Operational maintenance window announcement",
            ),
            author,
            db,
        )
        assert maintenance_item["section"] == "maintenance"
    engine.dispose()

def test_public_appearance_is_global_versioned_and_does_not_modify_site_content():
    engine = _db()
    with Session(engine) as db:
        root = User(
            email="appearance-root@example.test",
            full_name="Root Superadmin",
            password_hash="unused",
            platform_role="root_superadmin",
        )
        db.add(root)
        db.commit()
        app = FastAPI()
        app.include_router(cms.router)
        app.dependency_overrides[cms.get_db] = lambda: db
        app.dependency_overrides[current_user] = lambda: root
        client = TestClient(app)
        try:
            before = client.get("/api/v1/public-site/appearance")
            assert before.status_code == 200
            assert before.json()["logo_url"] is None
            assert before.json()["section_backgrounds"] == {}

            media_ids = ["a1" * 16, "b2" * 16, "c3" * 16]
            for media_id in media_ids:
                db.add(PlatformGlobalConfig(
                    config_key="public_site_media:" + media_id,
                    version=1,
                    value={
                        "media_id": media_id,
                        "object_key": "platform/public-site/media/" + media_id,
                        "content_type": "image/png",
                        "sha256": "test",
                    },
                    reason="test media",
                    is_current=True,
                    created_by_user_id=root.id,
                ))
            db.commit()

            published = client.put("/api/v1/admin/public-site/appearance", json={
                "logo_media_id": media_ids[0],
                "stamp_media_id": media_ids[2],
                "section_backgrounds": {"hero": media_ids[1], "trust": media_ids[1]},
                "reason": "Publish company brand assets",
            })
            assert published.status_code == 200
            assert published.json()["version"] == 1
            assert published.json()["logo_url"] == "/api/v1/public-site/media/" + media_ids[0]
            assert published.json()["section_backgrounds"]["hero"] == "/api/v1/public-site/media/" + media_ids[1]

            public_after = client.get("/api/v1/public-site/appearance")
            assert public_after.json() == published.json()
            admin_appearance = client.get("/api/v1/admin/public-site/appearance")
            assert admin_appearance.status_code == 200
            assert admin_appearance.json()["stamp_media_id"] == media_ids[2]
            assert admin_appearance.json()["stamp_preview_url"].endswith("/" + media_ids[2] + "/preview")
            assert "stamp_media_id" not in public_after.json()

            versions = client.get("/api/v1/admin/public-site/appearance/versions")
            assert versions.status_code == 200
            assert versions.json()[0]["version"] == 1
            assert versions.json()[0]["stamp_media_id"] == media_ids[2]
            assert versions.json()[0]["is_current"] is True

            changed = client.put("/api/v1/admin/public-site/appearance", json={
                "logo_media_id": media_ids[1],
                "stamp_media_id": None,
                "reason": "Temporarily replace company identity",
            })
            assert changed.status_code == 200
            restored = client.post(
                "/api/v1/admin/public-site/appearance/restore/1",
                params={"reason": "Restore approved original company identity"},
            )
            assert restored.status_code == 200
            assert restored.json()["version"] == 3
            assert restored.json()["logo_media_id"] == media_ids[0]
            history_after_restore = client.get("/api/v1/admin/public-site/appearance/versions").json()
            assert [item["version"] for item in history_after_restore[:3]] == [3, 2, 1]
            assert history_after_restore[0]["is_current"] is True
            assert db.query(AuditEvent).filter_by(action="public_site.appearance.restored").count() == 1

            invalid = client.put("/api/v1/admin/public-site/appearance", json={
                "section_backgrounds": {"unknown-section": media_ids[1]},
                "reason": "Reject unknown section slot",
            })
            assert invalid.status_code == 422

            saved = db.query(PlatformGlobalConfig).filter_by(
                config_key=cms.PUBLIC_APPEARANCE_KEY, is_current=True,
            ).one()
            assert saved.value["logo_media_id"] == media_ids[0]
            assert saved.value["section_backgrounds"] == {"hero": media_ids[1], "trust": media_ids[1]}
            assert db.query(AuditEvent).filter_by(
                action="public_site.appearance.updated",
                resource_id=cms.PUBLIC_APPEARANCE_KEY,
            ).count() == 2
            assert db.query(PortalWorkflowRecord).filter_by(
                portal_key="website", record_type="content",
            ).count() == 0
        finally:
            app.dependency_overrides.clear()
            client.close()
    engine.dispose()



def test_public_website_configuration_and_content_responses_are_never_browser_cached():
    engine = _db()
    with Session(engine) as db:
        profile_response = Response()
        cms.public_contact_profile(db, response=profile_response)
        assert profile_response.headers["cache-control"] == "no-store, max-age=0"
        assert profile_response.headers["pragma"] == "no-cache"

        appearance_response = Response()
        cms.public_site_appearance(db, response=appearance_response)
        assert appearance_response.headers["cache-control"] == "no-store, max-age=0"

        content_response = Response()
        cms.public_content("homepage", db, response=content_response)
        assert content_response.headers["cache-control"] == "no-store, max-age=0"
        assert content_response.headers["pragma"] == "no-cache"
    engine.dispose()


def test_public_navigation_is_versioned_ordered_visible_and_blocks_private_paths():
    engine = _db()
    with Session(engine) as db:
        root = User(
            email="navigation-root@example.test", full_name="Navigation Root",
            password_hash="unused", platform_role="root_superadmin",
        )
        db.add(root)
        db.commit()
        app = FastAPI()
        app.include_router(cms.router)
        app.dependency_overrides[cms.get_db] = lambda: db
        app.dependency_overrides[current_user] = lambda: root
        client = TestClient(app)
        try:
            initial = client.get("/api/v1/public-site/navigation")
            assert initial.status_code == 200
            assert [item["path"] for item in initial.json()["items"]] == [
                "/", "/solutions", "/services", "/products", "/about", "/trust",
            ]
            saved = client.put("/api/v1/admin/public-site/navigation", json={
                "items": [
                    {"label": "Products", "path": "/products", "sort_order": 20, "is_visible": True},
                    {"label": "Hidden news", "path": "/news", "sort_order": 10, "is_visible": False},
                    {"label": "Home", "path": "/", "sort_order": 5, "is_visible": True},
                ],
                "reason": "Configure public navigation",
            })
            assert saved.status_code == 200
            assert saved.json()["version"] == 1
            assert [item["path"] for item in saved.json()["items"]] == ["/", "/news", "/products"]
            public = client.get("/api/v1/public-site/navigation")
            assert [item["path"] for item in public.json()["items"]] == ["/", "/products"]
            forbidden = client.put("/api/v1/admin/public-site/navigation", json={
                "items": [{"label": "Admin", "path": "/admin", "sort_order": 1, "is_visible": True}],
                "reason": "Attempt private navigation",
            })
            assert forbidden.status_code == 422
        finally:
            app.dependency_overrides.clear()
            client.close()
    engine.dispose()


def test_published_homepage_hero_slide_exposes_managed_ctas_and_revision_fields():
    engine = _db()
    with Session(engine) as db:
        author, reviewer = _users(db)
        publisher = User(email="hero-publisher@example.test", full_name="Publisher", password_hash="unused")
        db.add(publisher)
        db.commit()
        item = create_content(ContentIn(
            section="homepage", title="A managed homepage headline", slug="managed-homepage-slide",
            summary="A short managed summary", body="A complete managed hero description",
            content_type="hero_slide", eyebrow="Managed eyebrow", accent_text="headline",
            primary_cta_label="Explore products", primary_cta_url="/products",
            secondary_cta_label="Contact OneCore", secondary_cta_url="/support",
            sort_order=15,
        ), author, db)
        submit_content(item["id"], author, db)
        review_content(item["id"], "approve", "Reviewed hero copy", reviewer, db)
        publish_content(item["id"], "Published by a separate publisher", publisher, db)
        public = public_content("homepage", db)
        assert len(public) == 1
        assert public[0]["content_type"] == "hero_slide"
        assert public[0]["primary_cta_label"] == "Explore products"
        assert public[0]["primary_cta_url"] == "/products"
        assert public[0]["secondary_cta_url"] == "/support"
        updated = update_content(item["id"], ContentPatch(body="Revised hero description"), author, db)
        assert updated["status"] == "draft"
        revisions = list_content_revisions(item["id"], author, db)
        assert revisions[-1]["snapshot"]["primary_cta_url"] == "/products"
    engine.dispose()
