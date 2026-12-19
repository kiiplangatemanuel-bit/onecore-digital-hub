"""Tenant-safe authenticated workflows for OneCore's public application suite.

This API intentionally keeps public discovery separate from authenticated write APIs.
Every organization record is selected through an active membership; confidential trust
and applicant records are always private to their owner.
"""
from datetime import date, datetime, timedelta, timezone
import hashlib
import secrets
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import AuditEvent, Membership, Organization, OrganizationInvitation, PortalWorkflowRecord, StatusAlertDelivery, User
from app.core.security import current_user, set_status_alert_fanout_context

router = APIRouter(prefix="/api/v1/portals", tags=["public portals"])

PORTALS = {"status", "developers", "docs", "community", "trust", "events", "careers", "partners"}
PUBLIC_TYPES = {
    "status": {"incident"},
    "developers": {"api_guide", "example"},
    "docs": {"guide"},
    "community": {"announcement", "public_post"},
    "trust": {"security_policy", "compliance_disclosure"},
    "events": {"event", "announcement"},
    "careers": {"vacancy", "company_information"},
    "partners": {"opportunity", "partner_information"},
}
PERSONAL_TYPES = {
    ("status", "alert_subscription"), ("status", "notification_preference"),
    ("trust", "security_report"), ("careers", "applicant_profile"), ("careers", "application"),
    ("events", "registration"), ("events", "booking"), ("community", "profile"),
    ("partners", "partner_profile"),
}
ALLOWED_TYPES = {
    "status": {"alert_subscription", "notification_preference", "incident"},
    "developers": {"application", "webhook", "sandbox_environment"},
    "docs": {"organization_guide"},
    "community": {"post", "comment", "group", "profile"},
    "trust": {"security_report"},
    "events": {"registration", "booking", "attendance"},
    "careers": {"applicant_profile", "application"},
    "partners": {"partner_profile", "referral", "lead", "agreement", "partner_resource", "commission", "payout"},
}
REQUIRED_FIELDS = {
    ("status", "alert_subscription"): {"service"},
    ("status", "notification_preference"): {"channel"},
    ("developers", "application"): {"name"},
    ("developers", "webhook"): {"name", "endpoint_url", "events"},
    ("developers", "sandbox_environment"): {"name"},
    ("docs", "organization_guide"): {"title", "body"},
    ("community", "post"): {"title", "body"},
    ("community", "comment"): {"post_id", "body"},
    ("community", "group"): {"name"},
    ("community", "profile"): {"display_name"},
    ("trust", "security_report"): {"title", "description", "severity"},
    ("events", "registration"): {"event_id"},
    ("events", "booking"): {"event_id"},
    ("events", "attendance"): {"event_id", "attendee_user_id"},
    ("careers", "applicant_profile"): {"full_name", "email"},
    ("careers", "application"): {"vacancy_id", "cover_letter"},
    ("partners", "partner_profile"): {"organization_name"},
    ("partners", "referral"): {"company_name", "contact_email"},
    ("partners", "lead"): {"company_name", "contact_email"},
    ("partners", "agreement"): {"title"},
    ("partners", "partner_resource"): {"title", "body"},
    ("partners", "payout"): {"amount_minor", "currency", "bank_account_reference"},
}
WRITE_ROLES = {
    "developers": {"org_admin", "developer", "manager"},
    "docs": {"org_admin", "manager", "school_admin", "teacher"},
    "community": {"org_admin", "branch_admin", "manager", "staff", "teacher"},
    "events": {"org_admin", "event_manager", "manager"},
    "partners": {"org_admin", "partner_manager", "partner_staff", "manager"},
}
MANAGER_ONLY = {
    ("developers", "application"), ("developers", "webhook"),
    ("developers", "sandbox_environment"), ("docs", "organization_guide"),
    ("community", "group"), ("events", "attendance"),
    ("partners", "partner_profile"), ("partners", "agreement"), ("partners", "partner_resource"), ("partners", "commission"),
}
STATUS_TRANSITIONS = {
    ("status", "alert_subscription"): {
        "active": {"disabled"}, "disabled": {"active"},
    },
    ("trust", "security_report"): {
        "submitted": {"acknowledged"}, "acknowledged": {"investigating"},
        "investigating": {"resolved"}, "resolved": {"closed"},
    },
    ("careers", "application"): {
        "submitted": {"screening", "rejected", "withdrawn"},
        "screening": {"interview", "rejected", "withdrawn"},
        "interview": {"offer", "rejected", "withdrawn"},
        "offer": {"withdrawn"},
    },
    ("events", "registration"): {
        "registered": {"waitlisted", "cancelled", "attended"},
        "waitlisted": {"registered", "cancelled", "attended"},
    },
    ("events", "booking"): {"booked": {"cancelled", "attended"}},
    ("partners", "partner_profile"): {"submitted": {"under_review", "rejected"}, "under_review": {"approved", "rejected"}, "approved": {"suspended"}, "suspended": {"approved"}},
    ("partners", "lead"): {"new": {"qualified", "rejected"}, "qualified": {"contacted", "rejected"}, "contacted": {"converted", "rejected"}},
    ("partners", "commission"): {"pending_approval": {"approved", "rejected"}, "approved": {"paid"}},
    ("partners", "payout"): {"submitted": {"under_review", "rejected"}, "under_review": {"approved", "rejected"}, "approved": {"paid"}},
    ("partners", "referral"): {
        "submitted": {"accepted", "rejected"}, "accepted": {"converted", "rejected"},
    },
    ("developers", "webhook"): {"active": {"disabled"}},
}


class CareerVacancyCreate(BaseModel):
    payload: dict[str, Any] = Field(min_length=1, max_length=80)


