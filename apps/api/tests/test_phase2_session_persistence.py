"""Task 2 regression suite: HttpOnly cookie session persistence, CSRF, rotation, revocation, and MFA."""
from datetime import datetime, timedelta, timezone
from http.cookies import SimpleCookie
import os
import time
import uuid

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.api.auth_mfa import _totp_code
from app.core.config import settings
from app.core.database import Base, get_db
from app.core.identity_models import UserSession
from app.core.models import (
    AuditEvent,
    Branch,
    Membership,
    Organization,
    User,
    UserMFAFactor,
)
from app.core.platform_security import LoginRateLimiter
from app.core.security import create_access_token, hash_password
from app.main import app
from app.services.user_sessions import CSRF_COOKIE_NAME, REFRESH_COOKIE_NAME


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


def _parse_set_cookies(response) -> dict[str, dict]:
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
                "max_age": str(morsel["max-age"] or ""),
            }
    return parsed


def test_login_issues_httponly_cookies_and_rotates_single_use_refresh_tokens(monkeypatch):
    engine, conn, SessionLocal = _sqlite_session()
    monkeypatch.setattr(settings, "force_https", False)
    try:
        with SessionLocal() as db:
            user = User(
                email="session-user@example.com",
                full_name="Session User",
                password_hash=hash_password("Session!Pass#2026"),
                is_active=True,
                platform_role="customer",
            )
            db.add(user)
            db.commit()
            user_id = user.id

        # HTTP local development flags: HttpOnly refresh cookie + SameSite=lax
        with TestClient(app, base_url="http://localhost:8000") as client:
            login_resp = client.post(
                "/api/v1/auth/login",
                data={"username": "session-user@example.com", "password": "Session!Pass#2026", "scope": "customer"},
                headers={"Origin": "http://localhost:8000", "X-OneCore-Device-Name": "Firefox Desktop"},
            )
            assert login_resp.status_code == 200, login_resp.text
            body = login_resp.json()
            assert body["access_token"]
            assert body["csrf_token"]

            cookies = _parse_set_cookies(login_resp)
            assert REFRESH_COOKIE_NAME in cookies
            assert CSRF_COOKIE_NAME in cookies
            assert cookies[REFRESH_COOKIE_NAME]["httponly"] is True
            assert cookies[REFRESH_COOKIE_NAME]["samesite"] == "lax"
            assert cookies[REFRESH_COOKIE_NAME]["path"] == "/api/v1/auth"
            assert cookies[CSRF_COOKIE_NAME]["httponly"] is False

            old_refresh = cookies[REFRESH_COOKIE_NAME]["value"]
            csrf_token = cookies[CSRF_COOKIE_NAME]["value"]

            # CSRF double-submit & Origin enforcement checks
            assert client.post(
                "/api/v1/auth/refresh",
                headers={"Origin": "https://evil.example", "X-OneCore-CSRF": csrf_token},
            ).status_code == 403
            assert client.post(
                "/api/v1/auth/refresh",
                headers={"Origin": "http://localhost:8000"},
            ).status_code == 403
            assert client.post(
                "/api/v1/auth/refresh",
                headers={"Origin": "http://localhost:8000", "X-OneCore-CSRF": "wrong-csrf-token-123456"},
            ).status_code == 403

            # CSRF endpoint inspects HttpOnly refresh cookie presence safely
            csrf_resp = client.get(
                "/api/v1/auth/session/csrf",
                headers={"Origin": "http://localhost:8000"},
            )
            assert csrf_resp.status_code == 200
            assert csrf_resp.json()["has_refresh_cookie"] is True

            # Legitimate refresh rotates refresh cookie and issues a fresh access token
            refreshed = client.post(
                "/api/v1/auth/refresh",
                headers={"Origin": "http://localhost:8000", "X-OneCore-CSRF": csrf_token},
            )
            assert refreshed.status_code == 200, refreshed.text
            refreshed_body = refreshed.json()
            assert refreshed_body["access_token"]
            refreshed_cookies = _parse_set_cookies(refreshed)
            new_refresh = refreshed_cookies[REFRESH_COOKIE_NAME]["value"]
            new_csrf = refreshed_cookies[CSRF_COOKIE_NAME]["value"]
            assert new_refresh != old_refresh

            # Authenticated calls succeed with the rotated access token
            me_resp = client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {refreshed_body['access_token']}"},
            )
            assert me_resp.status_code == 200
            assert me_resp.json()["email"] == "session-user@example.com"

            # Replaying the already-rotated refresh token must trigger reuse detection & revoke session
            replay_client = TestClient(app, base_url="http://localhost:8000")
            replay_client.cookies.set(REFRESH_COOKIE_NAME, old_refresh)
            replay_client.cookies.set(CSRF_COOKIE_NAME, new_csrf)
            replay_resp = replay_client.post(
                "/api/v1/auth/refresh",
                headers={"Origin": "http://localhost:8000", "X-OneCore-CSRF": new_csrf},
            )
            assert replay_resp.status_code == 401
            assert "reuse detected" in replay_resp.json()["detail"].lower()

            # Even the previously valid rotated cookie + access token are now revoked
            post_replay_refresh = client.post(
                "/api/v1/auth/refresh",
                headers={"Origin": "http://localhost:8000", "X-OneCore-CSRF": new_csrf},
            )
            assert post_replay_refresh.status_code == 401
            post_replay_me = client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {refreshed_body['access_token']}"},
            )
            assert post_replay_me.status_code == 401

        with SessionLocal() as db:
            row = db.query(UserSession).filter_by(user_id=user_id).one()
            assert row.revoked_reason == "refresh_token_reuse_detected"
            assert row.refresh_token_hash is None
            assert db.query(AuditEvent).filter_by(
                actor_user_id=user_id, action="auth.session.refresh_reuse_detected"
            ).count() == 1
    finally:
        app.dependency_overrides.clear()
        conn.close()
        engine.dispose()


