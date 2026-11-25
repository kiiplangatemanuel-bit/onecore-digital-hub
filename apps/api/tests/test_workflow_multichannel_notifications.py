import hashlib
import json
from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.models import Membership, User, WorkflowNotificationDelivery
from app.services.identity_email import (
    decrypt_workflow_channel_payload,
    encrypt_workflow_channel_payload,
)


def test_workflow_channel_payload_is_encrypted_and_round_trips(monkeypatch):
    key = Fernet.generate_key().decode("ascii")
    monkeypatch.setattr(settings, "identity_email_encryption_key", key)
    payload = {
        "to": "+254712345678",
        "body": "A purchase approval is waiting.",
        "callback_token": "random-provider-token",
        "callback_url": "https://api.onecore.co.ke/api/v1/provider-callbacks/workflow-notifications/token",
    }
    encrypted = encrypt_workflow_channel_payload(payload)
    assert "purchase approval" not in encrypted
    assert decrypt_workflow_channel_payload(encrypted) == payload


def test_workflow_sms_adapter_uses_authenticated_contract(monkeypatch):
    from app.workers.workflow_notification_delivery import _send_sms

    monkeypatch.setattr(settings, "integration_sms_enabled", True)
    monkeypatch.setattr(settings, "sms_provider", "generic_rest")
    monkeypatch.setattr(settings, "sms_base_url", "https://sms.example.test/v1/messages")
    monkeypatch.setattr(settings, "sms_api_key", "test-api-key")
    monkeypatch.setattr(settings, "sms_sender_id", "ONECORE")
    captured = {}

    class Response:
        status_code = 202
        def json(self):
            return {"message_id": "sms-123", "status": "queued"}

    def fake_post(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return Response()

    import app.workers.workflow_notification_delivery as worker
    monkeypatch.setattr(worker, "_provider_post", fake_post)
    message_id, status = _send_sms({
        "to": "+254712345678",
        "body": "Approval is waiting.",
        "callback_token": "token",
        "callback_url": "https://api.onecore.co.ke/api/v1/provider-callbacks/workflow-notifications/token",
    }, 42)
    assert captured["url"] == "https://sms.example.test/v1/messages"
    assert captured["headers"]["Authorization"] == "Bearer test-api-key"
    assert captured["json"]["to"] == "+254712345678"
    assert captured["json"]["from"] == "ONECORE"
    assert captured["json"]["client_reference"] == "42"
    assert captured["json"]["status_callback_url"].endswith("/token")
    assert (message_id, status) == ("sms-123", "queued")


def test_workflow_whatsapp_adapter_uses_meta_cloud_api_receipt_token(monkeypatch):
    from app.workers.workflow_notification_delivery import _send_whatsapp

    monkeypatch.setattr(settings, "integration_whatsapp_enabled", True)
    monkeypatch.setattr(settings, "whatsapp_base_url", "https://graph.facebook.com/v22.0")
    monkeypatch.setattr(settings, "whatsapp_token", "meta-test-token")
    monkeypatch.setattr(settings, "whatsapp_phone_number_id", "123456789")
    captured = {}

    class Response:
        status_code = 200
        def json(self):
            return {"messages": [{"id": "wamid.test.123"}]}

    def fake_post(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return Response()

    import app.workers.workflow_notification_delivery as worker
    monkeypatch.setattr(worker, "_provider_post", fake_post)
    message_id, status = _send_whatsapp({
        "to": "+254712345678",
        "body": "Approval is waiting.",
        "callback_token": "opaque-receipt-token",
        "callback_url": "https://api.onecore.co.ke/api/v1/provider-callbacks/workflow-notifications/opaque-receipt-token",
    }, 43)
    assert captured["url"] == "https://graph.facebook.com/v22.0/123456789/messages"
    assert captured["headers"]["Authorization"] == "Bearer meta-test-token"
    assert captured["json"]["messaging_product"] == "whatsapp"
    assert captured["json"]["to"] == "254712345678"
    assert captured["json"]["biz_opaque_callback_data"] == "opaque-receipt-token"
    assert (message_id, status) == ("wamid.test.123", "accepted")


def test_workflow_notification_channel_fanout_obeys_opt_in_and_encrypts_rows(monkeypatch):
    from app.services.workflow_notifications import queue_workflow_notifications

    key = Fernet.generate_key().decode("ascii")
    monkeypatch.setattr(settings, "identity_email_encryption_key", key)
    monkeypatch.setattr(settings, "integration_email_enabled", False)
    monkeypatch.setattr(settings, "integration_sms_enabled", True)
    monkeypatch.setattr(settings, "sms_provider", "generic_rest")
    monkeypatch.setattr(settings, "sms_base_url", "https://sms.example.test/send")
    monkeypatch.setattr(settings, "sms_api_key", "sms-key")
    monkeypatch.setattr(settings, "sms_sender_id", "ONECORE")
    monkeypatch.setattr(settings, "integration_whatsapp_enabled", True)
    monkeypatch.setattr(settings, "whatsapp_base_url", "https://graph.facebook.com/v22.0")
    monkeypatch.setattr(settings, "whatsapp_token", "meta-token")
    monkeypatch.setattr(settings, "whatsapp_phone_number_id", "123456")
    monkeypatch.setattr(settings, "whatsapp_webhook_verify_token", "verify-token")
    monkeypatch.setattr(settings, "whatsapp_app_secret", "app-secret")
    monkeypatch.setattr(settings, "workflow_notification_callback_base_url",
                        "https://api.onecore.co.ke/api/v1/provider-callbacks/workflow-notifications")

    membership = SimpleNamespace(
        user_id=7, role="manager", branch_scope="branch-a", is_active=True,
        notification_preferences={"email": False, "sms": True, "whatsapp": True},
    )
    recipient = SimpleNamespace(
        id=7, email="operator@example.test", full_name="Operator",
        phone="+254712345678", is_active=True,
    )

    class Query:
        def __init__(self, rows):
            self.rows = rows
        def filter(self, *_filters):
            return self
        def all(self):
            return self.rows

    class DB:
        info = {}
        bind = None
        def __init__(self):
            self.rows = []
        def query(self, model):
            if model is Membership:
                return Query([membership])
            if model is User:
                return Query([recipient])
            raise AssertionError(model)
        def begin_nested(self):
            return nullcontext()
        def add(self, row):
            self.rows.append(row)
        def flush(self):
            pass

    db = DB()
    workflow = SimpleNamespace(
        id=81, branch_id="branch-a",
        data={
            "title": "Purchase order approval",
            "maker_checker": True,
            "maker_user_id": 1,
            "current_step": 0,
            "due_at": "2026-11-16T10:00:00+00:00",
            "steps": [{"name": "Finance review", "assignee_user_ids": [7], "assignee_role": None}],
        },
    )
    queued = queue_workflow_notifications(
        db, organization_id=5, workflow_row=workflow, kind="workflow_assignment"
    )
    assert queued == 2
    assert {row.channel for row in db.rows} == {"sms", "whatsapp"}
    assert all(row.status == "pending" for row in db.rows)
    assert all(row.branch_id == "branch-a" for row in db.rows)
    payloads = [decrypt_workflow_channel_payload(row.payload_ciphertext) for row in db.rows]
    assert all(payload["to"] == "+254712345678" for payload in payloads)
    assert all(payload["callback_url"].endswith(payload["callback_token"]) for payload in payloads)
    assert all(row.callback_token_hash == hashlib.sha256(payload["callback_token"].encode()).hexdigest()
               for row, payload in zip(db.rows, payloads))
    assert "onecore_user_id" not in db.info


def test_provider_receipt_parser_supports_sms_and_meta_whatsapp():
    from app.api.workflow_notification_receipts import _extract_provider_receipt

    sms = _extract_provider_receipt({"status": "delivered", "message_id": "sms-1"}, "callback-token")
    assert sms[:3] == ("callback-token", "delivered", "sms-1")

    meta = _extract_provider_receipt({
        "entry": [{
            "changes": [{
                "value": {
                    "statuses": [{
                        "id": "wamid.123", "status": "read",
                        "timestamp": "1794823200",
                        "biz_opaque_callback_data": "meta-callback-token",
                    }]
                }
            }]
        }]
    })
    assert meta[:3] == ("meta-callback-token", "read", "wamid.123")


def test_provider_receipt_updates_only_token_bound_delivery(tmp_path):
    from app.api.workflow_notification_receipts import _apply_receipt

    engine = create_engine(f"sqlite:///{tmp_path / 'receipts.db'}")
    WorkflowNotificationDelivery.__table__.create(engine)
    token = "provider-callback-token-012345678901234567"
    now = datetime.now(timezone.utc)
    with Session(engine) as db:
        row = WorkflowNotificationDelivery(
            organization_id=9, branch_id="branch-z", recipient_user_id=15,
            channel="sms", event_key="e" * 64,
            callback_token_hash=hashlib.sha256(token.encode()).hexdigest(),
            payload_ciphertext="encrypted", status="accepted", attempts=1,
            next_attempt_at=now, expires_at=now + timedelta(days=2),
            provider_message_id="sms-provider-77",
        )
        db.add(row)
        db.commit()
        result = _apply_receipt(
            {"status": "delivered", "provider_message_id": "sms-provider-77"},
            token, db, "sms",
        )
        assert result["accepted"] is True
        assert result["status"] == "delivered"
        saved = db.query(WorkflowNotificationDelivery).one()
        assert saved.provider_status == "delivered"
        assert saved.delivered_at is not None
        assert saved.branch_id == "branch-z"
    engine.dispose()


def test_provider_receipt_rejects_wrong_provider_message_id(tmp_path):
    from app.api.workflow_notification_receipts import _apply_receipt

    engine = create_engine(f"sqlite:///{tmp_path / 'receipt-mismatch.db'}")
    WorkflowNotificationDelivery.__table__.create(engine)
    token = "provider-callback-token-012345678901234567"
    now = datetime.now(timezone.utc)
    with Session(engine) as db:
        db.add(WorkflowNotificationDelivery(
            organization_id=9, branch_id="branch-z", recipient_user_id=15,
            channel="whatsapp", event_key="f" * 64,
            callback_token_hash=hashlib.sha256(token.encode()).hexdigest(),
            payload_ciphertext="encrypted", status="accepted", attempts=1,
            next_attempt_at=now, expires_at=now + timedelta(days=2),
            provider_message_id="wamid.expected",
        ))
        db.commit()
        with pytest.raises(HTTPException) as error:
            _apply_receipt(
                {"status": "delivered", "provider_message_id": "wamid.other"},
                token, db, "whatsapp",
            )
        assert error.value.status_code == 409
    engine.dispose()


def test_workflow_notification_retry_delay_is_exponential_and_bounded():
    from app.workers.workflow_notification_delivery import _retry_delay

    assert _retry_delay(1) == timedelta(seconds=120)
    assert _retry_delay(3) == timedelta(seconds=480)
    assert _retry_delay(20) == timedelta(seconds=3600)


def test_workflow_notification_worker_retries_transient_provider_failure(tmp_path, monkeypatch):
    import app.workers.workflow_notification_delivery as worker

    engine = create_engine(f"sqlite:///{tmp_path / 'worker-retry.db'}")
    WorkflowNotificationDelivery.__table__.create(engine)
    now = datetime.now(timezone.utc)
    with Session(engine) as db:
        db.add(WorkflowNotificationDelivery(
            organization_id=3, branch_id=None, recipient_user_id=4,
            channel="sms", event_key="a" * 64, callback_token_hash="b" * 64,
            payload_ciphertext="encrypted", status="pending", attempts=0,
            next_attempt_at=now - timedelta(seconds=1), expires_at=now + timedelta(days=1),
        ))
        db.commit()

    monkeypatch.setattr(worker, "_worker_engine", lambda: engine)
    monkeypatch.setattr(worker, "decrypt_workflow_channel_payload", lambda _ciphertext: {
        "to": "+254712345678", "body": "Approval", "callback_token": "token", "callback_url": "https://api.test/token",
    })
    def fail_send(_row, _payload):
        raise worker.ProviderDeliveryError("provider timeout", retryable=True)
    monkeypatch.setattr(worker, "_send", fail_send)

    assert worker.run_workflow_notification_delivery_worker() == 1
    with Session(engine) as db:
        saved = db.query(WorkflowNotificationDelivery).one()
        assert saved.status == "pending"
        assert saved.attempts == 1
        assert saved.last_error == "ProviderDeliveryError"
        assert worker._aware(saved.next_attempt_at) > now
    engine.dispose()


def test_workflow_notification_worker_marks_nonretryable_provider_failure_failed(tmp_path, monkeypatch):
    import app.workers.workflow_notification_delivery as worker

    engine = create_engine(f"sqlite:///{tmp_path / 'worker-failed.db'}")
    WorkflowNotificationDelivery.__table__.create(engine)
    now = datetime.now(timezone.utc)
    with Session(engine) as db:
        db.add(WorkflowNotificationDelivery(
            organization_id=3, branch_id=None, recipient_user_id=4,
            channel="sms", event_key="c" * 64, callback_token_hash="d" * 64,
            payload_ciphertext="encrypted", status="pending", attempts=0,
            next_attempt_at=now - timedelta(seconds=1), expires_at=now + timedelta(days=1),
        ))
        db.commit()

    monkeypatch.setattr(worker, "_worker_engine", lambda: engine)
    monkeypatch.setattr(worker, "decrypt_workflow_channel_payload", lambda _ciphertext: {
        "to": "+254712345678", "body": "Approval", "callback_token": "token", "callback_url": "https://api.test/token",
    })
    monkeypatch.setattr(
        worker, "_send",
        lambda _row, _payload: (_ for _ in ()).throw(
            worker.ProviderDeliveryError("provider rejected request", retryable=False)
        ),
    )
    assert worker.run_workflow_notification_delivery_worker() == 1
    with Session(engine) as db:
        saved = db.query(WorkflowNotificationDelivery).one()
        assert saved.status == "failed"
        assert saved.attempts == 1
    engine.dispose()


def test_provider_callback_routes_are_public_token_bound_and_not_tenant_module_routes():
    from app.main import app
    from app.core.authorization import module_for_request_path

    paths = app.openapi()["paths"]
    assert "/api/v1/provider-callbacks/workflow-notifications" in paths
    assert "/api/v1/provider-callbacks/workflow-notifications/{token}" in paths
    assert module_for_request_path("/api/v1/provider-callbacks/workflow-notifications/{token}") is None


def test_notification_preferences_are_self_service_and_do_not_require_update_role(monkeypatch):
    from app.api.workflow_engine import update_notification_preferences
    from app.core.authorization import request_module_action

    key = Fernet.generate_key().decode("ascii")
    monkeypatch.setattr(settings, "identity_email_encryption_key", key)
    monkeypatch.setattr(settings, "integration_sms_enabled", True)
    monkeypatch.setattr(settings, "sms_provider", "generic_rest")
    monkeypatch.setattr(settings, "sms_base_url", "https://sms.example.test/send")
    monkeypatch.setattr(settings, "sms_api_key", "sms-key")
    monkeypatch.setattr(settings, "sms_sender_id", "ONECORE")
    monkeypatch.setattr(settings, "integration_whatsapp_enabled", True)
    monkeypatch.setattr(settings, "whatsapp_base_url", "https://graph.facebook.com/v22.0")
    monkeypatch.setattr(settings, "whatsapp_token", "meta-token")
    monkeypatch.setattr(settings, "whatsapp_phone_number_id", "123456")
    monkeypatch.setattr(settings, "whatsapp_webhook_verify_token", "verify-token")
    monkeypatch.setattr(settings, "whatsapp_app_secret", "app-secret")
    monkeypatch.setattr(settings, "workflow_notification_callback_base_url",
                        "https://api.onecore.co.ke/api/v1/provider-callbacks/workflow-notifications")

    membership = SimpleNamespace(notification_preferences={"email": True, "sms": False, "whatsapp": False})
    user = SimpleNamespace(phone="+254712345678")
    class DB:
        def add(self, _row):
            pass
        def commit(self):
            pass
        def refresh(self, _row):
            pass

    result = update_notification_preferences({"sms": True, "whatsapp": True}, membership, user, DB())
    assert result == {"email": True, "sms": True, "whatsapp": True}
    assert request_module_action("/api/v1/workflows/notifications/preferences", "PUT") == ("workflows", "read")


def test_multichannel_migration_adds_forced_rls_and_worker_column_grants():
    from pathlib import Path

    path = Path(__file__).parents[1] / "migrations" / "versions" / "0081_workflow_multichannel_delivery.py"
    source = path.read_text(encoding="utf-8")
    assert 'revision = "0081_workflow_multichannel_delivery"' in source
    assert 'down_revision = "0080_sacco_disbursement_general_ledger_link"' in source
    assert "FORCE ROW LEVEL SECURITY" in source
    assert "onecore_identity_email_worker" in source
    assert "onecore_ci_runtime" in source
    assert "workflow_delivery_api_read" in source
    assert "provider_callback_token_hash" in source
    assert "onecore_branch_scope_restrictive" in source


def test_meta_whatsapp_webhook_requires_valid_raw_body_signature(monkeypatch):
    import asyncio
    from starlette.requests import Request
    from app.api.workflow_notification_receipts import _receive_provider_receipt

    monkeypatch.setattr(settings, "whatsapp_app_secret", "expected-app-secret")
    raw = json.dumps({"entry": []}).encode("utf-8")
    scope = {
        "type": "http", "method": "POST", "path": "/api/v1/provider-callbacks/workflow-notifications",
        "headers": [(b"x-hub-signature-256", b"sha256=invalid")],
        "query_string": b"", "scheme": "https", "server": ("api.onecore.co.ke", 443),
        "client": ("127.0.0.1", 12345),
    }
    sent = False
    async def receive():
        nonlocal sent
        if sent:
            return {"type": "http.disconnect"}
        sent = True
        return {"type": "http.request", "body": raw, "more_body": False}

    request = Request(scope, receive=receive)
    with pytest.raises(HTTPException) as error:
        asyncio.run(_receive_provider_receipt(request, None, None, "whatsapp"))
    assert error.value.status_code == 403


def test_whatsapp_webhook_verification_handshake_checks_shared_token(monkeypatch):
    from app.api.workflow_notification_receipts import verify_whatsapp_webhook

    monkeypatch.setattr(settings, "whatsapp_webhook_verify_token", "expected-verify-token")
    response = verify_whatsapp_webhook("subscribe", "expected-verify-token", "challenge-123")
    assert response.body == b"challenge-123"
    with pytest.raises(HTTPException) as error:
        verify_whatsapp_webhook("subscribe", "wrong-token", "challenge-123")
    assert error.value.status_code == 403


def test_twilio_sms_adapter_uses_basic_auth_and_status_callback(monkeypatch):
    from app.workers.workflow_notification_delivery import _send_sms

    monkeypatch.setattr(settings, "integration_sms_enabled", True)
    monkeypatch.setattr(settings, "sms_provider", "twilio")
    monkeypatch.setattr(settings, "sms_base_url", "https://api.twilio.com/2010-04-01/Accounts/AC123/Messages.json")
    monkeypatch.setattr(settings, "sms_api_key", "AC123:twilio-auth-secret")
    monkeypatch.setattr(settings, "sms_sender_id", "+15005550006")
    captured = {}

    class Response:
        status_code = 201
        def json(self):
            return {"sid": "SM123", "status": "queued"}

    def fake_post(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return Response()

    import app.workers.workflow_notification_delivery as worker
    monkeypatch.setattr(worker, "_provider_post", fake_post)
    result = _send_sms({
        "to": "+254712345678", "body": "Approval is waiting.",
        "callback_token": "token",
        "callback_url": "https://api.onecore.co.ke/api/v1/provider-callbacks/workflow-notifications/token",
    }, 99)
    assert captured["auth"] == ("AC123", "twilio-auth-secret")
    assert captured["data"]["StatusCallback"].endswith("/token")
    assert captured["data"]["To"] == "+254712345678"
    assert result == ("SM123", "queued")


def test_twilio_receipt_signature_matches_provider_algorithm():
    from app.api.workflow_notification_receipts import _twilio_signature

    url = "https://api.onecore.co.ke/api/v1/provider-callbacks/workflow-notifications/token"
    body = b"MessageSid=SM123&MessageStatus=delivered&To=%2B254712345678"
    signature = _twilio_signature(url, body, "twilio-auth-secret")
    assert _twilio_signature(url, body, "twilio-auth-secret") == signature
    assert _twilio_signature(url, body, "wrong-secret") != signature


def test_twilio_form_receipt_rejects_invalid_signature_before_database_access(monkeypatch):
    import asyncio
    from starlette.requests import Request
    from app.api.workflow_notification_receipts import _receive_provider_receipt

    monkeypatch.setattr(settings, "sms_provider", "twilio")
    monkeypatch.setattr(settings, "sms_api_key", "AC123:twilio-auth-secret")
    token = "twilio-callback-token-012345678901234567"
    raw = b"MessageSid=SM123&MessageStatus=delivered"
    scope = {
        "type": "http", "method": "POST",
        "path": f"/api/v1/provider-callbacks/workflow-notifications/{token}",
        "headers": [
            (b"content-type", b"application/x-www-form-urlencoded"),
            (b"x-twilio-signature", b"invalid"),
        ],
        "query_string": b"", "scheme": "https",
        "server": ("api.onecore.co.ke", 443), "client": ("127.0.0.1", 12345),
    }
    sent = False
    async def receive():
        nonlocal sent
        if sent:
            return {"type": "http.disconnect"}
        sent = True
        return {"type": "http.request", "body": raw, "more_body": False}

    request = Request(scope, receive=receive)
    with pytest.raises(HTTPException) as error:
        asyncio.run(_receive_provider_receipt(request, token, None, "sms"))
    assert error.value.status_code == 403


def test_production_readiness_gate_requires_workflow_delivery_rls():
    from pathlib import Path

    main_source = (Path(__file__).parents[1] / "app" / "main.py").read_text(encoding="utf-8")
    assert '"workflow_notification_deliveries"' in main_source


def test_delivery_receipt_monitor_is_registered_and_requires_manage_permission():
    from pathlib import Path
    from app.main import app
    from app.core.authorization import request_module_action

    assert "/api/v1/workflows/notifications/deliveries" in app.openapi()["paths"]
    source = (Path(__file__).parents[1] / "app" / "api" / "workflow_engine.py").read_text(encoding="utf-8")
    assert 'require_permission(membership, "manage")' in source
    assert request_module_action("/api/v1/workflows/notifications/deliveries", "GET") == ("workflows", "read")



def test_provider_receipt_rejects_expired_token_even_with_old_provider_timestamp(tmp_path):
    from app.api.workflow_notification_receipts import _apply_receipt

    engine = create_engine(f"sqlite:///{tmp_path / 'expired-receipt.db'}")
    WorkflowNotificationDelivery.__table__.create(engine)
    token = "expired-provider-callback-token-0123456789"
    now = datetime.now(timezone.utc)
    with Session(engine) as db:
        db.add(WorkflowNotificationDelivery(
            organization_id=9, branch_id="branch-z", recipient_user_id=15,
            channel="sms", event_key="g" * 64,
            callback_token_hash=hashlib.sha256(token.encode()).hexdigest(),
            payload_ciphertext="encrypted", status="accepted", attempts=1,
            next_attempt_at=now - timedelta(days=10),
            expires_at=now - timedelta(days=1),
        ))
        db.commit()
        with pytest.raises(HTTPException) as error:
            _apply_receipt(
                {"status": "delivered", "provider_message_id": "sms-expired",
                 "timestamp": (now - timedelta(days=5)).isoformat()},
                token, db, "sms",
            )
        assert error.value.status_code == 410
    engine.dispose()


def test_workflow_notification_worker_moves_exhausted_transient_failures_to_dead_letter(tmp_path, monkeypatch):
    import app.workers.workflow_notification_delivery as worker

    engine = create_engine(f"sqlite:///{tmp_path / 'worker-dead-letter.db'}")
    WorkflowNotificationDelivery.__table__.create(engine)
    now = datetime.now(timezone.utc)
    with Session(engine) as db:
        db.add(WorkflowNotificationDelivery(
            organization_id=3, branch_id="branch-a", recipient_user_id=4,
            channel="sms", event_key="e" * 64, callback_token_hash="f" * 64,
            payload_ciphertext="encrypted", status="pending", attempts=worker.MAX_ATTEMPTS - 1,
            next_attempt_at=now - timedelta(seconds=1), expires_at=now + timedelta(days=1),
        ))
        db.commit()

    monkeypatch.setattr(worker, "_worker_engine", lambda: engine)
    monkeypatch.setattr(worker, "decrypt_workflow_channel_payload", lambda _ciphertext: {
        "to": "+254712345678", "body": "Approval", "callback_token": "token",
        "callback_url": "https://api.test/token",
    })
    monkeypatch.setattr(
        worker, "_send",
        lambda _row, _payload: (_ for _ in ()).throw(
            worker.ProviderDeliveryError("temporary provider outage", retryable=True)
        ),
    )

    assert worker.run_workflow_notification_delivery_worker() == 1
    with Session(engine) as db:
        saved = db.query(WorkflowNotificationDelivery).one()
        assert saved.status == "dead_letter"
        assert saved.attempts == worker.MAX_ATTEMPTS
        assert saved.dead_letter_at is not None
        assert saved.branch_id == "branch-a"
    engine.dispose()


def test_workflow_notification_dead_letter_routes_are_registered():
    from app.main import app

    paths = app.openapi()["paths"]
    assert "/api/v1/workflows/notifications/dead-letter" in paths
    assert "/api/v1/workflows/notifications/dead-letter/{delivery_id}/retry" in paths


def test_workflow_notification_dead_letter_migration_is_additive_and_chained():
    from pathlib import Path

    path = Path(__file__).parents[1] / "migrations" / "versions" / "0147_workflow_notification_dead_letter.py"
    source = path.read_text(encoding="utf-8")
    assert 'revision = "0147_workflow_notification_dead_letter"' in source
    assert 'down_revision = "0146_restrict_developer_api_admin_execute"' in source
    assert 'sa.Column("dead_letter_at"' in source
    assert "'dead_letter'" in source
    assert "ix_workflow_delivery_dead_letter" in source


def test_dead_letter_operations_are_management_actions_and_tenant_scoped():
    from app.core.authorization import request_module_action

    assert request_module_action("/api/v1/workflows/notifications/dead-letter", "GET") == ("workflows", "read")
    assert request_module_action("/api/v1/workflows/notifications/dead-letter/12/retry", "POST") == ("workflows", "update")


def test_provider_receipt_token_expiry_is_enforced_server_side(tmp_path):
    from app.api.workflow_notification_receipts import _apply_receipt

    engine = create_engine(f"sqlite:///{tmp_path / 'expired-receipt.db'}")
    WorkflowNotificationDelivery.__table__.create(engine)
    token = "expired-provider-callback-token-0123456789"
    with Session(engine) as db:
        db.add(WorkflowNotificationDelivery(
            organization_id=9, branch_id="branch-z", recipient_user_id=15,
            channel="sms", event_key="x" * 64,
            callback_token_hash=hashlib.sha256(token.encode()).hexdigest(),
            payload_ciphertext="encrypted", status="accepted", attempts=1,
            next_attempt_at=datetime.now(timezone.utc),
            expires_at=datetime.now(timezone.utc) - timedelta(minutes=1),
            provider_message_id="sms-expired",
        ))
        db.commit()
        with pytest.raises(HTTPException) as error:
            _apply_receipt(
                {"status": "delivered", "provider_message_id": "sms-expired"},
                token, db, "sms",
            )
        assert error.value.status_code == 410
    engine.dispose()


def test_workflow_notification_worker_recovers_stale_sending_delivery_after_restart(tmp_path, monkeypatch):
    import app.workers.workflow_notification_delivery as worker

    engine = create_engine(f"sqlite:///{tmp_path / 'worker-stale-recovery.db'}")
    WorkflowNotificationDelivery.__table__.create(engine)
    now = datetime.now(timezone.utc)
    with Session(engine) as db:
        db.add(WorkflowNotificationDelivery(
            organization_id=3, branch_id="branch-a", recipient_user_id=4,
            channel="whatsapp", event_key="g" * 64, callback_token_hash="h" * 64,
            payload_ciphertext="encrypted", status="sending", attempts=2,
            next_attempt_at=now - timedelta(minutes=20),
            expires_at=now + timedelta(days=1),
            updated_at=now - timedelta(minutes=11),
        ))
        db.commit()

    monkeypatch.setattr(worker, "_worker_engine", lambda: engine)
    monkeypatch.setattr(worker, "decrypt_workflow_channel_payload", lambda _ciphertext: {
        "to": "+254712345678", "body": "Approval", "callback_token": "opaque",
        "callback_url": "https://api.test/opaque",
    })
    monkeypatch.setattr(worker, "_send", lambda _row, _payload: ("wamid.recovered", "accepted"))

    assert worker.run_workflow_notification_delivery_worker() == 1
    with Session(engine) as db:
        saved = db.query(WorkflowNotificationDelivery).one()
        assert saved.status == "accepted"
        assert saved.attempts == 3
        assert saved.provider_message_id == "wamid.recovered"
        assert saved.provider_status == "accepted"
        assert saved.branch_id == "branch-a"
    engine.dispose()

def test_shared_sms_credentials_override_legacy_environment(monkeypatch):
    from app.workers import workflow_notification_delivery as worker
    monkeypatch.setattr(worker, "get_shared_provider_credentials", lambda key: {
        "provider": "generic_rest", "base_url": "https://sms.example.test/v1/messages",
        "api_key": "database-managed-token", "sender_id": "ACME",
    })
    monkeypatch.setattr(settings, "integration_sms_enabled", False)
    captured = {}
    class Response:
        status_code = 202
        def json(self): return {"message_id": "msg-123", "status": "accepted"}
    def post(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return Response()
    monkeypatch.setattr(worker, "_provider_post", post)
    monkeypatch.setattr(worker, "_check_provider_response", lambda response: response.json())
    result = worker._send_sms({"to": "+254712345678", "body": "Company reminder",
        "callback_url": "https://api.onecore.co.ke/callback", "callback_token": "opaque"}, 42)
    assert result == ("msg-123", "accepted")
    assert captured["url"] == "https://sms.example.test/v1/messages"
    assert captured["headers"]["Authorization"] == "Bearer database-managed-token"
    assert captured["json"]["from"] == "ACME"


def test_shared_whatsapp_credentials_override_legacy_environment(monkeypatch):
    from app.workers import workflow_notification_delivery as worker
    monkeypatch.setattr(worker, "get_shared_provider_credentials", lambda key: {
        "base_url": "https://graph.facebook.com/v22.0",
        "access_token": "database-managed-token", "phone_number_id": "123456789",
    })
    monkeypatch.setattr(settings, "integration_whatsapp_enabled", False)
    captured = {}
    class Response:
        status_code = 200
        def json(self): return {"messages": [{"id": "wamid.123"}]}
    def post(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return Response()
    monkeypatch.setattr(worker, "_provider_post", post)
    monkeypatch.setattr(worker, "_check_provider_response", lambda response: response.json())
    result = worker._send_whatsapp({"to": "+254712345678", "body": "Company reminder",
        "callback_token": "opaque"}, 43)
    assert result == ("wamid.123", "accepted")
    assert captured["url"] == "https://graph.facebook.com/v22.0/123456789/messages"
    assert captured["headers"]["Authorization"] == "Bearer database-managed-token"


def test_worker_shared_credential_resolver_uses_authenticated_https_api(monkeypatch):
    from app.services import platform_provider_runtime as runtime
    monkeypatch.setattr(settings, "integration_worker_api_base_url", "https://api.onecore.co.ke")
    monkeypatch.setattr(settings, "integration_worker_token", "worker-token-for-tests")
    captured = {}
    class Response:
        status_code = 200
        def raise_for_status(self): pass
        def json(self): return {"configured": True, "credentials": {"api_key": "hidden"}}
    def get(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return Response()
    monkeypatch.setattr(runtime.httpx, "get", get)
    assert runtime.get_shared_provider_credentials("sms_provider") == {"api_key": "hidden"}
    assert captured["url"] == "https://api.onecore.co.ke/api/v1/internal/integrations/runtime/sms_provider"
    assert captured["headers"]["Authorization"] == "Bearer worker-token-for-tests"
    assert captured["follow_redirects"] is False


def test_published_company_template_renders_tenant_brand_and_variables():
    from types import SimpleNamespace
    from app.core.integration_registry_models import OrganizationBrandProfile, OrganizationMessageTemplate
    from app.services.workflow_notifications import _render_company_message

    brand = SimpleNamespace(display_name="Acme Kenya", support_email="help@acme.test",
                           support_phone="+254700000000", website_url="https://acme.test",
                           sender_name="Acme Support")
    template = SimpleNamespace(subject="Reminder from {{company_name}}",
                               body="Hello {{recipient_name}}, {{workflow_title}} is due {{due_at}}.",
                               version=2)
    class FakeQuery:
        def __init__(self, model): self.model=model
        def filter_by(self, **kwargs): return self
        def order_by(self, *args): return self
        def first(self): return brand if self.model is OrganizationBrandProfile else template
    class FakeDB:
        def query(self, model): return FakeQuery(model)
    subject, body, sender = _render_company_message(
        FakeDB(), 7, "email", "workflow_assignment",
        {"recipient_name":"Amina", "workflow_title":"Budget approval", "due_at":"Friday"},
        "fallback", "fallback subject",
    )
    assert subject == "Reminder from Acme Kenya"
    assert body == "Hello Amina, Budget approval is due Friday."
    assert sender == "Acme Support"


def test_unpublished_company_template_is_never_selected():
    from types import SimpleNamespace
    from app.core.integration_registry_models import OrganizationBrandProfile, OrganizationMessageTemplate
    from app.services.workflow_notifications import _render_company_message

    brand = SimpleNamespace(display_name="Acme", support_email="", support_phone="", website_url="", sender_name="")
    class FakeQuery:
        def __init__(self, model): self.model=model
        def filter_by(self, **kwargs):
            if self.model is OrganizationMessageTemplate:
                assert kwargs["status"] == "published"
            return self
        def order_by(self, *args): return self
        def first(self): return brand if self.model is OrganizationBrandProfile else None
    class FakeDB:
        def query(self, model): return FakeQuery(model)
    _, body, sender = _render_company_message(FakeDB(), 7, "sms", "workflow_assignment",
        {"recipient_name":"Amina"}, "Hello {{recipient_name}}", "")
    assert body == "Hello Amina\n\nAcme"
    assert sender == "Acme"


def test_shared_email_provider_allows_queue_without_legacy_env(monkeypatch):
    import json
    from cryptography.fernet import Fernet
    from types import SimpleNamespace
    from app.services import identity_email
    from app.core.config import settings
    key = Fernet.generate_key().decode("ascii")
    encrypted = Fernet(key.encode()).encrypt(json.dumps({
        "api_key": "shared-key", "from_email": "notifications@example.test"
    }).encode()).decode("ascii")
    class Query:
        def filter_by(self, **kwargs):
            assert kwargs == {"provider_key": "email_provider", "enabled": True}
            return self
        def first(self): return SimpleNamespace(encrypted_payload=encrypted)
    class DB:
        def execute(self, statement): assert "app.integration_worker" in str(statement)
        def query(self, model): return Query()
        bind = None
    monkeypatch.setattr(settings, "integration_credentials_encryption_key", key)
    monkeypatch.setattr(settings, "integration_email_enabled", False)
    monkeypatch.setattr(settings, "resend_api_key", "")
    monkeypatch.setattr(settings, "email_from", "")
    monkeypatch.setattr(settings, "public_site_url", "https://onecore.test")
    identity_email._validate_delivery_configuration(DB())

def test_shared_email_worker_applies_company_sender_name(monkeypatch):
    from app.workers import identity_email_delivery as worker
    from app.core.config import settings
    monkeypatch.setattr(worker, "get_shared_provider_credentials", lambda key: {
        "api_key": "shared-test-key", "from_email": "notices@onecore.test",
    })
    captured = {}
    class Response:
        is_error = False
        def json(self): return {"id": "re_delivery_123"}
    def post(url, **kwargs):
        captured.update(url=url, **kwargs)
        return Response()
    monkeypatch.setattr(worker.httpx, "post", post)
    result = worker._send_email({
        "recipient_email": "user@example.test", "subject": "Hello",
        "body": "Company branded", "sender_name": "Acme Kenya",
    }, 88)
    assert result == "re_delivery_123"
    assert captured["json"]["from"] == "Acme Kenya <notices@onecore.test>"


def test_workflow_email_failure_monitoring_and_retry_routes_are_registered():
    from app.main import app
    paths = app.openapi()["paths"]
    assert "/api/v1/workflows/notifications/email-failures" in paths
    assert "/api/v1/workflows/notifications/email-failures/{delivery_id}/retry" in paths
