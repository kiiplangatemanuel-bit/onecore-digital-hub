from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
import jwt
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.config import Settings, settings
from app.core.database import Base, normalized_database_url
from app.core.identity_models import UserSession
from app.core.models import AuditEvent, Organization, POSPayment, User, UserMFAFactor, Membership
from app.core.platform_security import LoginRateLimiter
from app.core.runtime_role import apply_runtime_database_role
from app.core.security import create_access_token, current_user
from app.main import _bootstrap_root_superadmin, app


def test_root_superadmin_email_has_no_hardcoded_default():
    fresh = Settings(_env_file=None)
    assert fresh.root_superadmin_email == ""

    engine = create_engine("sqlite://")
    User.__table__.create(engine)
    AuditEvent.__table__.create(engine)
    with Session(engine) as db:
        customer = User(
            email="emanuelkirui1@gmail.com",
            full_name="Customer User",
            password_hash="hashed",
            platform_role="customer",
        )
        db.add(customer)
        db.commit()
        settings_backup = (settings.root_superadmin_email, settings.bootstrap_admin_email)
        try:
            settings.root_superadmin_email = ""
            settings.bootstrap_admin_email = ""
            _bootstrap_root_superadmin(db)
            db.refresh(customer)
            assert customer.platform_role == "customer"
        finally:
            settings.root_superadmin_email, settings.bootstrap_admin_email = settings_backup
    engine.dispose()


def test_cors_rejects_arbitrary_external_origins():
    with TestClient(app) as client:
        denied = client.options(
            "/api/v1/auth/me",
            headers={
                "Origin": "https://attacker-controlled.example",
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "authorization",
            },
        )
        allowed = client.options(
            "/api/v1/auth/me",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "authorization",
            },
        )
    assert "access-control-allow-origin" not in denied.headers
    assert allowed.status_code == 200
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:3000"


def test_staging_enforces_nobypassrls_runtime_role(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "staging")
    monkeypatch.delenv("ONECORE_DATABASE_RUNTIME_ROLE", raising=False)
    fake_conn = SimpleNamespace(dialect=SimpleNamespace(name="postgresql"))
    with pytest.raises(RuntimeError, match="ONECORE_DATABASE_RUNTIME_ROLE"):
        apply_runtime_database_role(fake_conn)


def test_database_url_requires_tls_for_render_and_supabase():
    render_url = normalized_database_url("postgresql://user:pass@dpg-abc123.oregon-postgres.render.com:5432/onecore")
    supabase_url = normalized_database_url("postgresql://postgres.ref:pass@aws-0-eu.pooler.supabase.com:6543/postgres")
    assert render_url.query.get("sslmode") == "require"
    assert supabase_url.query.get("sslmode") == "require"


def test_jwt_requires_valid_issuer_type_and_tracked_session_in_production_like(monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, Membership.__table__,
        UserMFAFactor.__table__, UserSession.__table__,
    ])
    with Session(engine) as db:
        user = User(email="sec@example.com", full_name="Sec User", password_hash="x", is_active=True)
        db.add(user)
        db.commit()

        wrong_issuer = jwt.encode(
            {"sub": str(user.id), "exp": datetime.now(timezone.utc) + timedelta(minutes=10), "ver": 0, "iss": "other", "typ": "access"},
            settings.secret_key,
            algorithm="HS256",
        )
        with pytest.raises(HTTPException) as exc_iss:
            current_user(token=wrong_issuer, db=db)
        assert exc_iss.value.status_code == 401

        wrong_type = jwt.encode(
            {"sub": str(user.id), "exp": datetime.now(timezone.utc) + timedelta(minutes=10), "ver": 0, "iss": "onecore-api", "typ": "mfa_setup"},
            settings.secret_key,
            algorithm="HS256",
        )
        with pytest.raises(HTTPException) as exc_typ:
            current_user(token=wrong_type, db=db)
        assert exc_typ.value.status_code == 401

        sessionless = create_access_token(user.id, user.auth_version)
        monkeypatch.setattr(settings, "app_env", "staging")
        with pytest.raises(HTTPException) as exc_sid:
            current_user(token=sessionless, db=db)
        assert exc_sid.value.status_code == 401
    engine.dispose()


