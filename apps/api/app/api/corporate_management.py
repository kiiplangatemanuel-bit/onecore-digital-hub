"""Platform-admin-only corporate CRM and delivery operations."""
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, or_
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.models import User, SupportTicket, AuditEvent
from app.core.security import current_user, require_platform_admin, MFA_REQUIRED_PLATFORM_ROLES
from app.core.platform_catalog_models import PlatformDocumentSignature
from app.core.identity_models import IdentityEmailDelivery
from app.services.document_security import (
    capture_branding_snapshot, require_ceo_mfa, require_active_signing_key, sign_document_bytes,
    verify_document_bytes, signature_summary,
)
from app.core.corporate_management_models import (
    CorporateStaff, CorporateLead, CorporateCustomer, CorporateContract,
    CorporateProject, CorporateProjectAssignment, CorporateFollowUp, CorporateDocument, CorporateQuotation, CorporateStaffSchedule,
    CorporateProjectMilestone, CorporateProjectProgressUpdate,
)

router = APIRouter(prefix="/api/v1/corporate", tags=["OneCore corporate management"])
STAGES = {"new", "qualified", "proposal", "negotiation", "won", "lost"}

def _audit(db, user, action, kind, record_id, detail=""):
    db.add(AuditEvent(actor_user_id=user.id, organization_id=None, action=action,
                      resource_type=kind, resource_id=str(record_id), detail=str(detail or "")[:500]))

def _staff_user(db, user_id):
    row = db.query(CorporateStaff).filter_by(user_id=user_id, is_active=True).first()
    if not row:
        raise HTTPException(422, "Assignee must be an active Corporate Staff member")
    return row

class LeadIn(BaseModel):
    company_name: str = Field(min_length=2, max_length=200)
    contact_name: str = Field(min_length=2, max_length=180)
    email: str = Field(min_length=5, max_length=320)
    phone: str = Field(default="", max_length=40)
    service_interest: str = Field(default="", max_length=160)
    source: str = Field(default="manual", max_length=40)
    estimated_value: Decimal = Field(default=Decimal("0"), ge=0)
    currency: str = Field(default="KES", min_length=3, max_length=3)
    assigned_to: int | None = None
    next_follow_up_at: datetime | None = None
    notes: str = Field(default="", max_length=5000)

class StageIn(BaseModel):
    stage: str
    notes: str | None = None

class StaffIn(BaseModel):
    user_id: int
    team: str = Field(default="sales", max_length=32)
    job_title: str = Field(default="", max_length=120)

class CustomerIn(BaseModel):
    lead_id: int | None = None
    legal_name: str = Field(min_length=2, max_length=200)
    contact_name: str = Field(default="", max_length=180)
    email: str = Field(default="", max_length=320)
    phone: str = Field(default="", max_length=40)
    country: str = Field(default="KE", min_length=2, max_length=2)
    account_owner_id: int | None = None
    notes: str = Field(default="", max_length=5000)

class ContractIn(BaseModel):
    customer_id: int
    contract_number: str = Field(min_length=2, max_length=60)
    title: str = Field(min_length=2, max_length=180)
    value: Decimal = Field(default=Decimal("0"), ge=0)
    currency: str = Field(default="KES", min_length=3, max_length=3)
    start_date: datetime | None = None
    end_date: datetime | None = None
    renewal_date: datetime | None = None
    document_key: str = Field(default="", max_length=500)
    terms_summary: str = Field(default="", max_length=10000)

class ProjectIn(BaseModel):
    customer_id: int
    contract_id: int | None = None
    name: str = Field(min_length=2, max_length=180)
    description: str = Field(default="", max_length=5000)
    project_manager_id: int | None = None
    start_date: datetime | None = None
    due_date: datetime | None = None
    budget: Decimal = Field(default=Decimal("0"), ge=0)
    currency: str = Field(default="KES", min_length=3, max_length=3)

class AssignmentIn(BaseModel):
    staff_user_id: int
    responsibility: str = Field(default="", max_length=120)

class FollowUpIn(BaseModel):
    lead_id: int
    assigned_to: int | None = None
    due_at: datetime
    channel: str = Field(default="call", max_length=24)
    subject: str = Field(default="Lead follow-up", max_length=180)
    notes: str = Field(default="", max_length=3000)

class DocumentIn(BaseModel):
    customer_id: int | None = None
    project_id: int | None = None
    contract_id: int | None = None
    name: str = Field(min_length=2, max_length=180)
    category: str = Field(default="general", max_length=40)
    private_storage_key: str = Field(min_length=3, max_length=500)
    content_type: str = Field(default="application/octet-stream", max_length=120)
    content_sha256: str | None = Field(default=None, pattern=r"^[0-9a-fA-F]{64}$")

@router.get("/dashboard")
def dashboard(user: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    stage_counts = {stage: db.query(func.count(CorporateLead.id)).filter_by(stage=stage).scalar() or 0 for stage in sorted(STAGES)}
    open_pipeline = db.query(func.coalesce(func.sum(CorporateLead.estimated_value), 0)).filter(CorporateLead.stage.notin_(["won","lost"])).scalar()
    won_value = db.query(func.coalesce(func.sum(CorporateLead.estimated_value), 0)).filter_by(stage="won").scalar()
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "leads_total": db.query(func.count(CorporateLead.id)).scalar() or 0,
        "stage_counts": stage_counts, "open_pipeline_value": str(open_pipeline or 0),
        "won_pipeline_value": str(won_value or 0),
        "customers": db.query(func.count(CorporateCustomer.id)).scalar() or 0,
        "active_contracts": db.query(func.count(CorporateContract.id)).filter_by(status="active").scalar() or 0,
        "active_projects": db.query(func.count(CorporateProject.id)).filter_by(status="active").scalar() or 0,
        "active_staff": db.query(func.count(CorporateStaff.id)).filter_by(is_active=True).scalar() or 0,
        "open_followups": db.query(func.count(CorporateFollowUp.id)).filter_by(status="pending").scalar() or 0,
        "open_support_tickets": db.query(func.count(SupportTicket.id)).filter(SupportTicket.status.notin_(["resolved","closed"])).scalar() or 0,
    }

