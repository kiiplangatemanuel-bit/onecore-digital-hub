import hashlib
import logging
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.models import AuditEvent, Branch, EmailVerification, Membership, Organization, OrganizationInvitation, PasswordResetToken, PortalAuthorizationCode, PortalWorkflowRecord, User
from app.core.identity_models import IdentityEmailDelivery, UserSession
from app.core.schemas import ApplicantRegistrationIn, EmailVerificationIn, OrganizationRegistrationIn, PasswordResetRequestIn, PasswordResetConfirmIn
from app.core.security import hash_password, set_verified_user_context
from app.services.identity_email import queue_password_reset_email, queue_verification_email

router = APIRouter(prefix="/api/v1/auth", tags=["authentication"])
logger = logging.getLogger(__name__)


class PartnerRegistrationIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    organization_name: str = Field(min_length=2, max_length=180)
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    partner_type: str = Field(pattern=r"^(referral|reseller|implementation|integration|technology)$")
    website: str | None = Field(default=None, max_length=2048)
    overview: str = Field(min_length=30, max_length=4000)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class InvitedRegistrationIn(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    full_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=12, max_length=128)


@router.post("/register-invited", status_code=202)
def register_invited_user(payload: InvitedRegistrationIn, db: Session = Depends(get_db)):
    """Create an inactive account and tenant membership from a verified invitation."""
    invitation_hash = _token_hash(payload.token)
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT set_config('app.invitation_token_hash', :token_hash, true)"), {"token_hash": invitation_hash})
    invitation = db.query(OrganizationInvitation).filter_by(
        token_hash=invitation_hash
    ).with_for_update().first()
    now = datetime.now(timezone.utc)
    if not invitation or invitation.accepted_at or invitation.revoked_at:
        raise HTTPException(404, "Invitation is invalid or no longer active.")
    expiry = invitation.expires_at if invitation.expires_at.tzinfo else invitation.expires_at.replace(tzinfo=timezone.utc)
    if expiry <= now:
        raise HTTPException(410, "Invitation has expired. Ask your organization administrator to resend it.")
    # Bind the recorded inviter so tenant RLS can authorize reading the organization
    # and inserting the role granted by this single-use invitation.
    set_verified_user_context(db, invitation.created_by)
    email = invitation.email.strip().lower()
    if db.query(User).filter(func.lower(User.email) == email).first():
        raise HTTPException(409, "An account with this email already exists. Sign in and accept the invitation instead.")
    organization = db.get(Organization, invitation.organization_id)
    if not organization or not organization.is_active:
        raise HTTPException(404, "The invited organization is no longer available.")
    raw_token = secrets.token_urlsafe(36)
    verification_expires = now + timedelta(hours=24)
    user = User(email=email, full_name=payload.full_name.strip(), phone="",
        password_hash=hash_password(payload.password), is_active=False, platform_role="customer")
    try:
        db.add(user)
        db.flush()
        # The invitation creator is the trusted actor authorizing membership insertion.
        # RLS verifies that actor remains an active organization administrator.
        set_verified_user_context(db, invitation.created_by)
        if invitation.branch_scope != "*":
            expected_ids = {part.strip() for part in invitation.branch_scope.split(",")}
            allowed_ids = {row[0] for row in db.query(Branch.id).filter(
                Branch.organization_id == invitation.organization_id,
                Branch.is_active.is_(True),
                Branch.id.in_(expected_ids),
            ).all()}
            if allowed_ids != expected_ids:
                raise HTTPException(409, "The invitation references a branch that is no longer active.")
        if invitation.role == "org_admin":
            raise HTTPException(403, "Organization administrator access must be provisioned by an authorized platform administrator.")
        db.add(Membership(user_id=user.id, organization_id=invitation.organization_id,
            role=invitation.role, branch_scope=invitation.branch_scope, is_active=True))
        db.flush()
        set_verified_user_context(db, user.id)
        # Keep the invitation pending until the new user verifies email and signs in.
        verification_hash = _token_hash(raw_token)
        db.add(EmailVerification(user_id=user.id, token_hash=verification_hash, expires_at=verification_expires))
        queue_verification_email(db, user_id=user.id, email=email, full_name=user.full_name,
            token=raw_token, token_hash=verification_hash, expires_at=verification_expires)
        db.add(AuditEvent(actor_user_id=user.id, organization_id=invitation.organization_id,
            action="organization.invitation_registration.requested",
            resource_type="organization_invitation", resource_id=str(invitation.id)))
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "An account with this email already exists.")
    except RuntimeError as exc:
        db.rollback()
        raise HTTPException(503, "Verification email delivery is not configured. Please try again later.") from exc
    return {"status": "verification_required",
        "message": "Your account is created. Verify your email within 24 hours, then sign in to access your organization.",
        "organization": organization.name}


