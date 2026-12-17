import hashlib
import json
import secrets
import uuid
import re
import logging
import socket
import struct
import httpx
from pathlib import Path
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from cryptography.fernet import Fernet
from pydantic import BaseModel, Field
from sqlalchemy import and_, or_, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.models import (
    AuditEvent, Branch, Membership, Organization, SupportAttachment, SupportMessage, SupportTicket, SystemNotice, SupportTicketVerification, SupportTicketEvent, SupportNotification, SupportEmailOutbox, User,
)
from app.core.schemas import SupportMessageIn, SupportStatusIn, SupportTicketCreateIn, PublicSupportVerificationIn, PublicSupportResendIn, SupportReopenIn, SupportFeedbackIn
from app.core.security import current_user, require_platform_admin, require_platform_permission, set_verified_organization_context, set_verified_branch_scope
from app.core.authorization import can_access_branch, branch_scope_ids
from app.core.public_rate_limit import enforce_public_write_limit

router = APIRouter(prefix="/api/v1/support", tags=["support"])
logger = logging.getLogger(__name__)



def _support_sla_deadline(start_at: datetime, target_minutes: int, priority: str = "normal") -> datetime:
    multiplier = {"urgent": 0.5, "high": 0.75, "normal": 1.0, "low": 1.5}.get(priority, 1.0)
    remaining = max(1, int(target_minutes * multiplier))
    if not settings.support_sla_use_business_hours:
        return start_at + timedelta(minutes=remaining)
    try:
        zone = ZoneInfo(settings.support_sla_timezone)
    except Exception:
        zone = ZoneInfo("UTC")
    holidays = set()
    for value in settings.support_sla_holidays.split(","):
        try:
            holidays.add(date.fromisoformat(value.strip()))
        except ValueError:
            continue
    local = start_at.astimezone(zone)
    start_hour = settings.support_sla_business_start_hour
    end_hour = settings.support_sla_business_end_hour
    if end_hour <= start_hour:
        end_hour = start_hour + 1
    while remaining > 0:
        if local.weekday() >= 5 or local.date() in holidays:
            local = (local + timedelta(days=1)).replace(hour=start_hour, minute=0, second=0, microsecond=0)
            continue
        opening = local.replace(hour=start_hour, minute=0, second=0, microsecond=0)
        closing = local.replace(hour=end_hour, minute=0, second=0, microsecond=0)
        if local < opening:
            local = opening
        if local >= closing:
            local = (local + timedelta(days=1)).replace(hour=start_hour, minute=0, second=0, microsecond=0)
            continue
        available = int((closing - local).total_seconds() // 60)
        if remaining <= available:
            return (local + timedelta(minutes=remaining)).astimezone(timezone.utc)
        remaining -= available
        local = (local + timedelta(days=1)).replace(hour=start_hour, minute=0, second=0, microsecond=0)
    return local.astimezone(timezone.utc)


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _hash_token(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _ticket_number() -> str:
    return "OCS-" + uuid.uuid4().hex[:12].upper()


def _message_out(message: SupportMessage) -> dict:
    return {
        "id": message.id, "author_name": message.author_name,
        "body": message.body, "is_staff": message.is_staff, "is_internal": message.is_internal,
        "created_at": message.created_at.isoformat(),
    }


def _ticket_out(ticket: SupportTicket, db: Session, include_messages: bool = False, include_internal_messages: bool = False) -> dict:
    result = {
        "ticket_number": ticket.ticket_number, "subject": ticket.subject,
        "category": ticket.category, "status": ticket.status, "priority": ticket.priority,
        "contact_name": ticket.contact_name, "contact_email": ticket.contact_email,
        "organization_id": ticket.organization_id, "branch_id": ticket.branch_id,
        "module_key": ticket.module_key, "created_by_user_id": ticket.created_by_user_id,
        "assigned_to_user_id": ticket.assigned_to_user_id,
        "source": "public" if ticket.created_by_user_id is None else ("organization" if ticket.organization_id is not None else "authenticated"),
        "created_at": ticket.created_at.isoformat(), "updated_at": ticket.updated_at.isoformat(),
        "response_due_at": ticket.response_due_at.isoformat() if ticket.response_due_at else None,
        "sla_due_at": ticket.sla_due_at.isoformat() if ticket.sla_due_at else None,
        "sla_breached": bool(ticket.status not in {"resolved", "closed", "rejected", "pending_verification"} and ((_as_utc(ticket.sla_due_at) and _as_utc(ticket.sla_due_at) < datetime.now(timezone.utc)) or (ticket.first_response_at is None and _as_utc(ticket.response_due_at) and _as_utc(ticket.response_due_at) < datetime.now(timezone.utc)))),
        "sla_warning": bool(ticket.status not in {"resolved", "closed", "rejected", "pending_verification"} and (ticket.response_sla_warning_at or ticket.resolution_sla_warning_at) and not (ticket.response_sla_breached_at or ticket.resolution_sla_breached_at)),
        "first_response_at": ticket.first_response_at.isoformat() if ticket.first_response_at else None,
        "response_sla_warning_at": ticket.response_sla_warning_at.isoformat() if ticket.response_sla_warning_at else None,
        "response_sla_breached_at": ticket.response_sla_breached_at.isoformat() if ticket.response_sla_breached_at else None,
        "resolution_sla_warning_at": ticket.resolution_sla_warning_at.isoformat() if ticket.resolution_sla_warning_at else None,
        "resolution_sla_breached_at": ticket.resolution_sla_breached_at.isoformat() if ticket.resolution_sla_breached_at else None,
        "resolved_at": ticket.resolved_at.isoformat() if ticket.resolved_at else None,
        "closed_at": ticket.closed_at.isoformat() if ticket.closed_at else None,
        "resolution_confirmed_at": ticket.resolution_confirmed_at.isoformat() if ticket.resolution_confirmed_at else None,
        "feedback_rating": ticket.feedback_rating, "feedback_comment": ticket.feedback_comment,
    }
    attachments = db.query(SupportAttachment).filter_by(ticket_id=ticket.id).order_by(
        SupportAttachment.created_at.asc(), SupportAttachment.id.asc()
    ).all()
    result["attachments"] = [{
        "id": item.id, "file_name": item.file_name, "content_type": item.content_type,
        "size_bytes": item.size_bytes, "status": item.status, "scan_engine": item.scan_engine,
        "scan_result": item.scan_result, "scanned_at": item.scanned_at.isoformat() if item.scanned_at else None,
        "created_at": item.created_at.isoformat(),
    } for item in attachments]
    if include_messages:
        message_query = db.query(SupportMessage).filter_by(ticket_id=ticket.id)
        if not include_internal_messages:
            message_query = message_query.filter(SupportMessage.is_internal.is_(False))
        messages = message_query.order_by(
            SupportMessage.created_at.asc(), SupportMessage.id.asc()
        ).all()
        result["messages"] = [_message_out(item) for item in messages]
    return result


def _set_guest_context(db: Session, token: str) -> str:
    token_hash = _hash_token(token)
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT set_config('app.support_guest_token_hash', :token_hash, true)"),
                   {"token_hash": token_hash})
    return token_hash


def _guest_ticket(db: Session, ticket_number: str, token: str) -> SupportTicket:
    if not token or len(token) < 32:
        raise HTTPException(401, "A valid support access token is required")
    # Bind guest access only after hashing the supplied token; RLS scopes the rows.
    token_hash = _set_guest_context(db, token)
    ticket = db.query(SupportTicket).filter_by(ticket_number=ticket_number).first()
    if not ticket or not ticket.guest_token_hash or not secrets.compare_digest(
        ticket.guest_token_hash, token_hash
    ):
        raise HTTPException(404, "Support ticket not found")
    return ticket


def _user_ticket(db: Session, ticket_number: str, user: User) -> SupportTicket:
    ticket = db.query(SupportTicket).filter_by(ticket_number=ticket_number).first()
    if not ticket:
        raise HTTPException(404, "Support ticket not found")
    membership = None
    if ticket.organization_id is not None:
        membership = db.query(Membership).filter_by(
            user_id=user.id, organization_id=ticket.organization_id, is_active=True
        ).first()
        # Organization tickets are inaccessible immediately after membership revocation,
        # including to the original creator.
        if not membership:
            raise HTTPException(404, "Support ticket not found")
    if membership and ticket.branch_id and not can_access_branch(membership, ticket.branch_id):
        raise HTTPException(404, "Support ticket not found")
    if ticket.created_by_user_id == user.id:
        return ticket
    if membership and membership.role == "org_admin":
        return ticket
    if membership and membership.role in {"branch_admin", "branch_manager"} and ticket.branch_id:
        return ticket
    raise HTTPException(404, "Support ticket not found")


def _audit(db: Session, user_id: int | None, organization_id: int | None,
           action: str, ticket: SupportTicket, detail: str = ""):
    db.add(AuditEvent(
        actor_user_id=user_id, organization_id=organization_id, action=action,
        resource_type="support_ticket", resource_id=ticket.ticket_number, detail=detail,
    ))



def _queue_support_notifications(db: Session, ticket: SupportTicket, notification_type: str,
                                 title: str, message: str, requester: bool = False,
                                 assigned_only: bool = False):
    recipient_ids = set()
    if requester and ticket.created_by_user_id:
        recipient_ids.add(ticket.created_by_user_id)
    if ticket.assigned_to_user_id:
        recipient_ids.add(ticket.assigned_to_user_id)
    if not assigned_only:
        staff = db.query(User.id).filter(
            User.is_active.is_(True),
            User.platform_role.in_(("root_superadmin", "platform_admin", "support_admin")),
        ).all()
        recipient_ids.update(row[0] for row in staff)
    for recipient_id in recipient_ids:
        if ticket.guest_token_hash and db.bind is not None and db.bind.dialect.name == "postgresql":
            # Public guest notifications are inserted through a narrowly-scoped
            # SECURITY DEFINER writer. It verifies the exact public ticket and
            # active staff recipient; table RLS remains enabled for all normal access.
            db.execute(
                text("""
                    SELECT public.onecore_insert_public_support_notification(
                        :ticket_id, :ticket_number, :guest_token_hash, :recipient_user_id,
                        :notification_type, :title, :message
                    )
                """),
                {
                    "ticket_id": ticket.id,
                    "ticket_number": ticket.ticket_number,
                    "guest_token_hash": ticket.guest_token_hash,
                    "recipient_user_id": recipient_id,
                    "notification_type": notification_type,
                    "title": title[:180],
                    "message": message[:1000],
                },
            )
        else:
            db.add(SupportNotification(
                ticket_id=ticket.id, recipient_user_id=recipient_id,
                notification_type=notification_type, title=title[:180], message=message[:1000],
            ))


def _create_ticket(payload: SupportTicketCreateIn, db: Session,
                   user: User | None = None, guest_token_hash: str | None = None) -> SupportTicket:
    organization = None
    membership = None
    if payload.organization_id is not None:
        if user is None:
            raise HTTPException(401, "Sign in before attaching a support ticket to an organization")
        membership = db.query(Membership).filter_by(
            user_id=user.id, organization_id=payload.organization_id, is_active=True
        ).first()
        organization = db.query(Organization).filter_by(
            id=payload.organization_id, is_active=True
        ).first()
        if not membership or not organization:
            raise HTTPException(403, "You do not have access to this organization")
    if payload.branch_id:
        if not user or not organization or not membership:
            raise HTTPException(422, "A branch can only be attached to an authenticated organization ticket")
        branch = db.query(Branch).filter_by(id=payload.branch_id, organization_id=organization.id, is_active=True).first()
        if not branch or not can_access_branch(membership, branch.id):
            raise HTTPException(403, "You do not have access to the selected branch")

    # The support route authenticates the user directly rather than through
    # active_membership. Bind the verified tenant and membership-derived branch
    # scope before inserting the ticket and its dependent support records, or
    # PostgreSQL's restrictive branch RLS policy correctly rejects branch rows.
    if organization is not None and membership is not None:
        set_verified_organization_context(db, organization.id)
        verified_branch_scope = str(payload.branch_id) if payload.branch_id else (membership.branch_scope or "")
        set_verified_branch_scope(db, verified_branch_scope)

    created_at = datetime.now(timezone.utc)
    ticket_priority = payload.priority if user and membership and membership.role in {"org_admin", "branch_admin"} else "normal"
    ticket = SupportTicket(
        ticket_number=_ticket_number(), subject=payload.subject.strip(),
        category=payload.category, priority=ticket_priority, contact_name=payload.contact_name.strip(),
        contact_email=str(payload.contact_email).lower(), contact_phone=payload.contact_phone.strip(),
        organization_id=organization.id if organization else None,
        branch_id=payload.branch_id if organization else None, module_key=payload.module_key,
        created_by_user_id=user.id if user else None,
        guest_token_hash=guest_token_hash,
        response_due_at=_support_sla_deadline(created_at, settings.support_sla_first_response_minutes, ticket_priority),
        sla_due_at=_support_sla_deadline(created_at, settings.support_sla_resolution_minutes, ticket_priority),
    )
    db.add(ticket)
    db.flush()
    # Bind the one guest audit insert to this exact ticket without making the
    # audit_events RLS policy query support_tickets (which can deadlock against
    # concurrent ticket transactions during a rolling deployment).
    if guest_token_hash and db.bind is not None and db.bind.dialect.name == "postgresql":
        # Reassert both guest-scoped settings on the same transaction and
        # connection that will write the audit row. Earlier request-level
        # settings may have been cleared by transaction boundaries or pool
        # lifecycle hooks; never rely on context established before this
        # ticket transaction began.
        db.execute(
            text("""
                SELECT
                    set_config('app.support_guest_token_hash', :token_hash, true),
                    set_config('app.support_guest_ticket_number', :ticket_number, true)
            """),
            {"token_hash": guest_token_hash, "ticket_number": ticket.ticket_number},
        )
    db.add(SupportMessage(
        ticket_id=ticket.id, author_user_id=user.id if user else None,
        author_name=ticket.contact_name, body=payload.message.strip(), is_staff=False,
    ))
    if guest_token_hash and db.bind is not None and db.bind.dialect.name == "postgresql":
        # Use a narrowly-scoped SECURITY DEFINER writer. The function verifies
        # the exact uncommitted ticket number + guest hash before inserting the
        # public-ticket audit event, avoiding fragile GUC-based INSERT RLS.
        db.execute(
            text("SELECT public.onecore_insert_public_support_audit(:ticket_number, :token_hash)"),
            {"ticket_number": ticket.ticket_number, "token_hash": guest_token_hash},
        )
    else:
        _audit(db, user.id if user else None, ticket.organization_id, "support.ticket.created", ticket)
    # Guest ticket rows are intentionally hidden by RLS unless the exact
    # guest credential is present in transaction-local settings. SQLAlchemy
    # expires ORM objects on commit; a refresh after COMMIT can therefore turn
    # a successfully saved ticket into ObjectDeletedError. Keep this request's
    # already-authorized in-memory object alive instead of widening RLS.
    ticket_number = ticket.ticket_number
    ticket_subject = ticket.subject
    if guest_token_hash:
        db.expire_on_commit = False
    # Commit the customer's ticket, first message, and audit record before
    # attempting notification delivery. Notification failures must never
    # roll back a valid support request.
    db.commit()
    try:
        _queue_support_notifications(
            db, ticket, "ticket_created", "New support ticket",
            ticket_number + ": " + ticket_subject, requester=True,
        )
        db.commit()
    except Exception:
        db.rollback()
        logger.exception(
            "Support ticket %s was saved, but notification enqueue failed",
            ticket_number,
        )
    # Do not refresh guest rows here: their post-commit visibility is deliberately
    # restricted by RLS. The in-memory object retains the committed scalar data.
    if not guest_token_hash:
        db.refresh(ticket)
    return ticket



class SupportAttachmentIntent(BaseModel):
    file_name: str = Field(min_length=1, max_length=255)
    content_type: str = Field(min_length=3, max_length=120)
    size_bytes: int = Field(gt=0, le=10 * 1024 * 1024)


class SupportAttachmentScanResult(BaseModel):
    status: str = Field(pattern=r"^(available|rejected)$")


_ALLOWED_ATTACHMENT_TYPES = {
    "application/pdf", "image/jpeg", "image/png", "text/plain", "text/csv",
}


def _storage_client():
    if not settings.integration_object_storage_enabled or not settings.s3_bucket:
        raise HTTPException(503, "Support file storage is not configured")
    if not settings.s3_access_key_id or not settings.s3_secret_access_key:
        raise HTTPException(503, "Support file storage credentials are not configured")
    try:
        import boto3
        return boto3.client(
            "s3", endpoint_url=settings.s3_endpoint_url or None,
            aws_access_key_id=settings.s3_access_key_id,
            aws_secret_access_key=settings.s3_secret_access_key,
            region_name=settings.s3_region or "us-east-1",
        )
    except Exception as exc:
        raise HTTPException(503, "Support file storage is unavailable") from exc


def _safe_attachment_name(value: str) -> str:
    name = Path(value.replace("\\", "/")).name.strip()
    name = re.sub(r"[^A-Za-z0-9._ -]", "_", name)
    if not name or name in {".", ".."}:
        raise HTTPException(422, "Invalid attachment filename")
    return name[:255]


def _create_attachment_upload(ticket: SupportTicket, payload: SupportAttachmentIntent,
                              user: User | None, db: Session) -> dict:
    if ticket.status in {"resolved", "closed", "rejected"}:
        raise HTTPException(409, "Attachments cannot be added to a closed support ticket")
    content_type = payload.content_type.lower().strip()
    if content_type not in _ALLOWED_ATTACHMENT_TYPES:
        raise HTTPException(422, "Unsupported attachment type")
    file_name = _safe_attachment_name(payload.file_name)
    storage = _storage_client()
    object_key = f"support/{ticket.ticket_number}/{uuid.uuid4().hex}"
    try:
        upload_url = storage.generate_presigned_url(
            "put_object",
            Params={"Bucket": settings.s3_bucket, "Key": object_key, "ContentType": content_type,
                    "ContentLength": payload.size_bytes},
            ExpiresIn=300,
        )
    except Exception as exc:
        raise HTTPException(503, "Could not prepare a secure attachment upload") from exc
    attachment = SupportAttachment(
        ticket_id=ticket.id, uploaded_by_user_id=user.id if user else None, file_name=file_name,
        object_key=object_key, content_type=content_type,
        size_bytes=payload.size_bytes, status="pending",
    )
    db.add(attachment)
    db.flush()
    _audit(db, user.id if user else None, ticket.organization_id, "support.attachment.upload_started",
           ticket, f"attachment_id={attachment.id};size_bytes={attachment.size_bytes}")
    db.commit()
    db.refresh(attachment)
    return {
        "id": attachment.id, "upload_url": upload_url,
        "method": "PUT", "required_headers": {"Content-Type": content_type},
        "expires_in": 300,
    }


def _parse_clamav_response(response: str) -> tuple[str, str | None]:
    value = response.strip().rstrip(chr(0))
    if value.endswith(': OK'):
        return 'clean', None
    if value.endswith(' FOUND'):
        return 'infected', value.rsplit(': ', 1)[-1][:-6]
    raise RuntimeError('ClamAV returned an invalid or error response')


def _scan_attachment_object(storage, object_key: str) -> tuple[str, str | None]:
    if not settings.support_attachment_scanning_enabled or not settings.clamav_host.strip():
        raise HTTPException(503, 'Automated attachment scanning is not configured')
    try:
        remote = storage.get_object(Bucket=settings.s3_bucket, Key=object_key)
        body = remote['Body']
        try:
            with socket.create_connection((settings.clamav_host.strip(), settings.clamav_port), timeout=settings.clamav_timeout_seconds) as scanner:
                scanner.settimeout(settings.clamav_timeout_seconds)
                scanner.sendall(b'zINSTREAM' + bytes([0]))
                total = 0
                while True:
                    chunk = body.read(64 * 1024)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > 10 * 1024 * 1024:
                        raise RuntimeError('Attachment exceeds the scanner size limit')
                    scanner.sendall(struct.pack('!I', len(chunk)))
                    scanner.sendall(chunk)
                scanner.sendall(struct.pack('!I', 0))
                chunks = []
                received = 0
                while received < 1024:
                    part = scanner.recv(1024 - received)
                    if not part:
                        break
                    chunks.append(part)
                    received += len(part)
                    if bytes([0]) in part:
                        break
                response = b''.join(chunks).decode('utf-8', errors='replace')
        finally:
            body.close()
        return _parse_clamav_response(response)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(503, 'Automated attachment scan failed; file remains quarantined') from exc

def _complete_attachment(ticket: SupportTicket, attachment_id: int, user: User | None, db: Session) -> dict:
    attachment = db.query(SupportAttachment).filter_by(
        id=attachment_id, ticket_id=ticket.id
    ).with_for_update().first()
    if not attachment:
        raise HTTPException(404, "Support attachment not found")
    if attachment.status != "pending":
        return {"id": attachment.id, "status": attachment.status}
    storage = _storage_client()
    try:
        remote = storage.head_object(Bucket=settings.s3_bucket, Key=attachment.object_key)
    except Exception as exc:
        raise HTTPException(409, "Attachment upload is not present in storage") from exc
    if int(remote.get("ContentLength", -1)) != attachment.size_bytes:
        raise HTTPException(422, "Uploaded attachment size does not match the declared size")
    if remote.get("ContentType", "").lower() != attachment.content_type:
        raise HTTPException(422, "Uploaded attachment content type does not match")
    # Fail closed: only an explicit clean ClamAV verdict releases a file.
    # Scanner outages leave the object private and quarantined.
    if settings.support_attachment_scanning_enabled:
        result, signature = _scan_attachment_object(storage, attachment.object_key)
        attachment.scan_engine = "clamav"
        attachment.scan_result = result
        attachment.scan_signature = signature
        attachment.scanned_at = datetime.now(timezone.utc)
        attachment.status = "available" if result == "clean" else "rejected"
        action = "support.attachment.scan_clean" if result == "clean" else "support.attachment.scan_infected"
        _audit(db, user.id if user else None, ticket.organization_id, action, ticket,
               f"attachment_id={attachment.id};engine=clamav;result={result}")
    else:
        attachment.status = "pending_scan"
        _audit(db, user.id if user else None, ticket.organization_id, "support.attachment.upload_completed",
               ticket, f"attachment_id={attachment.id};status=pending_scan")
    db.commit()
    return {"id": attachment.id, "status": attachment.status,
            "scan_engine": attachment.scan_engine, "scan_result": attachment.scan_result}


def _attachment_download(attachment: SupportAttachment) -> dict:
    if attachment.status != "available":
        raise HTTPException(409, "Attachment is not available for download until its security review is complete")
    storage = _storage_client()
    try:
        url = storage.generate_presigned_url(
            "get_object",
            Params={
                "Bucket": settings.s3_bucket, "Key": attachment.object_key,
                "ResponseContentDisposition": f'attachment; filename="{attachment.file_name}"',
                "ResponseContentType": "application/octet-stream",
            },
            ExpiresIn=120,
        )
    except Exception as exc:
        raise HTTPException(503, "Could not prepare a secure attachment download") from exc
    return {"download_url": url, "expires_in": 120}




def _queue_support_email(db: Session, ticket: SupportTicket, subject: str, body: str,
                         event_key: str, verification_id: int | None = None) -> bool:
    encryption_key = settings.identity_email_encryption_key.strip()
    if not encryption_key or not settings.public_site_url.strip():
        return False
    try:
        encrypted = Fernet(encryption_key.encode()).encrypt(
            json.dumps({"subject": subject[:180], "body": body[:10000]}).encode()
        ).decode()
    except Exception:
        return False
    db.add(SupportEmailOutbox(
        ticket_id=ticket.id, branch_id=ticket.branch_id, verification_id=verification_id,
        recipient_email=ticket.contact_email.lower(), encrypted_payload=encrypted,
        event_key=event_key, status="queued", attempts=0,
        next_attempt_at=datetime.now(timezone.utc),
    ))
    db.flush()
    return True


def _queue_support_verification_email(ticket: SupportTicket, raw_token: str,
                                      verification: SupportTicketVerification, db: Session) -> bool:
    if not settings.public_site_url.strip():
        verification.last_error = "public_site_url_missing"
        return False
    verify_url = settings.public_site_url.rstrip("/") + "/support/verify#ticket=" + ticket.ticket_number + "&token=" + raw_token
    body = (
        f"Hello {ticket.contact_name},\n\n"
        f"We received your OneCore support request ({ticket.ticket_number}). "
        "Verify that you own this email address to access the conversation.\n\n"
        f"Verify your support request: {verify_url}\n\n"
        "This single-use link expires in 30 minutes. If you did not submit this request, ignore this email."
    )
    queued = _queue_support_email(
        db, ticket, "Verify OneCore support request " + ticket.ticket_number,
        body, "verification-" + str(verification.id), verification.id,
    )
    verification.last_error = "" if queued else "identity_email_encryption_key_missing_or_invalid"
    return queued


def _issue_support_verification(ticket: SupportTicket, db: Session) -> tuple[SupportTicketVerification, str, bool]:
    now = datetime.now(timezone.utc)
    raw_token = secrets.token_urlsafe(40)
    # _create_ticket commits before issuing the email verification. PostgreSQL
    # transaction-local guest settings are cleared by that commit, so restore
    # the exact guest credential on this new transaction before the INSERT.
    # The INSERT policy checks guest_token_hash against this setting; RLS stays
    # enabled and the value is scoped to this ticket's verification transaction.
    if ticket.guest_token_hash and db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(
            text("""
                SELECT
                    set_config('app.support_guest_token_hash', :token_hash, true),
                    set_config('app.support_guest_ticket_number', :ticket_number, true)
            """),
            {"token_hash": ticket.guest_token_hash, "ticket_number": ticket.ticket_number},
        )
    verification = SupportTicketVerification(
        ticket_id=ticket.id, ticket_number=ticket.ticket_number, guest_token_hash=ticket.guest_token_hash or "", branch_id=ticket.branch_id,
        email=ticket.contact_email.lower(), token_hash=_hash_token(raw_token), expires_at=now + __import__("datetime").timedelta(minutes=30),
    )
    if ticket.guest_token_hash and db.bind is not None and db.bind.dialect.name == "postgresql":
        # The writer validates the exact public ticket/guest hash before inserting.
        # It returns only the new row id; no broad table privilege or RLS bypass
        # is exposed to the API role.
        verification.id = db.execute(
            text("""
                SELECT public.onecore_insert_public_support_verification(
                    :ticket_id, :ticket_number, :guest_token_hash, :branch_id,
                    :email, :token_hash, :expires_at
                )
            """),
            {
                "ticket_id": ticket.id,
                "ticket_number": ticket.ticket_number,
                "guest_token_hash": ticket.guest_token_hash,
                "branch_id": ticket.branch_id,
                "email": ticket.contact_email.lower(),
                "token_hash": verification.token_hash,
                "expires_at": verification.expires_at,
            },
        ).scalar_one()
    else:
        db.add(verification)
        db.flush()
    queued = _queue_support_verification_email(ticket, raw_token, verification, db)
    db.commit()
    if not (ticket.guest_token_hash and db.bind is not None and db.bind.dialect.name == "postgresql"):
        db.refresh(verification)
    return verification, raw_token, queued


@router.post("/public/tickets", status_code=201)
def create_public_ticket(payload: SupportTicketCreateIn, request: Request, db: Session = Depends(get_db)):
    enforce_public_write_limit(request, "support-ticket-create")
    provisional_access = secrets.token_urlsafe(36)
    _set_guest_context(db, provisional_access)
    ticket = _create_ticket(payload, db, guest_token_hash=_hash_token(provisional_access))
    _set_guest_context(db, provisional_access)
    ticket.status = "pending_verification"
    # Capture response scalars before issuing verification. A failure in the
    # secondary transaction triggers Session.rollback(), which expires ORM
    # state even when expire_on_commit is disabled. Guest RLS then correctly
    # hides the committed ticket from a refresh, so reading ticket attributes
    # in the exception handler can itself fail after the ticket was saved.
    # Returning these already-authorized scalar values preserves the successful
    # create response without widening guest RLS or weakening tenant isolation.
    saved_ticket_number = ticket.ticket_number
    saved_ticket_status = ticket.status
    try:
        verification, _raw_token, email_queued = _issue_support_verification(ticket, db)
    except Exception:
        # Ticket creation is committed before verification is issued. A failure
        # in the secondary verification/outbox transaction must not turn a
        # successfully-created ticket into a lost HTTP response (which makes
        # the browser report a network error and can cause duplicate tickets).
        db.rollback()
        logger.exception("Support ticket %s was saved, but verification enqueue failed", saved_ticket_number)
        return {"ticket_number": saved_ticket_number, "status": saved_ticket_status,
                "verification_required": True,
                "verification_delivery_status": "blocked_verification_error"}
    return {"ticket_number": ticket.ticket_number, "status": ticket.status,
            "verification_required": True,
            "verification_delivery_status": "queued" if email_queued else "blocked_missing_encryption_key",
            "verification_expires_at": verification.expires_at.isoformat()}


def _reopen_support_ticket(ticket: SupportTicket, reason: str, actor_user_id: int | None, db: Session):
    now = datetime.now(timezone.utc)
    if ticket.status not in {"resolved", "closed"}:
        raise HTTPException(409, "Only resolved or closed tickets can be reopened")
    closed_at = _as_utc(ticket.closed_at or ticket.resolved_at)
    if not closed_at or now > closed_at + timedelta(days=settings.support_reopen_window_days):
        raise HTTPException(409, "The permitted ticket reopening window has expired")
    previous = ticket.status
    ticket.status = "reopened"
    ticket.resolved_at = None
    ticket.closed_at = None
    ticket.resolution_confirmed_at = None
    ticket.response_due_at = _support_sla_deadline(now, settings.support_sla_first_response_minutes, ticket.priority)
    ticket.sla_due_at = _support_sla_deadline(now, settings.support_sla_resolution_minutes, ticket.priority)
    ticket.updated_at = now
    db.add(SupportTicketEvent(ticket_id=ticket.id, actor_user_id=actor_user_id,
        event_type="status", previous_value=previous, new_value="reopened", reason=reason.strip()))
    _audit(db, actor_user_id, ticket.organization_id, "support.ticket.reopened", ticket, reason.strip())
    _queue_support_notifications(db, ticket, "ticket_reopened", "Support ticket reopened",
        ticket.ticket_number + ": " + reason.strip())
    db.commit()
    return _ticket_out(ticket, db, include_messages=True)


def _record_support_feedback(ticket: SupportTicket, payload: SupportFeedbackIn,
                              actor_user_id: int | None, db: Session):
    if ticket.status not in {"resolved", "closed"}:
        raise HTTPException(409, "Feedback is available after a ticket is resolved")
    ticket.feedback_rating = payload.rating
    ticket.feedback_comment = payload.comment.strip()
    ticket.resolution_confirmed_at = datetime.now(timezone.utc)
    ticket.updated_at = datetime.now(timezone.utc)
    db.add(SupportTicketEvent(ticket_id=ticket.id, actor_user_id=actor_user_id,
        event_type="feedback", previous_value="", new_value=str(payload.rating),
        reason=payload.comment.strip()))
    _audit(db, actor_user_id, ticket.organization_id, "support.ticket.feedback_submitted",
           ticket, f"rating={payload.rating}")
    db.commit()
    return _ticket_out(ticket, db, include_messages=True)


@router.post("/public/tickets/verification/resend", status_code=202)
def resend_public_ticket_verification(payload: PublicSupportResendIn, request: Request, db: Session = Depends(get_db)):
    enforce_public_write_limit(request, "support-ticket-verification-resend")
    # Always return the same response so references and email addresses cannot be enumerated.
    db.execute(text("SELECT set_config('app.support_ticket_reference', :reference, true)"), {"reference": payload.ticket_number})
    db.execute(text("SELECT set_config('app.support_ticket_email', :email, true)"), {"email": payload.email.strip().lower()})
    ticket = db.query(SupportTicket).filter(
        SupportTicket.ticket_number == payload.ticket_number,
        SupportTicket.contact_email == payload.email.strip().lower(),
        SupportTicket.created_by_user_id.is_(None),
    ).first()
    if ticket and ticket.status not in {"rejected"}:
        db.execute(text("SELECT set_config('app.support_guest_token_hash', :token_hash, true)"), {"token_hash": ticket.guest_token_hash or ""})
        now = datetime.now(timezone.utc)
        latest = db.query(SupportTicketVerification).filter_by(ticket_id=ticket.id).order_by(
            SupportTicketVerification.created_at.desc()
        ).first()
        latest_sent = _as_utc(latest.last_sent_at or latest.created_at) if latest else None
        if not latest or (now - latest_sent).total_seconds() >= 60:
            if latest and latest.consumed_at is None:
                latest.consumed_at = now
            raw_token = secrets.token_urlsafe(40)
            verification = SupportTicketVerification(
                ticket_id=ticket.id, ticket_number=ticket.ticket_number, guest_token_hash=ticket.guest_token_hash or "", branch_id=ticket.branch_id,
                email=ticket.contact_email.lower(), token_hash=_hash_token(raw_token), expires_at=now + __import__("datetime").timedelta(minutes=30),
            )
            db.add(verification)
            db.flush()
            _queue_support_verification_email(ticket, raw_token, verification, db)
            db.commit()
    return {"message": "If the ticket and email match, verification instructions will be sent."}


@router.post("/public/tickets/verify")
def verify_public_ticket(payload: PublicSupportVerificationIn, request: Request, db: Session = Depends(get_db)):
    enforce_public_write_limit(request, "support-ticket-verify")
    now = datetime.now(timezone.utc)
    token_hash = _hash_token(payload.token)
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT set_config('app.support_verification_token_hash', :token_hash, true)"), {"token_hash": token_hash})
    verification = db.query(SupportTicketVerification).filter_by(
        token_hash=token_hash
    ).with_for_update().first()
    if not verification or verification.ticket_id is None:
        raise HTTPException(404, "Support verification request not found")
    if verification.consumed_at is not None or _as_utc(verification.expires_at) <= now or verification.attempts >= 5:
        raise HTTPException(410, "Support verification link is expired or already used")
    ticket = db.query(SupportTicket).filter_by(id=verification.ticket_id, ticket_number=payload.ticket_number).with_for_update().first()
    verification.attempts += 1
    if not ticket or ticket.contact_email.lower() != verification.email.lower() or ticket.status == "rejected":
        db.commit()
        raise HTTPException(404, "Support verification request not found")
    verification.consumed_at = now
    access_token = secrets.token_urlsafe(36)
    ticket.guest_token_hash = _hash_token(access_token)
    previous_status = ticket.status
    if ticket.status == "pending_verification":
        ticket.status = "open"
    ticket.response_due_at = ticket.response_due_at or _support_sla_deadline(now, settings.support_sla_first_response_minutes, ticket.priority)
    ticket.sla_due_at = ticket.sla_due_at or _support_sla_deadline(now, settings.support_sla_resolution_minutes, ticket.priority)
    ticket.updated_at = now
    db.add(SupportTicketEvent(ticket_id=ticket.id, event_type="access_key_rotated" if previous_status != "pending_verification" else "verified",
                              previous_value=previous_status, new_value=ticket.status,
                              reason="Requester email ownership verified; previous access key invalidated"))
    _queue_support_notifications(db, ticket, "ticket_verified", "Support ticket verified",
        ticket.ticket_number + " email ownership was verified.")
    db.commit()
    return {"ticket_number": ticket.ticket_number, "status": ticket.status, "access_token": access_token}


@router.post("/public/tickets/{ticket_number}/reopen")
def reopen_public_support_ticket(
    ticket_number: str, payload: SupportReopenIn, request: Request,
    x_support_access_token: str = Header(default="", alias="X-Support-Access-Token"),
    db: Session = Depends(get_db),
):
    enforce_public_write_limit(request, "support-ticket-reopen")
    ticket = _guest_ticket(db, ticket_number, x_support_access_token)
    return _reopen_support_ticket(ticket, payload.reason, None, db)


@router.post("/public/tickets/{ticket_number}/feedback")
def public_support_ticket_feedback(
    ticket_number: str, payload: SupportFeedbackIn, request: Request,
    x_support_access_token: str = Header(default="", alias="X-Support-Access-Token"),
    db: Session = Depends(get_db),
):
    enforce_public_write_limit(request, "support-ticket-feedback")
    ticket = _guest_ticket(db, ticket_number, x_support_access_token)
    return _record_support_feedback(ticket, payload, None, db)


@router.get("/public/tickets/{ticket_number}")
def read_public_ticket(
    ticket_number: str,
    request: Request,
    x_support_access_token: str = Header(default="", alias="X-Support-Access-Token"),
    db: Session = Depends(get_db),
):
    ticket = _guest_ticket(db, ticket_number, x_support_access_token)
    return _ticket_out(ticket, db, include_messages=True)


@router.post("/public/tickets/{ticket_number}/messages", status_code=201)
def reply_public_ticket(
    ticket_number: str, payload: SupportMessageIn, request: Request,
    x_support_access_token: str = Header(default="", alias="X-Support-Access-Token"),
    db: Session = Depends(get_db),
):
    enforce_public_write_limit(request, "support-ticket-reply")
    ticket = _guest_ticket(db, ticket_number, x_support_access_token)
    if ticket.status in {"resolved", "closed", "rejected"}:
        raise HTTPException(409, "This ticket is closed. Open a new ticket for further assistance.")
    db.add(SupportMessage(ticket_id=ticket.id, author_name=ticket.contact_name,
                          body=payload.body.strip(), is_staff=False))
    ticket.status = "open" if ticket.status == "waiting_on_customer" else ticket.status
    ticket.updated_at = datetime.now(timezone.utc)
    _audit(db, None, ticket.organization_id, "support.ticket.replied", ticket)
    # Persist the requester message independently from best-effort notification delivery.
    db.commit()
    try:
        _queue_support_notifications(db, ticket, "customer_reply", "Customer replied", ticket.ticket_number + ": " + ticket.subject)
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("Support notification enqueue failed after public reply %s", ticket.ticket_number)
    _set_guest_context(db, x_support_access_token)
    return _ticket_out(ticket, db, include_messages=True)


@router.post("/tickets", status_code=201)
def create_authenticated_ticket(
    payload: SupportTicketCreateIn, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    if str(payload.contact_email).lower() != user.email.lower():
        raise HTTPException(422, "Use the email address associated with your signed-in account")
    ticket = _create_ticket(payload, db, user=user)
    return _ticket_out(ticket, db, include_messages=True)


@router.get("/tickets")
def list_my_tickets(
    limit: int = Query(default=50, ge=1, le=100),
    x_organization_id: int | None = Header(default=None, alias="X-Organization-ID"),
    user: User = Depends(current_user), db: Session = Depends(get_db),
):
    # The authenticated workspace sends its selected tenant in X-Organization-ID.
    # Validate membership before querying so a caller cannot enumerate another
    # tenant's support queue by changing the header.
    if x_organization_id is not None:
        membership = db.query(Membership).filter_by(
            user_id=user.id, organization_id=x_organization_id, is_active=True
        ).first()
        if not membership:
            raise HTTPException(403, "You do not have access to this organization")
        visibility = SupportTicket.organization_id == x_organization_id
        allowed_branches = branch_scope_ids(membership)
        if membership.role not in {"org_admin", "branch_admin", "branch_manager"}:
            visibility = and_(visibility, SupportTicket.created_by_user_id == user.id)
        elif membership.role in {"branch_admin", "branch_manager"}:
            visibility = and_(visibility, or_(SupportTicket.created_by_user_id == user.id, SupportTicket.branch_id.isnot(None)))
        if allowed_branches is not None:
            if not allowed_branches:
                visibility = and_(visibility, SupportTicket.branch_id.is_(None))
            else:
                visibility = and_(visibility, or_(SupportTicket.branch_id.is_(None), SupportTicket.branch_id.in_(allowed_branches)))
    else:
        # Without an active organization, expose only the user's personal tickets.
        visibility = and_(
            SupportTicket.organization_id.is_(None),
            SupportTicket.created_by_user_id == user.id,
        )
    rows = db.query(SupportTicket).filter(visibility).order_by(
        SupportTicket.updated_at.desc()
    ).limit(limit).all()
    return [_ticket_out(row, db) for row in rows]


@router.get("/tickets/notifications")
def list_my_support_notifications(
    unread_only: bool = False, limit: int = Query(default=50, ge=1, le=100),
    user: User = Depends(current_user), db: Session = Depends(get_db),
):
    query = db.query(SupportNotification).filter_by(recipient_user_id=user.id)
    if unread_only:
        query = query.filter(SupportNotification.read_at.is_(None))
    rows = query.order_by(SupportNotification.created_at.desc(), SupportNotification.id.desc()).limit(limit).all()
    unread = db.query(SupportNotification).filter_by(recipient_user_id=user.id, read_at=None).count()
    return {"unread_count": unread, "items": [
        {"id": row.id, "ticket_id": row.ticket_id, "notification_type": row.notification_type,
         "title": row.title, "message": row.message, "is_read": row.read_at is not None,
         "created_at": row.created_at.isoformat()} for row in rows
    ]}


@router.get("/tickets/{ticket_number}")
def read_my_ticket(
    ticket_number: str, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    ticket = _user_ticket(db, ticket_number, user)
    return _ticket_out(ticket, db, include_messages=True)


@router.post("/tickets/{ticket_number}/messages", status_code=201)
def reply_my_ticket(
    ticket_number: str, payload: SupportMessageIn,
    user: User = Depends(current_user), db: Session = Depends(get_db),
):
    ticket = _user_ticket(db, ticket_number, user)
    if ticket.status in {"resolved", "closed"}:
        raise HTTPException(409, "This ticket is closed. Open a new ticket for further assistance.")
    db.add(SupportMessage(ticket_id=ticket.id, author_user_id=user.id,
                          author_name=user.full_name or user.email, body=payload.body.strip()))
    ticket.status = "open" if ticket.status == "waiting_on_customer" else ticket.status
    ticket.updated_at = datetime.now(timezone.utc)
    _audit(db, user.id, ticket.organization_id, "support.ticket.replied", ticket)
    _queue_support_notifications(db, ticket, "customer_reply", "Customer replied", ticket.ticket_number + ": " + ticket.subject)
    db.commit()
    return _ticket_out(ticket, db, include_messages=True)



@router.post("/public/tickets/{ticket_number}/attachments", status_code=201)
def create_public_ticket_attachment(
    ticket_number: str, payload: SupportAttachmentIntent,
    request: Request,
    x_support_access_token: str = Header(default="", alias="X-Support-Access-Token"),
    db: Session = Depends(get_db),
):
    enforce_public_write_limit(request, "support-ticket-attachment")
    ticket = _guest_ticket(db, ticket_number, x_support_access_token)
    return _create_attachment_upload(ticket, payload, None, db)


@router.post("/public/tickets/{ticket_number}/attachments/{attachment_id}/complete")
def complete_public_ticket_attachment(
    ticket_number: str, attachment_id: int,
    request: Request,
    x_support_access_token: str = Header(default="", alias="X-Support-Access-Token"),
    db: Session = Depends(get_db),
):
    enforce_public_write_limit(request, "support-ticket-attachment-complete")
    ticket = _guest_ticket(db, ticket_number, x_support_access_token)
    return _complete_attachment(ticket, attachment_id, None, db)


@router.get("/public/tickets/{ticket_number}/attachments/{attachment_id}/download")
def download_public_ticket_attachment(
    ticket_number: str, attachment_id: int,
    x_support_access_token: str = Header(default="", alias="X-Support-Access-Token"),
    db: Session = Depends(get_db),
):
    ticket = _guest_ticket(db, ticket_number, x_support_access_token)
    attachment = db.query(SupportAttachment).filter_by(id=attachment_id, ticket_id=ticket.id).first()
    if not attachment:
        raise HTTPException(404, "Support attachment not found")
    return _attachment_download(attachment)


@router.post("/tickets/{ticket_number}/reopen")
def reopen_authenticated_support_ticket(
    ticket_number: str, payload: SupportReopenIn,
    user: User = Depends(current_user), db: Session = Depends(get_db),
):
    ticket = _user_ticket(db, ticket_number, user)
    return _reopen_support_ticket(ticket, payload.reason, user.id, db)


@router.post("/tickets/{ticket_number}/feedback")
def authenticated_support_ticket_feedback(
    ticket_number: str, payload: SupportFeedbackIn,
    user: User = Depends(current_user), db: Session = Depends(get_db),
):
    ticket = _user_ticket(db, ticket_number, user)
    return _record_support_feedback(ticket, payload, user.id, db)


@router.post("/tickets/{ticket_number}/attachments", status_code=201)
def create_ticket_attachment(
    ticket_number: str, payload: SupportAttachmentIntent,
    user: User = Depends(current_user), db: Session = Depends(get_db),
):
    ticket = _user_ticket(db, ticket_number, user)
    return _create_attachment_upload(ticket, payload, user, db)


@router.post("/tickets/{ticket_number}/attachments/{attachment_id}/complete")
def complete_ticket_attachment(
    ticket_number: str, attachment_id: int,
    user: User = Depends(current_user), db: Session = Depends(get_db),
):
    ticket = _user_ticket(db, ticket_number, user)
    return _complete_attachment(ticket, attachment_id, user, db)


@router.get("/tickets/{ticket_number}/attachments/{attachment_id}/download")
def download_ticket_attachment(
    ticket_number: str, attachment_id: int,
    user: User = Depends(current_user), db: Session = Depends(get_db),
):
    ticket = _user_ticket(db, ticket_number, user)
    attachment = db.query(SupportAttachment).filter_by(id=attachment_id, ticket_id=ticket.id).first()
    if not attachment:
        raise HTTPException(404, "Support attachment not found")
    return _attachment_download(attachment)



@router.post("/admin/tickets/{ticket_number}/attachments/{attachment_id}/scan")
def scan_support_attachment(
    ticket_number: str, attachment_id: int,
    user: User = Depends(require_platform_admin), db: Session = Depends(get_db),
):
    from app.services.support_scanner import scan_s3_attachment

    ticket = db.query(SupportTicket).filter_by(ticket_number=ticket_number).first()
    if not ticket:
        raise HTTPException(404, "Support ticket not found")
    attachment = db.query(SupportAttachment).filter_by(id=attachment_id, ticket_id=ticket.id).first()
    if not attachment:
        raise HTTPException(404, "Support attachment not found")
    if attachment.status != "pending_scan":
        raise HTTPException(409, "Only quarantined attachments can be scanned")
    result = scan_s3_attachment(_storage_client(), attachment)
    attachment.status = "rejected" if result["infected"] else "available"
    attachment.scan_engine = "clamav"
    attachment.scan_result = result["result"]
    attachment.scanned_at = datetime.now(timezone.utc)
    _audit(
        db, user.id, ticket.organization_id, "support.attachment.malware_scanned",
        ticket,
        f"attachment_id={attachment.id};engine=ClamAV;result={result['result']};"
        f"sha256={result['sha256']};bytes={result['bytes_scanned']}",
    )
    db.commit()
    return {
        "id": attachment.id, "status": attachment.status,
        "scanner": "ClamAV", "result": result["result"],
        "sha256": result["sha256"], "bytes_scanned": result["bytes_scanned"],
    }


@router.patch("/admin/tickets/{ticket_number}/attachments/{attachment_id}/scan")
def set_support_attachment_scan_result(
    ticket_number: str, attachment_id: int, payload: SupportAttachmentScanResult,
    user: User = Depends(require_platform_admin), db: Session = Depends(get_db),
):
    ticket = db.query(SupportTicket).filter_by(ticket_number=ticket_number).first()
    if not ticket:
        raise HTTPException(404, "Support ticket not found")
    attachment = db.query(SupportAttachment).filter_by(id=attachment_id, ticket_id=ticket.id).first()
    if not attachment:
        raise HTTPException(404, "Support attachment not found")
    if attachment.status != "pending_scan":
        raise HTTPException(409, "Only quarantined attachments can receive a security review decision")
    if payload.status == "available":
        raise HTTPException(409, "Attachments can only be released by a successful automated malware scan")
    attachment.status = payload.status
    _audit(db, user.id, ticket.organization_id, "support.attachment.security_reviewed",
           ticket, f"attachment_id={attachment.id};status={attachment.status}")
    db.commit()
    return {"id": attachment.id, "status": attachment.status}


@router.get("/admin/tickets/{ticket_number}/attachments/{attachment_id}/download")
def download_support_attachment_admin(
    ticket_number: str, attachment_id: int,
    user: User = Depends(require_platform_admin), db: Session = Depends(get_db),
):
    ticket = db.query(SupportTicket).filter_by(ticket_number=ticket_number).first()
    if not ticket:
        raise HTTPException(404, "Support ticket not found")
    attachment = db.query(SupportAttachment).filter_by(id=attachment_id, ticket_id=ticket.id).first()
    if not attachment:
        raise HTTPException(404, "Support attachment not found")
    return _attachment_download(attachment)


@router.get("/admin/tickets")
def list_support_queue(
    status: str | None = Query(default=None, pattern=r"^(pending_verification|open|assigned|in_progress|waiting_on_customer|waiting_on_internal|escalated|resolved|closed|reopened|rejected)$"),
    priority: str | None = Query(default=None, pattern=r"^(low|normal|high|urgent)$"),
    category: str | None = Query(default=None, max_length=48),
    created_from: date | None = None,
    created_to: date | None = None,
    assigned_to_user_id: int | None = Query(default=None, gt=0),
    organization_id: int | None = Query(default=None, gt=0),
    search: str | None = Query(default=None, max_length=120),
    overdue_only: bool = False,
    limit: int = Query(default=100, ge=1, le=250),
    source: str | None = Query(default=None, pattern=r"^(organization|authenticated|public)$"),
    user: User = Depends(require_platform_permission("support.read")), db: Session = Depends(get_db),
):
    query = db.query(SupportTicket)
    if source == "organization":
        query = query.filter(SupportTicket.organization_id.is_not(None))
    elif source == "authenticated":
        query = query.filter(SupportTicket.created_by_user_id.is_not(None), SupportTicket.organization_id.is_(None))
    elif source == "public":
        query = query.filter(SupportTicket.created_by_user_id.is_(None))
    if status:
        query = query.filter_by(status=status)
    if priority:
        query = query.filter_by(priority=priority)
    if category:
        query = query.filter_by(category=category)
    if created_from:
        query = query.filter(SupportTicket.created_at >= datetime.combine(created_from, datetime.min.time(), tzinfo=timezone.utc))
    if created_to:
        query = query.filter(SupportTicket.created_at < datetime.combine(created_to + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc))
    if assigned_to_user_id is not None:
        query = query.filter_by(assigned_to_user_id=assigned_to_user_id)
    if organization_id is not None:
        query = query.filter_by(organization_id=organization_id)
    if search:
        term = f"%{search.strip()}%"
        query = query.filter(or_(SupportTicket.ticket_number.ilike(term), SupportTicket.subject.ilike(term), SupportTicket.contact_email.ilike(term)))
    if overdue_only:
        query = query.filter(SupportTicket.sla_due_at < datetime.now(timezone.utc), SupportTicket.status.notin_(["resolved", "closed", "rejected"]))
    rows = query.order_by(SupportTicket.updated_at.desc()).limit(limit).all()
    return [_ticket_out(row, db) for row in rows]


@router.post("/tickets/notifications/{notification_id}/read")
def mark_my_support_notification_read(
    notification_id: int, user: User = Depends(current_user), db: Session = Depends(get_db),
):
    row = db.query(SupportNotification).filter_by(id=notification_id, recipient_user_id=user.id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Support notification not found")
    if row.read_at is None:
        row.read_at = datetime.now(timezone.utc)
        db.commit()
    return {"id": row.id, "is_read": True, "read_at": row.read_at.isoformat()}


@router.get("/admin/email-outbox")
def list_support_email_outbox(
    status: str | None = Query(default=None, pattern=r"^(queued|sent|failed)$"),
    limit: int = Query(default=100, ge=1, le=200),
    user: User = Depends(require_platform_permission("support.read")), db: Session = Depends(get_db),
):
    query = db.query(SupportEmailOutbox)
    if status:
        query = query.filter_by(status=status)
    rows = query.order_by(SupportEmailOutbox.created_at.desc(), SupportEmailOutbox.id.desc()).limit(limit).all()
    return [{"id": row.id, "ticket_id": row.ticket_id, "recipient_email": row.recipient_email,
             "status": row.status, "attempts": row.attempts, "last_error": row.last_error,
             "provider_message_id": row.provider_message_id, "created_at": row.created_at.isoformat(),
             "sent_at": row.sent_at.isoformat() if row.sent_at else None} for row in rows]


@router.post("/admin/email-outbox/{delivery_id}/retry")
def retry_support_email_delivery(
    delivery_id: int, user: User = Depends(require_platform_permission("support.manage")),
    db: Session = Depends(get_db),
):
    row = db.query(SupportEmailOutbox).filter_by(id=delivery_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Support email delivery not found")
    if row.status != "failed":
        raise HTTPException(409, "Only permanently failed support email deliveries can be retried manually")
    row.status = "queued"
    row.attempts = 0
    row.next_attempt_at = datetime.now(timezone.utc)
    row.last_error = ""
    db.add(SupportTicketEvent(ticket_id=row.ticket_id, actor_user_id=user.id,
        event_type="email_delivery", previous_value="failed", new_value="retry_queued",
        reason="Manually requeued by an authorised support administrator"))
    db.commit()
    return {"id": row.id, "status": row.status, "attempts": row.attempts}


@router.get("/admin/notifications")
def list_support_notifications(
    unread_only: bool = False, limit: int = Query(default=50, ge=1, le=100),
    user: User = Depends(require_platform_permission("support.read")), db: Session = Depends(get_db),
):
    query = db.query(SupportNotification).filter_by(recipient_user_id=user.id)
    if unread_only:
        query = query.filter(SupportNotification.read_at.is_(None))
    rows = query.order_by(SupportNotification.created_at.desc(), SupportNotification.id.desc()).limit(limit).all()
    unread = db.query(SupportNotification).filter_by(recipient_user_id=user.id, read_at=None).count()
    return {"unread_count": unread, "items": [
        {"id": row.id, "ticket_id": row.ticket_id, "notification_type": row.notification_type,
         "title": row.title, "message": row.message, "is_read": row.read_at is not None,
         "created_at": row.created_at.isoformat()} for row in rows
    ]}


@router.post("/admin/notifications/{notification_id}/read")
def mark_support_notification_read(
    notification_id: int, user: User = Depends(require_platform_permission("support.read")),
    db: Session = Depends(get_db),
):
    row = db.query(SupportNotification).filter_by(id=notification_id, recipient_user_id=user.id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Support notification not found")
    if row.read_at is None:
        row.read_at = datetime.now(timezone.utc)
        db.commit()
    return {"id": row.id, "is_read": True, "read_at": row.read_at.isoformat()}


@router.get("/admin/reports/summary")
def support_reporting_summary(
    created_from: date | None = None, created_to: date | None = None,
    user: User = Depends(require_platform_permission("support.read")), db: Session = Depends(get_db),
):
    query = db.query(SupportTicket)
    if created_from:
        query = query.filter(SupportTicket.created_at >= datetime.combine(created_from, datetime.min.time(), tzinfo=timezone.utc))
    if created_to:
        query = query.filter(SupportTicket.created_at < datetime.combine(created_to + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc))
    tickets = query.all()
    now = datetime.now(timezone.utc)
    status_counts: dict[str, int] = {}
    category_counts: dict[str, int] = {}
    priority_counts: dict[str, int] = {}
    response_minutes = []
    resolution_minutes = []
    feedback_scores = []
    response_breaches = 0
    resolution_breaches = 0
    for ticket in tickets:
        status_counts[ticket.status] = status_counts.get(ticket.status, 0) + 1
        category_counts[ticket.category] = category_counts.get(ticket.category, 0) + 1
        priority_counts[ticket.priority] = priority_counts.get(ticket.priority, 0) + 1
        created = _as_utc(ticket.created_at)
        first_response = _as_utc(ticket.first_response_at)
        resolved = _as_utc(ticket.resolved_at or ticket.closed_at)
        if created and first_response:
            response_minutes.append((first_response - created).total_seconds() / 60)
        if created and resolved:
            resolution_minutes.append((resolved - created).total_seconds() / 60)
        if ticket.feedback_rating is not None:
            feedback_scores.append(ticket.feedback_rating)
        if ticket.first_response_at is None and _as_utc(ticket.response_due_at) and _as_utc(ticket.response_due_at) < now and ticket.status not in {"rejected", "pending_verification", "resolved", "closed"}:
            response_breaches += 1
        if _as_utc(ticket.sla_due_at) and _as_utc(ticket.sla_due_at) < now and ticket.status not in {"rejected", "pending_verification", "resolved", "closed"}:
            resolution_breaches += 1
    return {
        "total_tickets": len(tickets), "status_counts": status_counts,
        "category_counts": category_counts, "priority_counts": priority_counts,
        "open_tickets": sum(count for status, count in status_counts.items() if status not in {"resolved", "closed", "rejected"}),
        "first_response_sla_breaches": response_breaches,
        "resolution_sla_breaches": resolution_breaches,
        "average_first_response_minutes": round(sum(response_minutes) / len(response_minutes), 2) if response_minutes else None,
        "average_resolution_minutes": round(sum(resolution_minutes) / len(resolution_minutes), 2) if resolution_minutes else None,
        "average_feedback_rating": round(sum(feedback_scores) / len(feedback_scores), 2) if feedback_scores else None,
        "feedback_count": len(feedback_scores), "generated_at": now.isoformat(),
    }


@router.get("/admin/sla/summary")
def support_sla_summary(user: User = Depends(require_platform_permission("support.read")), db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    open_query = db.query(SupportTicket).filter(SupportTicket.status.notin_(["resolved", "closed", "rejected", "pending_verification"]))
    open_count = open_query.count()
    overdue_count = open_query.filter(SupportTicket.sla_due_at < now).count()
    first_response_overdue = open_query.filter(SupportTicket.first_response_at.is_(None), SupportTicket.response_due_at < now).count()
    return {"open_tickets": open_count, "resolution_sla_breached": overdue_count,
            "first_response_sla_breached": first_response_overdue,
            "warning_count": open_query.filter(or_(SupportTicket.response_sla_warning_at.isnot(None), SupportTicket.resolution_sla_warning_at.isnot(None))).count(),
            "checked_at": now.isoformat()}


@router.get("/admin/tickets/{ticket_number}/events")
def support_ticket_events(ticket_number: str, user: User = Depends(require_platform_permission("support.read")), db: Session = Depends(get_db)):
    ticket = db.query(SupportTicket).filter_by(ticket_number=ticket_number).first()
    if not ticket:
        raise HTTPException(404, "Support ticket not found")
    rows = db.query(SupportTicketEvent).filter_by(ticket_id=ticket.id).order_by(SupportTicketEvent.created_at.asc(), SupportTicketEvent.id.asc()).all()
    return [{"id": row.id, "event_type": row.event_type, "previous_value": row.previous_value,
             "new_value": row.new_value, "reason": row.reason, "created_at": row.created_at.isoformat()} for row in rows]


@router.get("/admin/tickets/{ticket_number}")
def read_support_ticket_admin(
    ticket_number: str,
    user: User = Depends(require_platform_permission("support.read")), db: Session = Depends(get_db),
):
    ticket = db.query(SupportTicket).filter_by(ticket_number=ticket_number).first()
    if not ticket:
        raise HTTPException(404, "Support ticket not found")
    return _ticket_out(ticket, db, include_messages=True, include_internal_messages=True)


class SupportInternalNoteIn(BaseModel):
    body: str = Field(min_length=2, max_length=10000)


@router.post("/admin/tickets/{ticket_number}/notes", status_code=201)
def add_internal_support_note(
    ticket_number: str, payload: SupportInternalNoteIn,
    user: User = Depends(require_platform_permission("support.manage")), db: Session = Depends(get_db),
):
    ticket = db.query(SupportTicket).filter_by(ticket_number=ticket_number).first()
    if not ticket:
        raise HTTPException(404, "Support ticket not found")
    db.add(SupportMessage(
        ticket_id=ticket.id, author_user_id=user.id,
        author_name=user.full_name or user.email, body=payload.body.strip(),
        is_staff=True, is_internal=True,
    ))
    ticket.updated_at = datetime.now(timezone.utc)
    _audit(db, user.id, ticket.organization_id, "support.ticket.internal_note_added", ticket)
    db.commit()
    return _ticket_out(ticket, db, include_messages=True, include_internal_messages=True)


@router.post("/admin/tickets/{ticket_number}/messages", status_code=201)
def reply_as_support(
    ticket_number: str, payload: SupportMessageIn,
    user: User = Depends(require_platform_permission("support.manage")), db: Session = Depends(get_db),
):
    ticket = db.query(SupportTicket).filter_by(ticket_number=ticket_number).first()
    if not ticket:
        raise HTTPException(404, "Support ticket not found")
    db.add(SupportMessage(ticket_id=ticket.id, author_user_id=user.id,
                          author_name=user.full_name or user.email, body=payload.body.strip(), is_staff=True))
    if ticket.first_response_at is None:
        ticket.first_response_at = datetime.now(timezone.utc)
    if ticket.status in {"open", "assigned"}:
        ticket.status = "in_progress"
    ticket.updated_at = datetime.now(timezone.utc)
    _audit(db, user.id, ticket.organization_id, "support.staff.replied", ticket)
    if ticket.created_by_user_id is not None:
        db.add(SystemNotice(
            organization_id=None, title=f"Support replied to ticket {ticket.ticket_number}",
            message=f"Our support team replied to {ticket.subject}. Open your support conversation to view the response.",
            severity="info", audience={"user_ids": [ticket.created_by_user_id], "support_ticket_id": ticket.id},
            status="published", starts_at=datetime.now(timezone.utc), created_by=user.id, approved_by=user.id,
        ))
    if ticket.created_by_user_id is None:
        queued = _queue_support_email(db, ticket, "OneCore support replied to " + ticket.ticket_number,
            "OneCore Support has replied to your ticket " + ticket.ticket_number + ". Open your secure ticket tracking page to read the response: " + settings.public_site_url.rstrip("/") + "/support",
            "reply-" + str(ticket.id) + "-" + uuid.uuid4().hex)
        db.add(SupportTicketEvent(ticket_id=ticket.id, actor_user_id=user.id, event_type="email_delivery",
            previous_value="", new_value="queued" if queued else "blocked_missing_encryption_key",
            reason="Encrypted support email queued for asynchronous provider delivery"))
    # Commit the actual staff reply, audit event and requester delivery outbox first.
    # Notification RLS failures must never roll back a reply already written by support.
    db.commit()
    try:
        _queue_support_notifications(db, ticket, "staff_reply", "Support replied", "OneCore Support replied to " + ticket.ticket_number, requester=True)
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("Support notification enqueue failed after staff reply %s", ticket.ticket_number)
    return _ticket_out(ticket, db, include_messages=True, include_internal_messages=True)


@router.patch("/admin/tickets/{ticket_number}")
def update_support_ticket(
    ticket_number: str, payload: SupportStatusIn,
    user: User = Depends(require_platform_permission("support.manage")), db: Session = Depends(get_db),
):
    ticket = db.query(SupportTicket).filter_by(ticket_number=ticket_number).first()
    if not ticket:
        raise HTTPException(404, "Support ticket not found")
    now = datetime.now(timezone.utc)
    previous_status = ticket.status
    previous_priority = ticket.priority
    previous_assignee_id = ticket.assigned_to_user_id
    allowed = {
        "pending_verification": {"open", "rejected"},
        "open": {"assigned", "in_progress", "waiting_on_customer", "waiting_on_internal", "escalated", "resolved", "rejected"},
        "assigned": {"in_progress", "waiting_on_customer", "waiting_on_internal", "escalated", "resolved", "open"},
        "in_progress": {"waiting_on_customer", "waiting_on_internal", "escalated", "resolved", "open"},
        "waiting_on_customer": {"in_progress", "escalated", "resolved", "closed"},
        "waiting_on_internal": {"in_progress", "escalated", "resolved"},
        "escalated": {"assigned", "in_progress", "waiting_on_customer", "resolved"},
        "resolved": {"closed", "reopened"},
        "closed": {"reopened"},
        "reopened": {"assigned", "in_progress", "waiting_on_customer", "resolved"},
        "rejected": set(),
    }
    if payload.status != previous_status and payload.status not in allowed.get(previous_status, set()):
        raise HTTPException(409, f"Invalid support status transition: {previous_status} -> {payload.status}")
    if payload.status != previous_status and len(payload.reason.strip()) < 4:
        raise HTTPException(422, "A meaningful reason is required for every support status change")
    if payload.priority is not None and payload.priority != previous_priority and len(payload.reason.strip()) < 4:
        raise HTTPException(422, "A meaningful reason is required for every support priority change")
    if payload.assigned_to_user_id is not None and payload.assigned_to_user_id != previous_assignee_id and len(payload.reason.strip()) < 4:
        raise HTTPException(422, "A meaningful reason is required for every support assignment change")
    if payload.status != previous_status:
        db.add(SupportTicketEvent(ticket_id=ticket.id, actor_user_id=user.id, event_type="status",
                                  previous_value=previous_status, new_value=payload.status, reason=payload.reason.strip()))
        ticket.status = payload.status
        if payload.status == "resolved":
            ticket.resolved_at = now
        elif payload.status == "closed":
            ticket.closed_at = now
        elif payload.status == "reopened":
            ticket.resolved_at = None
            ticket.closed_at = None
    if payload.priority is not None and payload.priority != ticket.priority:
        db.add(SupportTicketEvent(ticket_id=ticket.id, actor_user_id=user.id, event_type="priority",
                                  previous_value=ticket.priority, new_value=payload.priority, reason=payload.reason.strip()))
        ticket.priority = payload.priority
        if ticket.first_response_at is None:
            ticket.response_due_at = _support_sla_deadline(now, settings.support_sla_first_response_minutes, ticket.priority)
        if ticket.status not in {"resolved", "closed", "rejected"}:
            ticket.sla_due_at = _support_sla_deadline(now, settings.support_sla_resolution_minutes, ticket.priority)
    if payload.assigned_to_user_id is not None and payload.assigned_to_user_id != ticket.assigned_to_user_id:
        assignee = db.get(User, payload.assigned_to_user_id)
        if not assignee or not assignee.is_active or assignee.platform_role not in {"root_superadmin", "platform_admin"}:
            raise HTTPException(422, "Assignee must be an active platform administrator")
        db.add(SupportTicketEvent(ticket_id=ticket.id, actor_user_id=user.id, event_type="assignment",
                                  previous_value=str(ticket.assigned_to_user_id or ""), new_value=str(assignee.id),
                                  reason=payload.reason.strip()))
        ticket.assigned_to_user_id = assignee.id
        if ticket.status == "open":
            db.add(SupportTicketEvent(ticket_id=ticket.id, actor_user_id=user.id, event_type="status",
                                      previous_value="open", new_value="assigned", reason=payload.reason.strip()))
            ticket.status = "assigned"
    ticket.updated_at = now
    _audit(db, user.id, ticket.organization_id, "support.ticket.updated", ticket,
           f"status={ticket.status};priority={ticket.priority};assigned_to={ticket.assigned_to_user_id}")
    if ticket.assigned_to_user_id != previous_assignee_id and ticket.assigned_to_user_id:
        _queue_support_notifications(db, ticket, "ticket_assigned", "Support ticket assigned",
            ticket.ticket_number + " has been assigned to you.", requester=True, assigned_only=True)
    if ticket.status != previous_status:
        _queue_support_notifications(db, ticket, "ticket_status_changed", "Support ticket status updated",
            ticket.ticket_number + " is now " + ticket.status.replace("_", " ") + ".", requester=True)
    if ticket.priority != previous_priority:
        _queue_support_notifications(db, ticket, "ticket_priority_changed", "Support ticket priority updated",
            ticket.ticket_number + " priority changed to " + ticket.priority + ".", requester=True)
    if ticket.created_by_user_id is None and payload.status != previous_status:
        queued = _queue_support_email(db, ticket, "OneCore support ticket status updated: " + ticket.ticket_number,
            "Your OneCore support ticket " + ticket.ticket_number + " is now " + ticket.status.replace("_", " ") + ". Sign in to your secure ticket tracking page to view details: " + settings.public_site_url.rstrip("/") + "/support",
            "status-" + str(ticket.id) + "-" + uuid.uuid4().hex)
        db.add(SupportTicketEvent(ticket_id=ticket.id, actor_user_id=user.id, event_type="email_delivery",
            previous_value="", new_value="queued" if queued else "blocked_missing_encryption_key",
            reason="Encrypted support email queued for asynchronous provider delivery"))
    db.commit()
    return _ticket_out(ticket, db, include_messages=True, include_internal_messages=True)
