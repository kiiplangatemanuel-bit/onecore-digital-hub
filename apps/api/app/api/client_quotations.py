"""Public client quotation intake and CEO / Root Superadmin call-response workflow."""
import secrets
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, EmailStr
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.models import User, AuditEvent
from app.core.security import current_user
from app.core.corporate_management_models import CorporateQuotationRequest, CorporateQuotationActivity

router = APIRouter(prefix="/api/v1/quotations", tags=["Client project quotations"])
EXECUTIVE_ROLES = {"ceo", "root_superadmin"}

def _executive(user: User):
    if str(user.platform_role or "").lower() not in EXECUTIVE_ROLES:
        raise HTTPException(403, "CEO or Root Superadmin access required")

def _view(row):
    return {"id": row.id, "reference": row.reference, "client_name": row.client_name,
        "company_name": row.company_name, "email": row.email, "phone": row.phone,
        "project_title": row.project_title, "project_description": row.project_description,
        "budget_range": row.budget_range, "preferred_call_time": row.preferred_call_time,
        "status": row.status, "created_at": row.created_at.isoformat(),
        "updated_at": row.updated_at.isoformat()}

class QuotationSubmit(BaseModel):
    client_name: str = Field(min_length=2, max_length=180)
    company_name: str = Field(default="", max_length=200)
    email: EmailStr
    phone: str = Field(min_length=7, max_length=40)
    project_title: str = Field(min_length=3, max_length=180)
    project_description: str = Field(min_length=20, max_length=10000)
    budget_range: str = Field(default="", max_length=100)
    preferred_call_time: str = Field(default="", max_length=120)

class CallRequest(BaseModel):
    note: str = Field(default="", max_length=2000)

class LegacyCallLog(BaseModel):\n    call_status: str = Field(min_length=2, max_length=32)\n    call_notes: str = Field(default="", max_length=2000)\n    next_call_at: datetime | None = None\n\nclass CallLog(BaseModel):
    outcome: str = Field(min_length=3, max_length=2000)
    next_action: str = Field(default="", max_length=1000)

@router.post("/public", status_code=201)
def submit_quotation(payload: QuotationSubmit, db: Session = Depends(get_db)):
    """Unauthenticated client intake; no internal records or user data are exposed."""
    row = CorporateQuotationRequest(reference="OCQ-" + secrets.token_hex(5).upper(),
        client_name=payload.client_name.strip(), company_name=payload.company_name.strip(),
        email=str(payload.email).lower(), phone=payload.phone.strip(),
        project_title=payload.project_title.strip(), project_description=payload.project_description.strip(),
        budget_range=payload.budget_range.strip(), preferred_call_time=payload.preferred_call_time.strip())
    db.add(row)
    db.flush()
    db.add(CorporateQuotationActivity(quotation_id=row.id, action="submitted", notes="Client submitted a project quotation request."))
    db.add(AuditEvent(actor_user_id=None, organization_id=None, action="corporate.quotation.submitted",
        resource_type="corporate_quotation_request", resource_id=str(row.id), detail=row.reference))
    db.commit()
    return {"reference": row.reference, "status": row.status, "message": "Your project request has been received. OneCore will contact you."}

@router.get("/corporate/ceo/quotations")\n@router.get("/executive")
def executive_inbox(status: str | None = Query(default=None, max_length=32),
                    user: User = Depends(current_user), db: Session = Depends(get_db)):
    _executive(user)
    query = db.query(CorporateQuotationRequest)
    if status:
        query = query.filter(CorporateQuotationRequest.status == status)
    rows = query.order_by(CorporateQuotationRequest.created_at.desc()).limit(500).all()
    return [{**_view(row), "project_name": row.project_title, "project_description": row.project_description, "client_email": row.email, "client_phone": row.phone, "call_status": row.status, "call_notes": "", "next_call_at": None, "last_called_at": None} for row in rows]

