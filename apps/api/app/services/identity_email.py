"""Encrypted transactional email enqueueing for account verification and recovery."""
import json
import hashlib
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import text
from app.core.integration_registry_models import PlatformIntegrationCredential

from app.core.config import settings
from app.core.identity_models import IdentityEmailDelivery


def _fernet() -> Fernet:
    key = settings.identity_email_encryption_key.strip()
    if not key:
        raise RuntimeError("IDENTITY_EMAIL_ENCRYPTION_KEY is not configured")
    try:
        return Fernet(key.encode("ascii"))
    except (ValueError, UnicodeEncodeError) as exc:
        raise RuntimeError("IDENTITY_EMAIL_ENCRYPTION_KEY is invalid") from exc


def encrypt_workflow_channel_payload(payload: dict[str, str]) -> str:
    """Encrypt SMS/WhatsApp content before it enters the tenant delivery outbox."""
    if not isinstance(payload, dict) or not payload or any(
        not isinstance(key, str) or not isinstance(value, str)
        for key, value in payload.items()
    ):
        raise ValueError("Workflow channel payload must contain only text fields")
    encoded = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return _fernet().encrypt(encoded).decode("ascii")


def decrypt_workflow_channel_payload(ciphertext: str) -> dict[str, str]:
    """Decrypt channel content only inside the dedicated delivery worker."""
    try:
        raw = _fernet().decrypt(ciphertext.encode("ascii"))
        payload = json.loads(raw.decode("utf-8"))
    except (InvalidToken, UnicodeError, ValueError, TypeError) as exc:
        raise RuntimeError("Workflow notification payload cannot be decrypted") from exc
    if not isinstance(payload, dict) or any(
        not isinstance(key, str) or not isinstance(value, str)
        for key, value in payload.items()
    ):
        raise RuntimeError("Workflow notification payload has an invalid shape")
    if not {"to", "body", "callback_token"}.issubset(payload):
        raise RuntimeError("Workflow notification payload is incomplete")
    return payload


def _validate_delivery_configuration(db=None) -> None:
    # Resolve the configured shared provider inside the caller's transaction;
    # never open a second connection while an outbox transaction is in flight.
    shared_ready = False
    if db is not None:
        bind = getattr(db, "bind", None)
        if bind is not None and bind.dialect.name == "postgresql":
            db.execute(text("SELECT set_config('app.integration_worker', 'true', true)"))
        shared_row = db.query(PlatformIntegrationCredential).filter_by(
            provider_key="email_provider", enabled=True
        ).first()
        if shared_row is not None:
            from cryptography.fernet import Fernet
            try:
                shared_values = json.loads(Fernet(settings.integration_credentials_encryption_key.encode("ascii")).decrypt(
                    shared_row.encrypted_payload.encode("ascii")
                ).decode("utf-8"))
                shared_ready = bool(shared_values.get("api_key", "").strip() and shared_values.get("from_email", "").strip())
            except Exception:
                shared_ready = False
    legacy_ready = bool(settings.integration_email_enabled and settings.resend_api_key.strip() and settings.email_from.strip())
    if not ((shared_ready or legacy_ready) and settings.public_site_url.strip()):
        raise RuntimeError("Transactional email delivery is not configured for a shared or legacy provider")
    production = settings.app_env.strip().lower() in {"production", "prod"}
    if production and not settings.public_site_url.strip().startswith("https://"):
        raise RuntimeError("Production transactional email links must use HTTPS")


def _enqueue(
    db,
    *,
    user_id: int,
    purpose: str,
    token_hash: str,
    recipient_email: str,
    subject: str,
    body: str,
    expires_at: datetime,
    attachments: list[dict[str, str]] | None = None,
    sender_name: str = "",
) -> IdentityEmailDelivery:
    if purpose not in {"email_verification", "password_reset", "workflow_assignment", "workflow_escalation", "organization_registration", "project_client_invitation", "payroll_payslip", "document_lifecycle_reminder"}:
        raise ValueError("Unsupported identity email purpose")
    if int(user_id) <= 0 or not token_hash or len(token_hash) != 64:
        raise ValueError("A verified account ID and token digest are required")
    _validate_delivery_configuration(db)
    cipher = _fernet()
    payload = {
        "recipient_email": recipient_email.strip().lower(),
        "subject": subject,
        "body": body,
        "sender_name": str(sender_name or "")[:120],
    }
    if attachments:
        if len(attachments) > 1 or any(
            set(item) != {"filename", "content"}
            or not isinstance(item.get("filename"), str)
            or not isinstance(item.get("content"), str)
            or not item["filename"].lower().endswith(".pdf")
            or len(item["content"]) > 8_000_000
            for item in attachments
        ):
            raise ValueError("Payroll email supports one bounded PDF attachment")
        payload["attachments"] = attachments
    if not payload["recipient_email"] or len(payload["recipient_email"]) > 320:
        raise ValueError("A valid recipient email address is required")
    encoded = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ciphertext = cipher.encrypt(encoded).decode("ascii")
    now = datetime.now(timezone.utc)
    expiry = expires_at if expires_at.tzinfo else expires_at.replace(tzinfo=timezone.utc)
    if expiry <= now:
        raise ValueError("Identity email expiry must be in the future")
    row = IdentityEmailDelivery(
        user_id=int(user_id),
        purpose=purpose,
        event_key=f"{purpose}:{token_hash}",
        payload_ciphertext=ciphertext,
        status="pending",
        attempts=0,
        next_attempt_at=now,
        expires_at=expiry,
        last_error="",
        created_at=now,
        updated_at=now,
    )
    db.add(row)
    return row