def test_public_partner_recovery_and_support_attachment_routes_are_rate_limited():
    original = app.state.public_write_rate_limiter
    app.state.public_write_rate_limiter = LoginRateLimiter(max_attempts=1, window_seconds=300)
    try:
        with TestClient(app) as client:
            r1 = client.post("/api/v1/auth/register-partner", json={})
            r2 = client.post("/api/v1/auth/register-partner", json={})
            assert r1.status_code != 429
            assert r2.status_code == 429

        app.state.public_write_rate_limiter = LoginRateLimiter(max_attempts=1, window_seconds=300)
        with TestClient(app) as client:
            r1 = client.post("/api/v1/auth/registration/recover", json={})
            r2 = client.post("/api/v1/auth/registration/recover", json={})
            assert r1.status_code != 429
            assert r2.status_code == 429

        app.state.public_write_rate_limiter = LoginRateLimiter(max_attempts=1, window_seconds=300)
        with TestClient(app) as client:
            r1 = client.post("/api/v1/support/public/tickets/OC-1/attachments", json={})
            r2 = client.post("/api/v1/support/public/tickets/OC-1/attachments", json={})
            assert r1.status_code != 429
            assert r2.status_code == 429
    finally:
        app.state.public_write_rate_limiter = original


def test_active_web_uploads_blocked_and_presigned_downloads_force_attachment():
    from app.api.platform_commerce import _safe_disposition_name, _validated_upload_content_type

    with pytest.raises(HTTPException) as html_exc:
        _validated_upload_content_type("payload.html", "text/html")
    assert html_exc.value.status_code == 415

    with pytest.raises(HTTPException) as svg_exc:
        _validated_upload_content_type("diagram.svg", "image/svg+xml")
    assert svg_exc.value.status_code == 415

    assert _validated_upload_content_type("report.pdf", "application/pdf") == "application/pdf"
    assert _safe_disposition_name('evil"; filename="x.html') == 'evil__ filename__x.html'


def test_mpesa_callbacks_reject_non_finite_or_non_positive_amounts():
    import hashlib
    from app.api.mpesa import _b2c_callback
    from app.core.models import Branch, MpesaRefundIntent, POSRefund, POSReturn, POSSale, POSShift

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, Branch.__table__, POSShift.__table__,
        POSSale.__table__, POSReturn.__table__, POSRefund.__table__, MpesaRefundIntent.__table__,
    ])
    with Session(engine) as db:
        cashier = User(email="cashier@example.com", full_name="Cashier", password_hash="x", is_active=True)
        db.add(cashier)
        db.flush()
        org = Organization(name="Mpesa Test", slug="mpesa-test")
        db.add(org)
        db.flush()
        branch = Branch(id="br-mpesa-1", organization_id=org.id, code="MAIN", name="Main")
        db.add(branch)
        db.flush()
        shift = POSShift(
            organization_id=org.id,
            branch_id=branch.id,
            cashier_user_id=cashier.id,
        )
        db.add(shift)
        db.flush()
        sale = POSSale(
            organization_id=org.id,
            branch_id=branch.id,
            shift_id=shift.id,
            cashier_user_id=cashier.id,
            client_transaction_id="sale-1",
            request_hash="h" * 64,
            total_amount=Decimal("100.00"),
        )
        db.add(sale)
        db.flush()
        ret = POSReturn(
            organization_id=org.id,
            branch_id=branch.id,
            sale_id=sale.id,
            client_return_id="ret-1",
            request_hash="r" * 64,
            reason="Test refund",
            refund_total=Decimal("100.00"),
            created_by=cashier.id,
        )
        db.add(ret)
        db.flush()
        refund = POSRefund(
            organization_id=org.id,
            return_id=ret.id,
            method="mpesa",
            amount=Decimal("100.00"),
            provider_reference="ref-1",
        )
        db.add(refund)
        db.flush()
        raw_token = "callback-token-secret-123"
        intent = MpesaRefundIntent(
            organization_id=org.id,
            branch_id=branch.id,
            refund_id=refund.id,
            phone_number="254712345678",
            amount=Decimal("100.00"),
            callback_token_hash=hashlib.sha256(raw_token.encode()).hexdigest(),
            conversation_id="conv-1",
            status="pending",
        )
        db.add(intent)
        db.commit()

        ok = _b2c_callback(
            db,
            raw_token,
            {"Result": {
                "ConversationID": "conv-1",
                "ResultCode": 0,
                "ResultDesc": "Success",
                "ResultParameters": {"ResultParameter": [
                    {"Key": "TransactionAmount", "Value": "NaN"},
                    {"Key": "TransactionReceipt", "Value": "REC123"},
                ]},
            }},
        )
        assert ok is True
        db.refresh(intent)
        assert intent.status == "exception"
        assert "valid transaction amount" in intent.result_description
    engine.dispose()