class CareerVacancyPatch(BaseModel):
    payload: dict[str, Any] | None = Field(default=None, max_length=80)
    status: str | None = Field(default=None, pattern=r"^(published|closed|archived)$")


class PortalRecordCreate(BaseModel):
    organization_id: int | None = Field(default=None, gt=0)
    payload: dict[str, Any] = Field(min_length=1, max_length=80)
    visibility: str = Field(default="private", pattern=r"^(private|organization)$")


class PortalRecordUpdate(BaseModel):
    payload: dict[str, Any] | None = Field(default=None, max_length=80)
    status: str | None = Field(default=None, min_length=2, max_length=24)


class PortalPublicContentCreate(BaseModel):
    payload: dict[str, Any] = Field(min_length=1, max_length=80)


def _membership(db: Session, user: User, organization_id: int) -> Membership:
    membership = db.query(Membership).filter_by(
        user_id=user.id, organization_id=organization_id, is_active=True
    ).first()
    if not membership:
        raise HTTPException(404, "Portal record not found")
    return membership


def _validate_recruitment_application_patch(payload: dict, user: User) -> None:
    """Recruiters may update interview workflow metadata, never applicant-submitted data."""
    allowed = {"interview_at", "interviewer_user_id", "interview_notes", "interview_outcome"}
    if user.platform_role not in {"root_superadmin", "recruitment_admin", "ceo"}:
        if set(payload) & allowed:
            raise HTTPException(403, "Only authorized recruitment staff can edit interview metadata")
        return
    unexpected = set(payload) - allowed
    if unexpected:
        raise HTTPException(
            403,
            "Recruitment staff may update interview metadata only; applicant-submitted information is immutable",
        )
    outcome = payload.get("interview_outcome")
    if outcome not in (None, "", "pending", "passed", "failed", "rescheduled", "no_show"):
        raise HTTPException(422, "Unsupported interview outcome")
    notes = payload.get("interview_notes")
    if notes is not None and len(str(notes)) > 12000:
        raise HTTPException(422, "Interview notes exceed the allowed length")


def _can_read(row: PortalWorkflowRecord, user: User, db: Session) -> bool:
    if row.portal_key == "partners" and user.platform_role in {"root_superadmin", "platform_admin"}:
        return True
    if row.organization_id is None:
        if row.owner_user_id == user.id:
            return True
        if row.portal_key == "trust" and user.platform_role in {"root_superadmin", "security_admin"}:
            return True
        if row.portal_key == "careers" and user.platform_role in {"root_superadmin", "recruitment_admin", "ceo"}:
            return True
        if row.portal_key == "partners" and user.platform_role in {"root_superadmin", "platform_admin"}:
            return True
        return False
    membership = db.query(Membership.id).filter_by(
        user_id=user.id, organization_id=row.organization_id, is_active=True
    ).first()
    if not membership:
        return False
    if row.visibility == "private":
        return row.owner_user_id == user.id
    return row.visibility == "organization"


def _can_manage(row: PortalWorkflowRecord, user: User, db: Session) -> bool:
    if row.portal_key == "partners" and user.platform_role in {"root_superadmin", "platform_admin"}:
        return True
    if row.organization_id is None:
        if row.owner_user_id == user.id:
            return not (row.portal_key == "partners" and row.record_type == "partner_profile")
        if row.portal_key == "trust" and user.platform_role in {"root_superadmin", "security_admin"}:
            return True
        if row.portal_key == "careers" and user.platform_role in {"root_superadmin", "recruitment_admin", "ceo"}:
            return True
        if row.portal_key == "partners" and user.platform_role in {"root_superadmin", "platform_admin"}:
            return True
        return False
    membership = db.query(Membership).filter_by(
        user_id=user.id, organization_id=row.organization_id, is_active=True
    ).first()
    if not membership:
        return False
    if row.visibility == "private":
        return row.owner_user_id == user.id
    if row.visibility != "organization":
        return False
    if (row.portal_key, row.record_type) in MANAGER_ONLY:
        return membership.role in {"org_admin", "manager", "school_admin", "partner_manager", "developer", "event_manager"}
    return membership.role in {"org_admin", "manager", "partner_manager", "partner_staff"}


def _queue_status_alert_deliveries(db: Session, incident: PortalWorkflowRecord, event_key: str) -> None:
    """Enqueue one idempotent email per active subscriber in the same DB transaction."""
    payload = incident.payload or {}
    service = str(payload.get("service") or "OneCore").strip()
    title = str(payload.get("title") or "Service incident").strip()
    severity = str(payload.get("severity") or "information").strip()
    summary = str(payload.get("summary") or "").strip()
    set_status_alert_fanout_context(db, incident.id)
    subscriptions = db.query(PortalWorkflowRecord).filter_by(
        portal_key="status", record_type="alert_subscription", status="active"
    ).all()
    channel_preferences = db.query(PortalWorkflowRecord).filter_by(
        portal_key="status", record_type="notification_preference", status="active"
    ).all()
    email_opt_outs = set()
    for preference in channel_preferences:
        preference_payload = preference.payload or {}
        preference_service = str(preference_payload.get("service") or "all").strip().casefold()
        if (
            str(preference_payload.get("channel") or "").strip().casefold() == "email"
            and preference_payload.get("enabled") is False
            and preference_service in {"*", "all", service.casefold()}
        ):
            email_opt_outs.add(preference.owner_user_id)
    queued_users = set()
    for subscription in subscriptions:
        if subscription.owner_user_id in queued_users:
            continue
        preferences = subscription.payload or {}
        subscribed_service = str(preferences.get("service") or "").strip().casefold()
        if subscribed_service not in {"*", "all", service.casefold()}:
            continue
        if subscription.owner_user_id in email_opt_outs:
            continue
        recipient = db.query(User).filter_by(id=subscription.owner_user_id, is_active=True).first()
        if recipient is None or not recipient.email:
            continue
        db.add(StatusAlertDelivery(
            user_id=recipient.id,
            incident_record_id=incident.id,
            recipient_email=recipient.email,
            event_key=f"status-incident-{incident.id}-{event_key}",
            subject=f"OneCore Status: {title}"[:240],
            body=(
                f"Service: {service}\nSeverity: {severity}\n"
                f"Incident: {title}\n\n{summary}\n\n"
                "You received this message because you subscribed to OneCore Status alerts."
            ),
            status="pending",
            attempts=0,
            next_attempt_at=datetime.now(timezone.utc),
        ))
        queued_users.add(recipient.id)


