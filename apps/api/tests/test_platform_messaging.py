from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api import platform_messaging
from app.core.database import Base, get_db
from app.core.identity_models import PlatformPermissionOverride
from app.core.models import AuditEvent, User
from app.core.platform_messaging_models import (
    PlatformConversation, PlatformConversationMember, PlatformMessage,
    PlatformMessageMention,
)
from app.core.security import current_user


def _client():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, AuditEvent.__table__, PlatformPermissionOverride.__table__,
        PlatformConversation.__table__, PlatformConversationMember.__table__,
        PlatformMessage.__table__, PlatformMessageMention.__table__,
    ])
    db = Session(engine)
    users = {
        "alice": User(email="alice@example.test", full_name="Alice One", password_hash="x", platform_role="client_delivery_manager"),
        "bob": User(email="bob@example.test", full_name="Bob Two", password_hash="x", platform_role="product_developer"),
        "carol": User(email="carol@example.test", full_name="Carol Three", password_hash="x", platform_role="client_delivery_manager"),
        "customer": User(email="customer@example.test", full_name="Customer", password_hash="x", platform_role="customer"),
        "unprivileged": User(email="outside@example.test", full_name="Outside", password_hash="x", platform_role=""),
    }
    db.add_all(users.values())
    db.commit()
    for value in users.values():
        db.refresh(value)
    actor = {"user": users["alice"]}
    app = FastAPI()
    app.include_router(platform_messaging.router)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[current_user] = lambda: actor["user"]
    return engine, db, TestClient(app), users, actor


def test_direct_and_group_recipient_selection_and_forged_recipient_ids():
    engine, db, client, users, actor = _client()
    try:
        response = client.post("/api/v1/platform/messages/conversations", json={"recipient_user_ids": [users["bob"].id]})
        assert response.status_code == 201
        assert response.json()["is_group"] is False
        group = client.post("/api/v1/platform/messages/conversations", json={
            "recipient_user_ids": [users["bob"].id, users["carol"].id], "title": "Delivery team",
        })
        assert group.status_code == 201
        assert group.json()["is_group"] is True
        assert {member["id"] for member in group.json()["members"]} == {users["alice"].id, users["bob"].id, users["carol"].id}
        forged = client.post("/api/v1/platform/messages/conversations", json={"recipient_user_ids": [999999]})
        assert forged.status_code == 404
        customer = client.post("/api/v1/platform/messages/conversations", json={"recipient_user_ids": [users["customer"].id]})
        assert customer.status_code == 404
        self_add = client.post("/api/v1/platform/messages/conversations", json={"recipient_user_ids": [users["alice"].id]})
        assert self_add.status_code == 422
    finally:
        client.close(); db.close(); engine.dispose()


def test_non_members_cannot_read_or_send_messages_and_members_can_mention_members():
    engine, db, client, users, actor = _client()
    try:
        created = client.post("/api/v1/platform/messages/conversations", json={"recipient_user_ids": [users["bob"].id]})
        conversation_id = created.json()["id"]
        sent = client.post(f"/api/v1/platform/messages/conversations/{conversation_id}/messages", json={
            "body": "Hello @Bob", "mention_user_ids": [users["bob"].id],
        })
        assert sent.status_code == 201
        assert sent.json()["mention_user_ids"] == [users["bob"].id]
        actor["user"] = users["carol"]
        assert client.get(f"/api/v1/platform/messages/conversations/{conversation_id}/messages").status_code == 404
        assert client.post(f"/api/v1/platform/messages/conversations/{conversation_id}/messages", json={"body": "Intrusion"}).status_code == 404
        actor["user"] = users["bob"]
        history = client.get(f"/api/v1/platform/messages/conversations/{conversation_id}/messages")
        assert history.status_code == 200
        assert len(history.json()) == 1
    finally:
        client.close(); db.close(); engine.dispose()


def test_staff_without_message_permissions_cannot_read_or_send():
    engine, db, client, users, actor = _client()
    try:
        actor["user"] = users["alice"]
        created = client.post("/api/v1/platform/messages/conversations", json={"recipient_user_ids": [users["bob"].id]})
        conversation_id = created.json()["id"]
        actor["user"] = users["unprivileged"]
        assert client.get("/api/v1/platform/messages/staff").status_code == 403
        assert client.get(f"/api/v1/platform/messages/conversations/{conversation_id}/messages").status_code == 403
        assert client.post(f"/api/v1/platform/messages/conversations/{conversation_id}/messages", json={"body": "Denied"}).status_code == 403
        assert client.post("/api/v1/platform/messages/conversations", json={"recipient_user_ids": [users["alice"].id]}).status_code == 403
    finally:
        client.close(); db.close(); engine.dispose()


def test_mention_targets_must_be_conversation_members():
    engine, db, client, users, actor = _client()
    try:
        created = client.post("/api/v1/platform/messages/conversations", json={"recipient_user_ids": [users["bob"].id]})
        conversation_id = created.json()["id"]
        response = client.post(f"/api/v1/platform/messages/conversations/{conversation_id}/messages", json={
            "body": "Forged tag", "mention_user_ids": [users["carol"].id],
        })
        assert response.status_code == 422
    finally:
        client.close(); db.close(); engine.dispose()


def test_unread_mentions_and_read_receipts_update_notification_state():
    engine, db, client, users, actor = _client()
    try:
        created = client.post("/api/v1/platform/messages/conversations", json={"recipient_user_ids": [users["bob"].id]})
        conversation_id = created.json()["id"]
        sent = client.post(f"/api/v1/platform/messages/conversations/{conversation_id}/messages", json={
            "body": "Please review this", "mention_user_ids": [users["bob"].id],
        })
        assert sent.status_code == 201
        actor["user"] = users["bob"]
        before = client.get("/api/v1/platform/messages/notifications")
        assert before.status_code == 200
        assert before.json()["unread_count"] == 1
        assert before.json()["mentions"][0]["message_id"] == sent.json()["id"]
        read = client.post(f"/api/v1/platform/messages/conversations/{conversation_id}/read")
        assert read.status_code == 200
        after = client.get("/api/v1/platform/messages/notifications")
        assert after.json()["unread_count"] == 0
        assert after.json()["mentions"] == []
    finally:
        client.close(); db.close(); engine.dispose()