@router.get("/ceo/dashboard")
def ceo_executive_dashboard(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """CEO-only executive summary; root superadmin retains break-glass visibility."""
    role = str(user.platform_role or "").strip().lower()
    if role not in {"ceo", "root_superadmin"}:
        raise HTTPException(403, "CEO executive workspace access required")

    now = datetime.now(timezone.utc)
    stage_counts = {
        stage: db.query(func.count(CorporateLead.id)).filter_by(stage=stage).scalar() or 0
        for stage in sorted(STAGES)
    }
    open_pipeline = db.query(func.coalesce(func.sum(CorporateLead.estimated_value), 0)).filter(
        CorporateLead.stage.notin_(["won", "lost"])
    ).scalar()
    won_value = db.query(func.coalesce(func.sum(CorporateLead.estimated_value), 0)).filter_by(stage="won").scalar()
    active_contract_value = db.query(func.coalesce(func.sum(CorporateContract.value), 0)).filter(
        CorporateContract.status == "active"
    ).scalar()
    project_statuses = ("planned", "active", "on_hold", "completed", "cancelled")
    project_counts = {
        status: db.query(func.count(CorporateProject.id)).filter_by(status=status).scalar() or 0
        for status in project_statuses
    }
    overdue_followups = db.query(func.count(CorporateFollowUp.id)).filter(
        CorporateFollowUp.status == "pending",
        CorporateFollowUp.due_at < now,
    ).scalar() or 0

    return {
        "generated_at": now.isoformat(),
        "kpis": {
            "leads": db.query(func.count(CorporateLead.id)).scalar() or 0,
            "customers": db.query(func.count(CorporateCustomer.id)).scalar() or 0,
            "active_contracts": db.query(func.count(CorporateContract.id)).filter_by(status="active").scalar() or 0,
            "active_projects": project_counts["active"],
            "active_staff": db.query(func.count(CorporateStaff.id)).filter_by(is_active=True).scalar() or 0,
            "open_support_tickets": db.query(func.count(SupportTicket.id)).filter(
                SupportTicket.status.notin_(["resolved", "closed"])
            ).scalar() or 0,
            "overdue_followups": overdue_followups,
        },
        "pipeline": {
            "stage_counts": stage_counts,
            "open_value_kes": str(open_pipeline or 0),
            "won_value_kes": str(won_value or 0),
        },
        "contracts": {"active_value_kes": str(active_contract_value or 0)},
        "projects": {"status_counts": project_counts},
    }


@router.get("/ceo/trends")
def ceo_executive_trends(months: int = Query(default=12, ge=1, le=36),
                         user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Monthly executive activity counts, limited to the CEO and root superadmin."""
    role = str(user.platform_role or "").strip().lower()
    if role not in {"ceo", "root_superadmin"}:
        raise HTTPException(403, "CEO executive workspace access required")
    from dateutil.relativedelta import relativedelta
    now = datetime.now(timezone.utc)
    first_month = (now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
                   - relativedelta(months=months - 1))
    def monthly_counts(model):
        rows = db.query(
            func.date_trunc("month", model.created_at).label("month"),
            func.count(model.id).label("total"),
        ).filter(model.created_at >= first_month).group_by(
            func.date_trunc("month", model.created_at)
        ).all()
        return {row.month.strftime("%Y-%m"): int(row.total) for row in rows if row.month}
    leads = monthly_counts(CorporateLead)
    contracts = monthly_counts(CorporateContract)
    projects = monthly_counts(CorporateProject)
    result = []
    for offset in range(months):
        month = first_month + relativedelta(months=offset)
        key = month.strftime("%Y-%m")
        result.append({"month": key, "leads": leads.get(key, 0),
                       "contracts": contracts.get(key, 0), "projects": projects.get(key, 0)})
    return {"generated_at": now.isoformat(), "months": result}


@router.get("/leads")
def list_leads(stage: str | None = None, q: str | None = Query(default=None, max_length=120),
               user: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    query = db.query(CorporateLead)
    if stage: query = query.filter(CorporateLead.stage == stage)
    if q: query = query.filter(or_(CorporateLead.company_name.ilike(f"%{q}%"), CorporateLead.contact_name.ilike(f"%{q}%"), CorporateLead.email.ilike(f"%{q}%")))
    return [_lead_dict(x) for x in query.order_by(CorporateLead.created_at.desc()).limit(500).all()]

def _lead_dict(x):
    return {"id":x.id,"company_name":x.company_name,"contact_name":x.contact_name,"email":x.email,"phone":x.phone,
            "service_interest":x.service_interest,"source":x.source,"stage":x.stage,"estimated_value":str(x.estimated_value),
            "currency":x.currency,"assigned_to":x.assigned_to,"next_follow_up_at":x.next_follow_up_at.isoformat() if x.next_follow_up_at else None,
            "notes":x.notes,"created_at":x.created_at.isoformat()}

@router.post("/leads", status_code=201)
def create_lead(payload: LeadIn, user: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    assigned = payload.assigned_to
    if assigned is not None: _staff_user(db, assigned)
    else:
        staff = db.query(CorporateStaff).filter_by(team="sales", is_active=True).all()
        if staff:
            counts = [(db.query(func.count(CorporateLead.id)).filter_by(assigned_to=s.user_id).filter(CorporateLead.stage.notin_(["won","lost"])).scalar() or 0, s.user_id) for s in staff]
            assigned = sorted(counts)[0][1]
    row = CorporateLead(**payload.model_dump(exclude={"assigned_to"}), assigned_to=assigned)
    db.add(row); db.flush()
    if payload.next_follow_up_at:
        db.add(CorporateFollowUp(lead_id=row.id, assigned_to=assigned, due_at=payload.next_follow_up_at,
                                 subject=f"Follow up: {row.company_name}", channel="email"))
    _audit(db,user,"corporate.lead.created","corporate_lead",row.id); db.commit(); db.refresh(row)
    return _lead_dict(row)

@router.patch("/leads/{lead_id}")
def update_lead(lead_id: int, payload: StageIn, user: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    if payload.stage not in STAGES: raise HTTPException(422,"Invalid sales pipeline stage")
    row=db.get(CorporateLead,lead_id)
    if not row: raise HTTPException(404,"Lead not found")
    if row.stage in {"won","lost"} and payload.stage != row.stage: raise HTTPException(409,"Closed leads cannot be reopened through this endpoint")
    previous_stage = row.stage
    row.stage=payload.stage
    if payload.notes is not None: row.notes=payload.notes
    if previous_stage != payload.stage:
        _audit(db,user,"corporate.lead.stage_changed","corporate_lead",row.id,
               f"from={previous_stage};to={payload.stage}")
    elif payload.notes is not None:
        _audit(db,user,"corporate.lead.notes_updated","corporate_lead",row.id)
    db.commit(); db.refresh(row)
    return _lead_dict(row)

@router.get("/staff")
def list_staff(user: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    rows=db.query(CorporateStaff,User).join(User,User.id==CorporateStaff.user_id).order_by(User.full_name).all()
    return [{"id":s.id,"user_id":u.id,"name":u.full_name,"email":u.email,"platform_role":u.platform_role,"team":s.team,"job_title":s.job_title,"is_active":s.is_active} for s,u in rows]

@router.post("/staff",status_code=201)
def add_staff(payload: StaffIn,user: User=Depends(require_platform_admin),db: Session=Depends(get_db)):
    account=db.get(User,payload.user_id)
    if not account or not account.is_active: raise HTTPException(404,"Active OneCore user not found")
    if account.platform_role not in MFA_REQUIRED_PLATFORM_ROLES: raise HTTPException(422,"User must have an approved privileged OneCore staff role")
    if db.query(CorporateStaff).filter_by(user_id=account.id).first(): raise HTTPException(409,"User is already in the corporate staff directory")
    row=CorporateStaff(user_id=account.id,team=payload.team,job_title=payload.job_title);db.add(row);db.flush()
    _audit(db,user,"corporate.staff.added","corporate_staff",row.id);db.commit()
    return {"id":row.id,"user_id":row.user_id,"team":row.team,"job_title":row.job_title,"is_active":row.is_active}

@router.patch("/staff/{staff_id}/status")
def staff_status(staff_id:int,is_active:bool,user:User=Depends(require_platform_admin),db:Session=Depends(get_db)):
    row=db.get(CorporateStaff,staff_id)
    if not row: raise HTTPException(404,"Staff record not found")
    row.is_active=is_active;_audit(db,user,"corporate.staff.status_changed","corporate_staff",row.id);db.commit()
    return {"id":row.id,"is_active":row.is_active}

@router.get("/customers")
def customers(user:User=Depends(require_platform_admin),db:Session=Depends(get_db)):
    return [{"id":x.id,"legal_name":x.legal_name,"email":x.email,"phone":x.phone,"country":x.country,"status":x.status,"account_owner_id":x.account_owner_id,"lead_id":x.lead_id} for x in db.query(CorporateCustomer).order_by(CorporateCustomer.created_at.desc()).limit(500).all()]

@router.post("/customers",status_code=201)
def create_customer(payload:CustomerIn,user:User=Depends(require_platform_admin),db:Session=Depends(get_db)):
    if payload.lead_id and not db.get(CorporateLead,payload.lead_id): raise HTTPException(404,"Lead not found")
    if payload.account_owner_id is not None:_staff_user(db,payload.account_owner_id)
    row=CorporateCustomer(**payload.model_dump());db.add(row);db.flush()
    _audit(db,user,"corporate.customer.created","corporate_customer",row.id);db.commit()
    return {"id":row.id,"legal_name":row.legal_name,"status":row.status}

@router.get("/contracts")
def contracts(user:User=Depends(current_user),db:Session=Depends(get_db)):
    _require_corporate_document_read(user)
    rows = db.query(CorporateContract).order_by(CorporateContract.created_at.desc()).limit(500).all()
    result = []
    for x in rows:
        signature = db.query(PlatformDocumentSignature).filter_by(
            document_type="corporate_contract", document_id=str(x.id), document_version=1
        ).first()
        result.append({"id":x.id,"customer_id":x.customer_id,"contract_number":x.contract_number,
            "title":x.title,"status":x.status,"value":str(x.value),"currency":x.currency,
            "start_date":x.start_date.isoformat() if x.start_date else None,
            "end_date":x.end_date.isoformat() if x.end_date else None,
            "renewal_date":x.renewal_date.isoformat() if x.renewal_date else None,
            "document_key":x.document_key,"created_by":x.created_by,
            "approved_by_user_id":x.approved_by_user_id,
            "approved_at":x.approved_at.isoformat() if x.approved_at else None,
            "branding_snapshot":x.branding_snapshot,"customer_snapshot":x.customer_snapshot,
            "signature":signature_summary(signature)})
    return result

@router.post("/contracts",status_code=201)
def create_contract(payload:ContractIn,user:User=Depends(require_platform_admin),db:Session=Depends(get_db)):
    if not db.get(CorporateCustomer,payload.customer_id):raise HTTPException(404,"Customer not found")
    if payload.end_date and payload.start_date and payload.end_date < payload.start_date:raise HTTPException(422,"Contract end date must follow start date")
    customer = db.get(CorporateCustomer, payload.customer_id)
    if not customer: raise HTTPException(404, "Customer not found")
    customer_snapshot = {
        "customer_id": customer.id, "legal_name": customer.legal_name,
        "contact_name": customer.contact_name, "email": customer.email,
        "phone": customer.phone, "country": customer.country,
        "captured_at": datetime.now(timezone.utc).isoformat(),
    }
    row=CorporateContract(**payload.model_dump(),created_by=user.id,
        branding_snapshot=capture_branding_snapshot(db),customer_snapshot=customer_snapshot)
    db.add(row);db.flush()
    _audit(db,user,"corporate.contract.created","corporate_contract",row.id);db.commit()
    return {"id":row.id,"contract_number":row.contract_number,"status":row.status}

@router.post("/contracts/{contract_id}/approve")
def approve_corporate_contract(contract_id: int, reason: str = Query(min_length=3, max_length=500),
                               user: User = Depends(current_user), db: Session = Depends(get_db)):
    _require_ceo_or_superadmin(user)
    row = db.query(CorporateContract).filter_by(id=contract_id).with_for_update().first()
    if row is None: raise HTTPException(404, "Contract not found")
    if row.status != "draft": raise HTTPException(409, "Only draft contracts can be approved")
    if row.created_by == user.id: raise HTTPException(403, "The contract author cannot approve their own contract")
    row.approved_by_user_id = user.id
    row.approved_at = datetime.now(timezone.utc)
    row.status = "approved"
    _audit(db, user, "corporate.contract.approved", "corporate_contract", row.id)
    db.add(AuditEvent(actor_user_id=user.id, organization_id=None,
        action="corporate.contract.approved_reason", resource_type="corporate_contract",
        resource_id=str(row.id), detail=reason[:400]))
    db.commit(); db.refresh(row)
    return {"id": row.id, "status": row.status, "approved_by_user_id": row.approved_by_user_id,
            "approved_at": row.approved_at.isoformat(), "branding_snapshot": row.branding_snapshot}


def _build_corporate_contract_pdf(row, db, signed_at=None):
    """Render a contract from its immutable creation-time branding snapshot."""
    from io import BytesIO
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.utils import ImageReader
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
    from app.api.platform_commerce import _s3
    from app.core.config import settings
    from app.api.legal_documents import PNG_SIGNATURE, _stamp_snapshot, _read_pinned_brand_png, _pdf_escape

    historical = row.branding_snapshot if isinstance(row.branding_snapshot, dict) else {}
    stamp = _stamp_snapshot(db)
    stamp["logo"] = historical.get("logo")
    stamp["company_stamp"] = historical.get("company_stamp")
    stamp["contact"] = historical.get("contact") if isinstance(historical.get("contact"), dict) else {}
    logo_bytes = _read_pinned_brand_png(stamp.get("logo"))
    stamp_bytes = _read_pinned_brand_png(stamp.get("company_stamp"))
    try:
        remote = _s3().get_object(Bucket=settings.s3_bucket, Key=stamp["signature_object_key"])
        signature_bytes = remote["Body"].read(2 * 1024 * 1024 + 1)
    except Exception as exc:
        raise HTTPException(503, "The active CEO signature asset is unavailable") from exc
    import hashlib
    if (not signature_bytes.startswith(PNG_SIGNATURE)
            or len(signature_bytes) > 2 * 1024 * 1024
            or hashlib.sha256(signature_bytes).hexdigest() != stamp.get("signature_sha256")):
        raise HTTPException(502, "The CEO signature artwork failed its pinned hash check")

    output = BytesIO()
    styles = getSampleStyleSheet()
    title = ParagraphStyle("OneCoreContractTitle", parent=styles["Title"], fontName="Helvetica-Bold",
        fontSize=18, leading=22, textColor=colors.HexColor("#172B4D"), spaceAfter=5*mm)
    body = ParagraphStyle("OneCoreContractBody", parent=styles["BodyText"], fontSize=9.5,
        leading=14, textColor=colors.HexColor("#243247"), spaceAfter=2.5*mm)
    meta = ParagraphStyle("OneCoreContractMeta", parent=styles["Normal"], fontSize=8,
        leading=11, textColor=colors.HexColor("#64748B"))
    customer_snapshot = row.customer_snapshot if isinstance(row.customer_snapshot, dict) else {}
    customer_name = customer_snapshot.get("legal_name") or f"Customer #{row.customer_id}"
    story = [
        Paragraph(_pdf_escape(row.title), title),
        Paragraph(_pdf_escape(f"ONECORE OFFICIAL CONTRACT · {row.contract_number} · VERSION 1"), meta),
        Spacer(1, 6*mm),
        Paragraph(_pdf_escape(f"Contracting customer: {customer_name}"), body),
        Paragraph(_pdf_escape(f"Customer contact: {customer_snapshot.get('contact_name') or 'Not specified'}"), body),
        Paragraph(_pdf_escape(f"Customer email / phone: {customer_snapshot.get('email') or '—'} / {customer_snapshot.get('phone') or '—'}"), body),
        Paragraph(_pdf_escape(f"Customer country: {customer_snapshot.get('country') or 'KE'}"), body),
        Paragraph(_pdf_escape(f"Contract value: {row.currency} {row.value}"), body),
        Paragraph(_pdf_escape(f"Start date: {row.start_date.isoformat() if row.start_date else 'Not specified'}"), body),
        Paragraph(_pdf_escape(f"End date: {row.end_date.isoformat() if row.end_date else 'Not specified'}"), body),
        Paragraph(_pdf_escape(f"Renewal date: {row.renewal_date.isoformat() if row.renewal_date else 'Not specified'}"), body),
        Spacer(1, 5*mm),
        Paragraph("Terms and conditions", styles["Heading2"]),
        Paragraph(_pdf_escape(row.terms_summary or "No additional terms summary was supplied."), body),
        Spacer(1, 5*mm),
        Paragraph(_pdf_escape(f"Prepared by user #{row.created_by} · Independently approved by user #{row.approved_by_user_id}"), meta),
        Paragraph(_pdf_escape(f"Brand snapshot version: {historical.get('appearance_version')} · Captured: {historical.get('captured_at')}"), meta),
    ]
    contact = stamp.get("contact") if isinstance(stamp.get("contact"), dict) else {}
    offices = contact.get("offices") if isinstance(contact.get("offices"), list) else []
    address = str(contact.get("address") or "")[:105]
    for office in offices:
        if isinstance(office, dict):
            address = ", ".join(str(office.get(k) or "").strip() for k in ("address","city","country") if office.get(k))
            if address: break

    def draw_page(canvas, doc):
        canvas.saveState()
        width, height = doc.pagesize
        if logo_bytes:
            canvas.drawImage(ImageReader(BytesIO(logo_bytes)), 18*mm, height-24*mm,
                width=17*mm, height=17*mm, preserveAspectRatio=True, anchor="c", mask="auto")
        canvas.setFillColor(colors.HexColor("#172B4D"))
        canvas.setFont("Helvetica-Bold", 8)
        canvas.drawString(38*mm, height-17*mm, "ONECORE SOLUTIONS LTD")
        canvas.setFillColor(colors.HexColor("#64748B"))
        canvas.setFont("Helvetica", 6.5)
        canvas.drawString(38*mm, height-21*mm, f"{contact.get('phone','')} · {contact.get('email','')}"[:120])
        canvas.setStrokeColor(colors.HexColor("#CBD5E1"))
        canvas.line(18*mm, 10*mm, width-18*mm, 10*mm)
        canvas.setFont("Helvetica", 6)
        canvas.drawString(18*mm, 6*mm, "ONECORE SOLUTIONS LTD · OFFICIAL CONTRACT")
        canvas.drawRightString(width-18*mm, 6*mm, f"Page {doc.page}")
        box_x, box_y, box_w, box_h = width-86*mm, 14*mm, 68*mm, 37*mm
        canvas.setStrokeColor(colors.HexColor("#CBD5E1"))
        canvas.roundRect(box_x, box_y, box_w, box_h, 2*mm, stroke=1, fill=0)
        canvas.setFont("Helvetica-Bold", 6.5)
        canvas.setFillColor(colors.HexColor("#172B4D"))
        canvas.drawString(box_x+3*mm, box_y+box_h-5*mm, "CEO DIGITAL SIGNATURE")
        canvas.setFont("Helvetica", 5.5)
        canvas.setFillColor(colors.HexColor("#475569"))
        canvas.drawString(box_x+3*mm, box_y+box_h-9*mm, f"Signed: {(signed_at or datetime.now(timezone.utc)).astimezone(timezone.utc).strftime('%d %b %Y %H:%M UTC')}")
        if stamp_bytes:
            canvas.drawImage(ImageReader(BytesIO(stamp_bytes)), box_x+3*mm, box_y+13*mm,
                width=14*mm, height=11*mm, preserveAspectRatio=True, anchor="c", mask="auto")
        canvas.drawImage(ImageReader(BytesIO(signature_bytes)), box_x+3*mm, box_y+2*mm,
            width=18*mm, height=9*mm, preserveAspectRatio=True, anchor="c", mask="auto")
        canvas.setFont("Helvetica-Bold", 5.5)
        canvas.drawString(box_x+23*mm, box_y+7*mm, str(stamp.get("signer_name") or "")[:60])
        canvas.setFont("Helvetica", 5)
        canvas.drawString(box_x+23*mm, box_y+4*mm, str(stamp.get("signer_title") or "")[:65])
        if address:
            canvas.setFont("Helvetica", 5)
            canvas.drawString(box_x+3*mm, box_y+box_h-13*mm, address[:105])
        canvas.restoreState()

    document = SimpleDocTemplate(output, pagesize=A4, rightMargin=20*mm, leftMargin=20*mm,
        topMargin=32*mm, bottomMargin=58*mm, title=row.title, author="OneCore Solutions Ltd")
    document.build(story, onFirstPage=draw_page, onLaterPages=draw_page)
    output.seek(0)
    return output


def _corporate_contract_signing_manifest(row, pdf_sha256: str) -> bytes:
    payload = {
        "document_type": "corporate_contract", "document_id": str(row.id),
        "document_version": 1, "pdf_sha256": pdf_sha256,
        "contract_number": row.contract_number, "title": row.title,
        "customer_id": row.customer_id, "customer_snapshot": row.customer_snapshot,
        "value": str(row.value), "currency": row.currency,
        "start_date": row.start_date.isoformat() if row.start_date else None,
        "end_date": row.end_date.isoformat() if row.end_date else None,
        "renewal_date": row.renewal_date.isoformat() if row.renewal_date else None,
        "terms_summary": row.terms_summary, "branding_snapshot": row.branding_snapshot,
        "created_by": row.created_by, "approved_by_user_id": row.approved_by_user_id,
        "approved_at": row.approved_at.isoformat() if row.approved_at else None,
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str).encode("utf-8")


def _signed_contract_pdf(db, signature, row):
    from io import BytesIO
    from app.api.platform_commerce import _s3
    from app.core.config import settings
    from app.services.document_security import verify_document_bytes
    if not signature.storage_key or not signature.storage_key.startswith("platform/corporate/contracts/"):
        raise HTTPException(502, "Signed contract storage reference is invalid")
    try:
        remote = _s3().get_object(Bucket=settings.s3_bucket, Key=signature.storage_key)
        raw = remote["Body"].read(30*1024*1024+1)
    except Exception as exc:
        raise HTTPException(503, "Signed contract storage is temporarily unavailable") from exc
    file_digest = hashlib.sha256(raw).hexdigest() if len(raw) <= 30*1024*1024 else ""
    manifest = _corporate_contract_signing_manifest(row, file_digest)
    if (not file_digest or signature.file_sha256 != file_digest
            or not verify_document_bytes(signature, manifest)):
        raise HTTPException(502, "Signed contract PDF or its immutable contract manifest failed cryptographic integrity verification")
    return raw


@router.post("/contracts/{contract_id}/sign")
def sign_corporate_contract(contract_id: int, reason: str = Query(min_length=3, max_length=500),
                             user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_ceo_mfa(db, user)
    row = db.query(CorporateContract).filter_by(id=contract_id).with_for_update().first()
    if row is None: raise HTTPException(404, "Contract not found")
    if row.status != "approved" or not row.approved_by_user_id:
        raise HTTPException(409, "Only independently approved contracts can be signed")
    if (not isinstance(row.branding_snapshot, dict) or row.branding_snapshot.get("schema_version") != 1
            or not isinstance(row.customer_snapshot, dict) or not row.customer_snapshot.get("legal_name")):
        raise HTTPException(409, "This legacy contract has no immutable creation-time customer/branding snapshot; reissue it before signing")
    signing_at = datetime.now(timezone.utc)
    output = _build_corporate_contract_pdf(row, db, signing_at)
    raw = output.getvalue()
    import hashlib
    digest = hashlib.sha256(raw).hexdigest()
    manifest = _corporate_contract_signing_manifest(row, digest)
    storage_key = f"platform/corporate/contracts/{row.id}/v1-{digest}.pdf"
    from app.api.platform_commerce import _s3
    from app.core.config import settings
    try:
        _s3().put_object(Bucket=settings.s3_bucket, Key=storage_key, Body=raw,
            ContentType="application/pdf", Metadata={"sha256": digest, "document-type": "corporate-contract"})
    except Exception as exc:
        db.rollback()
        raise HTTPException(502, "Private storage rejected the signed contract PDF") from exc
    try:
        signature = sign_document_bytes(db, user, document_type="corporate_contract",
            document_id=str(row.id), document_version=1, raw=manifest, storage_key=storage_key,
            file_sha256=digest, signed_at=signing_at)
    except Exception:
        db.rollback()
        try: _s3().delete_object(Bucket=settings.s3_bucket, Key=storage_key)
        except Exception: pass
        raise
    _audit(db, user, "corporate.contract.cryptographically_signed", "corporate_contract", row.id)
    db.add(AuditEvent(actor_user_id=user.id, organization_id=None,
        action="corporate.contract.signature_recorded", resource_type="corporate_contract",
        resource_id=str(row.id), detail=f"sha256={signature.document_sha256};file_sha256={signature.file_sha256};key_id={signature.key_id};signed_at={signature.signed_at.isoformat()}"))
    db.add(AuditEvent(actor_user_id=user.id, organization_id=None,
        action="corporate.contract.signature_reason", resource_type="corporate_contract",
        resource_id=str(row.id), detail=reason[:400]))
    db.commit()
    return {"id": row.id, "status": row.status, "signature": signature_summary(signature)}

@router.get("/contracts/{contract_id}/verify")
def verify_corporate_contract(contract_id: int, user: User = Depends(current_user),
                              db: Session = Depends(get_db)):
    _require_ceo_or_superadmin(user)
    row = db.get(CorporateContract, contract_id)
    if row is None: raise HTTPException(404, "Contract not found")
    signature = db.query(PlatformDocumentSignature).filter_by(
        document_type="corporate_contract", document_id=str(row.id), document_version=1
    ).first()
    if signature is None: raise HTTPException(404, "Digital signature not found")
    _signed_contract_pdf(db, signature, row)
    return {"verified": True, "signature": signature_summary(signature)}


@router.get("/contracts/{contract_id}/pdf")
def download_signed_corporate_contract(contract_id: int, user: User = Depends(current_user),
                                       db: Session = Depends(get_db)):
    _require_ceo_or_superadmin(user)
    row = db.get(CorporateContract, contract_id)
    if row is None: raise HTTPException(404, "Contract not found")
    signature = db.query(PlatformDocumentSignature).filter_by(
        document_type="corporate_contract", document_id=str(row.id), document_version=1
    ).first()
    if signature is None: raise HTTPException(404, "Signed contract PDF not found")
    from io import BytesIO
    from fastapi.responses import StreamingResponse
    return StreamingResponse(BytesIO(_signed_contract_pdf(db, signature, row)), media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="onecore-contract-{row.contract_number}.pdf"',
                 "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})




@router.patch("/contracts/{contract_id}/status")
def contract_status(contract_id:int,status:str,user:User=Depends(require_platform_admin),db:Session=Depends(get_db)):
    if status not in {"sent","active","expired","terminated"}:raise HTTPException(422,"Status changes must use an approved contract")
    row=db.get(CorporateContract,contract_id)
    if not row:raise HTTPException(404,"Contract not found")
    if status == "sent" and row.status != "approved":
        raise HTTPException(409, "Only an approved contract can be sent")
    if status == "active" and row.status not in {"approved", "sent"}:
        raise HTTPException(409, "Only an approved or sent contract can be activated")
    if status in {"expired", "terminated"} and row.status not in {"sent", "active"}:
        raise HTTPException(409, "Only a sent or active contract can be expired or terminated")
    if status in {"sent", "active"}:
        signature = db.query(PlatformDocumentSignature).filter_by(
            document_type="corporate_contract", document_id=str(row.id), document_version=1
        ).first()
        if signature is None:
            raise HTTPException(409,"A contract must be independently approved and digitally signed before it can be sent or activated")
        require_active_signing_key(db, signature.key_id)
        _signed_contract_pdf(db, signature, row)
    row.status=status;_audit(db,user,"corporate.contract.status_changed","corporate_contract",row.id);db.commit()
    return {"id":row.id,"status":row.status}

@router.get("/projects")
def projects(user:User=Depends(require_platform_admin),db:Session=Depends(get_db)):
    return [{"id":x.id,"customer_id":x.customer_id,"contract_id":x.contract_id,"name":x.name,"description":x.description,"status":x.status,"project_manager_id":x.project_manager_id,"start_date":x.start_date.isoformat() if x.start_date else None,"due_date":x.due_date.isoformat() if x.due_date else None,"budget":str(x.budget),"currency":x.currency} for x in db.query(CorporateProject).order_by(CorporateProject.created_at.desc()).limit(500).all()]

@router.post("/projects",status_code=201)
def create_project(payload:ProjectIn,user:User=Depends(require_platform_admin),db:Session=Depends(get_db)):
    if not db.get(CorporateCustomer,payload.customer_id):raise HTTPException(404,"Customer not found")
    if payload.contract_id and not db.get(CorporateContract,payload.contract_id):raise HTTPException(404,"Contract not found")
    if payload.project_manager_id is not None:_staff_user(db,payload.project_manager_id)
    row=CorporateProject(**payload.model_dump(),created_by=user.id);db.add(row);db.flush()
    _audit(db,user,"corporate.project.created","corporate_project",row.id);db.commit()
    return {"id":row.id,"name":row.name,"status":row.status}

@router.post("/projects/{project_id}/assignments",status_code=201)
def assign_project(project_id:int,payload:AssignmentIn,user:User=Depends(require_platform_admin),db:Session=Depends(get_db)):
    if not db.get(CorporateProject,project_id):raise HTTPException(404,"Project not found")
    _staff_user(db,payload.staff_user_id)
    row=CorporateProjectAssignment(project_id=project_id,staff_user_id=payload.staff_user_id,responsibility=payload.responsibility,assigned_by=user.id)
    db.add(row);db.flush();_audit(db,user,"corporate.project.staff_assigned","corporate_project_assignment",row.id);db.commit()
    return {"id":row.id,"project_id":project_id,"staff_user_id":row.staff_user_id,"status":row.status}

@router.get("/followups")
def followups(status:str="pending",user:User=Depends(require_platform_admin),db:Session=Depends(get_db)):
    return [{"id":x.id,"lead_id":x.lead_id,"assigned_to":x.assigned_to,"due_at":x.due_at.isoformat(),"channel":x.channel,"subject":x.subject,"status":x.status,"notes":x.notes} for x in db.query(CorporateFollowUp).filter_by(status=status).order_by(CorporateFollowUp.due_at).limit(500).all()]

@router.post("/followups",status_code=201)
def create_followup(payload:FollowUpIn,user:User=Depends(require_platform_admin),db:Session=Depends(get_db)):
    if not db.get(CorporateLead,payload.lead_id):raise HTTPException(404,"Lead not found")
    if payload.assigned_to is not None:_staff_user(db,payload.assigned_to)
    row=CorporateFollowUp(**payload.model_dump());db.add(row);db.flush()
    _audit(db,user,"corporate.followup.created","corporate_followup",row.id);db.commit()
    return {"id":row.id,"status":row.status,"due_at":row.due_at.isoformat()}

@router.post("/followups/{followup_id}/complete")
def complete_followup(followup_id:int,notes:str="",user:User=Depends(require_platform_admin),db:Session=Depends(get_db)):
    row=db.get(CorporateFollowUp,followup_id)
    if not row:raise HTTPException(404,"Follow-up not found")
    row.status="completed";row.completed_at=datetime.now(timezone.utc);row.notes=notes or row.notes
    _audit(db,user,"corporate.followup.completed","corporate_followup",row.id);db.commit()
    return {"id":row.id,"status":row.status,"completed_at":row.completed_at.isoformat()}

@router.get("/documents")
def documents(customer_id:int|None=None,user:User=Depends(current_user),db:Session=Depends(get_db)):
    _require_corporate_document_read(user)
    query=db.query(CorporateDocument)
    if customer_id is not None:query=query.filter_by(customer_id=customer_id)
    rows=query.order_by(CorporateDocument.created_at.desc()).limit(500).all()
    result = []
    for x in rows:
        signature = db.query(PlatformDocumentSignature).filter_by(
            document_type="corporate_document", document_id=str(x.id), document_version=x.version
        ).first()
        result.append({"id":x.id,"customer_id":x.customer_id,"project_id":x.project_id,"contract_id":x.contract_id,
            "name":x.name,"category":x.category,"content_type":x.content_type,"content_sha256":x.content_sha256,
            "version":x.version,"status":x.status,"uploaded_by":x.uploaded_by,
            "approved_by_user_id":x.approved_by_user_id,
            "approved_at":x.approved_at.isoformat() if x.approved_at else None,
            "branding_snapshot":x.branding_snapshot,"signature":signature_summary(signature),
            "created_at":x.created_at.isoformat()})
    return result


@router.post("/documents",status_code=201)
def add_document(payload:DocumentIn,user:User=Depends(require_platform_admin),db:Session=Depends(get_db)):
    if not payload.private_storage_key.startswith("platform/corporate-documents/"):
        raise HTTPException(422, "Corporate documents must be stored under the private corporate document prefix")
    if not any([payload.customer_id,payload.project_id,payload.contract_id]):raise HTTPException(422,"Link a document to a customer, project or contract")
    if payload.customer_id and not db.get(CorporateCustomer,payload.customer_id):raise HTTPException(404,"Customer not found")
    if payload.project_id and not db.get(CorporateProject,payload.project_id):raise HTTPException(404,"Project not found")
    if payload.contract_id and not db.get(CorporateContract,payload.contract_id):raise HTTPException(404,"Contract not found")
    snapshot = capture_branding_snapshot(db)
    row=CorporateDocument(**payload.model_dump(),uploaded_by=user.id,branding_snapshot=snapshot)
    db.add(row);db.flush()
    _audit(db,user,"corporate.document.registered","corporate_document",row.id);db.commit();db.refresh(row)
    return {"id":row.id,"name":row.name,"category":row.category,"version":row.version,
        "status":row.status,"branding_snapshot":row.branding_snapshot}


@router.post("/documents/{document_id}/approve")
def approve_corporate_document(document_id: int, reason: str = Query(min_length=3, max_length=500),
                               user: User = Depends(current_user), db: Session = Depends(get_db)):
    _require_ceo_or_superadmin(user)
    row = db.query(CorporateDocument).filter_by(id=document_id).with_for_update().first()
    if row is None: raise HTTPException(404, "Corporate document not found")
    if row.status != "draft": raise HTTPException(409, "Only draft corporate documents can be approved")
    if row.uploaded_by == user.id: raise HTTPException(403, "The document author cannot approve their own document")
    if not row.content_sha256 or len(row.content_sha256) != 64:
        raise HTTPException(409, "A SHA-256 hash of the exact uploaded file is required before approval")
    row.approved_by_user_id = user.id
    row.approved_at = datetime.now(timezone.utc)
    row.status = "approved"
    _audit(db, user, "corporate.document.approved", "corporate_document", row.id)
    db.add(AuditEvent(actor_user_id=user.id, organization_id=None,
        action="corporate.document.approved_reason", resource_type="corporate_document",
        resource_id=str(row.id), detail=reason[:400]))
    db.commit(); db.refresh(row)
    return {"id": row.id, "status": row.status, "version": row.version,
            "approved_by_user_id": row.approved_by_user_id,
            "branding_snapshot": row.branding_snapshot}


def _corporate_document_signing_bytes(row):
    payload = {
        "document_id": row.id, "version": row.version, "name": row.name,
        "category": row.category, "content_type": row.content_type,
        "file_sha256": (row.content_sha256 or "").lower(),
        "customer_id": row.customer_id, "project_id": row.project_id,
        "contract_id": row.contract_id, "uploaded_by": row.uploaded_by,
        "approved_by_user_id": row.approved_by_user_id,
        "approved_at": row.approved_at.isoformat() if row.approved_at else None,
        "branding_snapshot": row.branding_snapshot,
    }
    return __import__("json").dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


@router.post("/documents/{document_id}/sign")
def sign_corporate_document(document_id: int, reason: str = Query(min_length=3, max_length=500),
                            user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_ceo_mfa(db, user)
    row = db.query(CorporateDocument).filter_by(id=document_id).with_for_update().first()
    if row is None: raise HTTPException(404, "Corporate document not found")
    if row.status != "approved" or not row.approved_by_user_id:
        raise HTTPException(409, "Only independently approved corporate documents can be signed")
    if not isinstance(row.branding_snapshot, dict) or row.branding_snapshot.get("schema_version") != 1:
        raise HTTPException(409, "This legacy document has no immutable creation-time branding snapshot; re-register it before signing")
    if not row.content_sha256: raise HTTPException(409, "The uploaded file SHA-256 hash is required")
    from app.api.platform_commerce import _s3
    from app.core.config import settings
    if not row.private_storage_key.startswith("platform/corporate-documents/"):
        raise HTTPException(409, "Corporate documents must use the private corporate document storage prefix")
    try:
        remote = _s3().get_object(Bucket=settings.s3_bucket, Key=row.private_storage_key)
        raw = remote["Body"].read(30 * 1024 * 1024 + 1)
    except Exception as exc:
        raise HTTPException(503, "The private corporate document could not be retrieved for signing") from exc
    import hashlib
    if len(raw) > 30 * 1024 * 1024 or hashlib.sha256(raw).hexdigest() != row.content_sha256.lower():
        raise HTTPException(409, "The stored corporate document bytes do not match the approved SHA-256 hash")
    from app.api.legal_documents import _read_pinned_brand_png
    _read_pinned_brand_png(row.branding_snapshot.get("logo"))
    _read_pinned_brand_png(row.branding_snapshot.get("company_stamp"))
    manifest = _corporate_document_signing_bytes(row)
    signature = sign_document_bytes(db, user, document_type="corporate_document",
        document_id=str(row.id), document_version=row.version, raw=manifest,
        storage_key=row.private_storage_key, file_sha256=row.content_sha256.lower())
    _audit(db, user, "corporate.document.cryptographically_signed", "corporate_document", row.id)
    db.add(AuditEvent(actor_user_id=user.id, organization_id=None,
        action="corporate.document.signature_recorded", resource_type="corporate_document",
        resource_id=str(row.id), detail=f"manifest_sha256={signature.document_sha256};file_sha256={signature.file_sha256};key_id={signature.key_id};signed_at={signature.signed_at.isoformat()}"))
    db.add(AuditEvent(actor_user_id=user.id, organization_id=None,
        action="corporate.document.signature_reason", resource_type="corporate_document",
        resource_id=str(row.id), detail=reason[:400]))
    db.commit()
    return {"id": row.id, "status": row.status, "signature": signature_summary(signature)}


@router.get("/documents/{document_id}/download")
def download_verified_corporate_document(document_id: int, user: User = Depends(current_user),
                                         db: Session = Depends(get_db)):
    _require_ceo_or_superadmin(user)
    row = db.get(CorporateDocument, document_id)
    if row is None: raise HTTPException(404, "Corporate document not found")
    signature = db.query(PlatformDocumentSignature).filter_by(
        document_type="corporate_document", document_id=str(row.id),
        document_version=row.version).first()
    if signature is None: raise HTTPException(404, "Digitally signed corporate document not found")
    if (signature.storage_key != row.private_storage_key
            or not isinstance(signature.storage_key, str)
            or not signature.storage_key.startswith("platform/corporate-documents/")):
        raise HTTPException(409, "Signed document storage reference does not match the approved record")
    from app.api.platform_commerce import _s3
    from app.core.config import settings
    from io import BytesIO
    try:
        remote = _s3().get_object(Bucket=settings.s3_bucket, Key=signature.storage_key)
        raw = remote["Body"].read(30 * 1024 * 1024 + 1)
    except Exception as exc:
        raise HTTPException(503, "Signed document storage is temporarily unavailable") from exc
    file_digest = hashlib.sha256(raw).hexdigest() if len(raw) <= 30 * 1024 * 1024 else ""
    manifest = _corporate_document_signing_bytes(row)
    valid = (file_digest == (row.content_sha256 or "").lower()
             and signature.file_sha256 == file_digest
             and verify_document_bytes(signature, manifest))
    if not valid:
        raise HTTPException(502, "Corporate document failed file or manifest signature verification")
    safe_name = "".join(ch for ch in row.name if ch.isalnum() or ch in "._-")[:120] or f"document-{row.id}"
    from fastapi.responses import StreamingResponse
    return StreamingResponse(BytesIO(raw), media_type=row.content_type or "application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}"',
                 "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@router.get("/documents/{document_id}/verify")
def verify_corporate_document(document_id: int, user: User = Depends(current_user),
                              db: Session = Depends(get_db)):
    _require_ceo_or_superadmin(user)
    row = db.get(CorporateDocument, document_id)
    if row is None: raise HTTPException(404, "Corporate document not found")
    signature = db.query(PlatformDocumentSignature).filter_by(
        document_type="corporate_document", document_id=str(row.id),
        document_version=row.version).first()
    if signature is None: raise HTTPException(404, "Digital signature not found")
    if (signature.storage_key != row.private_storage_key
            or not isinstance(signature.storage_key, str)
            or not signature.storage_key.startswith("platform/corporate-documents/")):
        raise HTTPException(409, "Signed document storage reference does not match the approved record")
    from app.api.platform_commerce import _s3
    from app.core.config import settings
    try:
        remote = _s3().get_object(Bucket=settings.s3_bucket, Key=signature.storage_key)
        raw = remote["Body"].read(30 * 1024 * 1024 + 1)
    except Exception as exc:
        raise HTTPException(503, "Signed document storage is temporarily unavailable") from exc
    import hashlib
    file_digest = hashlib.sha256(raw).hexdigest() if len(raw) <= 30 * 1024 * 1024 else ""
    manifest = _corporate_document_signing_bytes(row)
    valid = (file_digest == (row.content_sha256 or "").lower()
             and signature.file_sha256 == file_digest
             and verify_document_bytes(signature, manifest))
    return {"verified": valid, "signature": signature_summary(signature)}

@router.get("/support-tickets")
def support_tickets(status:str|None=None,user:User=Depends(require_platform_admin),db:Session=Depends(get_db)):
    query=db.query(SupportTicket)
    if status:query=query.filter(SupportTicket.status==status)
    rows=query.order_by(SupportTicket.created_at.desc()).limit(500).all()
    return [{"id":x.id,"ticket_number":x.ticket_number,"subject":x.subject,"category":x.category,"status":x.status,"priority":x.priority,"contact_name":x.contact_name,"contact_email":x.contact_email,"assigned_to_user_id":x.assigned_to_user_id,"created_at":x.created_at.isoformat(),"sla_due_at":x.sla_due_at.isoformat() if x.sla_due_at else None} for x in rows]


@router.post("/support-tickets/{ticket_id}/convert-to-lead",status_code=201)
def convert_support_ticket(ticket_id:int,user:User=Depends(require_platform_admin),db:Session=Depends(get_db)):
    ticket=db.get(SupportTicket,ticket_id)
    if not ticket: raise HTTPException(404,"Support enquiry not found")
    existing=db.query(CorporateLead).filter(func.lower(CorporateLead.email)==ticket.contact_email.lower()).first()
    if existing: raise HTTPException(409,"A corporate lead already exists for this email address")
    staff=db.query(CorporateStaff).filter_by(team="sales",is_active=True).all()
    assigned=None
    if staff:
        counts=[(db.query(func.count(CorporateLead.id)).filter_by(assigned_to=s.user_id).filter(CorporateLead.stage.notin_(["won","lost"])).scalar() or 0,s.user_id) for s in staff]
        assigned=sorted(counts)[0][1]
    lead=CorporateLead(company_name=ticket.contact_name or ticket.contact_email,contact_name=ticket.contact_name or "Website enquiry",
        email=ticket.contact_email,phone=ticket.contact_phone or "",service_interest=ticket.category or ticket.module_key or "",
        source="support_enquiry",stage="new",assigned_to=assigned,notes=f"Converted from support ticket {ticket.ticket_number}: {ticket.subject}")
    db.add(lead);db.flush()
    due=datetime.now(timezone.utc)
    db.add(CorporateFollowUp(lead_id=lead.id,assigned_to=assigned,due_at=due,channel="call",
        subject=f"Respond to enquiry: {ticket.ticket_number}",notes="Automatically created when converting a website/support enquiry."))
    if assigned is not None: ticket.assigned_to_user_id=assigned
    _audit(db,user,"corporate.support_enquiry.converted","corporate_lead",lead.id);db.commit();db.refresh(lead)
    return _lead_dict(lead)

@router.get("/reports")
def corporate_reports(user:User=Depends(require_platform_admin),db:Session=Depends(get_db)):
    contract_value=db.query(func.coalesce(func.sum(CorporateContract.value),0)).filter(CorporateContract.status.in_(["active","sent"])).scalar()
    won_value=db.query(func.coalesce(func.sum(CorporateLead.estimated_value),0)).filter_by(stage="won").scalar()
    project_budget=db.query(func.coalesce(func.sum(CorporateProject.budget),0)).filter(CorporateProject.status.in_(["planned","active","on_hold"])).scalar()
    overdue=db.query(func.count(CorporateFollowUp.id)).filter(CorporateFollowUp.status=="pending",CorporateFollowUp.due_at<datetime.now(timezone.utc)).scalar()
    return {"generated_at":datetime.now(timezone.utc).isoformat(),"won_sales_value":str(won_value or 0),
        "active_and_sent_contract_value":str(contract_value or 0),"active_project_budget":str(project_budget or 0),
        "overdue_followups":overdue or 0,"lead_conversion":{"total":db.query(func.count(CorporateLead.id)).scalar() or 0,
        "won":db.query(func.count(CorporateLead.id)).filter_by(stage="won").scalar() or 0,
        "lost":db.query(func.count(CorporateLead.id)).filter_by(stage="lost").scalar() or 0}}


@router.post("/leads/{lead_id}/convert-to-customer",status_code=201)
def convert_lead_to_customer(lead_id:int,user:User=Depends(require_platform_admin),db:Session=Depends(get_db)):
    lead=db.get(CorporateLead,lead_id)
    if not lead: raise HTTPException(404,"Lead not found")
    if lead.stage!="won": raise HTTPException(409,"Only a won lead can be converted to a customer")
    if db.query(CorporateCustomer).filter_by(lead_id=lead.id).first(): raise HTTPException(409,"Lead is already linked to a customer")
    row=CorporateCustomer(lead_id=lead.id,legal_name=lead.company_name,contact_name=lead.contact_name,email=lead.email,
        phone=lead.phone,country="KE",status="active",account_owner_id=lead.assigned_to,notes=lead.notes)
    db.add(row);db.flush();_audit(db,user,"corporate.lead.converted_to_customer","corporate_customer",row.id);db.commit()
    return {"id":row.id,"lead_id":lead.id,"legal_name":row.legal_name,"status":row.status}

@router.patch("/projects/{project_id}/status")
def project_status(project_id:int,status:str,user:User=Depends(require_platform_admin),db:Session=Depends(get_db)):
    if status not in {"planned","active","on_hold","completed","cancelled"}: raise HTTPException(422,"Invalid project status")
    row=db.get(CorporateProject,project_id)
    if not row: raise HTTPException(404,"Project not found")
    row.status=status;_audit(db,user,"corporate.project.status_changed","corporate_project",row.id);db.commit()
    return {"id":row.id,"status":row.status}

@router.get("/projects/{project_id}/assignments")
def project_assignments(project_id:int,user:User=Depends(require_platform_admin),db:Session=Depends(get_db)):
    if not db.get(CorporateProject,project_id): raise HTTPException(404,"Project not found")
    rows=db.query(CorporateProjectAssignment,User).join(User,User.id==CorporateProjectAssignment.staff_user_id).filter(CorporateProjectAssignment.project_id==project_id).all()
    return [{"id":a.id,"staff_user_id":u.id,"staff_name":u.full_name,"responsibility":a.responsibility,"status":a.status,"assigned_at":a.assigned_at.isoformat()} for a,u in rows]


# Public quotation intake and privileged call-back workflow.
class PublicQuotationIn(BaseModel):
    project_name: str = Field(min_length=3, max_length=180)
    project_description: str = Field(min_length=20, max_length=8000)
    client_name: str = Field(min_length=2, max_length=180)
    client_email: str = Field(min_length=5, max_length=320)
    client_phone: str = Field(min_length=7, max_length=40)
    preferred_call_time: str = Field(default="", max_length=180)
    website: str = Field(default="", max_length=200)  # honeypot

class QuotationCallUpdate(BaseModel):
    call_status: str
    call_notes: str = Field(default="", max_length=4000)
    next_call_at: datetime | None = None

def _quotation_dict(row):
    return {
        "id": row.id, "reference": row.reference, "project_name": row.project_name,
        "project_description": row.project_description, "client_name": row.client_name,
        "client_email": row.client_email, "client_phone": row.client_phone,
        "preferred_call_time": row.preferred_call_time, "status": row.status,
        "call_status": row.call_status, "call_notes": row.call_notes,
        "next_call_at": row.next_call_at.isoformat() if row.next_call_at else None,
        "last_called_at": row.last_called_at.isoformat() if row.last_called_at else None,
        "created_at": row.created_at.isoformat(),
    }

def _normalize_public_quotation_contact(email_value: str, phone_value: str) -> tuple[str, str]:
    """Normalize and validate public enquiry contact details."""
    import re

    email = email_value.strip().lower()
    phone = re.sub(r"[\s().-]", "", phone_value)
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(422, "Enter a valid email address")
    if not re.fullmatch(r"\+?[0-9]{7,15}", phone):
        raise HTTPException(422, "Enter a valid phone number with country code where possible")
    return email, phone


@router.post("/public/quotations", status_code=201)
def submit_public_quotation(payload: PublicQuotationIn, db: Session = Depends(get_db)):
    """Accept a project quotation enquiry without exposing corporate records."""
    import re
    from uuid import uuid4
    if payload.website.strip():
        # Silently accept honeypot submissions without persisting spam.
        return {"accepted": True, "message": "Your project request has been received."}
    email, phone = _normalize_public_quotation_contact(payload.client_email, payload.client_phone)
    reference = "OCQ-" + uuid4().hex[:10].upper()
    row = CorporateQuotation(
        reference=reference, project_name=payload.project_name.strip(),
        project_description=payload.project_description.strip(),
        client_name=payload.client_name.strip(), client_email=email,
        client_phone=phone, preferred_call_time=payload.preferred_call_time.strip(),
    )
    db.add(row)
    db.commit()
    return {"accepted": True, "reference": reference,
            "message": "Your request has been received. OneCore will contact you."}

def _require_ceo_or_superadmin(user):
    role = str(user.platform_role or "").strip().lower()
    if role not in {"ceo", "root_superadmin"}:
        raise HTTPException(403, "CEO or Root Superadmin access required")


def _require_corporate_document_read(user):
    role = str(user.platform_role or "").strip().lower()
    if role not in {"ceo", "root_superadmin", "platform_admin"}:
        raise HTTPException(403, "Corporate document access required")

@router.get("/ceo/quotations")
def list_ceo_quotations(user: User = Depends(current_user), db: Session = Depends(get_db)):
    _require_ceo_or_superadmin(user)
    rows = db.query(CorporateQuotation).order_by(CorporateQuotation.created_at.desc()).limit(500).all()
    return [_quotation_dict(row) for row in rows]

@router.patch("/ceo/quotations/{quotation_id}/call")
def update_quotation_call(quotation_id: int, payload: QuotationCallUpdate,
                           user: User = Depends(current_user), db: Session = Depends(get_db)):
    _require_ceo_or_superadmin(user)
    if payload.call_status not in {"called", "no_answer", "left_message", "follow_up"}:
        raise HTTPException(422, "Select a valid call outcome")
    row = db.query(CorporateQuotation).filter_by(id=quotation_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Quotation request not found")
    now = datetime.now(timezone.utc)
    row.call_status = payload.call_status
    row.call_notes = payload.call_notes.strip()
    row.next_call_at = payload.next_call_at
    row.last_called_at = now
    row.handled_by = user.id
    row.status = "contacted" if payload.call_status in {"called", "left_message"} else "contacting"
    db.add(AuditEvent(actor_user_id=user.id, organization_id=None,
        action="corporate.quotation.call_logged", resource_type="corporate_quotation",
        resource_id=str(row.id), detail=f"{payload.call_status}: {payload.call_notes.strip()[:700]}"))
    db.commit()
    db.refresh(row)
    return _quotation_dict(row)


class StaffProfileUpdate(BaseModel):
    full_name: str = Field(min_length=2, max_length=180)
    phone: str = Field(default="", max_length=32)

class StaffScheduleIn(BaseModel):
    title: str = Field(min_length=2, max_length=180)
    description: str = Field(default="", max_length=3000)
    schedule_type: str = Field(default="task", max_length=24)
    starts_at: datetime
    ends_at: datetime | None = None
    location: str = Field(default="", max_length=240)

class StaffScheduleUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=180)
    description: str | None = Field(default=None, max_length=3000)
    schedule_type: str | None = Field(default=None, max_length=24)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    location: str | None = Field(default=None, max_length=240)
    status: str | None = Field(default=None, max_length=20)


def _require_corporate_staff(db, user):
    role = str(user.platform_role or "").strip().lower()
    if role in {"ceo", "root_superadmin", "platform_admin"}:
        return
    if not db.query(CorporateStaff).filter_by(user_id=user.id, is_active=True).first():
        raise HTTPException(403, "Active OneCore staff profile required")

@router.get("/staffs/me/profile")
def get_staff_profile(user: User = Depends(current_user), db: Session = Depends(get_db)):
    _require_corporate_staff(db, user)
    staff = db.query(CorporateStaff).filter_by(user_id=user.id, is_active=True).first()
    return {"user_id": user.id, "full_name": user.full_name, "email": user.email,
            "phone": user.phone, "team": staff.team if staff else "executive",
            "job_title": staff.job_title if staff else str(user.platform_role or "")}

@router.patch("/staffs/me/profile")
def update_staff_profile(payload: StaffProfileUpdate, user: User = Depends(current_user),
                         db: Session = Depends(get_db)):
    _require_corporate_staff(db, user)
    user.full_name = payload.full_name.strip()
    user.phone = payload.phone.strip()
    db.add(AuditEvent(actor_user_id=user.id, organization_id=None,
        action="corporate.staff.profile_updated", resource_type="user",
        resource_id=str(user.id), detail="Staff self-service profile fields updated"))
    db.commit()
    return {"user_id": user.id, "full_name": user.full_name, "email": user.email, "phone": user.phone}

@router.patch("/staffs/me/calendar/{schedule_id}")
def update_staff_calendar_item(schedule_id: int, payload: StaffScheduleUpdate,
                               user: User = Depends(current_user),
                               db: Session = Depends(get_db)):
    """Update or complete/cancel only the signed-in staff member's own calendar item."""
    _require_corporate_staff(db, user)
    row = db.query(CorporateStaffSchedule).filter_by(
        id=schedule_id, assigned_to=user.id
    ).with_for_update().first()
    if not row:
        raise HTTPException(404, "Calendar item not found")
    changes = payload.model_dump(exclude_unset=True)
    if "schedule_type" in changes and changes["schedule_type"] not in {
        "task", "meeting", "milestone", "leave", "reminder"
    }:
        raise HTTPException(422, "Invalid calendar item type")
    if "status" in changes and changes["status"] not in {"scheduled", "completed", "cancelled"}:
        raise HTTPException(422, "Invalid calendar item status")
    starts_at = changes.get("starts_at", row.starts_at)
    ends_at = changes.get("ends_at", row.ends_at)
    if starts_at is None:
        raise HTTPException(422, "Start time is required")
    if ends_at is not None and ends_at <= starts_at:
        raise HTTPException(422, "End time must be later than start time")
    for field, value in changes.items():
        if field in {"title", "description", "location"} and isinstance(value, str):
            value = value.strip()
        setattr(row, field, value)
    db.add(AuditEvent(actor_user_id=user.id, organization_id=None,
        action="corporate.staff.calendar_updated", resource_type="corporate_staff_schedule",
        resource_id=str(row.id), detail=f"status={row.status}"))
    db.commit()
    db.refresh(row)
    return {"id": row.id, "title": row.title, "description": row.description,
        "schedule_type": row.schedule_type, "starts_at": row.starts_at.isoformat(),
        "ends_at": row.ends_at.isoformat() if row.ends_at else None,
        "location": row.location, "status": row.status}


@router.get("/staffs/me/calendar")
def get_staff_calendar(start: datetime | None = None, end: datetime | None = None,
                       user: User = Depends(current_user), db: Session = Depends(get_db)):
    _require_corporate_staff(db, user)
    query = db.query(CorporateStaffSchedule).filter_by(assigned_to=user.id)
    if start: query = query.filter(CorporateStaffSchedule.starts_at >= start)
    if end: query = query.filter(CorporateStaffSchedule.starts_at <= end)
    return [{"id": x.id, "title": x.title, "description": x.description,
        "schedule_type": x.schedule_type, "starts_at": x.starts_at.isoformat(),
        "ends_at": x.ends_at.isoformat() if x.ends_at else None, "location": x.location,
        "status": x.status} for x in query.order_by(CorporateStaffSchedule.starts_at.asc()).limit(500).all()]

@router.post("/staffs/me/calendar", status_code=201)
def create_staff_calendar_item(payload: StaffScheduleIn, user: User = Depends(current_user),
                               db: Session = Depends(get_db)):
    _require_corporate_staff(db, user)
    if payload.schedule_type not in {"task", "meeting", "milestone", "leave", "reminder"}:
        raise HTTPException(422, "Invalid calendar item type")
    if payload.ends_at and payload.ends_at <= payload.starts_at:
        raise HTTPException(422, "End time must be later than start time")
    row = CorporateStaffSchedule(assigned_to=user.id, title=payload.title.strip(),
        description=payload.description.strip(), schedule_type=payload.schedule_type,
        starts_at=payload.starts_at, ends_at=payload.ends_at, location=payload.location.strip(),
        created_by=user.id)
    db.add(row); db.flush()
    db.add(AuditEvent(actor_user_id=user.id, organization_id=None,
        action="corporate.staff.calendar_created", resource_type="corporate_staff_schedule",
        resource_id=str(row.id)))
    db.commit(); db.refresh(row)
    return {"id": row.id, "title": row.title, "schedule_type": row.schedule_type,
        "starts_at": row.starts_at.isoformat(), "ends_at": row.ends_at.isoformat() if row.ends_at else None,
        "location": row.location, "status": row.status}

@router.get("/ceo/reports/export")
def export_ceo_report(
    format: str = Query(default="csv", pattern="^(csv|pdf|xlsx)$"),
    months: int = Query(default=12, ge=1, le=36),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Export CEO KPIs and a complete monthly activity series as CSV, PDF or XLSX."""
    _require_ceo_or_superadmin(user)
    from datetime import datetime, timezone
    from io import BytesIO, StringIO
    from decimal import Decimal

    now = datetime.now(timezone.utc)
    current_month = datetime(now.year, now.month, 1, tzinfo=timezone.utc)
    first_index = current_month.year * 12 + current_month.month - 1 - (months - 1)
    first_month = datetime(first_index // 12, first_index % 12 + 1, 1, tzinfo=timezone.utc)
    month_keys = []
    for offset in range(months):
        index = first_index + offset
        month_keys.append(f"{index // 12:04d}-{index % 12 + 1:02d}")

    trends = {key: {
        "leads": 0, "lead_wins": 0, "lead_losses": 0,
        "customers": 0, "contracts": 0, "non_kes_contracts": 0, "contract_value_kes": Decimal("0"),
        "projects": 0, "non_kes_projects": 0, "project_budget_kes": Decimal("0"), "quotations": 0,
        "milestones_completed": 0, "client_updates_published": 0,
        "followups_completed": 0,
    } for key in month_keys}

    def key_for(value):
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.strftime("%Y-%m")

    def count_monthly(query, field, metric):
        for value, in query.filter(field >= first_month).all():
            key = key_for(value)
            if key in trends:
                trends[key][metric] += 1

    count_monthly(db.query(CorporateLead.created_at), CorporateLead.created_at, "leads")
    count_monthly(db.query(CorporateCustomer.created_at), CorporateCustomer.created_at, "customers")
    count_monthly(db.query(CorporateProject.created_at), CorporateProject.created_at, "projects")
    count_monthly(db.query(CorporateQuotation.created_at), CorporateQuotation.created_at, "quotations")
    count_monthly(db.query(CorporateProjectMilestone.completed_at).filter(
        CorporateProjectMilestone.status == "completed",
        CorporateProjectMilestone.completed_at.isnot(None)),
        CorporateProjectMilestone.completed_at, "milestones_completed")
    count_monthly(db.query(CorporateProjectProgressUpdate.published_at).filter(
        CorporateProjectProgressUpdate.visibility == "approved",
        CorporateProjectProgressUpdate.published_at.isnot(None)),
        CorporateProjectProgressUpdate.published_at, "client_updates_published")
    count_monthly(db.query(CorporateFollowUp.completed_at).filter(
        CorporateFollowUp.status == "completed", CorporateFollowUp.completed_at.isnot(None)),
        CorporateFollowUp.completed_at, "followups_completed")

    for created_at, amount, currency in db.query(
        CorporateContract.created_at, CorporateContract.value, CorporateContract.currency
    ).filter(CorporateContract.created_at >= first_month).all():
        key = key_for(created_at)
        if key in trends:
            trends[key]["contracts"] += 1
            if (currency or "KES").upper() == "KES":
                trends[key]["contract_value_kes"] += Decimal(str(amount or 0))
            else:
                trends[key]["non_kes_contracts"] += 1

    for created_at, amount, currency in db.query(
        CorporateProject.created_at, CorporateProject.budget, CorporateProject.currency
    ).filter(CorporateProject.created_at >= first_month).all():
        key = key_for(created_at)
        if key in trends:
            if (currency or "KES").upper() == "KES":
                trends[key]["project_budget_kes"] += Decimal(str(amount or 0))
            else:
                trends[key]["non_kes_projects"] += 1

    # Stage changes are event-dated. Older audit rows without from/to detail are
    # intentionally not guessed from today's lead stage.
    stage_events = db.query(AuditEvent.created_at, AuditEvent.detail).filter(
        AuditEvent.action == "corporate.lead.stage_changed",
        AuditEvent.resource_type == "corporate_lead",
        AuditEvent.created_at >= first_month,
    ).all()
    for changed_at, detail in stage_events:
        key = key_for(changed_at)
        if key not in trends or not detail:
            continue
        transition = dict(part.split("=", 1) for part in detail.split(";") if "=" in part)
        if transition.get("to") == "won":
            trends[key]["lead_wins"] += 1
        elif transition.get("to") == "lost":
            trends[key]["lead_losses"] += 1

    stage_counts = {
        stage: int(db.query(func.count(CorporateLead.id)).filter_by(stage=stage).scalar() or 0)
        for stage in sorted(STAGES)
    }
    open_pipeline = db.query(func.coalesce(func.sum(CorporateLead.estimated_value), 0)).filter(
        CorporateLead.stage.notin_(["won", "lost"]), func.upper(CorporateLead.currency) == "KES"
    ).scalar() or 0
    won_pipeline = db.query(func.coalesce(func.sum(CorporateLead.estimated_value), 0)).filter(
        CorporateLead.stage == "won", func.upper(CorporateLead.currency) == "KES"
    ).scalar() or 0
    summary = [
        ("Generated at (UTC)", now.isoformat()),
        ("Reporting window (months)", str(months)),
        ("Leads", str(db.query(func.count(CorporateLead.id)).scalar() or 0)),
        ("Customers", str(db.query(func.count(CorporateCustomer.id)).scalar() or 0)),
        ("Active contracts", str(db.query(func.count(CorporateContract.id)).filter_by(status="active").scalar() or 0)),
        ("Active contract value (KES)", str(db.query(func.coalesce(func.sum(CorporateContract.value), 0)).filter(CorporateContract.status == "active", func.upper(CorporateContract.currency) == "KES").scalar() or 0)),
        ("Active projects", str(db.query(func.count(CorporateProject.id)).filter_by(status="active").scalar() or 0)),
        ("Active staff", str(db.query(func.count(CorporateStaff.id)).filter_by(is_active=True).scalar() or 0)),
        ("Open support tickets", str(db.query(func.count(SupportTicket.id)).filter(SupportTicket.status.notin_(["resolved", "closed"])).scalar() or 0)),
        ("Open pipeline value (KES)", str(open_pipeline)),
        ("Won pipeline value (KES)", str(won_pipeline)),
    ]
    summary.extend((f"Leads — {stage}", str(count)) for stage, count in stage_counts.items())
    headers = ("Month", "New leads", "Lead wins", "Lead losses", "New customers",
               "Contracts created", "Contracts other FX", "Contract value (KES)",
               "Projects created", "Projects other FX", "Project budget (KES)",
               "Quotation requests", "Milestones completed", "Client updates published", "Follow-ups completed")
    monthly_rows = [headers] + [
        (key, item["leads"], item["lead_wins"], item["lead_losses"], item["customers"],
         item["contracts"], item["non_kes_contracts"], str(item["contract_value_kes"]),
         item["projects"], item["non_kes_projects"], str(item["project_budget_kes"]),
         item["quotations"], item["milestones_completed"],
         item["client_updates_published"], item["followups_completed"])
        for key, item in trends.items()
    ]

    # Keep currencies separate; never add USD/GBP/EUR figures into KES totals.
    currencies = set()
    contract_currency = {}
    for currency, amount, count in db.query(
        CorporateContract.currency, func.coalesce(func.sum(CorporateContract.value), 0),
        func.count(CorporateContract.id)
    ).filter_by(status="active").group_by(CorporateContract.currency).all():
        currency = (currency or "KES").upper()
        currencies.add(currency)
        contract_currency[currency] = (Decimal(str(amount or 0)), int(count or 0))
    project_currency = {}
    for currency, amount, count in db.query(
        CorporateProject.currency, func.coalesce(func.sum(CorporateProject.budget), 0),
        func.count(CorporateProject.id)
    ).group_by(CorporateProject.currency).all():
        currency = (currency or "KES").upper()
        currencies.add(currency)
        project_currency[currency] = (Decimal(str(amount or 0)), int(count or 0))
    lead_currency = {}
    for currency, amount, count in db.query(
        CorporateLead.currency, func.coalesce(func.sum(CorporateLead.estimated_value), 0),
        func.count(CorporateLead.id)
    ).filter(CorporateLead.stage.notin_(["won", "lost"])).group_by(CorporateLead.currency).all():
        currency = (currency or "KES").upper()
        currencies.add(currency)
        lead_currency[currency] = (Decimal(str(amount or 0)), int(count or 0))
    won_currency = {}
    for currency, amount in db.query(
        CorporateLead.currency, func.coalesce(func.sum(CorporateLead.estimated_value), 0)
    ).filter(CorporateLead.stage == "won").group_by(CorporateLead.currency).all():
        currency = (currency or "KES").upper()
        currencies.add(currency)
        won_currency[currency] = Decimal(str(amount or 0))
    currency_rows = [("Currency", "Active contract value", "Active contracts",
                      "Project budget", "Projects", "Open pipeline", "Won pipeline")]
    for currency in sorted(currencies):
        currency_rows.append((currency,
            str(contract_currency.get(currency, (Decimal("0"), 0))[0]),
            contract_currency.get(currency, (Decimal("0"), 0))[1],
            str(project_currency.get(currency, (Decimal("0"), 0))[0]),
            project_currency.get(currency, (Decimal("0"), 0))[1],
            str(lead_currency.get(currency, (Decimal("0"), 0))[0]),
            str(won_currency.get(currency, Decimal("0")))))

    _audit(db, user, "corporate.ceo.report_exported", "ceo_report", f"{format};months={months}")
    db.commit()

    if format == "csv":
        import csv
        output = StringIO()
        writer = csv.writer(output)
        writer.writerow(("OneCore Executive Report",))
        writer.writerow(("Executive summary",))
        writer.writerow(("Metric", "Value"))
        writer.writerows(summary)
        writer.writerow(())
        writer.writerow(("Monthly time series",))
        writer.writerows(monthly_rows)
        writer.writerow(())
        writer.writerow(("Currency breakdown (amounts are not converted)",))
        writer.writerows(currency_rows)
        return StreamingResponse(iter([output.getvalue()]), media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="onecore-executive-report-{months}m.csv"',
                     "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})

    if format == "xlsx":
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment
        output = BytesIO()
        workbook = Workbook()
        summary_sheet = workbook.active
        summary_sheet.title = "Executive Summary"
        summary_sheet.append(["OneCore Executive Report"])
        summary_sheet.append(["Metric", "Value"])
        for row in summary: summary_sheet.append(list(row))
        trend_sheet = workbook.create_sheet("Monthly Trends")
        for row in monthly_rows: trend_sheet.append(list(row))
        currency_sheet = workbook.create_sheet("Currency Breakdown")
        for row in currency_rows: currency_sheet.append(list(row))
        for sheet in (summary_sheet, trend_sheet, currency_sheet):
            sheet.freeze_panes = "A3"
            sheet.auto_filter.ref = sheet.dimensions
            for cell in sheet[1]:
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = PatternFill("solid", fgColor="14243A")
            for cell in sheet[2]:
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = PatternFill("solid", fgColor="0757D8")
            for column in sheet.columns:
                width = min(34, max(12, max(len(str(cell.value or "")) for cell in column) + 2))
                sheet.column_dimensions[column[0].column_letter].width = width
            for row in sheet.iter_rows():
                for cell in row:
                    cell.alignment = Alignment(vertical="top")
        workbook.save(output)
        output.seek(0)
        return StreamingResponse(output, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="onecore-executive-report-{months}m.xlsx"',
                     "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})

    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    output = BytesIO()
    doc = SimpleDocTemplate(output, pagesize=landscape(A4), rightMargin=12*mm, leftMargin=12*mm,
                            topMargin=14*mm, bottomMargin=14*mm)
    styles = getSampleStyleSheet()
    summary_table = [["Metric", "Value"]] + [list(row) for row in summary]
    report_header = ParagraphStyle("OneCoreReportHeader", parent=styles["Normal"],
        fontSize=5, leading=6, textColor=colors.white)
    report_cell = ParagraphStyle("OneCoreReportCell", parent=styles["Normal"],
        fontSize=5, leading=6, textColor=colors.HexColor("#243247"))
    trend_table = [
        [Paragraph(str(value), report_header if row_index == 0 else report_cell) for value in row]
        for row_index, row in enumerate(monthly_rows)
    ]
    currency_table = [
        [Paragraph(str(value), report_header if row_index == 0 else report_cell) for value in row]
        for row_index, row in enumerate(currency_rows)
    ]
    style = TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#14243A")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
        ("FONTSIZE", (0, 0), (-1, -1), 7), ("PADDING", (0, 0), (-1, -1), 5),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ])
    trend_style = TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0757D8")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
        ("FONTSIZE", (0, 0), (-1, -1), 5), ("PADDING", (0, 0), (-1, -1), 3),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ])
    story = [Paragraph("OneCore Executive Report", styles["Title"]),
             Paragraph(f"Generated {now.strftime('%d %b %Y %H:%M UTC')} · Monthly series: {months} months", styles["Normal"]),
             Spacer(1, 5*mm), Paragraph("Executive Summary", styles["Heading2"]),
             Table(summary_table, colWidths=[75*mm, 65*mm], style=style),
             Spacer(1, 7*mm), Paragraph("Monthly Activity and Value", styles["Heading2"]),
             Table(trend_table, colWidths=[18*mm] + [18*mm]*14, repeatRows=1, style=trend_style),
             PageBreak(), Paragraph("Currency Breakdown · No FX conversion applied", styles["Heading2"]),
             Table(currency_table, repeatRows=1, style=trend_style)]
    doc.build(story)
    output.seek(0)
    return StreamingResponse(output, media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="onecore-executive-report-{months}m.pdf"',
                 "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


# Client project access: representatives are scoped to one project, never to a tenant.
import hashlib as _hashlib
import secrets as _secrets
from datetime import timedelta as _timedelta
from app.core.corporate_management_models import (
    CorporateProjectClientContact, CorporateProjectMilestone, CorporateProjectProgressUpdate,
)

class ClientRepresentativeIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=180)
    email: str = Field(min_length=5, max_length=320)
    phone: str = Field(default="", max_length=40)

class ClientRepresentativePatch(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=180)
    phone: str | None = Field(default=None, max_length=40)
    status: str | None = None

class ClientInvitationAcceptIn(BaseModel):
    token: str = Field(min_length=32, max_length=128)

class ClientInvitationActivateIn(BaseModel):
    token: str = Field(min_length=32, max_length=128)
    password: str = Field(min_length=12, max_length=256)

class ProjectMilestoneIn(BaseModel):
    title: str = Field(min_length=2, max_length=180)
    description: str = Field(default="", max_length=4000)
    status: str = "planned"
    progress_percent: int = Field(default=0, ge=0, le=100)
    starts_at: datetime | None = None
    due_at: datetime | None = None
    sort_order: int = Field(default=100, ge=0, le=100000)

class ProjectMilestonePatch(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=180)
    description: str | None = Field(default=None, max_length=4000)
    status: str | None = None
    progress_percent: int | None = Field(default=None, ge=0, le=100)
    starts_at: datetime | None = None
    due_at: datetime | None = None
    sort_order: int | None = Field(default=None, ge=0, le=100000)

class ProjectProgressUpdateIn(BaseModel):
    title: str = Field(min_length=2, max_length=180)
    message: str = Field(min_length=2, max_length=8000)
    progress_percent: int = Field(ge=0, le=100)
    visibility: str = "internal"

def _require_project_admin(user):
    _require_ceo_or_superadmin(user)

def _require_project_delivery_editor(user, db, project_id):
    role = str(user.platform_role or '').strip().lower()
    if role in {'ceo', 'root_superadmin', 'client_delivery_manager'}:
        return
    if role == 'product_developer':
        assigned = db.query(CorporateProjectAssignment).filter_by(
            project_id=project_id, staff_user_id=user.id, status='active').first()
        if assigned:
            return
    raise HTTPException(403, 'You must be assigned to this project to manage delivery progress')

def _representative_dict(row, delivery=None):
    delivery_summary = None
    if delivery is not None:
        delivery_summary = {
            "status": delivery.status,
            "attempts": int(delivery.attempts or 0),
            "provider_status": delivery.provider_delivery_status,
            "last_error": delivery.last_error or "",
            "next_attempt_at": delivery.next_attempt_at.isoformat() if delivery.next_attempt_at else None,
            "delivered_at": delivery.delivered_at.isoformat() if delivery.delivered_at else None,
        }
    return {"id": row.id, "project_id": row.project_id, "full_name": row.full_name,
            "email": row.email, "phone": row.phone, "status": row.status,
            "user_id": row.user_id, "created_at": row.created_at.isoformat(),
            "invitation_expires_at": row.invitation_expires_at.isoformat() if row.invitation_expires_at else None,
            "email_delivery": delivery_summary}

@router.get("/projects/client-portal")
def list_client_portal_projects(user: User = Depends(current_user), db: Session = Depends(get_db)):
    _require_project_admin(user)
    projects = db.query(CorporateProject).order_by(CorporateProject.created_at.desc()).limit(500).all()
    result = []
    for project in projects:
        total = db.query(func.count(CorporateProjectClientContact.id)).filter_by(project_id=project.id).scalar() or 0
        accepted = db.query(func.count(CorporateProjectClientContact.id)).filter_by(
            project_id=project.id, status="active").scalar() or 0
        result.append({"id": project.id, "name": project.name, "status": project.status,
            "customer_id": project.customer_id,
            "start_date": project.start_date.isoformat() if project.start_date else None,
            "due_date": project.due_date.isoformat() if project.due_date else None,
            "representatives_total": total, "representatives_accepted": accepted})
    return result

@router.get("/projects/{project_id}/client-representatives")
def list_project_client_representatives(project_id: int, user: User = Depends(current_user),
                                        db: Session = Depends(get_db)):
    _require_project_admin(user)
    if not db.get(CorporateProject, project_id):
        raise HTTPException(404, "Project not found")
    rows = db.query(CorporateProjectClientContact).filter_by(project_id=project_id).order_by(
        CorporateProjectClientContact.created_at.asc()).all()
    delivery_ids = [row.invitation_email_delivery_id for row in rows if row.invitation_email_delivery_id]
    deliveries = db.query(IdentityEmailDelivery).filter(
        IdentityEmailDelivery.id.in_(delivery_ids)
    ).all() if delivery_ids else []
    delivery_by_id = {item.id: item for item in deliveries}
    return [_representative_dict(row, delivery_by_id.get(row.invitation_email_delivery_id)) for row in rows]

@router.post("/projects/{project_id}/client-representatives", status_code=201)
def invite_project_client_representative(project_id: int, payload: ClientRepresentativeIn,
        user: User = Depends(current_user), db: Session = Depends(get_db)):
    _require_project_admin(user)
    if not db.get(CorporateProject, project_id):
        raise HTTPException(404, "Project not found")
    email = payload.email.strip().lower()
    import re
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(422, "Enter a valid representative email address")
    if db.query(CorporateProjectClientContact).filter_by(project_id=project_id, email=email).first():
        raise HTTPException(409, "This email is already registered for the project")
    project = db.get(CorporateProject, project_id)
    account = db.query(User).filter(func.lower(User.email) == email).first()
    if account is not None and not account.is_active and account.platform_role != "client_pending":
        raise HTTPException(409, "This email belongs to an inactive OneCore account. Contact OneCore support before inviting it.")
    if account is None:
        from app.core.security import hash_password
        account = User(email=email, full_name=payload.full_name.strip(), phone=payload.phone.strip(),
            password_hash=hash_password(_secrets.token_urlsafe(48)), is_active=False,
            platform_role="client_pending")
        db.add(account)
        db.flush()
    token = _secrets.token_urlsafe(36)
    token_hash = _hashlib.sha256(token.encode()).hexdigest()
    expires_at = datetime.now(timezone.utc) + _timedelta(days=7)
    row = CorporateProjectClientContact(project_id=project_id, full_name=payload.full_name.strip(),
        email=email, phone=payload.phone.strip(), user_id=account.id, status="invited",
        invitation_token_hash=token_hash, invitation_expires_at=expires_at, invited_by=user.id)
    db.add(row); db.flush()
    from app.services.identity_email import queue_project_client_invitation_email
    try:
        delivery = queue_project_client_invitation_email(db, user_id=account.id, email=email,
            full_name=payload.full_name.strip(), project_name=project.name,
            token=token, token_hash=token_hash, expires_at=expires_at)
        db.flush()
        row.invitation_email_delivery_id = delivery.id
    except Exception as exc:
        db.rollback()
        raise HTTPException(503, "Invitation email could not be queued. Check transactional email configuration and retry.") from exc
    _audit(db, user, "corporate.project.client_contact_invited", "corporate_project_client_contact", row.id)
    db.commit(); db.refresh(row)
    return {**_representative_dict(row, delivery), "expires_at": expires_at.isoformat(),
            "delivery_status": "queued"}

@router.post("/projects/{project_id}/client-representatives/{contact_id}/resend")
def resend_project_client_representative_invitation(project_id: int, contact_id: int,
        user: User = Depends(current_user), db: Session = Depends(get_db)):
    _require_project_admin(user)
    project = db.get(CorporateProject, project_id)
    if not project:
        raise HTTPException(404, "Project not found")
    row = db.query(CorporateProjectClientContact).filter_by(
        id=contact_id, project_id=project_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Project representative not found")
    if row.status != "invited":
        raise HTTPException(409, "Only a pending project invitation can be resent")
    account = db.get(User, row.user_id) if row.user_id else None
    if not account or (account.email or "").strip().lower() != row.email:
        raise HTTPException(409, "The invited account is no longer available")

    previous = db.get(IdentityEmailDelivery, row.invitation_email_delivery_id) if row.invitation_email_delivery_id else None
    if previous and previous.status in {"pending", "sending"}:
        previous.status = "cancelled"
        previous.last_error = "superseded_by_resend"
        previous.updated_at = datetime.now(timezone.utc)

    token = _secrets.token_urlsafe(36)
    token_hash = _hashlib.sha256(token.encode()).hexdigest()
    expires_at = datetime.now(timezone.utc) + _timedelta(days=7)
    from app.services.identity_email import queue_project_client_invitation_email
    try:
        delivery = queue_project_client_invitation_email(db, user_id=account.id, email=row.email,
            full_name=row.full_name, project_name=project.name,
            token=token, token_hash=token_hash, expires_at=expires_at)
        db.flush()
    except Exception as exc:
        db.rollback()
        raise HTTPException(503, "Invitation email could not be queued. Check transactional email configuration and retry.") from exc

    row.invitation_token_hash = token_hash
    row.invitation_expires_at = expires_at
    row.invitation_email_delivery_id = delivery.id
    _audit(db, user, "corporate.project.client_invitation_resent", "corporate_project_client_contact", row.id)
    db.commit(); db.refresh(row)
    return {**_representative_dict(row, delivery), "delivery_status": "queued"}

@router.patch("/projects/{project_id}/client-representatives/{contact_id}")
def update_project_client_representative(project_id: int, contact_id: int,
        payload: ClientRepresentativePatch, user: User = Depends(current_user),
        db: Session = Depends(get_db)):
    _require_project_admin(user)
    row = db.query(CorporateProjectClientContact).filter_by(id=contact_id, project_id=project_id).first()
    if not row:
        raise HTTPException(404, "Project representative not found")
    if payload.full_name is not None: row.full_name = payload.full_name.strip()
    if payload.phone is not None: row.phone = payload.phone.strip()
    if payload.status is not None:
        if payload.status not in {"suspended", "revoked"}:
            raise HTTPException(422, "Status can only be changed to suspended or revoked; invitation acceptance is required for activation")
        row.status = payload.status
        if payload.status != "active":
            row.invitation_token_hash = None
            row.invitation_expires_at = None
    _audit(db, user, "corporate.project.client_contact_updated", "corporate_project_client_contact", row.id)
    db.commit(); db.refresh(row)
    return _representative_dict(row)

@router.post("/client/invitations/activate")
def activate_project_client_invitation(payload: ClientInvitationActivateIn,
        db: Session = Depends(get_db)):
    import re
    if len(payload.password) < 12 or not re.search(r"[A-Za-z]", payload.password) or not re.search(r"\d", payload.password):
        raise HTTPException(422, "Password must contain at least 12 characters, including a letter and a number")
    digest = _hashlib.sha256(payload.token.encode()).hexdigest()
    row = db.query(CorporateProjectClientContact).filter_by(
        invitation_token_hash=digest, status="invited").with_for_update().first()
    now = datetime.now(timezone.utc)
    if not row or not row.invitation_expires_at or row.invitation_expires_at <= now:
        raise HTTPException(410, "Invitation is invalid, expired or already used")
    account = db.query(User).filter(func.lower(User.email) == row.email).with_for_update().first()
    if not account or account.platform_role != "client_pending" or account.is_active:
        raise HTTPException(409, "This invitation belongs to an existing account. Sign in with the invited email and accept the invitation.")
    from app.core.security import hash_password
    account.password_hash = hash_password(payload.password)
    account.is_active = True
    account.platform_role = "customer"
    account.auth_version = int(account.auth_version or 0) + 1
    row.user_id = account.id
    row.status = "active"
    row.invitation_token_hash = None
    row.invitation_expires_at = None
    _audit(db, account, "corporate.project.client_contact_activated", "corporate_project_client_contact", row.id)
    db.commit()
    return {"activated": True, "email": row.email, "project_id": row.project_id,
            "message": "Account activated. Sign in to view the project when two representatives have accepted."}

@router.post("/client/invitations/accept")
def accept_project_client_invitation(payload: ClientInvitationAcceptIn,
        user: User = Depends(current_user), db: Session = Depends(get_db)):
    digest = _hashlib.sha256(payload.token.encode()).hexdigest()
    row = db.query(CorporateProjectClientContact).filter_by(
        invitation_token_hash=digest, status="invited").with_for_update().first()
    if not row or not row.invitation_expires_at or row.invitation_expires_at <= datetime.now(timezone.utc):
        raise HTTPException(410, "Invitation is invalid, expired or already used")
    if (user.email or "").strip().lower() != row.email:
        raise HTTPException(403, "Sign in with the exact email address this invitation was sent to")
    if not user.is_active:
        raise HTTPException(403, "This account is not active")
    row.user_id = user.id
    row.status = "active"
    row.invitation_token_hash = None
    row.invitation_expires_at = None
    _audit(db, user, "corporate.project.client_contact_accepted", "corporate_project_client_contact", row.id)
    db.commit()
    return {"accepted": True, "project_id": row.project_id,
            "message": "Project access activated. You can now view approved project progress."}

def _active_client_representative_count(db, project_id: int) -> int:
    # Count distinct authenticated identities, not contact rows. A single
    # account must never satisfy the two-representative publication threshold.
    return db.query(func.count(func.distinct(CorporateProjectClientContact.user_id))).filter_by(
        project_id=project_id, status="active").scalar() or 0


def _client_project_access(db, user, project_id):
    if _active_client_representative_count(db, project_id) < 2:
        return None
    return db.query(CorporateProjectClientContact).filter_by(
        project_id=project_id, user_id=user.id, status="active").first()

@router.get("/client/projects")
def list_client_projects(user: User = Depends(current_user), db: Session = Depends(get_db)):
    contacts = db.query(CorporateProjectClientContact).filter_by(user_id=user.id, status="active").all()
    result = []
    seen_project_ids = set()
    for contact in contacts:
        # Visibility requires two distinct active user accounts for this project.
        if contact.project_id in seen_project_ids:
            continue
        if _active_client_representative_count(db, contact.project_id) < 2:
            continue
        project = db.get(CorporateProject, contact.project_id)
        if project:
            seen_project_ids.add(project.id)
            result.append({"id": project.id, "name": project.name, "status": project.status,
                "start_date": project.start_date.isoformat() if project.start_date else None,
                "due_date": project.due_date.isoformat() if project.due_date else None,
                "client_contact_name": contact.full_name})
    return result

@router.get("/client/projects/{project_id}/progress")
def get_client_project_progress(project_id: int, user: User = Depends(current_user),
                                db: Session = Depends(get_db)):
    if not _client_project_access(db, user, project_id):
        raise HTTPException(404, "Project not found")
    project = db.get(CorporateProject, project_id)
    milestones = db.query(CorporateProjectMilestone).filter_by(project_id=project_id).order_by(
        CorporateProjectMilestone.sort_order, CorporateProjectMilestone.id).all()
    updates = db.query(CorporateProjectProgressUpdate).filter_by(
        project_id=project_id, visibility="approved").order_by(
        CorporateProjectProgressUpdate.published_at.desc()).limit(100).all()
    progress = round(sum(item.progress_percent for item in milestones) / len(milestones)) if milestones else 0
    return {"project": {"id": project.id, "name": project.name, "status": project.status,
                "start_date": project.start_date.isoformat() if project.start_date else None,
                "due_date": project.due_date.isoformat() if project.due_date else None,
                "progress_percent": progress},
        "milestones": [{"id": x.id, "title": x.title, "description": x.description,
                "status": x.status, "progress_percent": x.progress_percent,
                "starts_at": x.starts_at.isoformat() if x.starts_at else None,
                "due_at": x.due_at.isoformat() if x.due_at else None,
                "completed_at": x.completed_at.isoformat() if x.completed_at else None} for x in milestones],
        "updates": [{"id": x.id, "title": x.title, "message": x.message,
                "progress_percent": x.progress_percent,
                "published_at": x.published_at.isoformat() if x.published_at else None} for x in updates]}

@router.get("/staff/project-delivery/projects")
def list_staff_delivery_projects(user: User = Depends(current_user), db: Session = Depends(get_db)):
    role = str(user.platform_role or '').strip().lower()
    if role not in {'ceo', 'root_superadmin', 'client_delivery_manager', 'product_developer'}:
        raise HTTPException(403, 'Project delivery workspace access required')
    query = db.query(CorporateProject)
    if role == 'product_developer':
        assigned_ids = db.query(CorporateProjectAssignment.project_id).filter_by(
            staff_user_id=user.id, status='active').subquery()
        query = query.filter(CorporateProject.id.in_(assigned_ids))
    rows = query.order_by(CorporateProject.created_at.desc()).limit(500).all()
    return [{'id': x.id, 'name': x.name, 'status': x.status,
        'start_date': x.start_date.isoformat() if x.start_date else None,
        'due_date': x.due_date.isoformat() if x.due_date else None} for x in rows]

@router.get("/projects/{project_id}/milestones")
def list_project_milestones(project_id: int, user: User = Depends(current_user),
                            db: Session = Depends(get_db)):
    if not db.get(CorporateProject, project_id):
        raise HTTPException(404, "Project not found")
    _require_project_delivery_editor(user, db, project_id)
    rows = db.query(CorporateProjectMilestone).filter_by(project_id=project_id).order_by(
        CorporateProjectMilestone.sort_order, CorporateProjectMilestone.id).all()
    return [{"id": x.id, "title": x.title, "description": x.description, "status": x.status,
             "progress_percent": x.progress_percent,
             "starts_at": x.starts_at.isoformat() if x.starts_at else None,
             "due_at": x.due_at.isoformat() if x.due_at else None,
             "completed_at": x.completed_at.isoformat() if x.completed_at else None} for x in rows]

@router.get("/projects/{project_id}/progress-updates")
def list_project_progress_updates(project_id: int, user: User = Depends(current_user),
                                  db: Session = Depends(get_db)):
    if not db.get(CorporateProject, project_id):
        raise HTTPException(404, "Project not found")
    _require_project_delivery_editor(user, db, project_id)
    rows = db.query(CorporateProjectProgressUpdate).filter_by(project_id=project_id).order_by(
        CorporateProjectProgressUpdate.created_at.desc()).limit(200).all()
    return [{"id": x.id, "title": x.title, "message": x.message,
             "progress_percent": x.progress_percent, "visibility": x.visibility,
             "created_at": x.created_at.isoformat(),
             "published_at": x.published_at.isoformat() if x.published_at else None} for x in rows]

@router.post("/projects/{project_id}/milestones", status_code=201)
def create_project_milestone(project_id: int, payload: ProjectMilestoneIn,
        user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not db.get(CorporateProject, project_id): raise HTTPException(404, "Project not found")
    _require_project_delivery_editor(user, db, project_id)
    if payload.status not in {"planned", "in_progress", "blocked", "completed"}:
        raise HTTPException(422, "Invalid milestone status")
    if payload.due_at and payload.starts_at and payload.due_at < payload.starts_at:
        raise HTTPException(422, "Milestone due date must follow its start date")
    row = CorporateProjectMilestone(project_id=project_id, **payload.model_dump(), created_by=user.id,
        completed_at=datetime.now(timezone.utc) if payload.status == "completed" else None)
    db.add(row); db.flush()
    _audit(db, user, "corporate.project.milestone_created", "corporate_project_milestone", row.id)
    db.commit(); db.refresh(row)
    return {"id": row.id, "title": row.title, "status": row.status, "progress_percent": row.progress_percent}

@router.patch("/projects/{project_id}/milestones/{milestone_id}")
def update_project_milestone(project_id: int, milestone_id: int, payload: ProjectMilestonePatch,
        user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not db.get(CorporateProject, project_id):
        raise HTTPException(404, "Project not found")
    _require_project_delivery_editor(user, db, project_id)
    row = db.query(CorporateProjectMilestone).filter_by(
        id=milestone_id, project_id=project_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Milestone not found")
    changes = payload.model_dump(exclude_unset=True)
    if "status" in changes and changes["status"] not in {"planned", "in_progress", "blocked", "completed"}:
        raise HTTPException(422, "Invalid milestone status")
    next_start = changes.get("starts_at", row.starts_at)
    next_due = changes.get("due_at", row.due_at)
    if next_start and next_due and next_due < next_start:
        raise HTTPException(422, "Milestone due date must follow its start date")
    for key, value in changes.items():
        setattr(row, key, value)
    if row.status == "completed" and row.completed_at is None:
        row.completed_at = datetime.now(timezone.utc)
    elif row.status != "completed":
        row.completed_at = None
    _audit(db, user, "corporate.project.milestone_updated", "corporate_project_milestone", row.id)
    db.commit(); db.refresh(row)
    return {"id": row.id, "title": row.title, "status": row.status,
            "progress_percent": row.progress_percent,
            "completed_at": row.completed_at.isoformat() if row.completed_at else None}

@router.post("/projects/{project_id}/progress-updates", status_code=201)
def create_project_progress_update(project_id: int, payload: ProjectProgressUpdateIn,
        user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not db.get(CorporateProject, project_id): raise HTTPException(404, "Project not found")
    _require_project_delivery_editor(user, db, project_id)
    role = str(user.platform_role or "").strip().lower()
    if role not in {"ceo", "root_superadmin"} and payload.visibility == "approved":
        raise HTTPException(403, "Only the CEO or Root Superadmin can publish a client-visible progress update")
    if payload.visibility not in {"internal", "approved"}:
        raise HTTPException(422, "Visibility must be internal or approved")
    now = datetime.now(timezone.utc)
    row = CorporateProjectProgressUpdate(project_id=project_id, **payload.model_dump(),
        created_by=user.id, published_by=user.id if payload.visibility == "approved" else None,
        published_at=now if payload.visibility == "approved" else None)
    db.add(row); db.flush()
    _audit(db, user, "corporate.project.progress_update_created", "corporate_project_progress_update", row.id)
    db.commit(); db.refresh(row)
    return {"id": row.id, "title": row.title, "visibility": row.visibility,
            "progress_percent": row.progress_percent, "published_at": row.published_at.isoformat() if row.published_at else None}