@router.post("/register-applicant", status_code=202)
def register_applicant(payload: ApplicantRegistrationIn, db: Session = Depends(get_db)):
    """Create a standalone job-seeker identity without creating a customer organization."""
    email = str(payload.email).strip().lower()
    if db.query(User).filter(func.lower(User.email) == email).first():
        raise HTTPException(409, "An account with this email already exists. Sign in or contact support.")
    token = secrets.token_urlsafe(36)
    user = User(
        email=email, full_name=payload.full_name.strip(), phone="",
        password_hash=hash_password(payload.password), is_active=False,
        platform_role="customer",
    )
    try:
        db.add(user)
        db.flush()
        set_verified_user_context(db, user.id)
        expires_at = datetime.now(timezone.utc) + timedelta(hours=24)
        token_hash = _token_hash(token)
        db.add(EmailVerification(user_id=user.id, token_hash=token_hash, expires_at=expires_at))
        queue_verification_email(
            db, user_id=user.id, email=email, full_name=user.full_name,
            token=token, token_hash=token_hash, expires_at=expires_at,
        )
        db.add(AuditEvent(
            actor_user_id=user.id, action="careers.applicant_registration.requested",
            resource_type="user", resource_id=str(user.id),
        ))
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "An account with this email already exists.")
    except RuntimeError as exc:
        db.rollback()
        raise HTTPException(503, "Verification email delivery is not configured. Please try again later.") from exc
    return {
        "status": "verification_required",
        "message": "Check your email to verify your applicant account before signing in.",
    }



@router.post("/register-partner", status_code=202)
def register_partner(payload: PartnerRegistrationIn, db: Session = Depends(get_db)):
    """Create a standalone partner identity and private application pending review."""
    email = str(payload.email).strip().lower()
    if db.query(User).filter(func.lower(User.email) == email).first():
        raise HTTPException(409, "An account with this email already exists. Sign in or contact support.")
    token = secrets.token_urlsafe(36)
    user = User(
        email=email, full_name=payload.full_name.strip(), phone="",
        password_hash=hash_password(payload.password), is_active=False,
        platform_role="customer",
    )
    try:
        db.add(user)
        db.flush()
        set_verified_user_context(db, user.id)
        application = PortalWorkflowRecord(
            portal_key="partners",
            record_type="partner_profile",
            organization_id=None,
            owner_user_id=user.id,
            visibility="private",
            status="submitted",
            payload={
                "contact_name": payload.full_name.strip(),
                "organization_name": payload.organization_name.strip(),
                "email": email,
                "partner_type": payload.partner_type,
                "website": payload.website.strip() if payload.website else "",
                "overview": payload.overview.strip(),
            },
        )
        db.add(application)
        db.flush()
        expires_at = datetime.now(timezone.utc) + timedelta(hours=24)
        token_hash = _token_hash(token)
        db.add(EmailVerification(user_id=user.id, token_hash=token_hash, expires_at=expires_at))
        queue_verification_email(
            db, user_id=user.id, email=email, full_name=user.full_name,
            token=token, token_hash=token_hash, expires_at=expires_at,
        )
        db.add(AuditEvent(
            actor_user_id=user.id,
            action="partners.application.submitted",
            resource_type="portal_workflow_record",
            resource_id=str(application.id),
            detail="Partner application submitted for review.",
        ))
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "An account with this email already exists.")
    except RuntimeError as exc:
        db.rollback()
        raise HTTPException(503, "Verification email delivery is not configured. Please try again later.") from exc
    return {
        "status": "verification_required",
        "message": "Verify your email to activate your partner applicant account. Your partnership application will then be reviewed.",
    }