def queue_verification_email(
    db,
    *,
    user_id: int,
    email: str,
    full_name: str,
    token: str,
    token_hash: str,
    expires_at: datetime,
    validity_hours: int = 24,
) -> IdentityEmailDelivery:
    verify_url = (
        settings.public_site_url.rstrip("/")
        + "/verify-email?token="
        + quote(token, safe="")
    )
    body = (
        f"Hello {full_name},\n\n"
        "Thank you for registering your organization with OneCore. "
        f"Verify your email address within {validity_hours} hours using this link:\n\n"
        f"{verify_url}\n\n"
        "If you did not request this registration, you can ignore this email."
    )
    return _enqueue(
        db,
        user_id=user_id,
        purpose="email_verification",
        token_hash=token_hash,
        recipient_email=email,
        subject="Verify your OneCore account",
        body=body,
        expires_at=expires_at,
    )


def queue_organization_invitation_email(
    db,
    *,
    user_id: int,
    email: str,
    full_name: str,
    organization_name: str,
    token: str,
    token_hash: str,
    expires_at: datetime,
    accept_path: str = "/accept-invitation",
) -> IdentityEmailDelivery:
    """Queue an encrypted, single-use invitation email."""
    if not accept_path.startswith("/") or "://" in accept_path:
        raise ValueError("Invitation acceptance path must be a local application path")
    invite_url = (
        settings.public_site_url.rstrip("/")
        + accept_path
        + ("&" if "?" in accept_path or "#" in accept_path else "?")
        + "token="
        + quote(token, safe="")
    )
    if accept_path.startswith("/accept-invitation#kind=platform"):
        body = (
            f"Hello {full_name or 'there'},\n\n"
            "You have been invited to join OneCore as platform staff. "
            "This single-use link expires in seven days and verifies control of this email address. "
            "If you are new to OneCore, create your account on the secure page. "
            "If you already have an account, sign in using this email address and accept the invitation. "
            "Privileged platform access requires multi-factor authentication.\n\n"
            f"{invite_url}\n\n"
            "If you were not expecting this invitation, ignore this email."
        )
    else:
        body = (
            f"Hello {full_name or 'there'},\n\n"
            f"You have been invited to join {organization_name} on OneCore. "
            "The invitation expires in seven days. Open the secure link below, "
            "If you are new to OneCore, create your account on that page using this invited email address and verify it. "
            "If you already have an account, sign in with this email address to accept your role:\n\n"
            f"{invite_url}\n\n"
            "If you were not expecting this invitation, you can ignore this email."
        )
    # Reuse the existing encrypted transactional outbox delivery class and worker.
    # The event key is tied to the invitation token digest for idempotency.
    return _enqueue(
        db,
        user_id=user_id,
        purpose="workflow_assignment",
        token_hash=token_hash,
        recipient_email=email,
        subject=f"You are invited to {organization_name} on OneCore",
        body=body,
        expires_at=expires_at,
    )


def queue_organization_registration_email(
    db, *, user_id: int, email: str, full_name: str, payment_token: str,
    amount: str, currency: str, interval: str, expires_at: datetime,
) -> IdentityEmailDelivery:
    payment_url = settings.public_site_url.rstrip("/") + "/complete-registration?token=" + quote(payment_token, safe="")
    body = (
        f"Hello {full_name},\n\n"
        "Your request for a OneCore business account has been received.\n\n"
        f"Selected modules total: {currency} {amount} ({interval}).\n\n"
        "Open the secure payment link below and complete the M-Pesa prompt to activate your business account and selected modules.\n\n"
        f"Continue to payment: {payment_url}\n\n"
        "This secure link expires in 48 hours. If you did not request this account, ignore this email."
    )
    return _enqueue(
        db, user_id=user_id, purpose="organization_registration",
        token_hash=hashlib.sha256(payment_token.encode("utf-8")).hexdigest(),
        recipient_email=email, subject="OneCore business account request received",
        body=body, expires_at=expires_at,
    )


