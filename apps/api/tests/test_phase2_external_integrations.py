"""Task 5 verification suite: isolated mocks & sandbox checks for external integrations."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import io
import json
import os
import socket
import struct
from types import SimpleNamespace
import uuid

from cryptography.fernet import Fernet
from fastapi import HTTPException
from fastapi.testclient import TestClient
import httpx
from pydantic import ValidationError
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session, sessionmaker

from app.api import mpesa, platform_commerce
from app.core.config import Settings, settings
from app.core.database import Base, get_db
from app.core.identity_models import IdentityEmailDelivery
from app.core.models import (
    Branch,
    Membership,
    MpesaPaymentIntent,
    Organization,
    POSPayment,
    POSSale,
    POSShift,
    User,
)
from app.core.platform_commerce_models import OrganizationSubscription, SubscriptionPlan
from app.core.platform_security import RedisLoginRateLimiter
from app.core.security import create_access_token, hash_password
from app.main import app
from app.services import support_scanner
from app.services.identity_email import decrypt_identity_email_payload
from app.workers import identity_email_delivery as email_worker


def _pg_url() -> str:
    return (
        os.getenv("ONECORE_POSTGRES_ACCEPTANCE_URL")
        or os.getenv("SUPABASE_DB_URL")
        or ""
    ).strip()


def _sqlite_session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    conn = engine.connect()
    Base.metadata.create_all(conn)
    SessionLocal = sessionmaker(bind=conn, autoflush=False, autocommit=False)

    def _override_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    return engine, conn, SessionLocal


# ---------------------------------------------------------------------------
# 1. M-Pesa Daraja OAuth & Callback Security
# ---------------------------------------------------------------------------


def test_mpesa_daraja_oauth_and_callback_security(monkeypatch):
    engine, conn, SessionLocal = _sqlite_session()
    try:
        with SessionLocal() as db:
            admin = User(
                email="mpesa-admin@example.com",
                full_name="Mpesa Admin",
                password_hash=hash_password("MpesaAdmin!2026#Sec"),
                is_active=True,
            )
            db.add(admin)
            db.flush()
            org = Organization(
                name="Safari Shop",
                slug="safari-shop",
                owner_user_id=admin.id,
                currency="KES",
                is_active=True,
            )
            db.add(org)
            db.flush()
            branch = Branch(
                id="main",
                organization_id=org.id,
                name="Main Branch",
                code="MAIN",
                is_active=True,
            )
            db.add(branch)
            db.add(
                Membership(
                    user_id=admin.id,
                    organization_id=org.id,
                    role="org_admin",
                    branch_scope="*",
                    is_active=True,
                )
            )
            plan = SubscriptionPlan(
                code="mpesa-plan",
                name="Mpesa Plan",
                amount=Decimal("100.00"),
                currency="KES",
                interval="monthly",
                entitlements={"modules": "*"},
                is_active=True,
            )
            db.add(plan)
            db.flush()
            now = datetime.now(timezone.utc)
            db.add(
                OrganizationSubscription(
                    organization_id=org.id,
                    plan_id=plan.id,
                    status="active",
                    amount=Decimal("100.00"),
                    billing_interval="monthly",
                    created_by=admin.id,
                    starts_at=now - timedelta(days=1),
                    ends_at=now + timedelta(days=30),
                )
            )
            shift = POSShift(
                organization_id=org.id,
                branch_id="main",
                cashier_user_id=admin.id,
                status="open",
            )
            db.add(shift)
            db.flush()
            sale = POSSale(
                organization_id=org.id,
                branch_id="main",
                shift_id=shift.id,
                cashier_user_id=admin.id,
                client_transaction_id="mpesa-ext-sale-1",
                request_hash="a" * 64,
                status="posted",
                total_amount=Decimal("500.00"),
                currency="KES",
            )
            db.add(sale)
            db.flush()
            pay1 = POSPayment(
                organization_id=org.id,
                sale_id=sale.id,
                method="mpesa",
                amount=Decimal("500.00"),
                status="unsettled",
            )
            pay2 = POSPayment(
                organization_id=org.id,
                sale_id=sale.id,
                method="mpesa",
                amount=Decimal("500.00"),
                status="unsettled",
            )
            pay3 = POSPayment(
                organization_id=org.id,
                sale_id=sale.id,
                method="mpesa",
                amount=Decimal("500.00"),
                status="unsettled",
            )
            db.add_all([pay1, pay2, pay3])
            db.flush()

            tok1 = "valid-callback-token-" + "1" * 20
            tok2 = "valid-callback-token-" + "2" * 20
            tok3 = "valid-callback-token-" + "3" * 20
            intent1 = MpesaPaymentIntent(
                organization_id=org.id,
                branch_id="main",
                payment_id=pay1.id,
                requested_by=admin.id,
                phone_number="254712345678",
                amount=Decimal("500.00"),
                callback_token_hash=hashlib.sha256(tok1.encode()).hexdigest(),
                checkout_request_id="ws_CO_1001",
                status="pending",
            )
            intent2 = MpesaPaymentIntent(
                organization_id=org.id,
                branch_id="main",
                payment_id=pay2.id,
                requested_by=admin.id,
                phone_number="254712345678",
                amount=Decimal("500.00"),
                callback_token_hash=hashlib.sha256(tok2.encode()).hexdigest(),
                checkout_request_id="ws_CO_1002",
                status="pending",
            )
            intent3 = MpesaPaymentIntent(
                organization_id=org.id,
                branch_id="main",
                payment_id=pay3.id,
                requested_by=admin.id,
                phone_number="254712345678",
                amount=Decimal("500.00"),
                callback_token_hash=hashlib.sha256(tok3.encode()).hexdigest(),
                checkout_request_id="ws_CO_1003",
                status="pending",
            )
            db.add_all([intent1, intent2, intent3])
            db.commit()

            admin_id, org_id = admin.id, org.id
            intent1_id, intent2_id, intent3_id = intent1.id, intent2.id, intent3.id
            pay1_id = pay1.id

        # 1a. Verify Daraja OAuth sandbox call succeeds via mocked httpx.Client, while prod host is blocked.
        monkeypatch.setattr(settings, "integration_mpesa_enabled", True)
        sandbox_runtime = SimpleNamespace(
            config={
                "base_url": "https://sandbox.safaricom.co.ke",
                "callback_url": "https://api.onecore.co.ke/api/v1/integrations/mpesa/callbacks",
                "transaction_type": "CustomerPayBillOnline",
            },
            credentials={"consumer_key": "sandbox-key", "consumer_secret": "sandbox-secret"},
        )
        prod_runtime = SimpleNamespace(
            config={
                "base_url": "https://api.safaricom.co.ke",
                "callback_url": "https://api.onecore.co.ke/api/v1/integrations/mpesa/callbacks",
                "transaction_type": "CustomerPayBillOnline",
            },
            credentials={"consumer_key": "live-key", "consumer_secret": "live-secret"},
        )

        class _FakeDarajaResponse:
            def __init__(self, status_code: int, payload: dict):
                self.status_code = status_code
                self._payload = payload

            def raise_for_status(self):
                if self.status_code >= 400:
                    request = httpx.Request("GET", "https://sandbox.safaricom.co.ke/oauth/v1/generate")
                    raise httpx.HTTPStatusError("err", request=request, response=httpx.Response(self.status_code, request=request, json=self._payload))

            def json(self):
                return self._payload

        oauth_calls = []

        class _FakeHttpxClient:
            def __init__(self, *args, **kwargs):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def get(self, url, auth=None, timeout=None):
                oauth_calls.append((url, auth))
                return _FakeDarajaResponse(200, {"access_token": "sandbox-oauth-token"})

            def post(self, url, json=None, headers=None, timeout=None):
                return _FakeDarajaResponse(503, {"errorMessage": "Upstream gateway timeout"})

        monkeypatch.setattr(mpesa.httpx, "Client", _FakeHttpxClient)
        monkeypatch.setattr(mpesa, "require_organization_provider", lambda _db, _org, _prov: prod_runtime)
        admin_token = create_access_token(admin_id, 0)
        client = TestClient(app, base_url="http://localhost:8000")
        blocked_live = client.post(
            "/api/v1/integrations/mpesa/verify-connection",
            headers={"Authorization": f"Bearer {admin_token}", "X-Organization-Id": str(org_id)},
        )
        assert blocked_live.status_code == 503

        monkeypatch.setattr(mpesa, "require_organization_provider", lambda _db, _org, _prov: sandbox_runtime)
        verified = client.post(
            "/api/v1/integrations/mpesa/verify-connection",
            headers={"Authorization": f"Bearer {admin_token}", "X-Organization-Id": str(org_id)},
        )
        assert verified.status_code == 200
        assert verified.json()["environment"] == "sandbox"
        assert verified.json()["payment_initiated"] is False
        assert len(oauth_calls) == 1

        # 5xx from Daraja _post raises 503 so STK initiation transitions to uncertain "unknown"
        with pytest.raises(HTTPException) as post_exc:
            mpesa._post("mpesa/stkpush/v1/processrequest", {"Amount": 500}, sandbox_runtime)
        assert post_exc.value.status_code == 503

        # 1b. Test _stk_callback validation, ledger settlement, replay protection, and duplicate receipt blocking.
        monkeypatch.setattr(mpesa, "SessionLocal", SessionLocal)
        monkeypatch.setattr(
            "app.api.accounting_pos.post_pos_source",
            lambda *_args, **_kwargs: SimpleNamespace(status="posted"),
        )

        # Wrong token returns 404 without mutating intent
        bad_cb = client.post(
            "/api/v1/integrations/mpesa/callbacks/stk/wrong-token",
            json={"Body": {"stkCallback": {"CheckoutRequestID": "ws_CO_1001", "ResultCode": 0}}},
        )
        assert bad_cb.status_code == 404

        # Mismatched phone number -> intent quarantined to "exception"
        mismatch_phone_cb = client.post(
            f"/api/v1/integrations/mpesa/callbacks/stk/{tok1}",
            json={
                "Body": {
                    "stkCallback": {
                        "CheckoutRequestID": "ws_CO_1001",
                        "ResultCode": 0,
                        "ResultDesc": "Success",
                        "CallbackMetadata": {
                            "Item": [
                                {"Name": "Amount", "Value": 500},
                                {"Name": "MpesaReceiptNumber", "Value": "RCPT_MISMATCH_1"},
                                {"Name": "PhoneNumber", "Value": 254799999999},
                            ]
                        },
                    }
                }
            },
        )
        assert mismatch_phone_cb.status_code == 200
        with SessionLocal() as db:
            i1 = db.get(MpesaPaymentIntent, intent1_id)
            p1 = db.get(POSPayment, pay1_id)
            assert i1.status == "exception"
            assert p1.status == "unsettled"

        # Replay of quarantined intent must remain "exception", never flip to "success"
        replay_after_exception = client.post(
            f"/api/v1/integrations/mpesa/callbacks/stk/{tok1}",
            json={
                "Body": {
                    "stkCallback": {
                        "CheckoutRequestID": "ws_CO_1001",
                        "ResultCode": 0,
                        "ResultDesc": "Success",
                        "CallbackMetadata": {
                            "Item": [
                                {"Name": "Amount", "Value": 500},
                                {"Name": "MpesaReceiptNumber", "Value": "RCPT_LEGIT_1"},
                                {"Name": "PhoneNumber", "Value": 254712345678},
                            ]
                        },
                    }
                }
            },
        )
        assert replay_after_exception.status_code == 200
        with SessionLocal() as db:
            assert db.get(MpesaPaymentIntent, intent1_id).status == "exception"

        # Legitimate settlement on intent2
        good_cb = client.post(
            f"/api/v1/integrations/mpesa/callbacks/stk/{tok2}",
            json={
                "Body": {
                    "stkCallback": {
                        "CheckoutRequestID": "ws_CO_1002",
                        "ResultCode": 0,
                        "ResultDesc": "The service request is processed successfully.",
                        "CallbackMetadata": {
                            "Item": [
                                {"Name": "Amount", "Value": 500},
                                {"Name": "MpesaReceiptNumber", "Value": "QWE1234567"},
                                {"Name": "PhoneNumber", "Value": 254712345678},
                            ]
                        },
                    }
                }
            },
        )
        assert good_cb.status_code == 200
        with SessionLocal() as db:
            i2 = db.get(MpesaPaymentIntent, intent2_id)
            assert i2.status == "success"
            assert i2.mpesa_receipt_number == "QWE1234567"

        # Duplicate M-Pesa receipt on intent3 must be blocked and quarantined
        dup_receipt_cb = client.post(
            f"/api/v1/integrations/mpesa/callbacks/stk/{tok3}",
            json={
                "Body": {
                    "stkCallback": {
                        "CheckoutRequestID": "ws_CO_1003",
                        "ResultCode": 0,
                        "ResultDesc": "Success",
                        "CallbackMetadata": {
                            "Item": [
                                {"Name": "Amount", "Value": 500},
                                {"Name": "MpesaReceiptNumber", "Value": "QWE1234567"},
                                {"Name": "PhoneNumber", "Value": 254712345678},
                            ]
                        },
                    }
                }
            },
        )
        assert dup_receipt_cb.status_code == 200
        with SessionLocal() as db:
            i3 = db.get(MpesaPaymentIntent, intent3_id)
            assert i3.status == "exception"
            assert "already" in i3.result_description.lower()
    finally:
        app.dependency_overrides.pop(get_db, None)
        conn.close()
        engine.dispose()


# ---------------------------------------------------------------------------
# 2. S3 Download Security & Upload Rollback
# ---------------------------------------------------------------------------


def test_s3_download_disposition_and_upload_rollback_security(monkeypatch):
    # Disabled object storage must fail closed 503
    monkeypatch.setattr(settings, "integration_object_storage_enabled", False)
    with pytest.raises(HTTPException) as exc503:
        platform_commerce._s3()
    assert exc503.value.status_code == 503

    # Active web/markup/script content types and extensions must be rejected 415
    for fname, ctype in [
        ("payload.svg", "image/svg+xml"),
        ("index.html", "text/plain"),
        ("script.js", "application/javascript"),
        ("doc.pdf", "text/html; charset=utf-8"),
    ]:
        with pytest.raises(HTTPException) as exc415:
            platform_commerce._validated_upload_content_type(fname, ctype)
        assert exc415.value.status_code == 415

    # Filename disposition sanitization neutralizes header injection / traversal
    safe_name = platform_commerce._safe_disposition_name('bad\r\n"../../evil.pdf')
    assert "\r" not in safe_name and "\n" not in safe_name and '"' not in safe_name and "/" not in safe_name

    engine, conn, SessionLocal = _sqlite_session()
    try:
        with SessionLocal() as db:
            admin = User(
                email="s3-admin@example.com",
                full_name="S3 Admin",
                password_hash=hash_password("S3Admin!2026#Secure"),
                is_active=True,
            )
            db.add(admin)
            db.flush()
            org = Organization(name="Storage Org", slug="storage-org", owner_user_id=admin.id, is_active=True)
            db.add(org)
            db.flush()
            db.add(Membership(user_id=admin.id, organization_id=org.id, role="org_admin", branch_scope="*", is_active=True))
            plan = SubscriptionPlan(
                code="storage-plan",
                name="Storage Plan",
                amount=Decimal("100.00"),
                currency="KES",
                interval="monthly",
                entitlements={"modules": "*"},
                is_active=True,
            )
            db.add(plan)
            db.flush()
            now = datetime.now(timezone.utc)
            db.add(
                OrganizationSubscription(
                    organization_id=org.id,
                    plan_id=plan.id,
                    status="active",
                    amount=Decimal("100.00"),
                    billing_interval="monthly",
                    created_by=admin.id,
                    starts_at=now - timedelta(days=1),
                    ends_at=now + timedelta(days=30),
                )
            )
            db.commit()
            admin_id, org_id = admin.id, org.id

        uploaded_objects = {}
        deleted_keys = []
        presign_calls = []

        class _FakeS3:
            def put_object(self, Bucket, Key, Body, ContentType, Metadata=None):
                uploaded_objects[Key] = {"bucket": Bucket, "body": Body, "content_type": ContentType, "meta": Metadata}

            def delete_object(self, Bucket, Key):
                deleted_keys.append((Bucket, Key))
                uploaded_objects.pop(Key, None)

            def generate_presigned_url(self, op, Params, ExpiresIn):
                presign_calls.append({"op": op, "params": Params, "expires_in": ExpiresIn})
                return f"https://s3.mock.local/{Params['Bucket']}/{Params['Key']}?expires={ExpiresIn}"

        fake_s3 = _FakeS3()
        monkeypatch.setattr(platform_commerce, "_s3", lambda: fake_s3)
        monkeypatch.setattr(platform_commerce, "_scan", lambda _data: None)
        monkeypatch.setattr(settings, "s3_bucket", "onecore-private-vault")

        token = create_access_token(admin_id, 0)
        client = TestClient(app, base_url="http://localhost:8000")
        headers = {"Authorization": f"Bearer {token}", "X-Organization-Id": str(org_id)}

        upload_resp = client.post(
            "/api/v1/files/upload",
            headers=headers,
            files={"file": ('report"evil.pdf', b"%PDF-1.7 clean bytes", "application/pdf")},
            data={"classification": "confidential"},
        )
        assert upload_resp.status_code == 201
        file_id = upload_resp.json()["id"]
        assert len(uploaded_objects) == 1

        # Presigned download must force Content-Disposition: attachment and application/octet-stream with short TTL (300s)
        dl_resp = client.get(f"/api/v1/files/{file_id}/download", headers=headers)
        assert dl_resp.status_code == 200
        assert dl_resp.json()["expires_in"] == 300
        last_presign = presign_calls[-1]
        assert last_presign["expires_in"] == 300
        assert last_presign["params"]["ResponseContentType"] == "application/octet-stream"
        assert last_presign["params"]["ResponseContentDisposition"].startswith('attachment; filename="')
        assert '"evil.pdf"' not in last_presign["params"]["ResponseContentDisposition"]

        # Version download must enforce the same attachment + octet-stream + 300s TTL guarantees
        versions_resp = client.get(f"/api/v1/files/{file_id}/versions", headers=headers)
        assert versions_resp.status_code == 200
        version_id = versions_resp.json()[0]["id"]
        vdl_resp = client.get(f"/api/v1/files/{file_id}/versions/{version_id}/download", headers=headers)
        assert vdl_resp.status_code == 200
        v_presign = presign_calls[-1]
        assert v_presign["expires_in"] == 300
        assert v_presign["params"]["ResponseContentType"] == "application/octet-stream"
        assert v_presign["params"]["ResponseContentDisposition"].startswith('attachment; filename="')

        # Upload active HTML masquerading inside /files/upload must fail 415 without hitting S3 put_object
        before_count = len(uploaded_objects)
        xss_resp = client.post(
            "/api/v1/files/upload",
            headers=headers,
            files={"file": ("xss.html", b"<script>alert(1)</script>", "text/html")},
            data={"classification": "internal"},
        )
        assert xss_resp.status_code == 415
        assert len(uploaded_objects) == before_count

        # DB commit failure during upload_file must delete orphan object from S3
        def _failing_db():
            db = SessionLocal()
            real_commit = db.commit
            def _boom():
                raise RuntimeError("Simulated DB commit failure")
            db.commit = _boom
            try:
                yield db
            finally:
                db.commit = real_commit
                db.close()

        app.dependency_overrides[get_db] = _failing_db
        with pytest.raises(RuntimeError, match="Simulated DB commit failure"):
            client.post(
                "/api/v1/files/upload",
                headers=headers,
                files={"file": ("orphan-test.txt", b"rollback me", "text/plain")},
                data={"classification": "internal"},
            )
        assert len(deleted_keys) == 1
        assert deleted_keys[0][0] == "onecore-private-vault"
    finally:
        app.dependency_overrides.pop(get_db, None)
        conn.close()
        engine.dispose()


# ---------------------------------------------------------------------------
# 3. ClamAV INSTREAM Malware Scanning & Config Guards
# ---------------------------------------------------------------------------


def test_clamav_instream_scan_and_fail_closed_controls(monkeypatch):
    # Disabled ClamAV must fail closed HTTP 503
    monkeypatch.setattr(settings, "support_attachment_scanning_enabled", False)
    monkeypatch.setattr(settings, "clamav_host", "")
    with pytest.raises(HTTPException) as exc_off:
        support_scanner.scan_s3_attachment(SimpleNamespace(), SimpleNamespace(object_key="k", size_bytes=5))
    assert exc_off.value.status_code == 503

    monkeypatch.setattr(settings, "support_attachment_scanning_enabled", True)
    monkeypatch.setattr(settings, "clamav_host", "clamav.internal")
    monkeypatch.setattr(settings, "clamav_port", 3310)
    monkeypatch.setattr(settings, "s3_bucket", "onecore-support")

    wire_log = []

    class _FakeClamSocket:
        def __init__(self, reply: bytes):
            self.sent = bytearray()
            self._reply = io.BytesIO(reply)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def settimeout(self, _timeout):
            pass

        def sendall(self, data: bytes):
            self.sent.extend(data)

        def recv(self, size: int) -> bytes:
            return self._reply.read(size)

    def _storage_with_bytes(payload: bytes):
        class _FakeStorage:
            def get_object(self, Bucket, Key):
                return {"Body": io.BytesIO(payload)}
        return _FakeStorage()

    # Clean scan verifies exact zINSTREAM\0 + !I length framing + sha256 digest
    clean_payload = b"trusted pdf payload bytes"
    clean_sock = _FakeClamSocket(b"stream: OK\x00")
    monkeypatch.setattr(socket, "create_connection", lambda addr, timeout=None: (wire_log.append(addr) or clean_sock))
    res_clean = support_scanner.scan_s3_attachment(
        _storage_with_bytes(clean_payload),
        SimpleNamespace(object_key="support/1/a.pdf", size_bytes=len(clean_payload)),
    )
    assert wire_log[-1] == ("clamav.internal", 3310)
    expected_wire = (
        b"zINSTREAM\0"
        + struct.pack("!I", len(clean_payload))
        + clean_payload
        + struct.pack("!I", 0)
    )
    assert bytes(clean_sock.sent) == expected_wire
    assert res_clean == {
        "infected": False,
        "result": "clean",
        "sha256": hashlib.sha256(clean_payload).hexdigest(),
        "bytes_scanned": len(clean_payload),
    }

    # EICAR signature triggers infected=True and platform_commerce._scan HTTP 422
    infected_sock = _FakeClamSocket(b"stream: Win.Test.EICAR_HDB-1 FOUND\x00")
    monkeypatch.setattr(socket, "create_connection", lambda *_args, **_kwargs: infected_sock)
    res_infected = support_scanner.scan_s3_attachment(
        _storage_with_bytes(b"EICAR-BYTES"),
        SimpleNamespace(object_key="support/1/eicar.txt", size_bytes=11),
    )
    assert res_infected["infected"] is True
    assert res_infected["result"] == "infected"

    infected_sock2 = _FakeClamSocket(b"stream: Eicar-Signature FOUND\x00")
    monkeypatch.setattr(socket, "create_connection", lambda *_args, **_kwargs: infected_sock2)
    with pytest.raises(HTTPException) as scan_422:
        platform_commerce._scan(b"EICAR-BYTES")
    assert scan_422.value.status_code == 422

    # Declared size mismatch or socket failure fails closed 503
    monkeypatch.setattr(socket, "create_connection", lambda *_args, **_kwargs: _FakeClamSocket(b"stream: OK\x00"))
    with pytest.raises(HTTPException) as mismatch_503:
        support_scanner.scan_s3_attachment(
            _storage_with_bytes(b"short"),
            SimpleNamespace(object_key="support/1/tampered.pdf", size_bytes=999),
        )
    assert mismatch_503.value.status_code == 503

    monkeypatch.setattr(socket, "create_connection", lambda *_args, **_kwargs: (_ for _ in ()).throw(OSError("timeout")))
    with pytest.raises(HTTPException) as net_503:
        platform_commerce._scan(b"bytes")
    assert net_503.value.status_code == 503

    # Settings must block public IP ClamAV hosts & enforce scanning when production S3 is enabled
    with pytest.raises(ValidationError):
        Settings(support_attachment_scanning_enabled=True, clamav_host="8.8.8.8")
    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            debug=False,
            secret_key="S" * 40,
            mfa_encryption_key=Fernet.generate_key().decode(),
            database_url="postgresql+psycopg://postgres.proj@aws-0.pooler.supabase.com:6543/postgres",
            alembic_database_url="postgresql+psycopg://postgres.proj@aws-0.pooler.supabase.com:6543/postgres",
            cors_origins="https://onecore.co.ke",
            trusted_hosts="api.onecore.co.ke",
            force_https=True,
            portal_redirect_origins="https://portal.onecore.co.ke",
            integration_object_storage_enabled=True,
            support_attachment_scanning_enabled=False,
        )


# ---------------------------------------------------------------------------
# 4. Redis Rate Limiting (Atomic Script, Hashed Keys, Fail-Closed)
# ---------------------------------------------------------------------------


def test_redis_rate_limiter_window_hashing_and_fail_closed():
    class _FakeRedis:
        def __init__(self):
            self.counts = {}
            self.expiries = {}
            self.fail = False

        def eval(self, script, numkeys, key, window):
            assert numkeys == 1
            assert "INCR" in script and "EXPIRE" in script
            if self.fail:
                raise OSError("redis unreachable")
            count = self.counts.get(key, 0) + 1
            self.counts[key] = count
            if count == 1:
                self.expiries[key] = int(window)
            return count

        def delete(self, key):
            if self.fail:
                raise OSError("redis unreachable")
            self.counts.pop(key, None)

    fake_redis = _FakeRedis()
    limiter = RedisLoginRateLimiter(
        redis_url="",
        max_attempts=3,
        window_seconds=60,
        key_prefix="onecore:test:rl",
        client=fake_redis,
    )
    raw_ip = "login:198.51.100.42"
    expected_digest = hashlib.sha256(raw_ip.encode("utf-8")).hexdigest()

    assert limiter.allow(raw_ip) is True
    assert limiter.allow(raw_ip) is True
    assert limiter.allow(raw_ip) is True
    assert limiter.allow(raw_ip) is False  # 4th attempt over window max=3 blocked

    # Raw IP never stored as Redis key; only hashed digest used
    stored_keys = list(fake_redis.counts.keys())
    assert stored_keys == [f"onecore:test:rl:{expected_digest}"]
    assert "198.51.100.42" not in stored_keys[0]
    assert fake_redis.expiries[stored_keys[0]] == 60

    # Reset clears counter cleanly
    limiter.reset(raw_ip)
    assert limiter.allow(raw_ip) is True

    # Infrastructure outage fails CLOSED (never returns True during Redis outage)
    fake_redis.fail = True
    assert limiter.allow(raw_ip) is False


# ---------------------------------------------------------------------------
# 5. Email Worker Security, Encryption, Redaction & Worker Role Isolation
# ---------------------------------------------------------------------------


def test_email_worker_encryption_resend_and_postgres_role_isolation(monkeypatch, tmp_path):
    email_key = Fernet.generate_key().decode("ascii")
    monkeypatch.setattr(settings, "identity_email_encryption_key", email_key)
    monkeypatch.setattr(settings, "integration_email_enabled", True)
    monkeypatch.setattr(settings, "resend_api_key", "re_test_secret_api_key")
    monkeypatch.setattr(settings, "email_from", "noreply@onecore.co.ke")
    monkeypatch.setattr(settings, "app_env", "development")

    # 5a. Process role separation: identity_email_worker runs without MFA_ENCRYPTION_KEY, API process rejects empty MFA key
    monkeypatch.delenv("RENDER", raising=False)
    monkeypatch.setenv("ONECORE_PROCESS_ROLE", "identity_email_worker")
    worker_settings = Settings(
        app_env="production",
        debug=False,
        secret_key="W" * 40,
        mfa_encryption_key="",
        database_url="postgresql+psycopg://postgres.proj@aws-0.pooler.supabase.com:6543/postgres",
        alembic_database_url="postgresql+psycopg://postgres.proj@aws-0.pooler.supabase.com:6543/postgres",
        cors_origins="https://onecore.co.ke",
        trusted_hosts="api.onecore.co.ke",
        force_https=True,
        portal_redirect_origins="https://portal.onecore.co.ke",
    )
    assert worker_settings.mfa_encryption_key == ""

    monkeypatch.setenv("ONECORE_PROCESS_ROLE", "")
    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            debug=False,
            secret_key="W" * 40,
            mfa_encryption_key="",
            database_url="postgresql+psycopg://postgres.proj@aws-0.pooler.supabase.com:6543/postgres",
            alembic_database_url="postgresql+psycopg://postgres.proj@aws-0.pooler.supabase.com:6543/postgres",
            cors_origins="https://onecore.co.ke",
            trusted_hosts="api.onecore.co.ke",
            force_https=True,
            portal_redirect_origins="https://portal.onecore.co.ke",
        )

    # 5b. Encrypted outbox -> Resend API delivery, idempotency header, expired cancel, and error redaction
    db_file = tmp_path / "email_worker_test.db"
    engine = create_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(engine, tables=[IdentityEmailDelivery.__table__])
    now = datetime.now(timezone.utc)
    cipher = Fernet(email_key.encode("ascii"))

    valid_payload = {
        "recipient_email": "alice@tenant-example.co.ke",
        "subject": "Verify your OneCore account",
        "body": "Secret verification token=tok_live_998877",
    }
    valid_ct = cipher.encrypt(json.dumps(valid_payload).encode("utf-8")).decode("ascii")
    assert "alice@tenant-example.co.ke" not in valid_ct
    assert "tok_live_998877" not in valid_ct

    expired_ct = cipher.encrypt(
        json.dumps({
            "recipient_email": "expired@tenant-example.co.ke",
            "subject": "Expired link",
            "body": "token=expired_123",
        }).encode("utf-8")
    ).decode("ascii")

    with Session(engine) as db:
        r_ok = IdentityEmailDelivery(
            user_id=101,
            purpose="email_verification",
            event_key="email_verification:" + ("a" * 64),
            payload_ciphertext=valid_ct,
            status="pending",
            attempts=0,
            next_attempt_at=now - timedelta(seconds=10),
            expires_at=now + timedelta(hours=1),
            last_error="",
            created_at=now,
            updated_at=now,
        )
        r_exp = IdentityEmailDelivery(
            user_id=102,
            purpose="password_reset",
            event_key="password_reset:" + ("b" * 64),
            payload_ciphertext=expired_ct,
            status="pending",
            attempts=0,
            next_attempt_at=now - timedelta(seconds=10),
            expires_at=now - timedelta(seconds=1),
            last_error="",
            created_at=now,
            updated_at=now,
        )
        db.add_all([r_ok, r_exp])
        db.commit()
        ok_id, exp_id = r_ok.id, r_exp.id
        assert decrypt_identity_email_payload(r_ok)["recipient_email"] == "alice@tenant-example.co.ke"
    engine.dispose()

    resend_calls = []

    class _FakeResendResponse:
        def __init__(self, status_code: int, body: dict):
            self.status_code = status_code
            self._body = body

        @property
        def is_error(self):
            return self.status_code >= 400

        def json(self):
            return self._body

    def _fake_resend_post(url, headers=None, json=None, timeout=None):
        resend_calls.append({"url": url, "headers": headers, "json": json})
        if len(resend_calls) == 1:
            return _FakeResendResponse(502, {"message": "Upstream leak alice@tenant-example.co.ke"})
        return _FakeResendResponse(200, {"id": "resend_msg_42"})

    monkeypatch.setattr(email_worker.httpx, "post", _fake_resend_post)
    monkeypatch.setattr(email_worker, "get_shared_provider_credentials", lambda _k: None)
    monkeypatch.setattr(settings, "identity_email_worker_database_url", f"sqlite:///{db_file}")

    # First run: r_ok gets 502 backoff (without leaking recipient in last_error), r_exp cancelled without calling Resend
    assert email_worker.run_identity_email_worker() == 2
    assert len(resend_calls) == 1

    engine = create_engine(f"sqlite:///{db_file}")
    with Session(engine) as db:
        row_ok = db.get(IdentityEmailDelivery, ok_id)
        row_exp = db.get(IdentityEmailDelivery, exp_id)
        assert row_exp.status == "cancelled"
        assert row_exp.last_error == "expired"
        assert row_ok.status == "pending"
        assert row_ok.attempts == 1
        assert row_ok.last_error == "RuntimeError"
        assert "alice@tenant-example.co.ke" not in row_ok.last_error
        # Fast-forward backoff to verify successful retry + Idempotency-Key
        row_ok.next_attempt_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()
    engine.dispose()

    assert email_worker.run_identity_email_worker() == 1
    assert len(resend_calls) == 2
    assert resend_calls[1]["url"] == email_worker.RESEND_API_URL
    assert resend_calls[1]["headers"]["Authorization"] == "Bearer re_test_secret_api_key"
    assert resend_calls[1]["headers"]["Idempotency-Key"] == f"onecore-identity-email-{ok_id}"

    engine = create_engine(f"sqlite:///{db_file}")
    with Session(engine) as db:
        delivered = db.get(IdentityEmailDelivery, ok_id)
        assert delivered.status == "delivered"
        assert delivered.provider_message_id == "resend_msg_42"
        assert delivered.provider_delivery_status == "accepted"
        assert delivered.last_error == ""
    engine.dispose()

    # 5c. Live PostgreSQL worker role security assertion (NOBYPASSRLS & table isolation)
    pg_url = _pg_url()
    if pg_url:
        pg_engine = create_engine(pg_url)
        try:
            with Session(pg_engine) as db:
                db.execute(text("SET LOCAL ROLE onecore_identity_email_worker"))
                email_worker._assert_worker_role(db)
                with pytest.raises(DBAPIError):
                    db.execute(text("SELECT count(*) FROM public.audit_events"))
                db.rollback()
        finally:
            pg_engine.dispose()
