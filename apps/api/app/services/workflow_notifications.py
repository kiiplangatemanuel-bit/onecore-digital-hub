"""Role- and branch-aware multi-channel workflow notification fan-out."""
import hashlib
import logging
import re
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.core.authorization import branch_scope_ids
from app.core.config import settings
from app.core.models import Membership, User, WorkflowNotificationDelivery
from app.core.integration_registry_models import (
    PlatformIntegrationCredential, OrganizationBrandProfile, OrganizationMessageTemplate,
)
from app.core.security import set_verified_organization_context, set_verified_user_context
from app.services.identity_email import encrypt_workflow_channel_payload, queue_workflow_email

logger = logging.getLogger("onecore.workflow_notifications")
_E164 = re.compile(r"^\+[1-9][0-9]{7,14}$")



def _render_company_message(db, organization_id: int, channel: str, template_key: str,
                            values: dict[str, str], fallback_body: str,
                            fallback_subject: str = ""):
    """Render the latest published template for this tenant; never use drafts."""
    brand = db.query(OrganizationBrandProfile).filter_by(organization_id=organization_id).first()
    company_name = (brand.display_name.strip() if brand and brand.display_name else "Your organisation")
    context = {
        "company_name": company_name,
        "support_email": (brand.support_email if brand else "") or "",
        "support_phone": (brand.support_phone if brand else "") or "",
        "website_url": (brand.website_url if brand else "") or "",
    }
    context.update({str(k): str(v)[:1000] for k, v in values.items()})
    template = (db.query(OrganizationMessageTemplate)
        .filter_by(organization_id=organization_id, channel=channel,
                   template_key=template_key, status="published")
        .order_by(OrganizationMessageTemplate.version.desc()).first())
    body = template.body if template else fallback_body
    subject = template.subject if template and channel == "email" else fallback_subject
    def replace(match):
        return context.get(match.group(1), "")
    body = re.sub(r"{{\s*([a-z][a-z0-9_]*)\s*}}", replace, body)
    subject = re.sub(r"{{\s*([a-z][a-z0-9_]*)\s*}}", replace, subject)
    if not template:
        footer = " ".join(x for x in (context["support_email"], context["support_phone"], context["website_url"]) if x)
        if brand:
            body += "\\n\\n" + company_name + (("\\n" + footer) if footer else "")
    return subject[:250], body[:10000], (brand.sender_name or company_name) if brand else company_name


def _eligible_memberships(db, organization_id: int, branch_id: str | None):
    rows = db.query(Membership).filter(
        Membership.organization_id == organization_id,
        Membership.is_active.is_(True),
    ).all()
    eligible = []
    for membership in rows:
        allowed = branch_scope_ids(membership)
        if allowed is not None and (not branch_id or branch_id not in allowed):
            continue
        eligible.append(membership)
    return eligible


def _channel_ready(channel: str, db=None) -> bool:
    callback_ready = settings.workflow_notification_callback_base_url.strip().startswith("https://")
    encryption_ready = bool(settings.identity_email_encryption_key.strip())
    if channel == "sms":
        if db is not None:
            db.execute(text("SELECT set_config('app.integration_worker', 'true', true)"))
        shared = db.query(PlatformIntegrationCredential).filter_by(provider_key="sms_provider", enabled=True).first() if db is not None else None
        if shared:
            return callback_ready and encryption_ready
        return bool(
            settings.integration_sms_enabled
            and settings.sms_provider.strip().lower() in {"twilio", "generic_rest"}
            and settings.sms_base_url.strip().startswith("https://")
            and settings.sms_api_key.strip() and settings.sms_sender_id.strip()
            and (settings.sms_provider.strip().lower() != "twilio" or (
                ":" in settings.sms_api_key
                and settings.sms_base_url.startswith("https://api.twilio.com/2010-04-01/Accounts/")
                and f"/Accounts/{settings.sms_api_key.split(':', 1)[0]}/Messages.json" in settings.sms_base_url
            ))
            and callback_ready and encryption_ready
        )
    if channel == "whatsapp":
        if db is not None:
            db.execute(text("SELECT set_config('app.integration_worker', 'true', true)"))
        shared = db.query(PlatformIntegrationCredential).filter_by(provider_key="whatsapp_cloud", enabled=True).first() if db is not None else None
        if shared:
            return callback_ready and encryption_ready
        return bool(
            settings.integration_whatsapp_enabled
            and settings.whatsapp_base_url.strip().startswith("https://graph.facebook.com/")
            and settings.whatsapp_token.strip() and settings.whatsapp_phone_number_id.strip()
            and settings.whatsapp_webhook_verify_token.strip() and settings.whatsapp_app_secret.strip()
            and callback_ready and encryption_ready
        )
    return False


def _queue_channel_delivery(
    db, *, organization_id: int, branch_id: str | None, recipient_user_id: int,
    phone: str, channel: str, event_key: str, body: str,
) -> bool:
    if not _E164.fullmatch(phone or ""):
        return False
    if not _channel_ready(channel, db):
        logger.warning("Workflow %s delivery is enabled by preference but provider configuration is incomplete", channel)
        return False
    callback_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(callback_token.encode("utf-8")).hexdigest()
    callback_base = settings.workflow_notification_callback_base_url.rstrip("/")
    callback_url = f"{callback_base}/{quote(callback_token, safe='')}"
    payload = {
        "to": phone,
        "body": body,
        "callback_token": callback_token,
        "callback_url": callback_url,
    }
    now = datetime.now(timezone.utc)
    row = WorkflowNotificationDelivery(
        organization_id=organization_id,
        branch_id=branch_id,
        recipient_user_id=recipient_user_id,
        channel=channel,
        event_key=event_key,
        callback_token_hash=token_hash,
        payload_ciphertext=encrypt_workflow_channel_payload(payload),
        status="pending",
        attempts=0,
        next_attempt_at=now,
        expires_at=now + timedelta(days=7),
        created_at=now,
        updated_at=now,
    )
    with db.begin_nested():
        db.add(row)
        db.flush()
    return True


