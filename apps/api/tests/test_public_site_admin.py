from datetime import datetime, timezone, timedelta

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.database import Base
from app.core.models import AuditEvent, Organization, PortalWorkflowRecord, User
from app.api.public_site_admin import (
    ContentIn, create_content, submit_content, review_content,
    publish_content, withdraw_content, public_content, publish_due_scheduled_content,
)


def _db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[User.__table__, Organization.__table__, AuditEvent.__table__, PortalWorkflowRecord.__table__])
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
