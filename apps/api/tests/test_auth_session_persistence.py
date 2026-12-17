"""Session persistence contract tests: cookies, CSRF, Origin, MFA, reload refresh, and logout."""
from datetime import datetime, timedelta, timezone
from http.cookies import SimpleCookie

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.core.database import Base, get_db
from app.core.identity_models import UserSession
from app.core.models import AuditEvent, Membership, Organization, User
from app.core.security import create_access_token, hash_password
from app.main import app
from app.services.user_sessions import (
    CSRF_COOKIE_NAME,
    REFRESH_COOKIE_NAME,
    create_user_session,
)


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


def _cookie_attrs(response) -> dict[str, dict]:
    parsed: dict[str, dict] = {}
    for header in response.headers.get_list("set-cookie"):
        jar = SimpleCookie()
        jar.load(header)
        for name, morsel in jar.items():
            parsed[name] = {
                "value": morsel.value,
                "httponly": bool(morsel["httponly"]),
                "secure": bool(morsel["secure"]),
                "samesite": str(morsel["samesite"] or "").lower(),
                "path": str(morsel["path"] or ""),
            }
    return parsed


def test_reload_restoration_csrf_and_origin_enforcement(monkeypatch):
    engine, conn, SessionLocal = _sqlite_session()
    monkeypatch.setattr(settings, "force_https", False)
    try:
        with SessionLocal() as db:
            user = User(
                email="persist-reload@example.com",
                full_name="Persist Reload",
                password_hash=hash_password("Persist!Pass#2026"),
                is_active=True,
                platform_role="customer",
            )
            db.add(user)
            db.commit()

        with TestClient(app, base_url="http://localhost:8000") as client:
            login = client.post(
                "/api/v1/auth/login",
                data={"username": "persist-reload@example.com", "password": "Persist!Pass#2026"},
                headers={"Origin": "http://localhost:8000"},
            )
            assert login.status_code == 200
            first_token = login.json()["access_token"]
            cookies = _cookie_attrs(login)
            assert cookies[REFRESH_COOKIE_NAME]["httponly"] is True
            assert cookies[CSRF_COOKIE_NAME]["httponly"] is False

            first_refresh = cookies[REFRESH_COOKIE_NAME]["value"]

            # Simulate browser reload: in-memory access_token is discarded, only cookies remain.
            csrf_probe = client.get(
                "/api/v1/auth/session/csrf",
                headers={"Origin": "http://localhost:8000"},
            )
            assert csrf_probe.status_code == 200
            assert csrf_probe.json()["has_refresh_cookie"] is True
            csrf_value = csrf_probe.json()["csrf_token"]

            # Untrusted Origin or Referer must fail 403
            assert client.post(
                "/api/v1/auth/refresh",
                headers={"Origin": "https://attacker.invalid", "X-OneCore-CSRF": csrf_value},
            ).status_code == 403
            assert client.post(
                "/api/v1/auth/refresh",
                headers={"Referer": "https://attacker.invalid/login", "X-OneCore-CSRF": csrf_value},
            ).status_code == 403

            # Valid CSRF + Origin rotates refresh token and restores an in-memory access token
            refreshed = client.post(
                "/api/v1/auth/refresh",
                headers={"Origin": "http://localhost:8000", "X-OneCore-CSRF": csrf_value},
            )
            assert refreshed.status_code == 200
            restored_body = refreshed.json()
            restored_token = restored_body["access_token"]
            assert restored_token
            rotated_cookies = _cookie_attrs(refreshed)
            assert rotated_cookies[REFRESH_COOKIE_NAME]["value"] != first_refresh
            assert restored_body["csrf_token"] != csrf_value
            assert client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {restored_token}"},
            ).status_code == 200
            assert client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {first_token}"},
            ).status_code == 200
    finally:
        app.dependency_overrides.clear()
        conn.close()
        engine.dispose()


def test_production_like_requires_origin_or_referer_on_cookie_endpoints(monkeypatch):
    engine, conn, _ = _sqlite_session()
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "force_https", True)
    try:
        with TestClient(app, base_url="https://api.onecore.co.ke") as client:
            resp = client.get("/api/v1/auth/session/csrf")
            assert resp.status_code == 403
            assert "origin" in resp.json()["detail"].lower()

            ok = client.get(
                "/api/v1/auth/session/csrf",
                headers={"Origin": "https://api.onecore.co.ke"},
            )
            assert ok.status_code == 200
            assert ok.json()["has_refresh_cookie"] is False
    finally:
        app.dependency_overrides.clear()
        conn.close()
        engine.dispose()


