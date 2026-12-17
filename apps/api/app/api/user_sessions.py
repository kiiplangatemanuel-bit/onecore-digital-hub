"""Authenticated account session inventory, cookie refresh rotation, and logout."""
from datetime import datetime, timezone
import jwt

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.identity_models import UserSession
from app.core.models import AuditEvent, User
from app.core.security import current_user, set_verified_user_context
from app.services.user_sessions import (
    REFRESH_COOKIE_NAME,
    ensure_csrf_cookie,
    logout_session_by_request,
    rotate_refresh_session,
    validate_csrf_and_origin,
)


router = APIRouter(prefix="/api/v1/auth/sessions", tags=["authentication"])
session_auth_router = APIRouter(prefix="/api/v1/auth", tags=["authentication"])


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def _session_view(row: UserSession, current_session_id: str | None, auth_version: int) -> dict:
    return {
        "id": row.id,
        "device_name": row.device_name,
        "user_agent": row.user_agent,
        "auth_method": row.auth_method,
        "mfa_verified": bool(row.mfa_verified),
        "created_at": _utc(row.created_at).isoformat(),
        "last_seen_at": _utc(row.last_seen_at).isoformat(),
        "expires_at": _utc(row.expires_at).isoformat(),
        "revoked_at": _utc(row.revoked_at).isoformat() if row.revoked_at else None,
        "revoked_reason": row.revoked_reason,
        "invalidated_by_auth_version": row.auth_version != auth_version,
        "current": row.id == current_session_id,
    }


@session_auth_router.get("/session/csrf")
def get_session_csrf(request: Request, response: Response):
    validate_csrf_and_origin(request, require_double_submit=False)
    csrf_token = ensure_csrf_cookie(response, request)
    return {
        "csrf_token": csrf_token,
        "has_refresh_cookie": bool(request.cookies.get(REFRESH_COOKIE_NAME)),
    }


@session_auth_router.post("/refresh")
def refresh_access_token(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    validate_csrf_and_origin(request, require_double_submit=True)
    raw_refresh = request.cookies.get(REFRESH_COOKIE_NAME)
    return rotate_refresh_session(db, raw_refresh, request, response)


@session_auth_router.post("/logout")
def logout_current_session(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    bearer_user_id: int | None = None
    bearer_session_id: str | None = None
    auth_header = request.headers.get("authorization", "").strip()
    if auth_header.lower().startswith("bearer "):
        raw_jwt = auth_header.split(" ", 1)[1].strip()
        try:
            payload = jwt.decode(
                raw_jwt,
                settings.secret_key,
                algorithms=["HS256"],
                issuer="onecore-api",
                options={"verify_exp": False},
            )
            uid = int(payload.get("sub", "0"))
            sid = payload.get("sid")
            if uid > 0 and isinstance(sid, str) and len(sid) == 36:
                set_verified_user_context(db, uid)
                user = db.get(User, uid)
                if user and int(user.auth_version or 0) == int(payload.get("ver", -1)):
                    bearer_user_id = uid
                    bearer_session_id = sid
        except (jwt.InvalidTokenError, ValueError):
            pass

    if bearer_session_id is None:
        # Cookie-only logout must satisfy Origin + double-submit CSRF validation.
        validate_csrf_and_origin(request, require_double_submit=True)

    return logout_session_by_request(
        db,
        bearer_user_id=bearer_user_id,
        bearer_session_id=bearer_session_id,
        raw_refresh_token=request.cookies.get(REFRESH_COOKIE_NAME),
        request=request,
        response=response,
    )


@router.get("")
def list_user_sessions(user: User = Depends(current_user), db: Session = Depends(get_db)):
    current_session_id = db.info.get("onecore_session_id")
    rows = db.query(UserSession).filter_by(user_id=user.id).order_by(
        UserSession.created_at.desc()
    ).limit(50).all()
    return {
        "sessions": [_session_view(row, current_session_id, int(user.auth_version or 0)) for row in rows],
        "current_session_id": current_session_id,
        "legacy_session": current_session_id is None,
    }


@router.post("/revoke-others")
def revoke_other_sessions(user: User = Depends(current_user), db: Session = Depends(get_db)):
    current_session_id = db.info.get("onecore_session_id")
    if not current_session_id:
        raise HTTPException(
            409,
            "This sign-in predates device tracking. Sign in again before revoking other sessions.",
        )
    now = _now()
    rows = db.query(UserSession).filter(
        UserSession.user_id == user.id,
        UserSession.id != current_session_id,
        UserSession.revoked_at.is_(None),
        UserSession.expires_at > now,
    ).with_for_update().all()
    for row in rows:
        row.revoked_at = now
        row.revoked_reason = "user_revoked_other_sessions"
        row.refresh_token_hash = None
        row.previous_refresh_token_hash = None
    db.add(AuditEvent(
        actor_user_id=user.id,
        organization_id=None,
        action="auth.sessions.other_sessions_revoked",
        resource_type="user",
        resource_id=str(user.id),
        detail=f"revoked_count={len(rows)}",
    ))
    db.commit()
    return {"status": "revoked", "revoked_count": len(rows), "current_session_id": current_session_id}


@router.delete("/{session_id}")
def revoke_user_session(
    session_id: str,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    row = db.query(UserSession).filter_by(id=session_id, user_id=user.id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Session not found")
    current_session_id = db.info.get("onecore_session_id")
    if row.revoked_at is None:
        row.revoked_at = _now()
        row.revoked_reason = "user_revoked_session"
        row.refresh_token_hash = None
        row.previous_refresh_token_hash = None
        db.add(AuditEvent(
            actor_user_id=user.id,
            organization_id=None,
            action="auth.session.revoked",
            resource_type="user_session",
            resource_id=row.id,
            detail="user_requested",
        ))
        db.commit()
    return {"status": "revoked", "current_session": row.id == current_session_id}