def queue_password_reset_email(
    db,
    *,
    user_id: int,
    email: str,
    full_name: str,
    token: str,
    token_hash: str,
    expires_at: datetime,
) -> IdentityEmailDelivery:
    # The secret remains in the URL fragment and is not sent to web-server access logs.
    reset_url = (
        settings.public_site_url.rstrip("/")
        + "/reset-password#token="
        + quote(token, safe="")
    )
    body = (
        f"Hello {full_name or 'OneCore user'},\n\n"
        "A password reset was requested for your OneCore account. "
        "Use this link within 30 minutes to choose a new password:\n\n"
        f"{reset_url}\n\n"
        "If you did not request this change, ignore this email. "
        "Your current password will remain active."
    )
    return _enqueue(
        db,
        user_id=user_id,
        purpose="password_reset",
        token_hash=token_hash,
        recipient_email=email,
        subject="Reset your OneCore password",
        body=body,
        expires_at=expires_at,
    )


def decrypt_identity_email_payload(row: IdentityEmailDelivery) -> dict:
    """Decrypt a delivery only inside the trusted email worker or a controlled test."""
    try:
        raw = _fernet().decrypt(row.payload_ciphertext.encode("ascii"))
        payload = json.loads(raw.decode("utf-8"))
    except (InvalidToken, UnicodeError, ValueError, TypeError) as exc:
        raise RuntimeError("Identity email payload cannot be decrypted") from exc
    required = {"recipient_email", "subject", "body"}
    if not isinstance(payload, dict) or not required.issubset(payload) or set(payload) - required - {"attachments", "sender_name"}:
        raise RuntimeError("Identity email payload has an invalid shape")
    if not all(isinstance(payload[key], str) for key in required):
        raise RuntimeError("Identity email payload fields must be text")
    attachments = payload.get("attachments", [])
    if not isinstance(attachments, list) or len(attachments) > 1 or any(
        not isinstance(item, dict) or set(item) != {"filename", "content"}
        or not isinstance(item["filename"], str) or not item["filename"].lower().endswith(".pdf")
        or not isinstance(item["content"], str) or len(item["content"]) > 8_000_000
        for item in attachments
    ):
        raise RuntimeError("Identity email attachment payload is invalid")
    return payload


def payroll_payslip_event_key(organization_id: int, run_id: int, payslip_id: int, attempt: int = 0) -> str:
    """Return a non-PII, deterministic event key for one employee's payslip email."""
    material = f"{int(organization_id)}:{int(run_id)}:{int(payslip_id)}:{int(attempt)}"
    digest = hashlib.sha256(material.encode("utf-8")).hexdigest()
    return f"payroll_payslip:{int(run_id):016x}{int(payslip_id):016x}{digest[:32]}"


def queue_payroll_payslip_email(
    db, *, user_id: int, email: str, employee_name: str, organization_name: str,
    period_start: str, period_end: str, organization_id: int, run_id: int,
    payslip_id: int, pdf_base64: str, attempt: int = 0,
) -> IdentityEmailDelivery:
    """Queue one private PDF to the employee account using the shared encrypted outbox."""
    event_key = payroll_payslip_event_key(organization_id, run_id, payslip_id, attempt)
    token_hash = event_key.split(":", 1)[1]
    body = (
        f"Hello {employee_name or 'there'},\n\n"
        f"Your payslip from {organization_name} for {period_start} to {period_end} is attached.\n\n"
        "This document contains confidential payroll information. Keep it secure. "
        "Sign in to your OneCore employee account to view your payroll history."
    )
    return _enqueue(
        db, user_id=user_id, purpose="payroll_payslip", token_hash=token_hash,
        recipient_email=email, subject=f"Payslip — {organization_name} — {period_start[:7]}",
        body=body, expires_at=datetime.now(timezone.utc) + timedelta(days=365),
        attachments=[{"filename": f"payslip-{period_start[:7]}-{payslip_id}.pdf", "content": pdf_base64}],
    )