def queue_workflow_notifications(
    db,
    *,
    organization_id: int,
    workflow_row,
    kind: str,
    include_org_admins: bool = False,
) -> int:
    """Queue idempotent email, SMS and WhatsApp messages for eligible approvers."""
    data = workflow_row.data or {}
    steps = data.get("steps") or []
    step_index = data.get("current_step", 0)
    if not isinstance(step_index, int) or not 0 <= step_index < len(steps):
        return 0
    step = steps[step_index]
    role = str(step.get("assignee_role") or "").strip().lower()
    assigned_ids = {
        int(value) for value in step.get("assignee_user_ids", [])
        if isinstance(value, int) and value > 0
    }
    memberships = _eligible_memberships(db, organization_id, workflow_row.branch_id)
    membership_by_user = {}
    recipient_ids = set()
    for membership in memberships:
        membership_by_user[membership.user_id] = membership
        is_assignee = membership.user_id in assigned_ids or (role and membership.role.lower() == role)
        if is_assignee and not (
            data.get("maker_checker") and data.get("maker_user_id") == membership.user_id
        ):
            recipient_ids.add(membership.user_id)
        if include_org_admins and membership.role.lower() == "org_admin":
            recipient_ids.add(membership.user_id)
    if not recipient_ids:
        return 0

    users = db.query(User).filter(
        User.id.in_(sorted(recipient_ids)),
        User.is_active.is_(True),
    ).all()
    original_user_id = db.info.get("onecore_user_id")
    set_verified_organization_context(db, organization_id)
    queued = 0
    due_at = str(data.get("due_at") or "")
    event_material = (
        f"workflow:{int(workflow_row.id)}:step:{int(step_index)}:"
        f"kind:{kind}:due:{due_at}"
    )
    event_key = hashlib.sha256(event_material.encode("utf-8")).hexdigest()
    title = str(data.get("title") or "Approval request")
    step_name = str(step.get("name") or "Approval")
    if kind == "workflow_assignment":
        intro = "A OneCore approval request has been assigned to you."
    else:
        intro = "A OneCore approval request is overdue and needs attention."
    body = (
        f"{intro} Request: {title}. Approval step: {step_name}. Due: {due_at}. "
        "Sign in to OneCore and open your approval queue to review the authorized details."
    )

    for recipient in users:
        membership = membership_by_user.get(recipient.id)
        if membership is None:
            continue
        set_verified_user_context(db, recipient.id)
        preferences = membership.notification_preferences or {}
        if recipient.email and bool(preferences.get("email", True)):
            try:
                with db.begin_nested():
                    email_subject, email_body, sender_name = _render_company_message(
                        db, organization_id, "email", kind,
                        {"recipient_name": recipient.full_name or "", "workflow_title": title,
                         "step_name": step_name, "due_at": due_at,
                         "action_url": settings.public_site_url.rstrip("/") + "/app/workflows"},
                        f"Hello {recipient.full_name or 'there'},

{body}",
                        f"{title} — {kind.replace('_', ' ').title()}",
                    )
                    queue_workflow_email(
                        db, user_id=recipient.id, email=recipient.email,
                        full_name=recipient.full_name, workflow_id=workflow_row.id,
                        workflow_title=title, step_name=step_name, step_index=step_index,
                        kind=kind, due_at=due_at, subject_override=email_subject,
                        body_override=email_body, sender_name=sender_name,
                    )
                    db.flush()
                queued += 1
            except IntegrityError:
                # Unique (user_id, event_key) makes repeated workflow events safe.
                pass
            except RuntimeError as exc:
                logger.warning(
                    "Workflow email was not queued: workflow_id=%s recipient_id=%s reason=%s",
                    workflow_row.id, recipient.id, type(exc).__name__,
                )

        phone = str(recipient.phone or "").strip()
        for channel in ("sms", "whatsapp"):
            if not bool(preferences.get(channel, False)):
                continue
            try:
                _, rendered_body, _ = _render_company_message(
                    db, organization_id, channel, kind,
                    {"recipient_name": recipient.full_name or "", "workflow_title": title,
                     "step_name": step_name, "due_at": due_at,
                     "action_url": settings.public_site_url.rstrip("/") + "/app/workflows"},
                    f"{body}",
                )
                if _queue_channel_delivery(
                    db, organization_id=organization_id, branch_id=workflow_row.branch_id,
                    recipient_user_id=recipient.id, phone=phone, channel=channel,
                    event_key=event_key, body=rendered_body,
                ):
                    queued += 1
            except IntegrityError:
                # The unique organization/user/channel/event key is the
                # idempotency boundary for API retries and worker replays.
                continue
            except RuntimeError as exc:
                logger.warning(
                    "Workflow %s delivery was not queued: workflow_id=%s recipient_id=%s reason=%s",
                    channel, workflow_row.id, recipient.id, type(exc).__name__,
                )
    # Recipient fan-out temporarily changes the transaction's verified user
    # context for RLS-protected outbox inserts. Restore the caller context before
    # returning so subsequent audit/workflow writes cannot run as a recipient.
    if original_user_id is None:
        db.info.pop("onecore_user_id", None)
        bind = getattr(db, "bind", None)
        if bind is not None and bind.dialect.name == "postgresql":
            db.execute(text("SELECT set_config('app.user_id', '', true)"))
    else:
        set_verified_user_context(db, original_user_id)
    return queued