def _out(row: PortalWorkflowRecord) -> dict:
    return {
        "id": row.id, "portal": row.portal_key, "record_type": row.record_type,
        "organization_id": row.organization_id,
        "visibility": row.visibility, "status": row.status, "payload": row.payload,
        "created_at": row.created_at.isoformat(), "updated_at": row.updated_at.isoformat(),
    }


def _partner_org_for_application(db: Session, application: PortalWorkflowRecord) -> Organization | None:
    org_id = (application.payload or {}).get("partner_organization_id")
    if not org_id:
        return None
    return db.query(Organization).filter_by(id=int(org_id)).first()


def _provision_partner_organization(db: Session, application: PortalWorkflowRecord, active: bool) -> None:
    """Provision or suspend a dedicated partner tenant after privileged review."""
    owner = db.query(User).filter_by(id=application.owner_user_id).first()
    if owner is None or not owner.is_active:
        raise HTTPException(409, "The partner must verify their email before approval")
    org = _partner_org_for_application(db, application)
    if org is None and active:
        org = Organization(
            name=str((application.payload or {}).get("organization_name") or "OneCore Partner").strip(),
            slug=f"onecore-partner-{application.id}",
            owner_user_id=owner.id,
            industry="partner",
            country="KE",
            currency="KES",
            timezone="Africa/Nairobi",
            is_active=True,
        )
        db.add(org)
        db.flush()
        db.add(Membership(user_id=owner.id, organization_id=org.id, role="partner_manager", branch_scope="*", is_active=True))
        application.payload = {
            **(application.payload or {}),
            "partner_organization_id": org.id,
            "partner_code": f"OC-P-{application.id:06d}",
            "commission_rate_bps": int((application.payload or {}).get("commission_rate_bps", 0)),
        }
    elif org is not None:
        org.is_active = active
        membership = db.query(Membership).filter_by(user_id=owner.id, organization_id=org.id).first()
        if membership:
            membership.is_active = active
        elif active:
            db.add(Membership(user_id=owner.id, organization_id=org.id, role="partner_manager", branch_scope="*", is_active=True))


def _audit(db: Session, user: User, row: PortalWorkflowRecord, action: str):
    db.add(AuditEvent(
        organization_id=row.organization_id, actor_user_id=user.id, action=action,
        resource_type="portal_workflow_record", resource_id=str(row.id),
        detail=f"{row.portal_key}:{row.record_type}:{row.status}",
    ))




def _validate_related_records(portal: str, record_type: str, payload: dict,
                              organization_id: int | None, db: Session):
    """Resolve cross-record references inside the same tenant or public catalogue."""
    if portal == "community" and record_type == "comment":
        post = db.query(PortalWorkflowRecord).filter_by(
            id=payload["post_id"], portal_key="community", record_type="post",
            organization_id=organization_id, visibility="organization",
        ).first()
        if not post:
            raise HTTPException(404, "Community post not found")
    if portal == "events" and record_type in {"registration", "booking", "attendance"}:
        event = db.query(PortalWorkflowRecord).filter_by(
            id=payload["event_id"], portal_key="events", record_type="event",
            organization_id=None, visibility="public", status="published",
        ).first()
        if not event:
            raise HTTPException(404, "Public event not found")
        if record_type == "attendance":
            attendee = db.query(Membership.id).filter_by(
                user_id=payload["attendee_user_id"], organization_id=organization_id,
                is_active=True,
            ).first()
            if not attendee:
                raise HTTPException(404, "Attendee is not an active member of this organization")
    if portal == "partners" and record_type == "payout":
        org = db.query(Organization).filter_by(id=payload.organization_id, is_active=True, industry="partner").first()
        if not org or org.owner_user_id is None:
            raise HTTPException(404, "Partner account not found")
        records = db.query(PortalWorkflowRecord).filter(
            PortalWorkflowRecord.portal_key == "partners",
            PortalWorkflowRecord.organization_id == org.id,
            PortalWorkflowRecord.record_type.in_({"commission", "payout"}),
        ).all()
        approved = sum(int((row.payload or {}).get("commission_amount_minor", 0)) for row in records
                       if row.record_type == "commission" and row.status == "approved")
        requested = sum(int((row.payload or {}).get("amount_minor", 0)) for row in records
                        if row.record_type == "payout" and row.status in {"submitted", "under_review", "approved"})
        amount = int(payload.payload.get("amount_minor", 0))
        if requested > 0:
            raise HTTPException(409, "Another payout request is already active for this partner")
        if amount <= 0 or amount != approved:
            raise HTTPException(422, "A payout request must equal the complete available approved commission balance")
        if str(payload.payload.get("currency", "")).upper() != org.currency:
            raise HTTPException(422, "Payout currency must match the partner account currency")
    if portal == "careers" and record_type == "application":
        vacancy = db.query(PortalWorkflowRecord).filter_by(
            id=payload["vacancy_id"], portal_key="careers", record_type="vacancy",
            organization_id=None, visibility="public", status="published",
        ).first()
        if not vacancy:
            raise HTTPException(404, "Public vacancy not found")


