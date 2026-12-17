"""Helpers for issuing, rotating, and revoking durable OneCore account sessions."""
from datetime import datetime, timedelta, timezone
import hashlib
import secrets
from urllib.parse import urlsplit
import uuid

from fastapi import HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.identity_models import UserSession
from app.core.models import AuditEvent, User
from app.core.security import (
    create_access_token,
    organization_requires_mfa,
    platform_role_requires_mfa,
    set_verified_user_context,
)


ALLOWED_AUTH_METHODS = frozenset({"password", "totp", "recovery_code", "supabase", "portal"})
REFRESH_COOKIE_NAME = "onecore_refresh_token"
CSRF_COOKIE_NAME = "onecore_csrf_token"
CSRF_HEADER_NAME = "x-onecore-csrf"
AUTH_COOKIE_PATH = "/api/v1/auth"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _format_refresh_token(user_id: int, session_id: str) -> str:
    return f"{user_id}.{session_id}.{secrets.token_urlsafe(32)}"


def _parse_refresh_token(raw_token: str | None) -> tuple[int, str] | None:
    if not raw_token:
        return None
    parts = raw_token.strip().split(".", 2)
    if len(parts) != 3:
        return None
    uid_part, sid_part, secret_part = parts
    if not uid_part.isdigit():
        return None
    user_id = int(uid_part)
    if user_id <= 0 or len(sid_part) != 36 or len(secret_part) < 24:
        return None
    try:
        normalized_sid = str(uuid.UUID(sid_part))
    except ValueError:
        return None
    if normalized_sid != sid_part.lower():
        return None
    return user_id, sid_part


def _cookie_security_flags(request: Request | None) -> tuple[bool, str]:
    scheme = getattr(getattr(request, "url", None), "scheme", "")
    headers = getattr(request, "headers", {}) if request is not None else {}
    forwarded_proto = str(headers.get("x-forwarded-proto", "")).split(",")[0].strip().lower()
    use_secure = bool(
        settings.is_production_like
        or settings.force_https
        or scheme == "https"
        or forwarded_proto == "https"
    )
    return use_secure, ("none" if use_secure else "lax")


def _allowed_browser_origins(request: Request) -> set[str]:
    origins = {
        item.strip().rstrip("/").lower()
        for item in settings.cors_origins.split(",")
        if item.strip() and item.strip() != "*"
    }
    origins.add("https://onecore-digital-hub.vercel.app")
    if request.url.scheme and request.url.netloc:
        origins.add(f"{request.url.scheme}://{request.url.netloc}".lower())
    return origins


def validate_csrf_and_origin(request: Request, *, require_double_submit: bool = True) -> None:
    """Enforce Origin allowlisting and double-submit CSRF checks on cookie endpoints."""
    allowed = _allowed_browser_origins(request)
    origin = request.headers.get("origin", "").strip().rstrip("/").lower()
    referer = request.headers.get("referer", "").strip()
    if origin:
        if origin not in allowed:
            raise HTTPException(status_code=403, detail="Untrusted request origin")
    elif referer:
        parsed = urlsplit(referer)
        referer_origin = f"{parsed.scheme}://{parsed.netloc}".lower() if parsed.scheme and parsed.netloc else ""
        if not referer_origin or referer_origin not in allowed:
            raise HTTPException(status_code=403, detail="Untrusted request referer")
    elif settings.is_production_like:
        raise HTTPException(status_code=403, detail="Origin header is required")

    if require_double_submit:
        cookie_csrf = request.cookies.get(CSRF_COOKIE_NAME, "").strip()
        header_csrf = request.headers.get(CSRF_HEADER_NAME, "").strip()
        if (
            len(cookie_csrf) < 16
            or len(header_csrf) < 16
            or not secrets.compare_digest(cookie_csrf, header_csrf)
        ):
            raise HTTPException(status_code=403, detail="CSRF validation failed")


def attach_session_cookies(
    response: Response | None,
    request: Request | None,
    refresh_token: str | None,
    csrf_token: str | None = None,
) -> str | None:
    """Set HttpOnly refresh cookie and matching CSRF cookie when HTTP response is active."""
    if response is None or not refresh_token:
        return None
    use_secure, samesite = _cookie_security_flags(request)
    max_age = max(1, int(settings.refresh_token_expire_days)) * 86400
    csrf = csrf_token or secrets.token_urlsafe(24)
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=refresh_token,
        max_age=max_age,
        path=AUTH_COOKIE_PATH,
        httponly=True,
        secure=use_secure,
        samesite=samesite,
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf,
        max_age=max_age,
        path=AUTH_COOKIE_PATH,
        httponly=False,
        secure=use_secure,
        samesite=samesite,
    )
    return csrf