@router.post("/register-organization", status_code=202)
def register_organization(payload: OrganizationRegistrationIn, db: Session = Depends(get_db)):
    email = str(payload.email).lower()
    if db.query(User).filter(func.lower(User.email) == email).first():
        raise HTTPException(409, "An account with this email already exists. Sign in or contact support.")
    if db.query(Organization).filter(Organization.slug == payload.organization_slug).first():
        raise HTTPException(409, "Organization URL is already in use. Choose another slug.")

    token = secrets.token_urlsafe(36)
    user = User(
        email=email, full_name=payload.full_name.strip(), phone=payload.phone.strip(),
        password_hash=hash_password(payload.password), is_active=False,
        platform_role="customer",
    )
    organization = Organization(
        name=payload.organization_name.strip(), slug=payload.organization_slug,
        industry=payload.industry, country=payload.country, currency=payload.currency,
        timezone=payload.timezone, is_active=True,
    )
    try:
        db.add(user)
        db.add(organization)
        db.flush()
        # The user ID is assigned by the database during flush; persist it as
        # the organization owner before the RLS-protected first membership insert.
        organization.owner_user_id = user.id
        db.flush()
        set_verified_user_context(db, user.id)
        db.add(Membership(
            user_id=user.id, organization_id=organization.id,
            role="org_admin", branch_scope="*", is_active=True,
        ))
        # The audit_events INSERT RLS policy verifies this user's active
        # organization membership. Flush it before adding the audit event so
        # the policy can see the membership row in this transaction.
        db.flush()
        verification_expires_at = datetime.now(timezone.utc) + timedelta(hours=24)
        verification_token_hash = _token_hash(token)
        db.add(EmailVerification(
            user_id=user.id, token_hash=verification_token_hash,
            expires_at=verification_expires_at,
        ))
        queue_verification_email(
            db,
            user_id=user.id,
            email=email,
            full_name=payload.full_name,
            token=token,
            token_hash=verification_token_hash,
            expires_at=verification_expires_at,
        )
        db.add(AuditEvent(
            actor_user_id=user.id, organization_id=organization.id,
            action="organization.registration.requested",
            resource_type="organization", resource_id=str(organization.id),
        ))
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "An account or organization with these details already exists.")
    except RuntimeError as exc:
        db.rollback()
        raise HTTPException(503, "Verification email delivery is not configured. Please try again later.") from exc

    return {
        "status": "verification_required",
        "message": "Check your email to verify your account before signing in.",
        "organization": {"name": organization.name, "slug": organization.slug},
    }


@router.post("/verify-email")
def verify_email(payload: EmailVerificationIn, db: Session = Depends(get_db)):
    verification = db.query(EmailVerification).filter_by(
        token_hash=_token_hash(payload.token)
    ).with_for_update().first()
    if not verification or verification.consumed_at is not None:
        raise HTTPException(400, "Verification link is invalid or has already been used.")
    expires_at = verification.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= datetime.now(timezone.utc):
        raise HTTPException(400, "Verification link has expired. Contact support for a new link.")
    user = db.get(User, verification.user_id)
    if not user:
        raise HTTPException(400, "Verification account could not be found.")
    set_verified_user_context(db, user.id)
    user.is_active = True
    verification.consumed_at = datetime.now(timezone.utc)
    db.query(IdentityEmailDelivery).filter(
        IdentityEmailDelivery.user_id == user.id,
        IdentityEmailDelivery.purpose == "email_verification",
        IdentityEmailDelivery.status.in_(["pending", "sending"]),
    ).update(
        {
            IdentityEmailDelivery.status: "cancelled",
            IdentityEmailDelivery.last_error: "token_consumed",
            IdentityEmailDelivery.updated_at: datetime.now(timezone.utc),
        },
        synchronize_session=False,
    )
    membership = db.query(Membership).filter_by(user_id=user.id, is_active=True).first()
    db.add(AuditEvent(
        actor_user_id=user.id,
        organization_id=membership.organization_id if membership else None,
        action="account.email_verified", resource_type="user", resource_id=str(user.id),
    ))
    db.commit()
    return {"status": "verified", "message": "Email verified. You can now sign in to OneCore."}