def test_https_proxy_cookies_use_secure_and_samesite_none(monkeypatch):
    engine, conn, SessionLocal = _sqlite_session()
    try:
        with SessionLocal() as db:
            db.add(User(
                email="https-user@example.com",
                full_name="HTTPS User",
                password_hash=hash_password("Https!Pass#2026"),
                is_active=True,
            ))
            db.commit()

        with TestClient(app, base_url="https://api.onecore.co.ke") as client:
            resp = client.post(
                "/api/v1/auth/login",
                data={"username": "https-user@example.com", "password": "Https!Pass#2026"},
                headers={"Origin": "https://api.onecore.co.ke"},
            )
            assert resp.status_code == 200
            cookies = _parse_set_cookies(resp)
            assert cookies[REFRESH_COOKIE_NAME]["httponly"] is True
            assert cookies[REFRESH_COOKIE_NAME]["secure"] is True
            assert cookies[REFRESH_COOKIE_NAME]["samesite"] == "none"
            assert cookies[CSRF_COOKIE_NAME]["secure"] is True
            assert cookies[CSRF_COOKIE_NAME]["samesite"] == "none"
    finally:
        app.dependency_overrides.clear()
        conn.close()
        engine.dispose()


def test_logout_revokes_session_for_both_bearer_and_cookie_only_calls(monkeypatch):
    engine, conn, SessionLocal = _sqlite_session()
    monkeypatch.setattr(settings, "force_https", False)
    try:
        with SessionLocal() as db:
            db.add(User(
                email="logout-user@example.com",
                full_name="Logout User",
                password_hash=hash_password("Logout!Pass#2026"),
                is_active=True,
            ))
            db.commit()

        with TestClient(app, base_url="http://localhost:8000") as client:
            login1 = client.post(
                "/api/v1/auth/login",
                data={"username": "logout-user@example.com", "password": "Logout!Pass#2026"},
                headers={"Origin": "http://localhost:8000"},
            )
            assert login1.status_code == 200
            tok1 = login1.json()["access_token"]
            csrf1 = login1.json()["csrf_token"]

            # Explicit logout revokes session, clears cookies, and invalidates JWT + refresh cookie
            out1 = client.post(
                "/api/v1/auth/logout",
                headers={"Authorization": f"Bearer {tok1}", "Origin": "http://localhost:8000"},
            )
            assert out1.status_code == 200
            assert out1.json()["status"] == "logged_out"
            assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok1}"}).status_code == 401
            # Logout deletes both refresh and CSRF cookies -> refresh without CSRF cookie fails 403
            assert client.post(
                "/api/v1/auth/refresh",
                headers={"Origin": "http://localhost:8000", "X-OneCore-CSRF": csrf1},
            ).status_code == 403
            # Even with a newly issued CSRF cookie and the captured pre-logout refresh cookie, DB session is revoked (401)
            fresh_csrf = client.get(
                "/api/v1/auth/session/csrf",
                headers={"Origin": "http://localhost:8000"},
            ).json()["csrf_token"]
            client.cookies.set(REFRESH_COOKIE_NAME, _parse_set_cookies(login1)[REFRESH_COOKIE_NAME]["value"])
            assert client.post(
                "/api/v1/auth/refresh",
                headers={"Origin": "http://localhost:8000", "X-OneCore-CSRF": fresh_csrf},
            ).status_code == 401

        # Cookie-only logout requires double-submit CSRF token and rejects missing CSRF
        with TestClient(app, base_url="http://localhost:8000") as client2:
            login2 = client2.post(
                "/api/v1/auth/login",
                data={"username": "logout-user@example.com", "password": "Logout!Pass#2026"},
                headers={"Origin": "http://localhost:8000"},
            )
            assert login2.status_code == 200
            tok2 = login2.json()["access_token"]
            csrf2 = login2.json()["csrf_token"]

            assert client2.post(
                "/api/v1/auth/logout",
                headers={"Origin": "http://localhost:8000"},
            ).status_code == 403
            out2 = client2.post(
                "/api/v1/auth/logout",
                headers={"Origin": "http://localhost:8000", "X-OneCore-CSRF": csrf2},
            )
            assert out2.status_code == 200
            assert client2.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok2}"}).status_code == 401
    finally:
        app.dependency_overrides.clear()
        conn.close()
        engine.dispose()