@router.get("/{quotation_id}/activity")
def quotation_activity(quotation_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _executive(user)
    if not db.get(CorporateQuotationRequest, quotation_id):
        raise HTTPException(404, "Quotation request not found")
    rows = db.query(CorporateQuotationActivity).filter_by(quotation_id=quotation_id).order_by(CorporateQuotationActivity.created_at.asc()).all()
    return [{"action": x.action, "notes": x.notes, "actor_user_id": x.actor_user_id,
        "created_at": x.created_at.isoformat()} for x in rows]

@router.post("/{quotation_id}/request-call")
def request_client_call(quotation_id: int, payload: CallRequest,
                        user: User = Depends(current_user), db: Session = Depends(get_db)):
    _executive(user)
    row = db.query(CorporateQuotationRequest).filter_by(id=quotation_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Quotation request not found")
    if row.status in {"closed", "declined"}:
        raise HTTPException(409, "Closed quotation requests cannot be called")
    row.status = "call_requested"
    row.assigned_ceo_id = user.id
    row.updated_at = datetime.now(timezone.utc)
    db.add(CorporateQuotationActivity(quotation_id=row.id, actor_user_id=user.id,
        action="call_requested", notes=payload.note.strip() or "Executive requested a direct phone call with the client."))
    db.add(AuditEvent(actor_user_id=user.id, organization_id=None, action="corporate.quotation.call_requested",
        resource_type="corporate_quotation_request", resource_id=str(row.id), detail=row.reference))
    db.commit()
    return {"reference": row.reference, "status": row.status, "client_phone": row.phone,
        "message": "Call request recorded. Use the client's contact number to place the call."}

@router.post("/{quotation_id}/log-call")
def log_client_call(quotation_id: int, payload: CallLog,
                    user: User = Depends(current_user), db: Session = Depends(get_db)):
    _executive(user)
    row = db.query(CorporateQuotationRequest).filter_by(id=quotation_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Quotation request not found")
    if row.status in {"closed", "declined"}:
        raise HTTPException(409, "Closed quotation requests cannot be updated")
    row.status = "contacted"
    row.assigned_ceo_id = user.id
    row.updated_at = datetime.now(timezone.utc)
    notes = "Call outcome: " + payload.outcome.strip()
    if payload.next_action.strip():
        notes += "\\nNext action: " + payload.next_action.strip()
    db.add(CorporateQuotationActivity(quotation_id=row.id, actor_user_id=user.id, action="call_completed", notes=notes))
    db.add(AuditEvent(actor_user_id=user.id, organization_id=None, action="corporate.quotation.call_logged",
        resource_type="corporate_quotation_request", resource_id=str(row.id), detail=row.reference))
    db.commit()
    return {"reference": row.reference, "status": row.status}


@router.patch("/corporate/ceo/quotations/{quotation_id}/call")
def legacy_call_log(quotation_id: int, payload: LegacyCallLog,
                    user: User = Depends(current_user), db: Session = Depends(get_db)):
    _executive(user)
    row = db.query(CorporateQuotationRequest).filter_by(id=quotation_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Quotation request not found")
    if payload.call_status not in {"called", "no_answer", "left_message", "follow_up"}:
        raise HTTPException(422, "Unsupported call outcome")
    row.status = "contacted" if payload.call_status == "called" else "call_requested"
    row.assigned_ceo_id = user.id
    row.updated_at = datetime.now(timezone.utc)
    db.add(CorporateQuotationActivity(quotation_id=row.id, actor_user_id=user.id,
        action="call_" + payload.call_status, notes=payload.call_notes.strip()))
    db.add(AuditEvent(actor_user_id=user.id, organization_id=None, action="corporate.quotation.call_logged",
        resource_type="corporate_quotation_request", resource_id=str(row.id), detail=row.reference))
    db.commit()
    result = _view(row)
    result.update({"project_name": row.project_title, "project_description": row.project_description,
        "client_email": row.email, "client_phone": row.phone, "call_status": payload.call_status,
        "call_notes": payload.call_notes, "next_call_at": payload.next_call_at.isoformat() if payload.next_call_at else None,
        "last_called_at": row.updated_at.isoformat()})
    return result