def _validate_payload(portal: str, record_type: str, payload: dict):
    def has_secret_key(value):
        if isinstance(value, dict):
            for key, child in value.items():
                normalized = str(key).lower().replace("-", "_")
                if any(term in normalized for term in ("password", "secret", "token", "private_key", "api_key", "credential")):
                    return True
                if has_secret_key(child):
                    return True
        elif isinstance(value, list):
            return any(has_secret_key(child) for child in value)
        return False

    if has_secret_key(payload):
        raise HTTPException(422, "Credentials and secrets must be stored in the dedicated secret manager, not portal records")
    required = REQUIRED_FIELDS.get((portal, record_type), set())
    required = required | {
        ("status", "incident"): {"title", "service", "severity", "summary"},
        ("developers", "api_guide"): {"title", "body"},
        ("developers", "example"): {"title", "language", "code"},
        ("docs", "guide"): {"title", "slug", "body"},
        ("community", "announcement"): {"title", "body"},
        ("community", "public_post"): {"title", "body"},
        ("trust", "security_policy"): {"title", "body"},
        ("trust", "compliance_disclosure"): {"title", "body"},
        ("events", "event"): {"title", "starts_at", "description"},
        ("events", "announcement"): {"title", "body"},
        ("careers", "vacancy"): {"title", "description", "location"},
        ("careers", "company_information"): {"title", "body"},
        ("partners", "opportunity"): {"title", "description"},
        ("partners", "partner_information"): {"title", "body"},
    }.get((portal, record_type), set())
    missing = sorted(key for key in required if key not in payload or payload[key] in (None, "", []))
    if missing:
        raise HTTPException(422, {"message": "Required portal fields are missing", "fields": missing})
    if len(str(payload).encode("utf-8")) > 48_000:
        raise HTTPException(413, "Portal record payload exceeds 48 KB")
    if portal == "careers" and record_type == "vacancy":
        for key, maximum in (("title", 200), ("description", 24000), ("location", 500)):
            if len(str(payload.get(key, ""))) > maximum:
                raise HTTPException(422, f"Vacancy {key} exceeds the allowed length")
        if payload.get("closing_date"):
            try:
                date.fromisoformat(str(payload["closing_date"]))
            except ValueError:
                raise HTTPException(422, "Vacancy closing_date must be a valid ISO date")
    if portal == "developers" and record_type == "webhook":
        endpoint = str(payload.get("endpoint_url", ""))
        if not endpoint.startswith("https://") or len(endpoint) > 2048:
            raise HTTPException(422, "Webhook endpoints must use HTTPS")