def ensure_csrf_cookie(response: Response | None, request: Request) -> str:
    """Return existing CSRF cookie or issue a fresh cookie scoped to auth routes."""
    existing = request.cookies.get(CSRF_COOKIE_NAME, "").strip()
    csrf = existing if len(existing) >= 16 else secrets.token_urlsafe(24)
    if response is not None and csrf != existing:
        use_secure, samesite = _cookie_security_flags(request)
        max_age = max(1, int(settings.refresh_token_expire_days)) * 86400
        response.set_cookie(
            key=CSRF_COOKIE_NAME,
            value=csrf,
            max_age=max_age,
            path=AUTH_COOKIE_PATH,
            httponly=False,
            secure=use_secure,
            samesite=samesite,
        )
    return csrf


def clear_session_cookies(response: Response | None, request: Request | None) -> None:
    """Clear refresh and CSRF cookies cleanly across HTTP and HTTPS configurations."""
    if response is None:
        return
    use_secure, samesite = _cookie_security_flags(request)
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        path=AUTH_COOKIE_PATH,
        secure=use_secure,
        samesite=samesite,
        httponly=True,
    )
    response.delete_cookie(
        key=CSRF_COOKIE_NAME,
        path=AUTH_COOKIE_PATH,
        secure=use_secure,
        samesite=samesite,
        httponly=False,
    )


def create_user_session(
    db: Session,
    user: User,
    request=None,
    *,
    auth_method: str,
    mfa_verified: bool = False,
) -> UserSession:
    """Persist a user-owned session before its signed token is returned.

    Only the verified user identity is used for the session RLS context. Raw
    IP addresses and bearer tokens are deliberately not stored.
    """
    method = str(auth_method or "").strip().lower()
    if method not in ALLOWED_AUTH_METHODS:
        raise ValueError("Unsupported authentication method")
    set_verified_user_context(db, user.id)
    now = _now()
    lifetime = max(1, int(settings.access_token_expire_minutes))
    refresh_days = max(1, int(settings.refresh_token_expire_days))
    session_id = str(uuid.uuid4())
    raw_refresh = _format_refresh_token(user.id, session_id)
    headers = getattr(request, "headers", {}) if request is not None else {}
    device_name = " ".join(str(headers.get("x-onecore-device-name", "")).split())[:120]
    user_agent = " ".join(str(headers.get("user-agent", "")).split())[:512]
    row = UserSession(
        id=session_id,
        user_id=user.id,
        auth_version=int(user.auth_version or 0),
        auth_method=method,
        mfa_verified=bool(mfa_verified),
        device_name=device_name,
        user_agent=user_agent,
        created_at=now,
        last_seen_at=now,
        expires_at=now + timedelta(minutes=lifetime),
        refresh_token_hash=_hash_token(raw_refresh),
        previous_refresh_token_hash=None,
        refresh_expires_at=now + timedelta(days=refresh_days),
        refresh_rotated_at=now,
    )
    db.add(row)
    db.add(AuditEvent(
        actor_user_id=user.id,
        organization_id=None,
        action="auth.session.created",
        resource_type="user_session",
        resource_id=row.id,
        detail=f"method={method};mfa_verified={str(bool(mfa_verified)).lower()}",
    ))
    db.flush()
    # Attach transient raw refresh token onto db.info for the active HTTP response;
    # never persist raw refresh tokens in database columns or logs.
    db.info["onecore_pending_refresh_token"] = raw_refresh
    return row


def issue_cookies_for_created_session(
    db: Session,
    response: Response | None,
    request: Request | None,
) -> str | None:
    raw_refresh = db.info.pop("onecore_pending_refresh_token", None)
    if not raw_refresh:
        return None
    return attach_session_cookies(response, request, raw_refresh)