def queue_workflow_email(
    db,
    *,
    user_id: int,
    email: str,
    full_name: str,
    workflow_id: int,
    workflow_title: str,
    step_name: str,
    step_index: int,
    kind: str,
    due_at: str,
    subject_override: str | None = None,
    body_override: str | None = None,
    sender_name: str = "",
) -> IdentityEmailDelivery:
    """Queue an idempotent encrypted workflow assignment or overdue reminder."""
    if kind not in {"workflow_assignment", "workflow_escalation"}:
        raise ValueError("Unsupported workflow email kind")
    event_material = (
        f"workflow:{int(workflow_id)}:step:{int(step_index)}:"
        f"kind:{kind}:due:{str(due_at)}"
    )
    token_hash = hashlib.sha256(event_material.encode("utf-8")).hexdigest()
    url = settings.public_site_url.rstrip("/") + "/app/workflows"
    if kind == "workflow_assignment":
        subject = f"Approval assigned: {workflow_title}"
        intro = "A OneCore approval request has been assigned to you."
    else:
        subject = f"Overdue approval: {workflow_title}"
        intro = "A OneCore approval request is overdue and needs attention."
    body = (
        f"Hello {full_name or 'OneCore user'},\n\n"
        f"{intro}\n\n"
        f"Request: {workflow_title}\n"
        f"Approval step: {step_name}\n"
        f"Due: {due_at}\n\n"
        f"Open your OneCore approval queue: {url}\n\n"
        "This message contains no sensitive request payload. Sign in to OneCore "
        "to review the request and its authorized details."
    )
    return _enqueue(
        db,
        user_id=user_id,
        purpose=kind,
        token_hash=token_hash,
        recipient_email=email,
        subject=subject_override or subject,
        body=body_override or body,
        sender_name=sender_name,
        expires_at=datetime.now(timezone.utc) + timedelta(days=30),
    )


def queue_document_lifecycle_reminder(
    db, *, user_id: int, email: str, full_name: str, organization_name: str,
    document_id: int, document_title: str, event_kind: str, due_date: str,
) -> IdentityEmailDelivery:
    """Queue a privacy-safe, idempotent document/contract reminder in the shared email outbox."""
    if event_kind not in {"contract_expiry_30d", "contract_expiry_7d", "contract_expiry_1d",
                          "acknowledgement_due", "contract_expired"}:
        raise ValueError("Unsupported document lifecycle reminder")
    material = f"document:{int(document_id)}:{event_kind}:{due_date}"
    token_hash = hashlib.sha256(material.encode("utf-8")).hexdigest()
    title = str(document_title or "Organisation document")[:180]
    org = str(organization_name or "Your organisation")[:180]
    if event_kind.startswith("contract_expiry"):
        message = f"The contract \"{title}\" for {org} is approaching its end date ({due_date})."
        subject = f"Contract expiry reminder — {org}"
    elif event_kind == "contract_expired":
        message = f"The contract \"{title}\" for {org} reached its end date ({due_date})."
        subject = f"Contract expiry notice — {org}"
    else:
        message = f"Acknowledgement is due for \"{title}\" by {due_date}."
        subject = f"Document acknowledgement reminder — {org}"
    body = (
        f"Hello {full_name or 'OneCore user'},\\n\\n{message}\\n\\n"
        "Sign in to your OneCore workspace to review the document and its authorized details. "
        "This email does not include the document contents.\\n"
        + settings.public_site_url.rstrip("/") + "/app/document-center"
    )
    return _enqueue(
        db, user_id=user_id, purpose="document_lifecycle_reminder",
        token_hash=token_hash, recipient_email=email, subject=subject,
        body=body, expires_at=datetime.now(timezone.utc) + timedelta(days=30),
    )


def queue_project_client_invitation_email(
    db, *, user_id: int, email: str, full_name: str, project_name: str,
    token: str, token_hash: str, expires_at: datetime,
) -> IdentityEmailDelivery:
    """Queue a project-scoped client invitation through the encrypted identity outbox."""
    invite_url = (
        settings.public_site_url.rstrip("/")
        + "/client/accept-invitation#token="
        + quote(token, safe="")
    )
    body = (
        f"Hello {full_name or 'there'},\n\n"
        f"You have been invited to view approved progress for the OneCore project "
        f"\"{str(project_name)[:180]}\". Your access is limited to this project.\n\n"
        "If you are new to OneCore, use the secure invitation page to create your password. "
        "If you already have a OneCore account, sign in with this exact email address and accept the invitation. "
        "The invitation expires in seven days and can be used only once.\n\n"
        f"{invite_url}\n\n"
        "Project progress becomes visible after at least two authorised representatives have accepted. "
        "If you were not expecting this invitation, contact OneCore and ignore this message."
    )
    return _enqueue(
        db, user_id=user_id, purpose="project_client_invitation", token_hash=token_hash,
        recipient_email=email, subject=f"OneCore project access invitation — {str(project_name)[:120]}",
        body=body, expires_at=expires_at, sender_name="OneCore Solutions Ltd",
    )