@router.get("/{portal}/public/{record_type}")
def list_public_portal_content(
    portal: str, record_type: str, limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """Unauthenticated, published-only public content. Never returns tenant records."""
    if portal not in PORTALS or record_type not in PUBLIC_TYPES.get(portal, set()):
        raise HTTPException(404, "Public portal resource not found")
    rows = db.query(PortalWorkflowRecord).filter_by(
        portal_key=portal, record_type=record_type, organization_id=None,
        visibility="public", status="published",
    ).order_by(PortalWorkflowRecord.updated_at.desc()).limit(limit).all()
    return [_out(row) for row in rows]


@router.get("/partners/workspace")
def partner_workspace(user: User = Depends(current_user), db: Session = Depends(get_db)):
    application = db.query(PortalWorkflowRecord).filter_by(
        portal_key="partners", record_type="partner_profile", owner_user_id=user.id
    ).order_by(PortalWorkflowRecord.id.desc()).first()
    membership = None
    org = None
    if application is not None:
        org = _partner_org_for_application(db, application)
    else:
        membership = db.query(Membership).join(Organization, Organization.id == Membership.organization_id).filter(
            Membership.user_id == user.id, Membership.is_active.is_(True),
            Organization.industry == "partner", Organization.is_active.is_(True),
        ).first()
        if membership:
            org = db.query(Organization).filter_by(id=membership.organization_id).first()
            application = db.query(PortalWorkflowRecord).filter_by(
                portal_key="partners", record_type="partner_profile", owner_user_id=org.owner_user_id
            ).order_by(PortalWorkflowRecord.id.desc()).first()
    if application is None:
        raise HTTPException(404, "Partner application or team membership not found")
    if application.status != "approved" or org is None or not org.is_active:
        return {"application": _out(application), "organization": None, "membership": None}
    if membership is None:
        membership = db.query(Membership).filter_by(
            user_id=user.id, organization_id=org.id, is_active=True
        ).first()
    if membership is None:
        raise HTTPException(403, "Partner organization membership is inactive")
    return {"application": _out(application), "organization": {"id": org.id, "name": org.name, "currency": org.currency},
            "membership": {"role": membership.role, "is_active": membership.is_active}}


@router.get("/partners/team")
def partner_team(user: User = Depends(current_user), db: Session = Depends(get_db)):
    workspace = partner_workspace(user, db)
    if workspace["organization"] is None or workspace["membership"]["role"] not in {"partner_manager", "partner_staff"}:
        raise HTTPException(403, "Partner team membership is required")
    org_id = workspace["organization"]["id"]
    rows = db.query(Membership, User).join(User, User.id == Membership.user_id).filter(
        Membership.organization_id == org_id, Membership.is_active.is_(True)
    ).order_by(User.full_name.asc()).all()
    return [{"user_id": member.user_id, "name": person.full_name, "email": person.email,
             "role": member.role, "is_active": member.is_active} for member, person in rows]


@router.get("/partners/team/invitations")
def partner_team_invitations(user: User = Depends(current_user), db: Session = Depends(get_db)):
    workspace = partner_workspace(user, db)
    if workspace["organization"] is None or workspace["membership"]["role"] != "partner_manager":
        raise HTTPException(403, "Partner manager access is required")
    rows = db.query(OrganizationInvitation).filter_by(
        organization_id=workspace["organization"]["id"]
    ).order_by(OrganizationInvitation.id.desc()).limit(100).all()
    return [{"id": row.id, "email": row.email, "role": row.role, "expires_at": row.expires_at.isoformat(),
             "accepted_at": row.accepted_at.isoformat() if row.accepted_at else None,
             "revoked_at": row.revoked_at.isoformat() if row.revoked_at else None} for row in rows]


@router.post("/partners/team/invitations", status_code=201)
def create_partner_team_invitation(payload: dict, user: User = Depends(current_user), db: Session = Depends(get_db)):
    from pydantic import EmailStr, TypeAdapter
    workspace = partner_workspace(user, db)
    if workspace["organization"] is None or workspace["membership"]["role"] != "partner_manager":
        raise HTTPException(403, "Partner manager access is required")
    try:
        email = TypeAdapter(EmailStr).validate_python(str(payload.get("email", ""))).lower()
    except Exception as exc:
        raise HTTPException(422, "A valid team member email is required") from exc
    role = str(payload.get("role", "partner_staff"))
    if role not in {"partner_manager", "partner_staff"}:
        raise HTTPException(422, "Partner team role must be partner_manager or partner_staff")
    org_id = workspace["organization"]["id"]
    pending = db.query(OrganizationInvitation).filter_by(
        organization_id=org_id, email=email, accepted_at=None, revoked_at=None
    ).first()
    if pending:
        raise HTTPException(409, "An active invitation already exists for this email")
    token = secrets.token_urlsafe(32)
    row = OrganizationInvitation(
        organization_id=org_id, email=email, role=role, branch_scope="*",
        token_hash=hashlib.sha256(token.encode()).hexdigest(),
        expires_at=datetime.now(timezone.utc) + timedelta(days=7), created_by=user.id,
    )
    db.add(row)
    db.flush()
    db.add(AuditEvent(organization_id=org_id, actor_user_id=user.id,
                      action="partners.team.invitation.created", resource_type="organization_invitation",
                      resource_id=str(row.id), detail=f"{email}:{role}"))
    db.commit()
    return {"id": row.id, "email": email, "role": role, "expires_at": row.expires_at.isoformat(),
            "invitation_token": token, "acceptance_endpoint": "/api/v1/invitations/accept",
            "delivery": "Copy the one-time token and share it securely with the invited account holder."}


@router.delete("/partners/team/invitations/{invitation_id}")
def revoke_partner_team_invitation(invitation_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    workspace = partner_workspace(user, db)
    if workspace["organization"] is None or workspace["membership"]["role"] != "partner_manager":
        raise HTTPException(403, "Partner manager access is required")
    row = db.query(OrganizationInvitation).filter_by(
        id=invitation_id, organization_id=workspace["organization"]["id"]
    ).first()
    if row is None:
        raise HTTPException(404, "Invitation not found")
    if row.accepted_at:
        raise HTTPException(409, "An accepted invitation cannot be revoked")
    row.revoked_at = datetime.now(timezone.utc)
    db.add(AuditEvent(organization_id=row.organization_id, actor_user_id=user.id,
                      action="partners.team.invitation.revoked", resource_type="organization_invitation",
                      resource_id=str(row.id), detail=row.email))
    db.commit()
    return {"status": "revoked", "id": row.id}


@router.get("/{portal}/records")
def list_portal_records(
    portal: str, record_type: str = Query(min_length=2, max_length=48),
    organization_id: int | None = Query(default=None, gt=0),
    limit: int = Query(default=50, ge=1, le=100),
    user: User = Depends(current_user), db: Session = Depends(get_db),
):
    if portal not in PORTALS or record_type not in ALLOWED_TYPES.get(portal, set()):
        raise HTTPException(404, "Portal resource not found")
    query = db.query(PortalWorkflowRecord).filter_by(portal_key=portal, record_type=record_type)
    if portal == "trust" and user.platform_role in {"root_superadmin", "security_admin"}:
        pass
    elif portal == "careers" and user.platform_role in {"root_superadmin", "recruitment_admin", "ceo"}:
        pass
    elif portal == "partners" and user.platform_role in {"root_superadmin", "platform_admin"}:
        pass
    elif (portal, record_type) in PERSONAL_TYPES or portal in {"trust", "careers"}:
        query = query.filter_by(owner_user_id=user.id)
    else:
        memberships = db.query(Membership.organization_id).filter_by(
            user_id=user.id, is_active=True
        )
        org_ids = [item[0] for item in memberships.all()]
        if organization_id is not None:
            if organization_id not in org_ids:
                raise HTTPException(404, "Portal resource not found")
            org_ids = [organization_id]
        if not org_ids:
            return []
        query = query.filter(or_(
            PortalWorkflowRecord.owner_user_id == user.id,
            and_(PortalWorkflowRecord.organization_id.in_(org_ids), PortalWorkflowRecord.visibility == "organization"),
        ))
    rows = query.order_by(PortalWorkflowRecord.updated_at.desc()).limit(limit).all()
    return [_out(row) for row in rows]


@router.get("/status/alert-deliveries")
def list_status_alert_deliveries(
    limit: int = Query(default=50, ge=1, le=200),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Return only the signed-in user's Status alert delivery history."""
    rows = db.query(StatusAlertDelivery).filter_by(
        user_id=user.id
    ).order_by(StatusAlertDelivery.created_at.desc(), StatusAlertDelivery.id.desc()).limit(limit).all()
    return [
        {
            "id": row.id,
            "incident_record_id": row.incident_record_id,
            "status": row.status,
            "attempts": row.attempts,
            "delivered_at": row.delivered_at.isoformat() if row.delivered_at else None,
            "created_at": row.created_at.isoformat(),
            "last_error": row.last_error,
        }
        for row in rows
    ]


@router.post("/{portal}/records/{record_type}", status_code=201)
def create_portal_record(
    portal: str, record_type: str, payload: PortalRecordCreate,
    user: User = Depends(current_user), db: Session = Depends(get_db),
):
    if portal not in PORTALS or record_type not in ALLOWED_TYPES.get(portal, set()):
        raise HTTPException(404, "Portal resource not found")
    if portal == "careers" and record_type == "vacancy":
        raise HTTPException(409, "Use the recruitment vacancy draft workflow to create vacancies")
    if portal == "partners" and record_type == "commission":
        raise HTTPException(403, "Commission records are generated by verified conversion workflows")
    _validate_payload(portal, record_type, payload.payload)
    personal = (portal, record_type) in PERSONAL_TYPES or portal in {"trust", "careers"}
    if personal and payload.organization_id is not None:
        raise HTTPException(422, "This record is personal and cannot be attached to an organization")
    if personal and payload.visibility != "private":
        raise HTTPException(422, "Personal portal records must remain private")
    if not personal and payload.organization_id is None:
        raise HTTPException(422, "An organization is required for this portal workflow")
    if payload.organization_id is not None:
        membership = _membership(db, user, payload.organization_id)
        if portal == "partners" and record_type == "payout" and membership.role != "partner_manager":
            raise HTTPException(403, "Partner manager approval is required to request a payout")
        allowed_roles = WRITE_ROLES.get(portal, {"org_admin", "manager", "staff"})
        if (portal, record_type) in MANAGER_ONLY:
            allowed_roles = {"org_admin", "manager", "school_admin", "partner_manager", "developer", "event_manager"}
        if membership.role not in allowed_roles:
            raise HTTPException(403, "Your organization role cannot create this portal resource")
    if portal == "careers" and record_type == "application":
        existing_application = db.query(PortalWorkflowRecord).filter(
            PortalWorkflowRecord.portal_key == "careers",
            PortalWorkflowRecord.record_type == "application",
            PortalWorkflowRecord.owner_user_id == user.id,
            PortalWorkflowRecord.status != "withdrawn",
            PortalWorkflowRecord.payload["vacancy_id"].as_integer() == int(payload.payload["vacancy_id"]),
        ).first()
        if existing_application:
            raise HTTPException(409, "You have already applied for this vacancy.")
    _validate_related_records(portal, record_type, payload.payload, payload.organization_id, db)
    initial_status = {
        ("trust", "security_report"): "submitted",
        ("careers", "application"): "submitted",
        ("events", "registration"): "registered",
        ("events", "booking"): "booked",
        ("partners", "partner_profile"): "submitted",
        ("partners", "lead"): "new",
        ("partners", "payout"): "submitted",
        ("partners", "referral"): "submitted",
        ("status", "alert_subscription"): "active",
        ("status", "notification_preference"): "active",
        ("developers", "webhook"): "active",
    }.get((portal, record_type), "draft")
    row = PortalWorkflowRecord(
        portal_key=portal, record_type=record_type,
        organization_id=payload.organization_id, owner_user_id=user.id,
        visibility=payload.visibility, status=initial_status, payload=payload.payload,
    )
    db.add(row)
    db.flush()
    _audit(db, user, row, f"portal.{portal}.{record_type}.created")
    if portal == "developers" and record_type in {"application", "sandbox_environment"}:
        from app.api.developer_webhooks import queue_organization_webhook_event
        event_type = "application.created" if record_type == "application" else "sandbox.created"
        queue_organization_webhook_event(
            db, row.organization_id, event_type,
            {"record_id": row.id, "name": (row.payload or {}).get("name", ""), "status": row.status},
            event_id=f"evt_{record_type}_{row.id}_created",
        )
    db.commit()
    db.refresh(row)
    return _out(row)


@router.get("/{portal}/records/{record_id}")
def read_portal_record(
    portal: str, record_id: int, user: User = Depends(current_user), db: Session = Depends(get_db),
):
    if portal not in PORTALS:
        raise HTTPException(404, "Portal record not found")
    row = db.query(PortalWorkflowRecord).filter_by(id=record_id, portal_key=portal).first()
    if not row or not _can_read(row, user, db):
        raise HTTPException(404, "Portal record not found")
    return _out(row)


@router.patch("/{portal}/records/{record_id}")
def update_portal_record(
    portal: str, record_id: int, payload: PortalRecordUpdate,
    user: User = Depends(current_user), db: Session = Depends(get_db),
):
    if portal not in PORTALS:
        raise HTTPException(404, "Portal record not found")
    row = db.query(PortalWorkflowRecord).filter_by(id=record_id, portal_key=portal).with_for_update().first()
    if not row or not _can_manage(row, user, db):
        raise HTTPException(404, "Portal record not found")
    if portal == "careers" and row.record_type == "vacancy":
        raise HTTPException(409, "Use the dedicated recruitment vacancy lifecycle to edit or publish vacancies")
    if payload.payload is not None:
        if portal == "careers" and row.record_type == "application":
            _validate_recruitment_application_patch(payload.payload, user)
            interviewer_id = payload.payload.get("interviewer_user_id")
            if interviewer_id not in (None, ""):
                try:
                    interviewer_id = int(interviewer_id)
                except (TypeError, ValueError):
                    raise HTTPException(422, "Interviewer must be a valid OneCore staff user ID")
                interviewer = db.query(User).filter_by(id=interviewer_id).first()
                if interviewer is None or not interviewer.is_active or interviewer.platform_role == "customer":
                    raise HTTPException(422, "Interviewer must be an active OneCore staff member")
            interview_at = payload.payload.get("interview_at")
            if interview_at:
                try:
                    datetime.fromisoformat(str(interview_at))
                except ValueError:
                    raise HTTPException(422, "Interview date and time must be a valid ISO date-time")
        if portal == "partners" and row.record_type in {"commission", "payout"}:
            raise HTTPException(403, "Partner financial records are immutable after submission")
        if portal == "developers" and row.record_type == "webhook" and {"endpoint_url", "events"} & set(payload.payload):
            raise HTTPException(409, "Use the authenticated webhook endpoint configuration API to change its destination or subscriptions")
        if (portal in {"trust", "careers"} or (portal, row.record_type) in PERSONAL_TYPES):
            if row.owner_user_id != user.id and not (portal == "careers" and row.record_type in {"application", "vacancy"} and user.platform_role in {"root_superadmin", "recruitment_admin", "ceo"}):
                raise HTTPException(404, "Portal record not found")
        _validate_payload(portal, row.record_type, {**row.payload, **payload.payload})
        row.payload = {**row.payload, **payload.payload}
    if payload.status is not None:
        if portal == "partners" and row.record_type in {"commission", "payout"} and user.platform_role not in {"root_superadmin", "platform_admin"}:
            raise HTTPException(403, "Only platform administrators can review partner financial records")
        if row.record_type in {"security_report", "application", "partner_profile"} and row.owner_user_id == user.id:
            raise HTTPException(403, "Submitted records are reviewed by authorized staff; owners cannot change case status")
        if row.owner_user_id != user.id and not _can_manage(row, user, db):
            raise HTTPException(403, "Insufficient portal permissions")
        allowed = STATUS_TRANSITIONS.get((portal, row.record_type), {})
        if payload.status not in allowed.get(row.status, set()):
            raise HTTPException(422, "Unsupported status transition")
        if portal == "partners" and row.record_type == "lead" and payload.status == "converted":
            membership = db.query(Membership).filter_by(user_id=user.id, organization_id=row.organization_id, is_active=True).first()
            if not membership or membership.role != "partner_manager":
                raise HTTPException(403, "Only a partner manager can convert a lead")
            deal_value = int((row.payload or {}).get("deal_value_minor", 0))
            if deal_value <= 0:
                raise HTTPException(422, "Set the confirmed deal value in minor currency units before conversion")
            org = db.query(Organization).filter_by(id=row.organization_id, is_active=True, industry="partner").first()
            profile = db.query(PortalWorkflowRecord).filter_by(
                portal_key="partners", record_type="partner_profile", owner_user_id=org.owner_user_id if org else None
            ).first() if org else None
            rate = int((profile.payload or {}).get("commission_rate_bps", 0)) if profile else 0
            if rate <= 0 or rate > 10000:
                raise HTTPException(409, "A Superadmin must configure the partner commission rate before converting this lead")
            commission_minor = int((Decimal(deal_value) * Decimal(rate) / Decimal(10000)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
            db.add(PortalWorkflowRecord(
                portal_key="partners", record_type="commission", organization_id=org.id,
                owner_user_id=row.owner_user_id, visibility="organization", status="pending_approval",
                payload={"lead_id": row.id, "deal_value_minor": deal_value, "commission_rate_bps": rate,
                         "commission_amount_minor": commission_minor, "currency": org.currency},
            ))
        if portal == "partners" and row.record_type == "payout" and payload.status == "paid":
            commissions = db.query(PortalWorkflowRecord).filter_by(
                portal_key="partners", record_type="commission", organization_id=row.organization_id, status="approved"
            ).all()
            amount = int((row.payload or {}).get("amount_minor", 0))
            if sum(int((item.payload or {}).get("commission_amount_minor", 0)) for item in commissions) != amount:
                raise HTTPException(409, "Payout must settle the complete approved commission balance")
            for item in commissions:
                item.status = "paid"
                item.updated_at = datetime.now(timezone.utc)
                _audit(db, user, item, "portal.partners.commission.paid")
        row.status = payload.status
        if portal == "partners" and row.record_type == "partner_profile":
            if payload.status == "approved":
                rate = int((row.payload or {}).get("commission_rate_bps", 0))
                if rate <= 0 or rate > 10000:
                    raise HTTPException(422, "Set a commission rate between 1 and 10000 basis points before approving this partner")
                _provision_partner_organization(db, row, True)
            elif payload.status == "suspended":
                _provision_partner_organization(db, row, False)
    row.updated_at = datetime.now(timezone.utc)
    _audit(db, user, row, f"portal.{portal}.{row.record_type}.updated")
    if portal == "status" and row.record_type == "incident" and row.organization_id is None:
        _queue_status_alert_deliveries(
            db, row, f"updated-{int(row.updated_at.timestamp() * 1_000_000)}"
        )
    if portal == "developers" and row.record_type in {"application", "sandbox_environment"}:
        from app.api.developer_webhooks import queue_organization_webhook_event
        event_type = "application.updated" if row.record_type == "application" else "sandbox.updated"
        queue_organization_webhook_event(
            db, row.organization_id, event_type,
            {"record_id": row.id, "name": (row.payload or {}).get("name", ""), "status": row.status},
            event_id=f"evt_{row.record_type}_{row.id}_{int(row.updated_at.timestamp() * 1_000_000)}_updated",
        )
    db.commit()
    db.refresh(row)
    return _out(row)



@router.get("/admin/careers/vacancies")
def list_admin_career_vacancies(
    limit: int = Query(default=100, ge=1, le=250),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    if user.platform_role not in {"root_superadmin", "recruitment_admin", "ceo"}:
        raise HTTPException(403, "Recruitment administrator access is required")
    rows = db.query(PortalWorkflowRecord).filter_by(
        portal_key="careers", record_type="vacancy", organization_id=None
    ).order_by(PortalWorkflowRecord.updated_at.desc()).limit(limit).all()
    return [_out(row) for row in rows]


@router.post("/admin/careers/vacancies", status_code=201)
def create_admin_career_vacancy(
    data: CareerVacancyCreate,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    if user.platform_role not in {"root_superadmin", "recruitment_admin", "ceo"}:
        raise HTTPException(403, "Recruitment administrator access is required")
    _validate_payload("careers", "vacancy", data.payload)
    row = PortalWorkflowRecord(
        portal_key="careers", record_type="vacancy", organization_id=None,
        owner_user_id=user.id, visibility="private", status="draft", payload=data.payload,
    )
    db.add(row)
    db.flush()
    _audit(db, user, row, "portal.careers.vacancy.draft_created")
    db.commit()
    db.refresh(row)
    return _out(row)


@router.patch("/admin/careers/vacancies/{vacancy_id}")
def update_admin_career_vacancy(
    vacancy_id: int,
    data: CareerVacancyPatch,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    if user.platform_role not in {"root_superadmin", "recruitment_admin", "ceo"}:
        raise HTTPException(403, "Recruitment administrator access is required")
    row = db.query(PortalWorkflowRecord).filter_by(
        id=vacancy_id, portal_key="careers", record_type="vacancy", organization_id=None
    ).with_for_update().first()
    if row is None:
        raise HTTPException(404, "Vacancy not found")
    if data.payload is not None:
        if row.status != "draft":
            raise HTTPException(409, "Published vacancy content is immutable; close it and create a replacement draft")
        _validate_payload("careers", "vacancy", data.payload)
        row.payload = data.payload
    if data.status is not None:
        allowed = {
            "draft": {"published", "archived"},
            "published": {"closed"},
            "closed": {"published", "archived"},
            "archived": set(),
        }
        if data.status not in allowed.get(row.status, set()):
            raise HTTPException(409, f"Invalid vacancy transition: {row.status} -> {data.status}")
        if data.status == "published" and row.payload.get("closing_date"):
            if date.fromisoformat(str(row.payload["closing_date"])) < date.today():
                raise HTTPException(409, "A vacancy with a past closing date cannot be published or reopened")
        row.status = data.status
        row.visibility = "public" if data.status in {"published", "closed"} else "private"
    row.updated_at = datetime.now(timezone.utc)
    _audit(db, user, row, "portal.careers.vacancy.updated", f"status={row.status}")
    db.commit()
    db.refresh(row)
    return _out(row)


@router.get("/admin/careers/interviewers")
def list_career_interviewers(
    limit: int = Query(default=250, ge=1, le=500),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Expose the active OneCore staff directory only to recruitment authorities."""
    if user.platform_role not in {"root_superadmin", "recruitment_admin", "ceo"}:
        raise HTTPException(403, "Recruitment administrator access is required")
    rows = db.query(User).filter(
        User.is_active.is_(True), User.platform_role != "customer"
    ).order_by(User.full_name.asc()).limit(limit).all()
    return [
        {"id": person.id, "name": person.full_name, "email": person.email, "platform_role": person.platform_role}
        for person in rows
    ]


@router.get("/admin/careers/applications")
def list_career_applications(
    limit: int = Query(default=100, ge=1, le=250),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Return applicant identity only to authorized recruitment administrators."""
    if user.platform_role not in {"root_superadmin", "recruitment_admin", "ceo"}:
        raise HTTPException(403, "Recruitment administrator access is required")
    rows = db.query(PortalWorkflowRecord).filter_by(
        portal_key="careers", record_type="application"
    ).order_by(PortalWorkflowRecord.updated_at.desc()).limit(limit).all()
    result = []
    for row in rows:
        applicant = db.query(User).filter_by(id=row.owner_user_id).first()
        payload = row.payload if isinstance(row.payload, dict) else {}
        vacancy = db.query(PortalWorkflowRecord).filter_by(
            id=int(payload.get("vacancy_id", 0)), portal_key="careers",
            record_type="vacancy", organization_id=None,
        ).first()
        result.append({
            "id": row.id, "status": row.status, "payload": payload,
            "created_at": row.created_at.isoformat(),
            "applicant": {
                "user_id": applicant.id if applicant else None,
                "name": applicant.full_name if applicant else "",
                "email": applicant.email if applicant else "",
            },
            "vacancy": {
                "id": vacancy.id if vacancy else 0,
                "title": str((vacancy.payload or {}).get("title", "Vacancy no longer available")) if vacancy else "Vacancy no longer available",
            },
        })
    return result

@router.post("/admin/{portal}/public/{record_type}", status_code=201)
def publish_public_portal_content(
    portal: str, record_type: str, payload: PortalPublicContentCreate,
    user: User = Depends(current_user), db: Session = Depends(get_db),
):
    """Publish global public content; only platform administrators may publish."""
    if user.platform_role not in {"root_superadmin", "platform_admin"} and not (portal == "careers" and user.platform_role in {"recruitment_admin", "ceo"}):
        raise HTTPException(403, "Platform administrator access is required")
    if portal not in PORTALS or record_type not in PUBLIC_TYPES.get(portal, set()):
        raise HTTPException(404, "Public portal resource not found")
    if portal == "careers" and record_type == "vacancy":
        raise HTTPException(409, "Use the recruitment vacancy draft and approval workflow to publish vacancies")
    _validate_payload(portal, record_type, payload.payload)
    row = PortalWorkflowRecord(
        portal_key=portal, record_type=record_type, organization_id=None,
        owner_user_id=user.id, visibility="public", status="published",
        payload=payload.payload,
    )
    db.add(row)
    db.flush()
    _audit(db, user, row, f"portal.{portal}.{record_type}.published")
    if portal == "status" and record_type == "incident":
        _queue_status_alert_deliveries(db, row, "published")
    db.commit()
    db.refresh(row)
    return _out(row)