def test_mfa_upgrade_on_existing_session_blocks_unverified_refresh_and_bearer(monkeypatch):
    engine, conn, SessionLocal = _sqlite_session()
    monkeypatch.setattr(settings, "force_https", False)
    monkeypatch.setattr(settings, "mfa_encryption_key", Fernet.generate_key().decode("ascii"))
    try:
        with SessionLocal() as db:
            user = User(
                email="mfa-upgrade@example.com",
                full_name="MFA Upgrade",
                password_hash=hash_password("Upgrade!Pass#2026"),
                is_active=True,
                platform_role="customer",
            )
            db.add(user)
            db.flush()
            org = Organization(
                name="Policy Org",
                slug="policy-org",
                owner_user_id=user.id,
                is_active=True,
                mfa_required=False,
            )
            db.add(org)
            db.flush()
            db.add(Membership(
                user_id=user.id,
                organization_id=org.id,
                role="org_admin",
                branch_scope="*",
                is_active=True,
            ))
            db.commit()
            user_id = user.id

        with TestClient(app, base_url="http://localhost:8000") as client:
            login = client.post(
                "/api/v1/auth/login",
                data={"username": "mfa-upgrade@example.com", "password": "Upgrade!Pass#2026"},
                headers={"Origin": "http://localhost:8000"},
            )
            assert login.status_code == 200
            tok = login.json()["access_token"]
            csrf = login.json()["csrf_token"]

            # Promote account to privileged platform_admin -> existing non-MFA bearer token immediately rejected 403
            with SessionLocal() as db:
                db.get(User, user_id).platform_role = "platform_admin"
                db.commit()

            me_blocked = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok}"})
            assert me_blocked.status_code == 403

            refresh_blocked = client.post(
                "/api/v1/auth/refresh",
                headers={"Origin": "http://localhost:8000", "X-OneCore-CSRF": csrf},
            )
            assert refresh_blocked.status_code == 403
            with SessionLocal() as db:
                row = db.query(UserSession).filter_by(user_id=user_id).one()
                assert row.revoked_reason == "mfa_required"
                assert db.query(AuditEvent).filter_by(
                    actor_user_id=user_id, action="auth.session.mfa_enforcement_revoked"
                ).count() == 1
    finally:
        app.dependency_overrides.clear()
        conn.close()
        engine.dispose()


def test_unauthorized_and_unauthenticated_refresh_fail_cleanly(monkeypatch):
    engine, conn, SessionLocal = _sqlite_session()
    monkeypatch.setattr(settings, "force_https", False)
    try:
        with SessionLocal() as db:
            user = User(
                email="inactive-refresh@example.com",
                full_name="Inactive User",
                password_hash=hash_password("Inactive!Pass#2026"),
                is_active=True,
            )
            db.add(user)
            db.flush()
            session = create_user_session(db, user, auth_method="password")
            raw_refresh = db.info.pop("onecore_pending_refresh_token")
            db.commit()
            token = create_access_token(
                user.id, user.auth_version, session_id=session.id, expires_at=session.expires_at
            )
            user_id = user.id

        with TestClient(app, base_url="http://localhost:8000") as client:
            csrf = client.get(
                "/api/v1/auth/session/csrf",
                headers={"Origin": "http://localhost:8000"},
            ).json()["csrf_token"]
            assert client.post(
                "/api/v1/auth/refresh",
                headers={"Origin": "http://localhost:8000", "X-OneCore-CSRF": csrf},
            ).status_code == 401

            # Deactivating user invalidates both existing bearer token and refresh cookie
            with SessionLocal() as db:
                db.get(User, user_id).is_active = False
                db.commit()

            assert client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {token}"},
            ).status_code == 401
            client.cookies.set(REFRESH_COOKIE_NAME, raw_refresh)
            assert client.post(
                "/api/v1/auth/refresh",
                headers={"Origin": "http://localhost:8000", "X-OneCore-CSRF": csrf},
            ).status_code == 401
    finally:
        app.dependency_overrides.clear()
        conn.close()
        engine.dispose()