def rotate_refresh_session(
    db: Session,
    raw_refresh_token: str | None,
    request: Request,
    response: Response,
) -> dict:
    """Validate and rotate a single-use HttpOnly refresh token into a fresh access token."""
    parsed = _parse_refresh_token(raw_refresh_token)
    if not parsed:
        clear_session_cookies(response, request)
        raise HTTPException(status_code=401, detail="Invalid or expired session refresh credential")
    user_id, session_id = parsed
    set_verified_user_context(db, user_id)

    now = _now()
    row = db.query(UserSession).filter_by(id=session_id, user_id=user_id).with_for_update().first()
    if not row or row.revoked_at is not None:
        clear_session_cookies(response, request)
        raise HTTPException(status_code=401, detail="Session has been revoked or expired")

    user = db.get(User, user_id)
    if not user or not user.is_active or int(row.auth_version) != int(user.auth_version or 0):
        row.revoked_at = now
        row.revoked_reason = "account_or_version_invalid"
        row.refresh_token_hash = None
        db.commit()
        clear_session_cookies(response, request)
        raise HTTPException(status_code=401, detail="Invalid or expired session credentials")

    incoming_hash = _hash_token(raw_refresh_token.strip())
    if row.refresh_token_hash and secrets.compare_digest(row.refresh_token_hash, incoming_hash):
        pass
    elif row.previous_refresh_token_hash and secrets.compare_digest(row.previous_refresh_token_hash, incoming_hash):
        # Refresh token reuse indicates theft or replay of an already-rotated cookie.
        row.revoked_at = now
        row.revoked_reason = "refresh_token_reuse_detected"
        row.refresh_token_hash = None
        row.previous_refresh_token_hash = None
        db.add(AuditEvent(
            actor_user_id=user.id,
            organization_id=None,
            action="auth.session.refresh_reuse_detected",
            resource_type="user_session",
            resource_id=row.id,
            detail="Rotated refresh token was replayed; session revoked",
        ))
        db.commit()
        clear_session_cookies(response, request)
        raise HTTPException(status_code=401, detail="Session refresh reuse detected; sign in again")
    else:
        clear_session_cookies(response, request)
        raise HTTPException(status_code=401, detail="Invalid or expired session refresh credential")

    if not row.refresh_expires_at or _utc(row.refresh_expires_at) <= now:
        row.revoked_at = now
        row.revoked_reason = "refresh_expired"
        row.refresh_token_hash = None
        db.commit()
        clear_session_cookies(response, request)
        raise HTTPException(status_code=401, detail="Session expired; sign in again")

    requires_mfa = (
        platform_role_requires_mfa(user.platform_role)
        or organization_requires_mfa(db, user.id)
    )
    if requires_mfa and not row.mfa_verified:
        row.revoked_at = now
        row.revoked_reason = "mfa_required"
        row.refresh_token_hash = None
        db.add(AuditEvent(
            actor_user_id=user.id,
            organization_id=None,
            action="auth.session.mfa_enforcement_revoked",
            resource_type="user_session",
            resource_id=row.id,
            detail="MFA policy requires verified second factor before refreshing session",
        ))
        db.commit()
        clear_session_cookies(response, request)
        raise HTTPException(
            status_code=403,
            detail="Multi-factor authentication is required. Sign in again to verify your second factor.",
        )

    new_refresh = _format_refresh_token(user.id, row.id)
    access_lifetime = max(1, int(settings.access_token_expire_minutes))
    refresh_cap = _utc(row.refresh_expires_at)
    new_expires_at = min(refresh_cap, now + timedelta(minutes=access_lifetime))

    row.previous_refresh_token_hash = incoming_hash
    row.refresh_token_hash = _hash_token(new_refresh)
    row.refresh_rotated_at = now
    row.last_seen_at = now
    row.expires_at = new_expires_at

    db.add(AuditEvent(
        actor_user_id=user.id,
        organization_id=None,
        action="auth.session.refreshed",
        resource_type="user_session",
        resource_id=row.id,
        detail=f"mfa_verified={str(bool(row.mfa_verified)).lower()}",
    ))
    db.commit()

    csrf_token = attach_session_cookies(response, request, new_refresh)
    access_token = create_access_token(
        user.id,
        int(user.auth_version or 0),
        mfa_verified=bool(row.mfa_verified),
        session_id=row.id,
        expires_at=new_expires_at,
    )
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "mfa_verified": bool(row.mfa_verified),
        "expires_at": new_expires_at.isoformat(),
        "csrf_token": csrf_token,
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "platform_role": user.platform_role,
        },
    }


def logout_session_by_request(
    db: Session,
    *,
    bearer_user_id: int | None,
    bearer_session_id: str | None,
    raw_refresh_token: str | None,
    request: Request,
    response: Response,
) -> dict:
    """Revoke the current UserSession via Bearer or refresh cookie and clear cookies."""
    now = _now()
    user_id = bearer_user_id
    session_id = bearer_session_id

    if not session_id and raw_refresh_token:
        parsed = _parse_refresh_token(raw_refresh_token)
        if parsed:
            user_id, session_id = parsed

    if user_id and session_id:
        set_verified_user_context(db, user_id)
        row = db.query(UserSession).filter_by(id=session_id, user_id=user_id).with_for_update().first()
        if row and row.revoked_at is None:
            row.revoked_at = now
            row.revoked_reason = "user_logged_out"
            row.refresh_token_hash = None
            row.previous_refresh_token_hash = None
            db.add(AuditEvent(
                actor_user_id=user_id,
                organization_id=None,
                action="auth.session.logged_out",
                resource_type="user_session",
                resource_id=row.id,
                detail="explicit_logout",
            ))
            db.commit()

    clear_session_cookies(response, request)
    return {"status": "logged_out"}
