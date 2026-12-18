import re, secrets, ssl, socket, hashlib
from datetime import datetime, timezone, timedelta
from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel, Field, EmailStr
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.models import CustomDomain, HealthcareRoleAssignment, SystemNotice, NoticeDismissal, Organization, Membership, OrganizationInvitation, User, AuditEvent, Branch, SchoolLearner
from app.core.platform_product_models import TenantProductProfile
from app.core.security import current_user, require_platform_admin, require_platform_roles, require_root_superadmin, require_platform_permission, set_verified_organization_context, set_verified_user_context
from app.core.tenancy import active_membership
from app.core.authorization import require_permission, ROLE_PERMISSIONS

router = APIRouter(prefix="/api/v1")

def _audit(db, actor, org_id, action, kind, resource_id, detail=""):
    db.add(AuditEvent(actor_user_id=actor, organization_id=org_id, action=action,
                      resource_type=kind, resource_id=str(resource_id), detail=detail))
    db.commit()

def _require_custom_domain_entitlement(db, organization_id: int):
    from app.api.platform_admin import tenant_entitlement_state
    if not tenant_entitlement_state(db, organization_id, "custom-domain").get("enabled"):
        raise HTTPException(403, "Custom domains are not enabled for this organisation's subscription")


def _validated_member_branch_scope(db, organization_id: int, raw_scope: str) -> str:
    """Normalize and validate a member's branch scope against active tenant branches."""
    scope = (raw_scope or "").strip()
    if scope == "*":
        return scope
    branch_ids = [part.strip() for part in scope.split(",")]
    if (not branch_ids
            or any(not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", branch_id) for branch_id in branch_ids)
            or len(branch_ids) != len(set(branch_ids))):
        raise HTTPException(422, "Branch scope must contain unique valid branch IDs")
    valid = {row.id for row in db.query(Branch).filter(
        Branch.organization_id == organization_id,
        Branch.is_active.is_(True),
        Branch.id.in_(branch_ids),
    ).all()}
    if valid != set(branch_ids):
        raise HTTPException(422, "Branch scope must reference active branches in this organization")
    return ",".join(branch_ids)


def _hostname(value: str) -> str:
    host = value.strip().lower().rstrip(".")
    if len(host) > 253 or not re.fullmatch(r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", host):
        raise HTTPException(422, "Enter a valid fully-qualified domain name")
    if host in {"localhost", "onecore.co.ke", "www.onecore.co.ke"} or host.endswith(".onecore.co.ke"):
        raise HTTPException(409, "This hostname is reserved by OneCore")
    return host

class DomainIn(BaseModel):
    hostname: str = Field(min_length=4, max_length=253)

class NoticeIn(BaseModel):
    title: str = Field(min_length=3, max_length=180)
    message: str = Field(min_length=1, max_length=5000)
    severity: str = Field(default="info", pattern="^(info|success|warning|critical)$")
    starts_at: datetime | None = None
    expires_at: datetime | None = None
    audience: dict = Field(default_factory=dict)
    organization_id: int | None = None

@router.post("/domains", status_code=201)
def request_domain(payload: DomainIn, membership=Depends(active_membership), user: User=Depends(current_user), db: Session=Depends(get_db)):
    require_permission(membership, "manage")
    _require_custom_domain_entitlement(db, membership.organization_id)
    host = _hostname(payload.hostname)
    if db.query(CustomDomain).filter_by(hostname=host).first():
        raise HTTPException(409, "Hostname is already registered")
    token = secrets.token_urlsafe(24)
    row = CustomDomain(organization_id=membership.organization_id, hostname=host, verification_token=token)
    db.add(row); db.flush()
    _audit(db,user.id,membership.organization_id,"domain.requested","custom_domain",row.id,host)
    db.refresh(row)
    return {"id":row.id,"hostname":host,"status":row.status,"tls_status":row.tls_status,
            "dns_record":{"type":"TXT","name":f"_onecore-verification.{host}","value":token}}

@router.get("/domains")
def list_domains(membership=Depends(active_membership), db:Session=Depends(get_db)):
    require_permission(membership,"read")
    rows=db.query(CustomDomain).filter_by(organization_id=membership.organization_id).order_by(CustomDomain.id.desc()).all()
    return [{
        "id": x.id, "hostname": x.hostname, "status": x.status,
        "tls_status": x.tls_status, "is_primary": x.is_primary,
        "verified_at": x.verified_at.isoformat() if x.verified_at else None,
        "dns_record": {
            "type": "TXT",
            "name": f"_onecore-verification.{x.hostname}",
            "value": x.verification_token,
        },
    } for x in rows]

@router.post("/domains/{domain_id}/verify")
def verify_domain(domain_id:int,membership=Depends(active_membership),user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(membership,"manage")
    _require_custom_domain_entitlement(db, membership.organization_id)
    row=db.query(CustomDomain).filter_by(id=domain_id,organization_id=membership.organization_id).first()
    if not row: raise HTTPException(404,"Domain not found")
    try:
        import dns.resolver
        answers=dns.resolver.resolve(f"_onecore-verification.{row.hostname}","TXT",lifetime=4)
        found=any(row.verification_token in "".join(part.decode() if isinstance(part,bytes) else str(part) for part in answer.strings) for answer in answers)
    except Exception:
        found=False
    if not found:
        raise HTTPException(409,"DNS TXT verification record not found. Allow DNS propagation and retry.")
    row.status="verified"; row.verified_at=datetime.now(timezone.utc)
    _audit(db,user.id,membership.organization_id,"domain.verified","custom_domain",row.id,row.hostname)
    return {"id":row.id,"hostname":row.hostname,"status":row.status,"tls_status":row.tls_status,
            "next_step":"Configure the verified hostname in the hosting ingress and provision TLS before activation."}

@router.post("/admin/domains/{domain_id}/activate")
def activate_domain(domain_id:int,user:User=Depends(require_root_superadmin),db:Session=Depends(get_db)):
    row=db.get(CustomDomain,domain_id)
    if not row or row.status!="verified":
        raise HTTPException(409,"Domain must pass DNS verification before activation")
    _require_custom_domain_entitlement(db, row.organization_id)
    try:
        context=ssl.create_default_context()
        with socket.create_connection((row.hostname,443),timeout=5) as raw:
            with context.wrap_socket(raw,server_hostname=row.hostname) as secured:
                if not secured.getpeercert():
                    raise ssl.SSLError("No peer certificate")
    except Exception:
        raise HTTPException(409,"A valid HTTPS certificate for this hostname is not available")
    row.status="active";row.tls_status="active"
    if not db.query(CustomDomain).filter(
        CustomDomain.organization_id == row.organization_id,
        CustomDomain.is_primary.is_(True),
        CustomDomain.id != row.id,
    ).first():
        row.is_primary = True
    _audit(db,user.id,row.organization_id,"domain.activated","custom_domain",row.id,row.hostname)
    return {"id":row.id,"hostname":row.hostname,"status":row.status,"tls_status":row.tls_status}

@router.post("/domains/{domain_id}/primary")
def set_primary_domain(domain_id:int,membership=Depends(active_membership),user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(membership,"manage")
    _require_custom_domain_entitlement(db, membership.organization_id)
    row=db.query(CustomDomain).filter_by(id=domain_id,organization_id=membership.organization_id,status="active",tls_status="active").first()
    if not row: raise HTTPException(409,"Only active HTTPS domains can be primary")
    db.query(CustomDomain).filter_by(organization_id=membership.organization_id).update({"is_primary":False})
    row.is_primary=True
    _audit(db,user.id,membership.organization_id,"domain.primary_changed","custom_domain",row.id,row.hostname)
    return {"id":row.id,"hostname":row.hostname,"is_primary":True}

@router.delete("/domains/{domain_id}",status_code=204)
def remove_domain(domain_id:int,membership=Depends(active_membership),user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(membership,"manage")
    row=db.query(CustomDomain).filter_by(id=domain_id,organization_id=membership.organization_id).first()
    if not row: raise HTTPException(404,"Domain not found")
    host=row.hostname; db.delete(row)
    _audit(db,user.id,membership.organization_id,"domain.removed","custom_domain",domain_id,host)

@router.get("/admin/notices")
def list_admin_notices(user:User=Depends(require_platform_permission("notices.read")),db:Session=Depends(get_db)):
    rows=db.query(SystemNotice).order_by(SystemNotice.created_at.desc()).limit(250).all()
    return [{
        "id":row.id,"title":row.title,"message":row.message,"severity":row.severity,
        "status":row.status,"organization_id":row.organization_id,
        "created_by":row.created_by,"approved_by":row.approved_by,
        "created_at":row.created_at.isoformat(),
    } for row in rows]

@router.post("/admin/notices",status_code=201)
def create_notice(payload:NoticeIn,user:User=Depends(require_platform_permission("notices.create")),db:Session=Depends(get_db)):
    starts=payload.starts_at or datetime.now(timezone.utc)
    expires=payload.expires_at
    if starts.tzinfo is None: starts=starts.replace(tzinfo=timezone.utc)
    if expires is not None and expires.tzinfo is None: expires=expires.replace(tzinfo=timezone.utc)
    if expires and expires<=starts:
        raise HTTPException(422,"Expiry must be after publication time")
    if payload.organization_id and not db.get(Organization,payload.organization_id):
        raise HTTPException(404,"Organization not found")
    # Authors create drafts; a different privileged user must approve publication.
    row=SystemNotice(title=payload.title,message=payload.message,severity=payload.severity,
        audience=payload.audience,organization_id=payload.organization_id,status="draft",
        starts_at=starts,expires_at=expires,created_by=user.id,approved_by=None)
    db.add(row);db.flush()
    _audit(db,user.id,payload.organization_id,"notice.created","system_notice",row.id)
    db.commit();db.refresh(row)
    return {"id":row.id,"status":row.status,"starts_at":row.starts_at.isoformat(),"created_by":user.id}

@router.put("/admin/notices/{notice_id}")
def edit_notice(notice_id:int,payload:NoticeIn,user:User=Depends(require_platform_permission("notices.create")),db:Session=Depends(get_db)):
    row=db.get(SystemNotice,notice_id)
    if not row: raise HTTPException(404,"Notice not found")
    if row.status!="draft": raise HTTPException(409,"Only draft notices can be edited")
    starts=payload.starts_at or row.starts_at
    expires=payload.expires_at
    if starts.tzinfo is None: starts=starts.replace(tzinfo=timezone.utc)
    if expires is not None and expires.tzinfo is None: expires=expires.replace(tzinfo=timezone.utc)
    if expires and expires<=starts: raise HTTPException(422,"Expiry must be after publication time")
    if payload.organization_id and not db.get(Organization,payload.organization_id):
        raise HTTPException(404,"Organization not found")
    row.title=payload.title;row.message=payload.message;row.severity=payload.severity
    row.audience=payload.audience;row.organization_id=payload.organization_id
    row.starts_at=starts;row.expires_at=expires;row.updated_at=datetime.now(timezone.utc)
    _audit(db,user.id,row.organization_id,"notice.edited","system_notice",row.id)
    return {"id":row.id,"status":row.status}

def _require_independent_notice_approver(notice: SystemNotice, user: User) -> None:
    if notice.created_by == user.id:
        raise HTTPException(status_code=403, detail="A different administrator must approve this notice")


@router.post("/admin/notices/{notice_id}/publish")
def publish_notice(notice_id:int,user:User=Depends(require_platform_permission("notices.publish")),db:Session=Depends(get_db)):
    row=db.get(SystemNotice,notice_id)
    if not row or row.status!="draft": raise HTTPException(404,"Draft notice not found")
    _require_independent_notice_approver(row, user)
    row.status="published";row.approved_by=user.id
    _audit(db,user.id,row.organization_id,"notice.published","system_notice",row.id)
    return {"id":row.id,"status":row.status,"approved_by":user.id}

@router.get("/notices")
def active_notices(user:User=Depends(current_user),x_organization_id:int|None=Header(default=None,alias="X-Organization-ID"),db:Session=Depends(get_db)):
    if x_organization_id is not None:
        membership=db.query(Membership).filter_by(user_id=user.id,organization_id=x_organization_id,is_active=True).first()
        if not membership:
            # Platform administrators can receive global platform notices even when
            # their browser retains an organization selected during an earlier session.
            if user.platform_role in {"root_superadmin", "platform_admin", "cms_admin"}:
                x_organization_id = None
            else:
                raise HTTPException(404,"Organization not found")
    now=datetime.now(timezone.utc)
    q=db.query(SystemNotice).filter(SystemNotice.status=="published",SystemNotice.starts_at<=now)
    q=q.filter((SystemNotice.expires_at.is_(None))|(SystemNotice.expires_at>now))
    rows=q.order_by(SystemNotice.created_at.desc()).all()
    dismissed={x.notice_id for x in db.query(NoticeDismissal).filter_by(user_id=user.id).all()}
    result=[]
    for x in rows:
        if x.id in dismissed: continue
        if x.organization_id is not None and x.organization_id != x_organization_id: continue
        aud=x.audience or {}
        if aud.get("user_ids") and user.id not in aud["user_ids"]: continue
        if aud.get("platform_roles") and user.platform_role not in aud["platform_roles"]: continue
        result.append({"id":x.id,"title":x.title,"message":x.message,"severity":x.severity,
                       "starts_at":x.starts_at.isoformat(),"expires_at":x.expires_at.isoformat() if x.expires_at else None})
    return result

@router.get("/notices/history")
def notice_history(
    status: str = Query(default="all", pattern="^(all|read|unread)$"),
    limit: int = Query(default=100, ge=1, le=250),
    user: User = Depends(current_user),
    x_organization_id: int | None = Header(default=None, alias="X-Organization-ID"),
    db: Session = Depends(get_db),
):
    if x_organization_id is not None and not db.query(Membership).filter_by(
        user_id=user.id, organization_id=x_organization_id, is_active=True
    ).first():
        # Match the unread endpoint: stale browser organization context must not
        # prevent privileged platform users from opening global notice history.
        if user.platform_role in {"root_superadmin", "platform_admin", "cms_admin"}:
            x_organization_id = None
        else:
            raise HTTPException(404, "Organization not found")
    now = datetime.now(timezone.utc)
    query = db.query(SystemNotice).filter(
        SystemNotice.status == "published",
        SystemNotice.starts_at <= now,
        SystemNotice.organization_id.is_(None) if x_organization_id is None
        else ((SystemNotice.organization_id.is_(None)) | (SystemNotice.organization_id == x_organization_id)),
    ).order_by(SystemNotice.created_at.desc()).limit(limit)
    rows = query.all()
    dismissals = {
        row.notice_id: row.dismissed_at
        for row in db.query(NoticeDismissal).filter_by(user_id=user.id).all()
    }
    items = []
    for row in rows:
        audience = row.audience or {}
        if audience.get("user_ids") and user.id not in audience["user_ids"]:
            continue
        if audience.get("platform_roles") and user.platform_role not in audience["platform_roles"]:
            continue
        read_at = dismissals.get(row.id)
        if status == "read" and read_at is None:
            continue
        if status == "unread" and read_at is not None:
            continue
        items.append({
            "id": row.id, "title": row.title, "message": row.message, "severity": row.severity,
            "organization_id": row.organization_id, "created_at": row.created_at.isoformat(),
            "starts_at": row.starts_at.isoformat(), "expires_at": row.expires_at.isoformat() if row.expires_at else None,
            "is_read": read_at is not None, "read_at": read_at.isoformat() if read_at else None,
        })
    return {"items": items, "status": status, "limit": limit}


@router.post("/notices/{notice_id}/dismiss",status_code=204)
def dismiss_notice(notice_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    row=db.get(SystemNotice,notice_id)
    if not row or row.status!="published": raise HTTPException(404,"Notice not found")
    if row.organization_id is not None:
        if not db.query(Membership).filter_by(user_id=user.id,organization_id=row.organization_id,is_active=True).first():
            raise HTTPException(404,"Notice not found")
    audience=row.audience or {}
    if audience.get("user_ids") and user.id not in audience["user_ids"]:
        raise HTTPException(404,"Notice not found")
    if audience.get("platform_roles") and user.platform_role not in audience["platform_roles"]:
        raise HTTPException(404,"Notice not found")
    if not db.query(NoticeDismissal).filter_by(notice_id=notice_id,user_id=user.id).first():
        db.add(NoticeDismissal(notice_id=notice_id,user_id=user.id));db.commit()
    return


@router.post("/notices/{notice_id}/read", status_code=204)
def mark_notice_read(
    notice_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return dismiss_notice(notice_id, user, db)


@router.post("/notices/read-all", status_code=204)
def mark_all_notices_read(
    user: User = Depends(current_user),
    x_organization_id: int | None = Header(default=None, alias="X-Organization-ID"),
    db: Session = Depends(get_db),
):
    unread = active_notices(user, x_organization_id, db)
    notice_ids = {item["id"] for item in unread}
    if not notice_ids:
        return
    existing = {
        row.notice_id for row in db.query(NoticeDismissal).filter(
            NoticeDismissal.user_id == user.id,
            NoticeDismissal.notice_id.in_(notice_ids),
        ).all()
    }
    db.add_all(
        NoticeDismissal(notice_id=notice_id, user_id=user.id)
        for notice_id in notice_ids - existing
    )
    db.commit()
    return


@router.post("/admin/notices/{notice_id}/withdraw")
def withdraw_notice(notice_id:int,user:User=Depends(require_platform_permission("notices.publish")),db:Session=Depends(get_db)):
    row=db.get(SystemNotice,notice_id)
    if not row: raise HTTPException(404,"Notice not found")
    row.status="withdrawn"
    _audit(db,user.id,row.organization_id,"notice.withdrawn","system_notice",row.id)
    return {"id":row.id,"status":row.status}


class InvitationIn(BaseModel):
    email: EmailStr
    role: str = Field(pattern="^(branch_admin|manager|accountant|staff|viewer|hr_admin|hr_manager|payroll_manager|payroll_approver|payroll_payment|payroll_accounting|sacco_officer|sacco_manager|sacco_kyc_approver|sacco_treasurer|sacco_auditor|sacco_credit_officer|sacco_credit_approver|sacco_guarantor_verifier)$")
    branch_scope: str = Field(default="*", max_length=500)

class AcceptInvitationIn(BaseModel):
    token: str = Field(min_length=20, max_length=200)

def _validated_branch_scope(db, organization_id: int, scope: str, status_code: int = 422) -> str:
    """Return a canonical branch scope after checking active branches belong to the tenant."""
    normalized = scope.strip()
    if normalized == "*":
        return "*"
    branch_ids = [part.strip() for part in normalized.split(",")]
    if (not branch_ids or any(not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", part) for part in branch_ids)
            or len(branch_ids) != len(set(branch_ids))):
        raise HTTPException(status_code, "Branch scope must contain unique valid branch IDs")
    rows = db.query(Branch.id).filter(
        Branch.organization_id == organization_id,
        Branch.is_active.is_(True),
        Branch.id.in_(branch_ids),
    ).all()
    found = {row[0] for row in rows}
    if found != set(branch_ids):
        raise HTTPException(status_code, "Branch scope must reference active branches in this organization")
    return ",".join(branch_ids)

@router.post("/invitations", status_code=201)
def create_invitation(payload:InvitationIn,membership=Depends(active_membership),user:User=Depends(current_user),db:Session=Depends(get_db)):
    if membership.role != "org_admin":
        raise HTTPException(403,"Only an organization administrator can invite staff")
    require_permission(membership,"manage")
    email=str(payload.email).lower()
    scope=_validated_branch_scope(db,membership.organization_id,payload.branch_scope)
    pending=db.query(OrganizationInvitation).filter_by(organization_id=membership.organization_id,email=email,accepted_at=None,revoked_at=None).first()
    if pending:
        raise HTTPException(409,"An active invitation already exists for this email")
    token=secrets.token_urlsafe(32)
    token_hash=hashlib.sha256(token.encode()).hexdigest()
    expires_at=datetime.now(timezone.utc)+timedelta(days=7)
    organization=db.get(Organization,membership.organization_id)
    row=OrganizationInvitation(organization_id=membership.organization_id,email=email,role=payload.role,
        branch_scope=scope,token_hash=token_hash,expires_at=expires_at,created_by=user.id)
    try:
        db.add(row)
        db.flush()
        from app.services.identity_email import queue_organization_invitation_email
        queue_organization_invitation_email(
            db,user_id=user.id,email=email,full_name="",organization_name=organization.name if organization else "your organization",
            token=token,token_hash=token_hash,expires_at=expires_at,
        )
        _audit(db,user.id,membership.organization_id,"invitation.created","organization_invitation",row.id,email)
        db.refresh(row)
    except RuntimeError as exc:
        db.rollback()
        raise HTTPException(503,"Invitation email delivery is not configured. Configure Resend and retry.") from exc
    except Exception:
        db.rollback()
        raise
    return {"id":row.id,"email":email,"role":row.role,"expires_at":row.expires_at.isoformat(),
            "delivery":"queued"}

@router.get("/invitations")
def list_invitations(membership=Depends(active_membership),db:Session=Depends(get_db)):
    if membership.role != "org_admin":
        raise HTTPException(403,"Only an organization administrator can view staff invitations")
    require_permission(membership,"manage")
    rows=db.query(OrganizationInvitation).filter_by(organization_id=membership.organization_id).order_by(OrganizationInvitation.id.desc()).all()
    return [{"id":x.id,"email":x.email,"role":x.role,"branch_scope":x.branch_scope,
             "expires_at":x.expires_at.isoformat(),"accepted_at":x.accepted_at.isoformat() if x.accepted_at else None,
             "revoked_at":x.revoked_at.isoformat() if x.revoked_at else None} for x in rows]

@router.post("/invitations/accept")
def accept_invitation(payload:AcceptInvitationIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    digest=hashlib.sha256(payload.token.encode()).hexdigest()
    # The invitation token is the only public selector. RLS exposes only this
    # exact invitation row; tenant reads/writes use the recorded inviter context.
    from sqlalchemy import text
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT set_config('app.invitation_token_hash', :token_hash, true)"), {"token_hash":digest})
    row=db.query(OrganizationInvitation).filter_by(token_hash=digest).with_for_update().first()
    if not row or row.revoked_at:
        raise HTTPException(404,"Invitation is invalid or no longer active")
    if user.email.lower()!=row.email.lower():
        raise HTTPException(403,"Sign in with the email address that received this invitation")
    inviter_id=row.created_by
    set_verified_user_context(db,inviter_id)
    org=db.get(Organization,row.organization_id)
    if not org or not org.is_active:
        raise HTTPException(404,"Organization not found")
    set_verified_organization_context(db,row.organization_id)
    learner = None
    if row.role == "school_student":
        if row.learner_id is None:
            raise HTTPException(409, "Student invitation has no learner link")
        learner = db.query(SchoolLearner).filter_by(
            id=row.learner_id,
            organization_id=row.organization_id,
        ).with_for_update().first()
        if not learner or learner.status not in {"active", "enrolled"}:
            raise HTTPException(409, "The invited learner is no longer active")
        if learner.user_id not in {None, user.id}:
            raise HTTPException(409, "The learner is already linked to another student account")
        another_learner = db.query(SchoolLearner).filter(
            SchoolLearner.organization_id == row.organization_id,
            SchoolLearner.user_id == user.id,
            SchoolLearner.id != learner.id,
        ).first()
        if another_learner:
            raise HTTPException(409, "This account is already linked to another learner in this school")
    elif row.learner_id is not None:
        raise HTTPException(409, "Only student invitations may include a learner link")
    # Invited self-registration provisions the tenant membership before email
    # verification but leaves the invitation pending. The verified user confirms
    # the matching membership here, which atomically consumes the invitation.
    if row.accepted_at:
        existing=db.query(Membership).filter_by(user_id=user.id,organization_id=row.organization_id,is_active=True).first()
        if not existing:
            raise HTTPException(404,"Invitation is no longer active")
        if learner is not None and existing.role != "school_student":
            raise HTTPException(409, "This account does not have the invited student role")
        if learner is not None and learner.user_id != user.id:
            raise HTTPException(409, "The accepted invitation does not match this student account")
        return {"organization_id":row.organization_id,"organization_name":org.name,"role":existing.role}
    expiry=row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=timezone.utc)
    if expiry<=datetime.now(timezone.utc):
        raise HTTPException(410,"Invitation has expired")
    provisioned_profile = None
    if row.role == "org_admin":
        provisioned_profile = db.query(TenantProductProfile).filter_by(
            organization_id=row.organization_id
        ).first()
        if not provisioned_profile:
            raise HTTPException(403,"Organization administrator access must be provisioned by an authorized platform administrator.")
    validated_scope=_validated_branch_scope(db,row.organization_id,row.branch_scope,status_code=409)
    existing=db.query(Membership).filter_by(user_id=user.id,organization_id=row.organization_id).first()
    if existing and existing.is_active:
        if existing.role != row.role or existing.branch_scope != validated_scope:
            raise HTTPException(409,"You already have organization access with a different role. Ask an administrator to update your membership.")
    elif existing:
        existing.role=row.role;existing.branch_scope=validated_scope;existing.is_active=True
    else:
        db.add(Membership(user_id=user.id,organization_id=row.organization_id,role=row.role,branch_scope=validated_scope,is_active=True))
    if (
        row.role == "org_admin"
        and provisioned_profile is not None
        and provisioned_profile.product_key == "onecore-healthcare"
    ):
        existing_healthcare_role = db.query(HealthcareRoleAssignment).filter_by(
            organization_id=row.organization_id,
            user_id=user.id,
            branch_id=None,
            scope_key="*",
            role="healthcare_admin",
        ).first()
        if existing_healthcare_role is None:
            set_verified_organization_context(db,row.organization_id)
            db.add(HealthcareRoleAssignment(
                organization_id=row.organization_id,
                user_id=user.id,
                branch_id=None,
                scope_key="*",
                role="healthcare_admin",
                is_active=True,
                assigned_by=inviter_id,
            ))
    if learner is not None:
        learner.user_id = user.id
    row.accepted_at=datetime.now(timezone.utc)
    db.flush()
    set_verified_user_context(db,user.id)
    # Persist the membership, invitation consumption and audit record in the
    # same transaction. Committing the invitation first would leave a partial
    # state change if the subsequent immutable audit insert failed.
    _audit(db,user.id,row.organization_id,"invitation.accepted","organization_invitation",row.id,row.email)
    db.commit()
    return {"organization_id":row.organization_id,"organization_name":org.name,"role":row.role}

@router.delete("/invitations/{invitation_id}",status_code=204)
def revoke_invitation(invitation_id:int,membership=Depends(active_membership),user:User=Depends(current_user),db:Session=Depends(get_db)):
    if membership.role != "org_admin":
        raise HTTPException(403,"Only an organization administrator can revoke staff invitations")
    require_permission(membership,"manage")
    row=db.query(OrganizationInvitation).filter_by(id=invitation_id,organization_id=membership.organization_id).first()
    if not row: raise HTTPException(404,"Invitation not found")
    if row.accepted_at: raise HTTPException(409,"Accepted invitations cannot be revoked")
    row.revoked_at=datetime.now(timezone.utc)
    # Keep revocation and its immutable audit event atomic.
    _audit(db,user.id,membership.organization_id,"invitation.revoked","organization_invitation",row.id,row.email)
    db.commit()

@router.get("/branding/footer")
def mandatory_footer():
    return {"text":"Powered by OneCore Solutions Ltd","mandatory":True}


def _require_org_admin_permission(membership, action: str) -> None:
    """Keep the organization-admin role gate and enforce its effective permission."""
    if membership.role != "org_admin":
        raise HTTPException(403, "Only an organization administrator can manage organization members")
    require_permission(membership, action)


class OrganizationNoticeIn(BaseModel):
    title: str = Field(min_length=3, max_length=180)
    message: str = Field(min_length=1, max_length=5000)
    severity: str = Field(default="info", pattern=r"^(info|success|warning|critical)$")
    user_ids: list[int] = Field(default_factory=list, max_length=500)


class OrganizationMemberUpdateIn(BaseModel):
    role: str = Field(min_length=2, max_length=50)
    branch_scope: str = Field(default="*", max_length=500)
    is_active: bool = True


@router.post("/workspace/notices", status_code=201)
def create_organization_notice(
    payload: OrganizationNoticeIn,
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Publish an organization-scoped notice to all or selected active members."""
    _require_org_admin_permission(membership, "manage")
    recipient_ids = sorted(set(payload.user_ids))
    if recipient_ids:
        matched = {
            row.user_id for row in db.query(Membership).join(
                User, User.id == Membership.user_id
            ).filter(
                Membership.organization_id == membership.organization_id,
                Membership.user_id.in_(recipient_ids),
                Membership.is_active.is_(True),
                User.is_active.is_(True),
            ).all()
        }
        if matched != set(recipient_ids):
            raise HTTPException(422, "Every selected recipient must be an active member of this organization")
    now = datetime.now(timezone.utc)
    row = SystemNotice(
        organization_id=membership.organization_id,
        title=payload.title.strip(),
        message=payload.message.strip(),
        severity=payload.severity,
        audience={"user_ids": recipient_ids} if recipient_ids else {},
        status="published",
        starts_at=now,
        created_by=user.id,
        approved_by=user.id,
    )
    db.add(row)
    db.flush()
    db.add(AuditEvent(
        actor_user_id=user.id,
        organization_id=membership.organization_id,
        action="organization.notice_published",
        resource_type="system_notice",
        resource_id=str(row.id),
        detail=f"severity={payload.severity};recipient_count={len(recipient_ids) if recipient_ids else 'all'}",
    ))
    db.commit()
    db.refresh(row)
    return {"id": row.id, "title": row.title, "message": row.message, "severity": row.severity,
            "status": row.status, "organization_id": row.organization_id, "created_at": row.created_at.isoformat()}


@router.get("/audit-history")
def organization_audit_history(
    limit: int = Query(default=50, ge=1, le=100),
    before_id: int | None = Query(default=None, ge=1),
    membership=Depends(active_membership),
    db: Session = Depends(get_db),
):
    """Read-only, tenant-scoped audit history for organization administrators."""
    if membership.role != "org_admin":
        raise HTTPException(403, "Only an organization administrator can view audit history")
    require_permission(membership, "manage")
    query = db.query(AuditEvent, User).outerjoin(
        User, User.id == AuditEvent.actor_user_id
    ).filter(AuditEvent.organization_id == membership.organization_id)
    if before_id is not None:
        query = query.filter(AuditEvent.id < before_id)
    rows = query.order_by(AuditEvent.id.desc()).limit(limit + 1).all()
    has_more = len(rows) > limit
    rows = rows[:limit]
    items = [
        {
            "id": event.id,
            "actor_user_id": event.actor_user_id,
            "actor_name": actor.full_name if actor else None,
            "actor_email": actor.email if actor else None,
            "action": event.action,
            "resource_type": event.resource_type,
            "resource_id": event.resource_id,
            "detail": event.detail,
            "created_at": event.created_at.isoformat() if event.created_at else None,
        }
        for event, actor in rows
    ]
    return {
        "items": items,
        "has_more": has_more,
        "next_before_id": items[-1]["id"] if has_more and items else None,
    }


@router.get("/members")
def list_organization_members(membership=Depends(active_membership), db: Session = Depends(get_db)):
    _require_org_admin_permission(membership, "read")
    rows = db.query(Membership, User).join(User, User.id == Membership.user_id).filter(
        Membership.organization_id == membership.organization_id
    ).order_by(User.full_name, User.email).all()
    return [{"id": m.id, "user_id": u.id, "email": u.email, "full_name": u.full_name,
             "role": m.role, "branch_scope": m.branch_scope, "is_active": m.is_active,
             "user_is_active": u.is_active} for m, u in rows]


def _validate_organization_admin_member_change(actor_membership, target_membership, payload):
    """Tenant admins may manage staff, but cannot appoint or administer peer org admins."""
    target_is_admin = (target_membership.role or "").lower() == "org_admin"
    actor_is_target = target_membership.id == actor_membership.id
    if target_is_admin and not actor_is_target:
        raise HTTPException(409, "Organization administrator memberships can only be changed by an authorized platform administrator")
    if (payload.role or "").lower() == "org_admin" and not target_is_admin:
        raise HTTPException(403, "Only an authorized platform administrator can appoint an organization administrator")
    if actor_is_target and (not payload.is_active or payload.role != "org_admin"):
        raise HTTPException(409, "You cannot remove your own organization administrator access")


@router.patch("/members/{membership_id}")
def update_organization_member(membership_id: int, payload: OrganizationMemberUpdateIn,
                               membership=Depends(active_membership), user: User=Depends(current_user),
                               db: Session=Depends(get_db)):
    _require_org_admin_permission(membership, "manage")
    if payload.role not in ROLE_PERMISSIONS and payload.role != "developer":
        raise HTTPException(422, "Unsupported organization role")
    # Serialize membership administration per tenant. Without this lock, two
    # concurrent requests can each observe the other's active admin and remove
    # both, leaving the organization without an administrator.
    organization = db.query(Organization).filter_by(
        id=membership.organization_id
    ).with_for_update().first()
    if not organization:
        raise HTTPException(404, "Organization not found")
    target = db.query(Membership).filter_by(
        id=membership_id, organization_id=membership.organization_id
    ).with_for_update().first()
    if not target:
        raise HTTPException(404, "Organization member not found")
    _validate_organization_admin_member_change(membership, target, payload)
    scope = _validated_branch_scope(db, membership.organization_id, payload.branch_scope)
    target.role = payload.role
    target.branch_scope = scope
    target.is_active = payload.is_active
    _audit(db, user.id, membership.organization_id, "organization.member_access_updated",
           "membership", target.id, f"role={target.role};active={target.is_active};branch_scope={scope}")
    db.commit()
    return {"id": target.id, "user_id": target.user_id, "role": target.role,
            "branch_scope": target.branch_scope, "is_active": target.is_active}