def test_expired_access_token_refreshes_while_expired_refresh_token_is_rejected(monkeypatch):
    engine, conn, SessionLocal = _sqlite_session()
    monkeypatch.setattr(settings, "force_https", False)
    try:
        with SessionLocal() as db:
            user = User(
                email="expiry-user@example.com",
                full_name="Expiry User",
                password_hash=hash_password("Expiry!Pass#2026"),
                is_active=True,
            )
            db.add(user)
            db.commit()
            user_id = user.id

        with TestClient(app, base_url="http://localhost:8000") as client:
            login_resp = client.post(
                "/api/v1/auth/login",
                data={"username": "expiry-user@example.com", "password": "Expiry!Pass#2026"},
                headers={"Origin": "http://localhost:8000"},
            )
            assert login_resp.status_code == 200
            csrf_token = login_resp.json()["csrf_token"]

            # Force short-lived access JWT expiration without revoking refresh session
            expired_jwt = create_access_token(
                user_id,
                0,
                session_id=client.cookies.get(REFRESH_COOKIE_NAME).split(".")[1],
                expires_at=datetime.now(timezone.utc) - timedelta(seconds=10),
            )
            assert client.get(
                "/api/v1/auth/me", headers={"Authorization": f"Bearer {expired_jwt}"}
            ).status_code == 401

            # Refresh restores an active session cleanly
            refreshed = client.post(
                "/api/v1/auth/refresh",
                headers={"Origin": "http://localhost:8000", "X-OneCore-CSRF": csrf_token},
            )
            assert refreshed.status_code == 200
            fresh_tok = refreshed.json()["access_token"]
            new_csrf = refreshed.json()["csrf_token"]
            assert client.get(
                "/api/v1/auth/me", headers={"Authorization": f"Bearer {fresh_tok}"}
            ).status_code == 200

            # Now expire the backing refresh window in DB -> /auth/refresh must reject 401 and revoke session
            with SessionLocal() as db:
                row = db.query(UserSession).filter_by(user_id=user_id).one()
                row.refresh_expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
                db.commit()

            expired_refresh = client.post(
                "/api/v1/auth/refresh",
                headers={"Origin": "http://localhost:8000", "X-OneCore-CSRF": new_csrf},
            )
            assert expired_refresh.status_code == 401
            with SessionLocal() as db:
                assert db.query(UserSession).filter_by(user_id=user_id).one().revoked_reason == "refresh_expired"
    finally:
        app.dependency_overrides.clear()
        conn.close()
        engine.dispose()