@router.post("/password-reset/request", status_code=202)
def request_password_reset(payload: PasswordResetRequestIn, db: Session = Depends(get_db)):
    """Return the same response for existing and unknown accounts."""
    generic_response = {
        "status": "accepted",
        "message": "If an active OneCore account matches that email, a password reset link will be sent.",
    }
    email = str(payload.email).strip().lower()
    user = db.query(User).filter(
        func.lower(User.email) == email,
        User.is_active.is_(True),
    ).first()
    if not user:
        return generic_response

    now = datetime.now(timezone.utc)
    raw_token = secrets.token_urlsafe(36)
    token_hash = _token_hash(raw_token)
    expires_at = now + timedelta(minutes=30)
    try:
        set_verified_user_context(db, user.id)
        db.query(PasswordResetToken).filter(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.consumed_at.is_(None),
        ).update(
            {PasswordResetToken.consumed_at: now},
            synchronize_session=False,
        )
        db.query(IdentityEmailDelivery).filter(
            IdentityEmailDelivery.user_id == user.id,
            IdentityEmailDelivery.purpose == "password_reset",
            IdentityEmailDelivery.status.in_(["pending", "sending"]),
        ).update(
            {
                IdentityEmailDelivery.status: "cancelled",
                IdentityEmailDelivery.last_error: "superseded",
                IdentityEmailDelivery.updated_at: now,
            },
            synchronize_session=False,
        )
        db.add(PasswordResetToken(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=expires_at,
        ))
        db.add(AuditEvent(
            actor_user_id=user.id,
            action="account.password_reset.requested",
            resource_type="user",
            resource_id=str(user.id),
        ))
        queue_password_reset_email(
            db,
            user_id=user.id,
            email=user.email,
            full_name=user.full_name,
            token=raw_token,
            token_hash=token_hash,
            expires_at=expires_at,
        )
        db.commit()
    except RuntimeError as exc:
        db.rollback()
        logger.warning(
            "Password reset email could not be queued for user id %s (%s)",
            user.id,
            type(exc).__name__,
        )
    return generic_response


@router.post("/password-reset/confirm")
def confirm_password_reset(payload: PasswordResetConfirmIn, db: Session = Depends(get_db)):
    row = db.query(PasswordResetToken).filter_by(
        token_hash=_token_hash(payload.token)
    ).with_for_update().first()
    now = datetime.now(timezone.utc)
    if not row or row.consumed_at is not None:
        raise HTTPException(400, "Password reset link is invalid or has expired.")
    expires_at = row.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        raise HTTPException(400, "Password reset link is invalid or has expired.")
    user = db.get(User, row.user_id)
    if not user or not user.is_active:
        raise HTTPException(400, "Password reset link is invalid or has expired.")

    set_verified_user_context(db, user.id)
    user.password_hash = hash_password(payload.new_password)
    user.auth_version = int(user.auth_version or 0) + 1
    row.consumed_at = now
    db.query(UserSession).filter(
        UserSession.user_id == user.id,
        UserSession.revoked_at.is_(None),
    ).update(
        {UserSession.revoked_at: now, UserSession.revoked_reason: "password_reset"},
        synchronize_session=False,
    )
    db.query(PortalAuthorizationCode).filter(
        PortalAuthorizationCode.user_id == user.id,
        PortalAuthorizationCode.consumed_at.is_(None),
    ).update(
        {PortalAuthorizationCode.consumed_at: now},
        synchronize_session=False,
    )
    db.query(PasswordResetToken).filter(
        PasswordResetToken.user_id == user.id,
        PasswordResetToken.id != row.id,
        PasswordResetToken.consumed_at.is_(None),
    ).update(
        {PasswordResetToken.consumed_at: now},
        synchronize_session=False,
    )
    db.query(IdentityEmailDelivery).filter(
        IdentityEmailDelivery.user_id == user.id,
        IdentityEmailDelivery.purpose == "password_reset",
        IdentityEmailDelivery.status.in_(["pending", "sending"]),
    ).update(
        {
            IdentityEmailDelivery.status: "cancelled",
            IdentityEmailDelivery.last_error: "token_consumed",
            IdentityEmailDelivery.updated_at: now,
        },
        synchronize_session=False,
    )
    db.add(AuditEvent(
        actor_user_id=user.id,
        action="account.password_reset.completed",
        resource_type="user",
        resource_id=str(user.id),
    ))
    db.commit()
    return {"status": "password_reset", "message": "Password updated. Sign in again with your new password."}