def test_mfa_challenge_enrollment_and_policy_upgrade_enforcement(monkeypatch):
    engine, conn, SessionLocal = _sqlite_session()
    monkeypatch.setattr(settings, "force_https", False)
    monkeypatch.setattr(settings, "mfa_encryption_key", Fernet.generate_key().decode("ascii"))
    try:
        with SessionLocal() as db:
            admin = User(
                email="mfa-admin@example.com",
                full_name="MFA Admin",
                password_hash=hash_password("MfaAdmin!Pass#2026"),
                is_active=True,
                platform_role="platform_admin",
            )
            cust = User(
                email="mfa-org-cust@example.com",
                full_name="Org Customer",
                password_hash=hash_password("OrgCust!Pass#2026"),
                is_active=True,
                platform_role="customer",
            )
            db.add_all([admin, cust])
            db.flush()
            org = Organization(name="MFA Org", slug="mfa-org", owner_user_id=cust.id, is_active=True, mfa_required=False)
            db.add(org)
            db.flush()
            db.add(Membership(user_id=cust.id, organization_id=org.id, role="org_admin", branch_scope="*", is_active=True))
            db.commit()
            org_id, cust_id = org.id, cust.id

        with TestClient(app, base_url="http://localhost:8000") as client:
            # 1) Privileged platform_admin without MFA receives mfa_enrollment_required setup token (no refresh cookie)
            enroll_login = client.post(
                "/api/v1/auth/login",
                data={"username": "mfa-admin@example.com", "password": "MfaAdmin!Pass#2026", "scope": "admin"},
                headers={"Origin": "http://localhost:8000"},
            )
            assert enroll_login.status_code == 200
            enroll_json = enroll_login.json()
            assert enroll_json["mfa_enrollment_required"] is True
            setup_tok = enroll_json["access_token"]
            assert REFRESH_COOKIE_NAME not in _parse_set_cookies(enroll_login)

            # Setup token cannot access normal /auth/me endpoints
            assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {setup_tok}"}).status_code == 401

            # Enroll + confirm TOTP using setup token
            enroll_resp = client.post(
                "/api/v1/auth/mfa/enroll",
                json={"password": "MfaAdmin!Pass#2026"},
                headers={"Authorization": f"Bearer {setup_tok}"},
            )
            assert enroll_resp.status_code == 200
            secret = enroll_resp.json()["secret"]
            totp_now = _totp_code(secret, time.time() + 30)
            confirm_resp = client.post(
                "/api/v1/auth/mfa/confirm",
                json={"code": totp_now},
                headers={"Authorization": f"Bearer {setup_tok}"},
            )
            assert confirm_resp.status_code == 200
            assert len(confirm_resp.json()["recovery_codes"]) == 10

            # Subsequent login issues MFA challenge, and challenge completion issues HttpOnly refresh cookie + MFA-verified token
            chal_login = client.post(
                "/api/v1/auth/login",
                data={"username": "mfa-admin@example.com", "password": "MfaAdmin!Pass#2026", "scope": "admin"},
                headers={"Origin": "http://localhost:8000"},
            )
            assert chal_login.status_code == 200
            assert chal_login.json()["mfa_required"] is True
            challenge_token = chal_login.json()["challenge_token"]

            totp_step2 = _totp_code(secret, time.time() + 60)
            # Advance step by overriding _matching_totp_step timestamp edge or use recovery code
            recovery_code = confirm_resp.json()["recovery_codes"][0]
            chal_done = client.post(
                "/api/v1/auth/mfa/challenge",
                json={"challenge_token": challenge_token, "code": recovery_code},
                headers={"Origin": "http://localhost:8000"},
            )
            assert chal_done.status_code == 200, chal_done.text
            assert chal_done.json()["access_token"]
            assert chal_done.json()["csrf_token"]
            assert REFRESH_COOKIE_NAME in _parse_set_cookies(chal_done)

            # 2) Customer signs in without MFA while org.require_mfa=False, then org enables require_mfa=True -> refresh revoked 403
        with TestClient(app, base_url="http://localhost:8000") as cust_client:
            cust_login = cust_client.post(
                "/api/v1/auth/login",
                data={"username": "mfa-org-cust@example.com", "password": "OrgCust!Pass#2026"},
                headers={"Origin": "http://localhost:8000"},
            )
            assert cust_login.status_code == 200
            cust_csrf = cust_login.json()["csrf_token"]

            with SessionLocal() as db:
                db.get(Organization, org_id).mfa_required = True
                db.commit()

            blocked_refresh = cust_client.post(
                "/api/v1/auth/refresh",
                headers={"Origin": "http://localhost:8000", "X-OneCore-CSRF": cust_csrf},
            )
            assert blocked_refresh.status_code == 403
            with SessionLocal() as db:
                assert db.query(UserSession).filter_by(user_id=cust_id).one().revoked_reason == "mfa_required"
    finally:
        app.dependency_overrides.clear()
        conn.close()
        engine.dispose()


def test_session_revocation_and_dedicated_refresh_rate_limiter(monkeypatch):
    engine, conn, SessionLocal = _sqlite_session()
    monkeypatch.setattr(settings, "force_https", False)
    original_public_limiter = app.state.public_write_rate_limiter
    original_refresh_limiter = app.state.session_refresh_rate_limiter
    app.state.public_write_rate_limiter = LoginRateLimiter(max_attempts=1, window_seconds=300)
    app.state.session_refresh_rate_limiter = LoginRateLimiter(max_attempts=6, window_seconds=60)
    try:
        with SessionLocal() as db:
            user = User(
                email="revoke-ctrl@example.com",
                full_name="Revoke Ctrl",
                password_hash=hash_password("Revoke!Pass#2026"),
                is_active=True,
            )
            db.add(user)
            db.commit()
            user_id = user.id

        with TestClient(app, base_url="http://localhost:8000") as client_a, TestClient(app, base_url="http://localhost:8000") as client_b:
            la = client_a.post(
                "/api/v1/auth/login",
                data={"username": "revoke-ctrl@example.com", "password": "Revoke!Pass#2026"},
                headers={"Origin": "http://localhost:8000", "X-OneCore-Device-Name": "Laptop A"},
            )
            lb = client_b.post(
                "/api/v1/auth/login",
                data={"username": "revoke-ctrl@example.com", "password": "Revoke!Pass#2026"},
                headers={"Origin": "http://localhost:8000", "X-OneCore-Device-Name": "Laptop B"},
            )
            assert la.status_code == 200 and lb.status_code == 200
            tok_a = la.json()["access_token"]
            csrf_b = lb.json()["csrf_token"]

            # Multiple refreshes on client_b succeed even though public_write_rate_limiter has max_attempts=1
            for _ in range(3):
                r = client_b.post(
                    "/api/v1/auth/refresh",
                    headers={"Origin": "http://localhost:8000", "X-OneCore-CSRF": csrf_b},
                )
                assert r.status_code == 200
                csrf_b = r.json()["csrf_token"]

            # client_a revokes other sessions -> client_b refresh & token are immediately rejected
            revoke_others = client_a.post(
                "/api/v1/auth/sessions/revoke-others",
                headers={"Authorization": f"Bearer {tok_a}"},
            )
            assert revoke_others.status_code == 200
            assert revoke_others.json()["revoked_count"] == 1
            assert client_b.post(
                "/api/v1/auth/refresh",
                headers={"Origin": "http://localhost:8000", "X-OneCore-CSRF": csrf_b},
            ).status_code == 401

            # Exceeding session_refresh_rate_limiter returns 429 cleanly
            csrf_a = la.json()["csrf_token"]
            r4 = client_a.post("/api/v1/auth/refresh", headers={"Origin": "http://localhost:8000", "X-OneCore-CSRF": csrf_a})
            assert r4.status_code == 200
            csrf_a = r4.json()["csrf_token"]
            r5 = client_a.post("/api/v1/auth/refresh", headers={"Origin": "http://localhost:8000", "X-OneCore-CSRF": csrf_a})
            assert r5.status_code == 200
            r6 = client_a.post("/api/v1/auth/refresh", headers={"Origin": "http://localhost:8000", "X-OneCore-CSRF": r5.json()["csrf_token"]})
            assert r6.status_code == 429

        # Reset limiter after intentionally tripping 429 before testing admin auth_version invalidation
        app.state.session_refresh_rate_limiter = LoginRateLimiter(max_attempts=60, window_seconds=60)
        with SessionLocal() as db:
            row_user = db.get(User, user_id)
            row_user.auth_version = int(row_user.auth_version or 0) + 1
            db.commit()
        with TestClient(app, base_url="http://localhost:8000") as client_c:
            lc = client_c.post(
                "/api/v1/auth/login",
                data={"username": "revoke-ctrl@example.com", "password": "Revoke!Pass#2026"},
                headers={"Origin": "http://localhost:8000"},
            )
            tok_c = lc.json()["access_token"]
            csrf_c = lc.json()["csrf_token"]
            with SessionLocal() as db:
                row_user = db.get(User, user_id)
                row_user.auth_version = int(row_user.auth_version or 0) + 1
                db.commit()
            assert client_c.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok_c}"}).status_code == 401
            assert client_c.post(
                "/api/v1/auth/refresh",
                headers={"Origin": "http://localhost:8000", "X-OneCore-CSRF": csrf_c},
            ).status_code == 401
    finally:
        app.state.public_write_rate_limiter = original_public_limiter
        app.state.session_refresh_rate_limiter = original_refresh_limiter
        app.dependency_overrides.clear()
        conn.close()
        engine.dispose()
