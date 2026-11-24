"""Tenant- and branch-scoped SACCO loan origination, credit checks and approvals."""
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from app.core.authorization import branch_scope_ids, can_access_branch
from app.core.database import get_db
from app.core.models import AccountingAccount, AccountingFiscalPeriod, AccountingJournal, AccountingJournalLine, AuditEvent, Branch, Membership, Organization, User
from app.core.sacco_models import SaccoLedgerEntry, SaccoMember
from app.core.sacco_loan_models import (
    SaccoLoanApplication, SaccoLoanCollateral, SaccoLoanDisbursement,
    SaccoLoanGuarantor, SaccoLoanInstallment, SaccoLoanProduct,
    SaccoLoanRepayment, SaccoLoanRepaymentAllocation, SaccoLoanRepaymentJournalLine, SaccoLoanAccountingMapping,
)
from app.core.sacco_loan_schemas import (
    SaccoLoanApplicationCreateIn, SaccoLoanAssessmentIn, SaccoLoanCollateralCreateIn,
    SaccoLoanCollateralVerificationIn, SaccoLoanDecisionIn, SaccoLoanDisbursementCreateIn,
    SaccoLoanDisbursementVerificationIn, SaccoLoanGuarantorConsentIn,
    SaccoLoanGuarantorCreateIn, SaccoLoanProductCreateIn,
    SaccoLoanRepaymentCreateIn, SaccoLoanRepaymentVerificationIn, SaccoLoanAccountingMappingIn,
)
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.services.sacco_loans import allocate_due_repayment, monthly_installment, projected_schedule
from app.services.sacco_membership import transaction_fingerprint

router = APIRouter(prefix="/api/v1/sacco", tags=["sacco-loans"])

LOAN_PERMISSIONS = {
    "org_admin": {"read", "manage_products", "create_application", "add_guarantor", "record_consent", "add_collateral", "verify_collateral", "assess", "decide", "request_disbursement", "verify_disbursement", "request_repayment", "verify_repayment"},
    "sacco_manager": {"read", "manage_products", "create_application", "add_guarantor", "record_consent", "add_collateral", "verify_collateral", "assess", "decide", "request_disbursement", "request_repayment"},
    "sacco_officer": {"read", "create_application", "add_guarantor", "add_collateral", "request_repayment"},
    "sacco_treasurer": {"read", "verify_disbursement", "verify_repayment"},
    "sacco_credit_officer": {"read", "create_application", "add_guarantor", "add_collateral", "assess"},
    "sacco_credit_approver": {"read", "decide"},
    "sacco_guarantor_verifier": {"read", "record_consent", "verify_collateral"},
    "sacco_auditor": {"read"},
}


def _require_permission(membership: Membership, action: str) -> None:
    role = (membership.role or "").strip().lower()
    if action not in LOAN_PERMISSIONS.get(role, set()):
        raise HTTPException(403, "Insufficient SACCO loan permissions")


def _validate_branch(db: Session, membership: Membership, branch_id: str | None) -> None:
    allowed = branch_scope_ids(membership)
    if branch_id is None:
        if allowed is not None:
            raise HTTPException(403, "Select an authorized branch for this membership")
        return
    branch = db.query(Branch).filter_by(
        id=branch_id, organization_id=membership.organization_id, is_active=True
    ).first()
    if not branch or not can_access_branch(membership, branch_id):
        raise HTTPException(404, "Branch not found")


def _product_query(db: Session, membership: Membership):
    query = db.query(SaccoLoanProduct).filter(
        SaccoLoanProduct.organization_id == membership.organization_id
    )
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        query = query.filter(or_(
            SaccoLoanProduct.branch_id.is_(None),
            SaccoLoanProduct.branch_id.in_(allowed) if allowed else SaccoLoanProduct.branch_id.is_(None),
        ))
    return query


def _application_query(db: Session, membership: Membership):
    query = db.query(SaccoLoanApplication).filter(
        SaccoLoanApplication.organization_id == membership.organization_id
    )
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        if not allowed:
            query = query.filter(SaccoLoanApplication.id == -1)
        else:
            query = query.filter(SaccoLoanApplication.branch_id.in_(allowed))
    return query


def _member_for_membership(db: Session, membership: Membership, member_id: int, *, for_update: bool = False) -> SaccoMember:
    query = db.query(SaccoMember).filter_by(
        organization_id=membership.organization_id, id=member_id
    )
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        if not allowed:
            query = query.filter(SaccoMember.id == -1)
        else:
            query = query.filter(SaccoMember.branch_id.in_(allowed))
    if for_update:
        query = query.with_for_update()
    member = query.first()
    if not member:
        raise HTTPException(404, "SACCO member not found")
    return member


def _guarantor_query(db: Session, membership: Membership, application_id: int):
    query = db.query(SaccoLoanGuarantor).join(
        SaccoMember,
        (SaccoMember.id == SaccoLoanGuarantor.member_id)
        & (SaccoMember.organization_id == SaccoLoanGuarantor.organization_id),
    ).filter(
        SaccoLoanGuarantor.organization_id == membership.organization_id,
        SaccoLoanGuarantor.application_id == application_id,
    )
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        if not allowed:
            query = query.filter(SaccoMember.id == -1)
        else:
            query = query.filter(SaccoMember.branch_id.in_(allowed))
    return query


def _application_for_membership(
    db: Session, membership: Membership, application_id: int, *, for_update: bool = False
) -> SaccoLoanApplication:
    query = _application_query(db, membership).filter(SaccoLoanApplication.id == application_id)
    if for_update:
        query = query.with_for_update()
    application = query.first()
    if not application:
        raise HTTPException(404, "SACCO loan application not found")
    return application


def _product_for_application(
    db: Session, membership: Membership, application: SaccoLoanApplication
) -> SaccoLoanProduct:
    product = _product_query(db, membership).filter(
        SaccoLoanProduct.id == application.product_id
    ).first()
    if not product:
        raise HTTPException(404, "SACCO loan product not found")
    return product


def _audit(
    db: Session, user: User, membership: Membership, action: str,
    resource_type: str, resource_id: int, detail: str = "",
) -> None:
    db.add(AuditEvent(
        organization_id=membership.organization_id, actor_user_id=user.id,
        action=action, resource_type=resource_type, resource_id=str(resource_id),
        detail=detail[:500],
    ))


def _product_out(row: SaccoLoanProduct) -> dict:
    return {
        "id": row.id, "organization_id": row.organization_id, "branch_id": row.branch_id,
        "code": row.code, "name": row.name, "currency": row.currency,
        "minimum_principal": format(row.minimum_principal, ".2f"),
        "maximum_principal": format(row.maximum_principal, ".2f"),
        "annual_interest_rate_bps": row.annual_interest_rate_bps,
        "minimum_term_months": row.minimum_term_months,
        "maximum_term_months": row.maximum_term_months,
        "minimum_guarantors": row.minimum_guarantors,
        "maximum_debt_service_ratio_bps": row.maximum_debt_service_ratio_bps,
        "requires_collateral": row.requires_collateral, "is_active": row.is_active,
        "created_at": row.created_at,
    }


def _application_out(row: SaccoLoanApplication) -> dict:
    return {
        "id": row.id, "organization_id": row.organization_id, "product_id": row.product_id,
        "member_id": row.member_id, "branch_id": row.branch_id,
        "principal": format(row.principal, ".2f"), "term_months": row.term_months,
        "purpose": row.purpose, "monthly_net_income": format(row.monthly_net_income, ".2f"),
        "monthly_existing_debt": format(row.monthly_existing_debt, ".2f"),
        "first_repayment_date": row.first_repayment_date.isoformat(),
        "assessment_status": row.assessment_status,
        "debt_service_ratio_bps": row.debt_service_ratio_bps,
        "estimated_monthly_installment": (
            format(row.estimated_monthly_installment, ".2f")
            if row.estimated_monthly_installment is not None else None
        ),
        "assessment_note": row.assessment_note, "assessed_by": row.assessed_by,
        "assessed_at": row.assessed_at, "status": row.status,
        "decided_by": row.decided_by, "decided_at": row.decided_at,
        "decision_note": row.decision_note, "created_by": row.created_by,
        "created_at": row.created_at,
    }


def _guarantor_out(row: SaccoLoanGuarantor) -> dict:
    return {
        "id": row.id, "application_id": row.application_id, "member_id": row.member_id,
        "guaranteed_amount": format(row.guaranteed_amount, ".2f"),
        "consent_status": row.consent_status, "consent_method": row.consent_method,
        "consent_reference": row.consent_reference, "consent_note": row.consent_note,
        "consent_recorded_by": row.consent_recorded_by, "consent_at": row.consent_at,
        "created_by": row.created_by, "created_at": row.created_at,
    }


def _collateral_out(row: SaccoLoanCollateral) -> dict:
    return {
        "id": row.id, "application_id": row.application_id,
        "collateral_type": row.collateral_type, "description": row.description,
        "declared_value": format(row.declared_value, ".2f"),
        "document_reference": row.document_reference, "status": row.status,
        "verification_note": row.verification_note, "verified_by": row.verified_by,
        "verified_at": row.verified_at, "created_by": row.created_by,
    }


def _installment_out(row: SaccoLoanInstallment) -> dict:
    return {
        "id": row.id, "installment_number": row.installment_number,
        "due_date": row.due_date.isoformat(), "principal_due": format(row.principal_due, ".2f"),
        "interest_due": format(row.interest_due, ".2f"), "total_due": format(row.total_due, ".2f"),
        "currency": row.currency, "status": row.status,
        "principal_paid": format(row.principal_paid, ".2f"),
        "interest_paid": format(row.interest_paid, ".2f"),
        "principal_outstanding": format(row.principal_due - row.principal_paid, ".2f"),
        "interest_outstanding": format(row.interest_due - row.interest_paid, ".2f"),
        "total_outstanding": format(row.total_due - row.principal_paid - row.interest_paid, ".2f"),
    }


def _advance_application(db: Session, membership: Membership, application: SaccoLoanApplication, product: SaccoLoanProduct) -> None:
    guarantors = db.query(SaccoLoanGuarantor).filter_by(
        organization_id=membership.organization_id, application_id=application.id,
        consent_status="accepted",
    ).all()
    guarantor_total = sum((row.guaranteed_amount for row in guarantors), Decimal("0.00"))
    guarantors_ready = (
        len(guarantors) >= product.minimum_guarantors
        and (product.minimum_guarantors == 0 or guarantor_total >= application.principal)
    )
    collateral_ready = True
    if product.requires_collateral:
        collateral = db.query(SaccoLoanCollateral).filter_by(
            organization_id=membership.organization_id, application_id=application.id,
            status="verified",
        ).all()
        collateral_ready = sum((row.declared_value for row in collateral), Decimal("0.00")) >= application.principal
    if application.assessment_status != "eligible":
        application.status = "pending_assessment"
    elif not guarantors_ready or not collateral_ready:
        application.status = "pending_guarantors"
    else:
        application.status = "pending_approval"


@router.post("/loan-products", status_code=201)
def create_loan_product(
    payload: SaccoLoanProductCreateIn,
    user: User = Depends(current_user),
    membership: Membership = Depends(active_membership),
    db: Session = Depends(get_db),
):
    _require_permission(membership, "manage_products")
    _validate_branch(db, membership, payload.branch_id)
    organization = db.get(Organization, membership.organization_id)
    if not organization:
        raise HTTPException(404, "Organization not found")
    if payload.currency != (organization.currency or "").upper():
        raise HTTPException(409, "Loan product currency must match the organization's configured currency")
    duplicate = _product_query(db, membership).filter(SaccoLoanProduct.code == payload.code).first()
    if duplicate:
        raise HTTPException(409, "Loan product code already exists")
    row = SaccoLoanProduct(
        organization_id=membership.organization_id, branch_id=payload.branch_id,
        code=payload.code, name=payload.name, currency=payload.currency,
        minimum_principal=payload.minimum_principal, maximum_principal=payload.maximum_principal,
        annual_interest_rate_bps=payload.annual_interest_rate_bps,
        minimum_term_months=payload.minimum_term_months, maximum_term_months=payload.maximum_term_months,
        minimum_guarantors=payload.minimum_guarantors,
        maximum_debt_service_ratio_bps=payload.maximum_debt_service_ratio_bps,
        requires_collateral=payload.requires_collateral, is_active=True, created_by=user.id,
    )
    db.add(row)
    try:
        db.flush()
        _audit(db, user, membership, "sacco.loan_product.created", "sacco_loan_product", row.id,
               f"code={row.code};currency={row.currency};branch_id={row.branch_id or ''}")
        db.commit()
        db.refresh(row)
        return _product_out(row)
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Loan product code conflicts with an existing product")


@router.get("/loan-products")
def list_loan_products(
    active_only: bool = True,
    membership: Membership = Depends(active_membership),
    db: Session = Depends(get_db),
):
    _require_permission(membership, "read")
    query = _product_query(db, membership)
    if active_only:
        query = query.filter(SaccoLoanProduct.is_active.is_(True))
    rows = query.order_by(SaccoLoanProduct.code.asc(), SaccoLoanProduct.id.asc()).all()
    return {"items": [_product_out(row) for row in rows]}


@router.post("/loan-applications", status_code=201)
def create_loan_application(
    payload: SaccoLoanApplicationCreateIn,
    user: User = Depends(current_user),
    membership: Membership = Depends(active_membership),
    db: Session = Depends(get_db),
):
    _require_permission(membership, "create_application")
    member = _member_for_membership(db, membership, payload.member_id, for_update=True)
    if member.status != "active":
        raise HTTPException(409, "Loan applications require an active, KYC-verified member")
    product = _product_query(db, membership).filter(
        SaccoLoanProduct.id == payload.product_id, SaccoLoanProduct.is_active.is_(True)
    ).first()
    if not product:
        raise HTTPException(404, "Active loan product not found")
    if product.branch_id and product.branch_id != member.branch_id:
        raise HTTPException(409, "Loan product is not available to the member's branch")
    if payload.principal < product.minimum_principal or payload.principal > product.maximum_principal:
        raise HTTPException(422, "Requested principal is outside the loan product limits")
    if not product.minimum_term_months <= payload.term_months <= product.maximum_term_months:
        raise HTTPException(422, "Requested term is outside the loan product limits")
    fingerprint = transaction_fingerprint(payload.model_dump(mode="json", exclude={"idempotency_key"}))
    replay = db.query(SaccoLoanApplication).filter_by(
        organization_id=membership.organization_id, idempotency_key=payload.idempotency_key
    ).first()
    if replay:
        if replay.request_fingerprint != fingerprint:
            raise HTTPException(409, "Idempotency key was already used for a different loan application")
        return _application_out(replay)
    row = SaccoLoanApplication(
        organization_id=membership.organization_id, product_id=product.id, member_id=member.id,
        branch_id=member.branch_id, principal=payload.principal, term_months=payload.term_months,
        purpose=payload.purpose, monthly_net_income=payload.monthly_net_income,
        monthly_existing_debt=payload.monthly_existing_debt,
        first_repayment_date=payload.first_repayment_date, assessment_status="pending",
        status="pending_assessment", created_by=user.id, idempotency_key=payload.idempotency_key,
        request_fingerprint=fingerprint,
    )
    db.add(row)
    try:
        db.flush()
        _audit(db, user, membership, "sacco.loan_application.created", "sacco_loan_application", row.id,
               f"product_id={product.id};member_id={member.id};status=pending_assessment")
        db.commit()
        db.refresh(row)
        return _application_out(row)
    except IntegrityError:
        db.rollback()
        replay = db.query(SaccoLoanApplication).filter_by(
            organization_id=membership.organization_id, idempotency_key=payload.idempotency_key
        ).first()
        if replay and replay.request_fingerprint == fingerprint:
            return _application_out(replay)
        raise HTTPException(409, "Loan application idempotency key conflicts with an existing request")


@router.get("/loan-applications")
def list_loan_applications(
    status: str | None = Query(default=None, pattern=r"^(pending_assessment|pending_guarantors|pending_approval|approved_pending_disbursement|active|rejected)$"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    membership: Membership = Depends(active_membership),
    db: Session = Depends(get_db),
):
    _require_permission(membership, "read")
    query = _application_query(db, membership)
    if status:
        query = query.filter(SaccoLoanApplication.status == status)
    total = query.count()
    rows = query.order_by(SaccoLoanApplication.created_at.desc(), SaccoLoanApplication.id.desc()).offset(offset).limit(limit).all()
    return {"items": [_application_out(row) for row in rows], "total": total, "limit": limit, "offset": offset}


@router.get("/loan-applications/{application_id}")
def get_loan_application(
    application_id: int,
    membership: Membership = Depends(active_membership),
    db: Session = Depends(get_db),
):
    _require_permission(membership, "read")
    return _application_out(_application_for_membership(db, membership, application_id))


@router.post("/loan-applications/{application_id}/guarantors", status_code=201)
def add_loan_guarantor(
    application_id: int,
    payload: SaccoLoanGuarantorCreateIn,
    user: User = Depends(current_user),
    membership: Membership = Depends(active_membership),
    db: Session = Depends(get_db),
):
    _require_permission(membership, "add_guarantor")
    application = _application_for_membership(db, membership, application_id, for_update=True)
    if application.status not in {"pending_assessment", "pending_guarantors"}:
        raise HTTPException(409, "Guarantors cannot be changed after an application reaches approval")
    member = _member_for_membership(db, membership, payload.member_id, for_update=True)
    if member.status != "active":
        raise HTTPException(409, "Only active members can guarantee a loan")
    if member.id == application.member_id:
        raise HTTPException(422, "A borrower cannot guarantee their own loan")
    duplicate = db.query(SaccoLoanGuarantor).filter_by(
        organization_id=membership.organization_id, application_id=application.id, member_id=member.id
    ).first()
    if duplicate:
        raise HTTPException(409, "This member is already recorded as a guarantor")
    product = _product_for_application(db, membership, application)
    existing_total = db.query(func.coalesce(func.sum(SaccoLoanGuarantor.guaranteed_amount), 0)).filter(
        SaccoLoanGuarantor.organization_id == membership.organization_id,
        SaccoLoanGuarantor.application_id == application.id,
        SaccoLoanGuarantor.consent_status.in_(["pending", "accepted"]),
    ).scalar()
    if Decimal(str(existing_total or "0")) + payload.guaranteed_amount > application.principal:
        raise HTTPException(422, "Combined pending and accepted guarantees cannot exceed the loan principal")
    row = SaccoLoanGuarantor(
        organization_id=membership.organization_id, application_id=application.id,
        member_id=member.id, guaranteed_amount=payload.guaranteed_amount,
        consent_status="pending", created_by=user.id,
    )
    db.add(row)
    _advance_application(db, membership, application, product)
    db.flush()
    _audit(db, user, membership, "sacco.loan_guarantor.added", "sacco_loan_guarantor", row.id,
           f"application_id={application.id};member_id={member.id};consent_status=pending")
    db.commit()
    db.refresh(row)
    return _guarantor_out(row)


@router.get("/loan-applications/{application_id}/guarantors")
def list_loan_guarantors(
    application_id: int,
    membership: Membership = Depends(active_membership),
    db: Session = Depends(get_db),
):
    _require_permission(membership, "read")
    application = _application_for_membership(db, membership, application_id)
    rows = _guarantor_query(db, membership, application.id).order_by(SaccoLoanGuarantor.id.asc()).all()
    return {"items": [_guarantor_out(row) for row in rows]}


@router.post("/loan-guarantors/{guarantor_id}/consent")
def record_loan_guarantor_consent(
    guarantor_id: int,
    payload: SaccoLoanGuarantorConsentIn,
    user: User = Depends(current_user),
    membership: Membership = Depends(active_membership),
    db: Session = Depends(get_db),
):
    _require_permission(membership, "record_consent")
    row = db.query(SaccoLoanGuarantor).filter_by(
        organization_id=membership.organization_id, id=guarantor_id
    ).with_for_update().first()
    if not row:
        raise HTTPException(404, "Loan guarantor record not found")
    application = _application_for_membership(db, membership, row.application_id, for_update=True)
    guarantor_member = _member_for_membership(db, membership, row.member_id, for_update=True)
    if guarantor_member.status != "active":
        raise HTTPException(409, "Only active members can remain guarantors")
    if application.status in {"approved_pending_disbursement", "rejected"}:
        raise HTTPException(409, "Guarantor consent is locked after the credit decision")
    if row.consent_status != "pending":
        raise HTTPException(409, "Guarantor consent has already been recorded")
    if application.created_by == user.id or row.created_by == user.id:
        raise HTTPException(403, "The application or guarantor recorder cannot attest the guarantor's consent")
    row.consent_status = "accepted" if payload.decision == "accept" else "rejected"
    row.consent_method = "in_person_documented"
    row.consent_reference = payload.consent_reference
    row.consent_note = payload.note
    row.consent_recorded_by = user.id
    row.consent_at = datetime.now(timezone.utc)
    product = _product_for_application(db, membership, application)
    _advance_application(db, membership, application, product)
    _audit(db, user, membership, "sacco.loan_guarantor.consent_recorded", "sacco_loan_guarantor", row.id,
           f"application_id={application.id};decision={payload.decision};method=in_person_documented")
    db.commit()
    db.refresh(row)
    return _guarantor_out(row)


@router.post("/loan-applications/{application_id}/collateral", status_code=201)
def add_loan_collateral(
    application_id: int,
    payload: SaccoLoanCollateralCreateIn,
    user: User = Depends(current_user),
    membership: Membership = Depends(active_membership),
    db: Session = Depends(get_db),
):
    _require_permission(membership, "add_collateral")
    application = _application_for_membership(db, membership, application_id, for_update=True)
    if application.status not in {"pending_assessment", "pending_guarantors"}:
        raise HTTPException(409, "Collateral cannot be changed after an application reaches approval")
    row = SaccoLoanCollateral(
        organization_id=membership.organization_id, application_id=application.id,
        collateral_type=payload.collateral_type, description=payload.description,
        declared_value=payload.declared_value, document_reference=payload.document_reference,
        status="pending_verification", created_by=user.id,
    )
    db.add(row)
    db.flush()
    _audit(db, user, membership, "sacco.loan_collateral.recorded", "sacco_loan_collateral", row.id,
           f"application_id={application.id};type={row.collateral_type};status=pending_verification")
    db.commit()
    db.refresh(row)
    return _collateral_out(row)


@router.get("/loan-applications/{application_id}/collateral")
def list_loan_collateral(
    application_id: int,
    membership: Membership = Depends(active_membership),
    db: Session = Depends(get_db),
):
    _require_permission(membership, "read")
    application = _application_for_membership(db, membership, application_id)
    rows = db.query(SaccoLoanCollateral).filter_by(
        organization_id=membership.organization_id, application_id=application.id
    ).order_by(SaccoLoanCollateral.id.asc()).all()
    return {"items": [_collateral_out(row) for row in rows]}


@router.post("/loan-collateral/{collateral_id}/verification")
def verify_loan_collateral(
    collateral_id: int,
    payload: SaccoLoanCollateralVerificationIn,
    user: User = Depends(current_user),
    membership: Membership = Depends(active_membership),
    db: Session = Depends(get_db),
):
    _require_permission(membership, "verify_collateral")
    row = db.query(SaccoLoanCollateral).filter_by(
        organization_id=membership.organization_id, id=collateral_id
    ).with_for_update().first()
    if not row:
        raise HTTPException(404, "Loan collateral record not found")
    application = _application_for_membership(db, membership, row.application_id, for_update=True)
    if application.status in {"approved_pending_disbursement", "rejected"}:
        raise HTTPException(409, "Collateral verification is locked after the credit decision")
    if row.status != "pending_verification":
        raise HTTPException(409, "Collateral has already been verified or rejected")
    if application.created_by == user.id or row.created_by == user.id:
        raise HTTPException(403, "The application or collateral recorder cannot verify their own submission")
    row.status = "verified" if payload.decision == "verify" else "rejected"
    row.verification_note = payload.note
    row.verified_by = user.id
    row.verified_at = datetime.now(timezone.utc)
    product = _product_for_application(db, membership, application)
    _advance_application(db, membership, application, product)
    _audit(db, user, membership, "sacco.loan_collateral.verified", "sacco_loan_collateral", row.id,
           f"application_id={application.id};decision={payload.decision}")
    db.commit()
    db.refresh(row)
    return _collateral_out(row)


@router.post("/loan-applications/{application_id}/assessment")
def assess_loan_application(
    application_id: int,
    payload: SaccoLoanAssessmentIn,
    user: User = Depends(current_user),
    membership: Membership = Depends(active_membership),
    db: Session = Depends(get_db),
):
    _require_permission(membership, "assess")
    application = _application_for_membership(db, membership, application_id, for_update=True)
    if application.status not in {"pending_assessment", "pending_guarantors"}:
        raise HTTPException(409, "Only applications awaiting assessment or guarantors can be assessed")
    if application.created_by == user.id:
        raise HTTPException(403, "The loan application creator cannot perform its credit assessment")
    product = _product_for_application(db, membership, application)
    payment = monthly_installment(application.principal, product.annual_interest_rate_bps, application.term_months)
    ratio = int((
        ((application.monthly_existing_debt + payment) / application.monthly_net_income) * Decimal("10000")
    ).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    application.estimated_monthly_installment = payment
    application.debt_service_ratio_bps = ratio
    application.assessment_status = "eligible" if ratio <= product.maximum_debt_service_ratio_bps else "ineligible"
    application.assessment_note = payload.note
    application.assessed_by = user.id
    application.assessed_at = datetime.now(timezone.utc)
    _advance_application(db, membership, application, product)
    _audit(db, user, membership, "sacco.loan_application.assessed", "sacco_loan_application", application.id,
           f"assessment={application.assessment_status};dsr_bps={ratio};status={application.status}")
    db.commit()
    db.refresh(application)
    return _application_out(application)


@router.post("/loan-applications/{application_id}/decision")
def decide_loan_application(
    application_id: int,
    payload: SaccoLoanDecisionIn,
    user: User = Depends(current_user),
    membership: Membership = Depends(active_membership),
    db: Session = Depends(get_db),
):
    _require_permission(membership, "decide")
    application = _application_for_membership(db, membership, application_id, for_update=True)
    if application.status != "pending_approval" or application.assessment_status != "eligible":
        raise HTTPException(409, "Application must pass assessment, guarantor and collateral checks before approval")
    if application.created_by == user.id or application.assessed_by == user.id:
        raise HTTPException(403, "The application creator or credit assessor cannot decide the same loan")
    product = _product_for_application(db, membership, application)
    if payload.decision == "approve":
        schedule = projected_schedule(
            application.principal, product.annual_interest_rate_bps,
            application.term_months, application.first_repayment_date,
        )
        for item in schedule:
            db.add(SaccoLoanInstallment(
                organization_id=membership.organization_id, application_id=application.id,
                installment_number=item["installment_number"], due_date=item["due_date"],
                principal_due=item["principal_due"], interest_due=item["interest_due"],
                total_due=item["total_due"], currency=product.currency, status="projected",
            ))
        application.status = "approved_pending_disbursement"
    else:
        application.status = "rejected"
    application.decided_by = user.id
    application.decided_at = datetime.now(timezone.utc)
    application.decision_note = payload.note
    _audit(db, user, membership, "sacco.loan_application.decided", "sacco_loan_application", application.id,
           f"decision={payload.decision};status={application.status}")
    db.commit()
    db.refresh(application)
    return _application_out(application)


@router.get("/loan-applications/{application_id}/schedule")
def get_loan_schedule(
    application_id: int,
    membership: Membership = Depends(active_membership),
    db: Session = Depends(get_db),
):
    _require_permission(membership, "read")
    application = _application_for_membership(db, membership, application_id)
    rows = db.query(SaccoLoanInstallment).filter_by(
        organization_id=membership.organization_id, application_id=application.id
    ).order_by(SaccoLoanInstallment.installment_number.asc()).all()
    return {"application_id": application.id, "status": application.status,
            "schedule_type": (
                "settled" if application.status == "settled"
                else "activated_after_staff_verified_disbursement"
                if application.status == "active" else "projected_until_verified_disbursement"
            ),
            "balance": _loan_balance_values(db, membership, application),
            "items": [_installment_out(row) for row in rows]}


@router.get("/loan-applications/{application_id}/summary")
def get_loan_application_summary(
    application_id: int,
    membership: Membership = Depends(active_membership),
    db: Session = Depends(get_db),
):
    _require_permission(membership, "read")
    application = _application_for_membership(db, membership, application_id)
    product = _product_for_application(db, membership, application)
    guarantors = _guarantor_query(db, membership, application.id).all()
    collateral = db.query(SaccoLoanCollateral).filter_by(
        organization_id=membership.organization_id, application_id=application.id
    ).all()
    return {
        "application": _application_out(application),
        "product": _product_out(product),
        "guarantors": [_guarantor_out(row) for row in guarantors],
        "collateral": [_collateral_out(row) for row in collateral],
    }



def _disbursement_out(row: SaccoLoanDisbursement) -> dict:
    return {
        "id": row.id, "application_id": row.application_id,
        "amount": format(row.amount, ".2f"), "currency": row.currency,
        "channel": row.channel, "external_reference": row.external_reference,
        "value_date": row.value_date.isoformat(), "status": row.status,
        "request_note": row.request_note, "requested_by": row.requested_by,
        "reviewed_by": row.reviewed_by, "reviewed_at": row.reviewed_at,
        "review_note": row.review_note, "created_at": row.created_at,
        "general_ledger_journal_id": row.general_ledger_journal_id,
    }


@router.post("/loan-applications/{application_id}/disbursements", status_code=201)
def request_loan_disbursement(
    application_id: int,
    payload: SaccoLoanDisbursementCreateIn,
    user: User = Depends(current_user),
    membership: Membership = Depends(active_membership),
    db: Session = Depends(get_db),
):
    _require_permission(membership, "request_disbursement")
    application = _application_for_membership(db, membership, application_id, for_update=True)
    fingerprint = transaction_fingerprint(payload.model_dump(mode="json", exclude={"idempotency_key"}))
    replay = db.query(SaccoLoanDisbursement).filter_by(
        organization_id=membership.organization_id, idempotency_key=payload.idempotency_key
    ).first()
    if replay:
        if replay.application_id != application.id or replay.request_fingerprint != fingerprint:
            raise HTTPException(409, "Idempotency key was already used for different disbursement evidence")
        return _disbursement_out(replay)

    if application.status != "approved_pending_disbursement":
        raise HTTPException(409, "Only an approved loan awaiting disbursement can be disbursed")
    if user.id in {application.created_by, application.assessed_by, application.decided_by}:
        raise HTTPException(403, "The application creator, assessor or credit approver cannot request its disbursement")
    product = _product_for_application(db, membership, application)
    if payload.amount != application.principal:
        raise HTTPException(422, "This workflow requires one full-principal disbursement; partial disbursement is not supported")
    if payload.currency != product.currency:
        raise HTTPException(409, "Disbursement currency must match the approved loan product")
    if payload.value_date >= application.first_repayment_date:
        raise HTTPException(409, "Disbursement value date must precede the first contractual repayment date")
    if application.decided_at and payload.value_date < application.decided_at.date():
        raise HTTPException(409, "Disbursement value date cannot precede the credit approval date")

    pending = db.query(SaccoLoanDisbursement).filter_by(
        organization_id=membership.organization_id, application_id=application.id,
        status="pending_verification",
    ).first()
    if pending:
        raise HTTPException(409, "A disbursement evidence request is already awaiting review")
    verified = db.query(SaccoLoanDisbursement).filter_by(
        organization_id=membership.organization_id, application_id=application.id,
        status="verified",
    ).first()
    if verified:
        raise HTTPException(409, "This loan already has a verified disbursement")

    row = SaccoLoanDisbursement(
        organization_id=membership.organization_id, application_id=application.id,
        amount=payload.amount, currency=payload.currency, channel=payload.channel,
        external_reference=payload.external_reference, value_date=payload.value_date,
        status="pending_verification", request_note=payload.request_note,
        requested_by=user.id, idempotency_key=payload.idempotency_key,
        request_fingerprint=fingerprint,
    )
    db.add(row)
    try:
        db.flush()
        _audit(db, user, membership, "sacco.loan_disbursement.requested",
               "sacco_loan_disbursement", row.id,
               f"application_id={application.id};amount={row.amount};currency={row.currency};channel={row.channel}")
        db.commit()
        db.refresh(row)
        return _disbursement_out(row)
    except IntegrityError:
        db.rollback()
        replay = db.query(SaccoLoanDisbursement).filter_by(
            organization_id=membership.organization_id, idempotency_key=payload.idempotency_key
        ).first()
        if replay and replay.request_fingerprint == fingerprint:
            return _disbursement_out(replay)
        raise HTTPException(409, "A disbursement request is already pending or the idempotency key conflicts")


@router.get("/loan-applications/{application_id}/disbursements")
def list_loan_disbursements(
    application_id: int,
    membership: Membership = Depends(active_membership),
    db: Session = Depends(get_db),
):
    _require_permission(membership, "read")
    application = _application_for_membership(db, membership, application_id)
    rows = db.query(SaccoLoanDisbursement).filter_by(
        organization_id=membership.organization_id, application_id=application.id
    ).order_by(SaccoLoanDisbursement.created_at.desc(), SaccoLoanDisbursement.id.desc()).all()
    return {"items": [_disbursement_out(row) for row in rows]}


@router.post("/loan-disbursements/{disbursement_id}/verification")
def verify_loan_disbursement(
    disbursement_id: int,
    payload: SaccoLoanDisbursementVerificationIn,
    user: User = Depends(current_user),
    membership: Membership = Depends(active_membership),
    db: Session = Depends(get_db),
):
    _require_permission(membership, "verify_disbursement")
    row = db.query(SaccoLoanDisbursement).filter_by(
        organization_id=membership.organization_id, id=disbursement_id
    ).with_for_update().first()
    if not row:
        raise HTTPException(404, "SACCO loan disbursement not found")
    application = _application_for_membership(db, membership, row.application_id, for_update=True)
    if row.status != "pending_verification":
        raise HTTPException(409, "Only pending disbursement evidence can be reviewed")
    if user.id in {
        row.requested_by, application.created_by, application.assessed_by, application.decided_by
    }:
        raise HTTPException(403, "Disbursement reviewer must be independent of application and evidence preparation")
    row.reviewed_by = user.id
    row.reviewed_at = datetime.now(timezone.utc)
    row.review_note = payload.note
    row.updated_at = datetime.now(timezone.utc)
    if payload.decision == "verify":
        if application.status != "approved_pending_disbursement":
            raise HTTPException(409, "Loan is no longer awaiting disbursement")
        if row.value_date >= application.first_repayment_date:
            raise HTTPException(409, "Disbursement date conflicts with the first contractual repayment date")
        row.status = "verified"
        # Flush evidence first: the PostgreSQL application trigger requires a
        # visible verified disbursement before allowing the loan to become active.
        db.flush()
        _post_sacco_disbursement_to_general_ledger(
            db, membership, user, application, row,
        )
        application.status = "active"
        db.query(SaccoLoanInstallment).filter(
            SaccoLoanInstallment.organization_id == membership.organization_id,
            SaccoLoanInstallment.application_id == application.id,
            SaccoLoanInstallment.status == "projected",
            SaccoLoanInstallment.due_date <= date.today(),
        ).update({"status": "due"}, synchronize_session=False)
        action = "sacco.loan_disbursement.verified"
    else:
        row.status = "rejected"
        action = "sacco.loan_disbursement.rejected"
    _audit(db, user, membership, action, "sacco_loan_disbursement", row.id,
           f"application_id={application.id};decision={payload.decision};application_status={application.status}")
    db.commit()
    db.refresh(row)
    return _disbursement_out(row)


def _repayment_query(db: Session, membership: Membership):
    query = db.query(SaccoLoanRepayment).join(
        SaccoLoanApplication,
        (SaccoLoanApplication.organization_id == SaccoLoanRepayment.organization_id)
        & (SaccoLoanApplication.id == SaccoLoanRepayment.application_id),
    ).filter(SaccoLoanRepayment.organization_id == membership.organization_id)
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        if not allowed:
            query = query.filter(SaccoLoanApplication.id == -1)
        else:
            query = query.filter(SaccoLoanApplication.branch_id.in_(allowed))
    return query


def _repayment_for_membership(
    db: Session, membership: Membership, repayment_id: int, *, for_update: bool = False,
) -> SaccoLoanRepayment:
    query = _repayment_query(db, membership).filter(SaccoLoanRepayment.id == repayment_id)
    if for_update:
        query = query.with_for_update()
    row = query.first()
    if not row:
        raise HTTPException(404, "SACCO loan repayment not found")
    return row


def _loan_balance_values(
    db: Session, membership: Membership, application: SaccoLoanApplication,
    as_of: date | None = None,
) -> dict:
    as_of = as_of or date.today()
    rows = db.query(SaccoLoanInstallment).filter_by(
        organization_id=membership.organization_id, application_id=application.id,
    ).order_by(SaccoLoanInstallment.due_date, SaccoLoanInstallment.installment_number).all()
    principal_outstanding = sum(
        (row.principal_due - row.principal_paid for row in rows if row.status != "waived"),
        Decimal("0.00"),
    )
    interest_outstanding = sum(
        (row.interest_due - row.interest_paid for row in rows if row.status != "waived"),
        Decimal("0.00"),
    )
    due_rows = [row for row in rows if row.due_date <= as_of and row.status not in {"paid", "waived"}]
    overdue_rows = [row for row in due_rows if row.due_date < as_of]
    due_amount = sum(
        (row.total_due - row.principal_paid - row.interest_paid for row in due_rows),
        Decimal("0.00"),
    )
    overdue_amount = sum(
        (row.total_due - row.principal_paid - row.interest_paid for row in overdue_rows),
        Decimal("0.00"),
    )
    next_due = next(
        (row.due_date for row in rows
         if row.due_date > as_of and row.status not in {"paid", "waived"}
         and row.total_due - row.principal_paid - row.interest_paid > 0),
        None,
    )
    currency = rows[0].currency if rows else _product_for_application(db, membership, application).currency
    return {
        "application_id": application.id,
        "status": application.status,
        "currency": currency,
        "as_of_date": as_of.isoformat(),
        "principal_outstanding": format(principal_outstanding, ".2f"),
        "interest_outstanding": format(interest_outstanding, ".2f"),
        "scheduled_total_outstanding": format(principal_outstanding + interest_outstanding, ".2f"),
        "amount_due": format(due_amount, ".2f"),
        "overdue_amount": format(overdue_amount, ".2f"),
        "next_due_date": next_due.isoformat() if next_due else None,
    }


def _repayment_out(row: SaccoLoanRepayment) -> dict:
    return {
        "id": row.id, "application_id": row.application_id,
        "amount": format(row.amount, ".2f"), "currency": row.currency,
        "channel": row.channel, "external_reference": row.external_reference,
        "value_date": row.value_date.isoformat(), "status": row.status,
        "request_note": row.request_note, "requested_by": row.requested_by,
        "reviewed_by": row.reviewed_by, "reviewed_at": row.reviewed_at,
        "review_note": row.review_note, "created_at": row.created_at,
        "general_ledger_journal_id": row.general_ledger_journal_id,
    }


def _repayment_allocation_out(row: SaccoLoanRepaymentAllocation) -> dict:
    return {
        "installment_id": row.installment_id,
        "principal_amount": format(row.principal_amount, ".2f"),
        "interest_amount": format(row.interest_amount, ".2f"),
        "currency": row.currency,
    }


def _repayment_journal_out(row: SaccoLoanRepaymentJournalLine) -> dict:
    return {
        "line_number": row.line_number, "account_code": row.account_code,
        "debit": format(row.debit, ".2f"), "credit": format(row.credit, ".2f"),
        "currency": row.currency, "branch_id": row.branch_id,
    }


def _post_sacco_disbursement_to_general_ledger(
    db: Session, membership: Membership, user: User,
    application: SaccoLoanApplication, disbursement: SaccoLoanDisbursement,
) -> AccountingJournal:
    """Recognize the loan principal receivable and cash outflow exactly once."""
    if disbursement.general_ledger_journal_id:
        journal = db.query(AccountingJournal).filter_by(
            id=disbursement.general_ledger_journal_id,
            organization_id=membership.organization_id,
        ).first()
        if (journal and journal.status == "posted"
                and journal.reference == f"SACCO-LOAN-DISBURSEMENT-{disbursement.id}"
                and journal.branch_id == application.branch_id
                and journal.entry_date.date() == disbursement.value_date):
            return journal
        raise HTTPException(409, "SACCO disbursement has a broken or mismatched general-ledger journal link")

    if disbursement.amount != application.principal:
        raise HTTPException(409, "Verified disbursement does not equal the approved loan principal")
    mapping = db.query(SaccoLoanAccountingMapping).filter_by(
        organization_id=membership.organization_id
    ).with_for_update().first()
    if not mapping:
        raise HTTPException(409, "Configure SACCO cash and principal ledger accounts before verifying disbursements")
    if mapping.currency != disbursement.currency:
        raise HTTPException(409, "SACCO disbursement currency does not match its configured general-ledger mapping")

    account_ids = [
        mapping.cash_clearing_account_id,
        mapping.loan_principal_receivable_account_id,
        mapping.loan_interest_income_account_id,
    ]
    if len(set(account_ids)) != 3:
        raise HTTPException(409, "SACCO ledger mapping must use three distinct accounts")
    accounts = db.query(AccountingAccount).filter(
        AccountingAccount.organization_id == membership.organization_id,
        AccountingAccount.id.in_(account_ids),
        AccountingAccount.is_active.is_(True),
    ).all()
    by_id = {account.id: account for account in accounts}
    if len(by_id) != 3:
        raise HTTPException(409, "A configured SACCO ledger account is missing, inactive or outside this organization")
    expected = {
        mapping.cash_clearing_account_id: "asset",
        mapping.loan_principal_receivable_account_id: "asset",
        mapping.loan_interest_income_account_id: "income",
    }
    if any(by_id[key].account_type != value for key, value in expected.items()):
        raise HTTPException(409, "Configured SACCO ledger account types have changed; review the mapping")

    period_start = datetime.combine(disbursement.value_date, datetime.min.time(), tzinfo=timezone.utc)
    period_end = datetime.combine(disbursement.value_date, datetime.max.time(), tzinfo=timezone.utc)
    closed_period = db.query(AccountingFiscalPeriod).filter(
        AccountingFiscalPeriod.organization_id == membership.organization_id,
        AccountingFiscalPeriod.status == "closed",
        AccountingFiscalPeriod.start_date <= period_end,
        AccountingFiscalPeriod.end_date >= period_start,
    ).first()
    if closed_period:
        raise HTTPException(409, "The SACCO disbursement date falls inside a closed accounting period")

    journal = AccountingJournal(
        organization_id=membership.organization_id,
        branch_id=application.branch_id,
        journal_number="JRN-" + __import__("uuid").uuid4().hex[:16].upper(),
        reference=f"SACCO-LOAN-DISBURSEMENT-{disbursement.id}",
        memo=f"SACCO loan principal disbursement {disbursement.external_reference}",
        status="posted",
        entry_date=period_start,
        created_by=user.id,
        posted_by=user.id,
        posted_at=datetime.now(timezone.utc),
    )
    db.add(journal)
    db.flush()
    db.add_all([
        AccountingJournalLine(
            organization_id=membership.organization_id,
            journal_id=journal.id,
            account_id=mapping.loan_principal_receivable_account_id,
            branch_id=application.branch_id,
            description="SACCO loan principal disbursed",
            debit=disbursement.amount,
            credit=Decimal("0.00"),
        ),
        AccountingJournalLine(
            organization_id=membership.organization_id,
            journal_id=journal.id,
            account_id=mapping.cash_clearing_account_id,
            branch_id=application.branch_id,
            description="SACCO cash clearing paid out",
            debit=Decimal("0.00"),
            credit=disbursement.amount,
        ),
    ])
    db.flush()
    disbursement.general_ledger_journal_id = journal.id
    return journal


def _post_sacco_repayment_to_general_ledger(
    db: Session, membership: Membership, user: User, application: SaccoLoanApplication,
    repayment: SaccoLoanRepayment, principal_total: Decimal, interest_total: Decimal,
) -> AccountingJournal:
    """Post a verified SACCO receipt once into the tenant's shared general ledger."""
    if repayment.general_ledger_journal_id:
        journal = db.query(AccountingJournal).filter_by(
            id=repayment.general_ledger_journal_id,
            organization_id=membership.organization_id,
        ).first()
        if (journal and journal.status == "posted"
                and journal.reference == f"SACCO-LOAN-REPAYMENT-{repayment.id}"
                and journal.branch_id == application.branch_id
                and journal.entry_date.date() == repayment.value_date):
            return journal
        raise HTTPException(409, "SACCO repayment has a broken or mismatched general-ledger journal link")

    mapping = db.query(SaccoLoanAccountingMapping).filter_by(
        organization_id=membership.organization_id
    ).with_for_update().first()
    if not mapping:
        raise HTTPException(409, "Configure SACCO cash, principal and interest ledger accounts before verifying repayments")
    if mapping.currency != repayment.currency:
        raise HTTPException(409, "SACCO repayment currency does not match its configured general-ledger mapping")

    account_ids = [
        mapping.cash_clearing_account_id,
        mapping.loan_principal_receivable_account_id,
        mapping.loan_interest_income_account_id,
    ]
    accounts = db.query(AccountingAccount).filter(
        AccountingAccount.organization_id == membership.organization_id,
        AccountingAccount.id.in_(account_ids),
        AccountingAccount.is_active.is_(True),
    ).all()
    by_id = {account.id: account for account in accounts}
    if len(by_id) != 3:
        raise HTTPException(409, "A configured SACCO ledger account is missing, inactive or outside this organization")
    expected = {
        mapping.cash_clearing_account_id: "asset",
        mapping.loan_principal_receivable_account_id: "asset",
        mapping.loan_interest_income_account_id: "income",
    }
    if any(by_id[key].account_type != value for key, value in expected.items()):
        raise HTTPException(409, "Configured SACCO ledger account types have changed; review the mapping")

    period_start = datetime.combine(repayment.value_date, datetime.min.time(), tzinfo=timezone.utc)
    period_end = datetime.combine(repayment.value_date, datetime.max.time(), tzinfo=timezone.utc)
    closed_period = db.query(AccountingFiscalPeriod).filter(
        AccountingFiscalPeriod.organization_id == membership.organization_id,
        AccountingFiscalPeriod.status == "closed",
        AccountingFiscalPeriod.start_date <= period_end,
        AccountingFiscalPeriod.end_date >= period_start,
    ).first()
    if closed_period:
        raise HTTPException(409, "The SACCO repayment date falls inside a closed accounting period")

    total = principal_total + interest_total
    if total != repayment.amount:
        raise HTTPException(409, "SACCO repayment allocations do not balance to the verified receipt")
    journal = AccountingJournal(
        organization_id=membership.organization_id,
        branch_id=application.branch_id,
        journal_number="JRN-" + __import__("uuid").uuid4().hex[:16].upper(),
        reference=f"SACCO-LOAN-REPAYMENT-{repayment.id}",
        memo=f"SACCO loan repayment {repayment.external_reference}",
        status="posted",
        entry_date=period_start,
        created_by=user.id,
        posted_by=user.id,
        posted_at=datetime.now(timezone.utc),
    )
    db.add(journal)
    db.flush()
    lines = [
        (mapping.cash_clearing_account_id, "SACCO repayment cash clearing", repayment.amount, Decimal("0.00")),
    ]
    if principal_total:
        lines.append((
            mapping.loan_principal_receivable_account_id,
            "SACCO loan principal recovered", Decimal("0.00"), principal_total,
        ))
    if interest_total:
        lines.append((
            mapping.loan_interest_income_account_id,
            "SACCO loan interest income", Decimal("0.00"), interest_total,
        ))
    for account_id, description, debit, credit in lines:
        db.add(AccountingJournalLine(
            organization_id=membership.organization_id,
            journal_id=journal.id,
            account_id=account_id,
            branch_id=application.branch_id,
            description=description,
            debit=debit,
            credit=credit,
        ))
    db.flush()
    repayment.general_ledger_journal_id = journal.id
    return journal


@router.get("/loan-applications/{application_id}/balance")
def get_loan_balance(
    application_id: int,
    membership: Membership = Depends(active_membership),
    db: Session = Depends(get_db),
):
    _require_permission(membership, "read")
    application = _application_for_membership(db, membership, application_id)
    return _loan_balance_values(db, membership, application)


@router.post("/loan-applications/{application_id}/repayments", status_code=201)
def request_loan_repayment(
    application_id: int,
    payload: SaccoLoanRepaymentCreateIn,
    user: User = Depends(current_user),
    membership: Membership = Depends(active_membership),
    db: Session = Depends(get_db),
):
    _require_permission(membership, "request_repayment")
    application = _application_for_membership(db, membership, application_id, for_update=True)
    fingerprint = transaction_fingerprint(
        payload.model_dump(mode="json", exclude={"idempotency_key"})
    )
    replay = db.query(SaccoLoanRepayment).filter_by(
        organization_id=membership.organization_id,
        idempotency_key=payload.idempotency_key,
    ).first()
    if replay:
        if replay.application_id != application.id or replay.request_fingerprint != fingerprint:
            raise HTTPException(409, "Idempotency key was already used for different repayment evidence")
        return _repayment_out(replay)

    if application.status != "active":
        raise HTTPException(409, "Only active loans can receive repayment evidence")
    if user.id in {application.created_by, application.assessed_by, application.decided_by}:
        raise HTTPException(403, "The loan creator, assessor or credit approver cannot prepare its repayment evidence")
    product = _product_for_application(db, membership, application)
    if payload.currency != product.currency:
        raise HTTPException(409, "Repayment currency must match the approved loan product")
    disbursement = db.query(SaccoLoanDisbursement).filter_by(
        organization_id=membership.organization_id,
        application_id=application.id,
        status="verified",
    ).first()
    if not disbursement:
        raise HTTPException(409, "Verified disbursement evidence is required before repayment")
    if payload.value_date < disbursement.value_date:
        raise HTTPException(422, "Repayment value date cannot precede the verified disbursement date")

    due_rows = db.query(SaccoLoanInstallment).filter(
        SaccoLoanInstallment.organization_id == membership.organization_id,
        SaccoLoanInstallment.application_id == application.id,
        SaccoLoanInstallment.due_date <= payload.value_date,
        SaccoLoanInstallment.status.in_(["projected", "due", "overdue", "partially_paid"]),
    ).order_by(
        SaccoLoanInstallment.due_date.asc(),
        SaccoLoanInstallment.installment_number.asc(),
    ).with_for_update().all()
    due_outstanding = sum(
        (row.total_due - row.principal_paid - row.interest_paid for row in due_rows),
        Decimal("0.00"),
    )
    if due_outstanding <= 0:
        raise HTTPException(409, "No contractual installment balance is due on this value date")
    if payload.amount > due_outstanding:
        raise HTTPException(422, "Repayment exceeds the outstanding installments due on its value date; advance and early-settlement payments are not enabled")

    pending = db.query(SaccoLoanRepayment).filter_by(
        organization_id=membership.organization_id,
        application_id=application.id,
        status="pending_verification",
    ).first()
    if pending:
        raise HTTPException(409, "A repayment receipt is already awaiting independent verification")

    row = SaccoLoanRepayment(
        organization_id=membership.organization_id,
        application_id=application.id,
        amount=payload.amount, currency=payload.currency,
        channel=payload.channel, external_reference=payload.external_reference,
        value_date=payload.value_date, status="pending_verification",
        request_note=payload.request_note, requested_by=user.id,
        idempotency_key=payload.idempotency_key, request_fingerprint=fingerprint,
    )
    db.add(row)
    try:
        db.flush()
        _audit(
            db, user, membership, "sacco.loan_repayment.requested",
            "sacco_loan_repayment", row.id,
            f"application_id={application.id};amount={row.amount};currency={row.currency};channel={row.channel}",
        )
        db.commit()
        db.refresh(row)
        return _repayment_out(row)
    except IntegrityError:
        db.rollback()
        replay = db.query(SaccoLoanRepayment).filter_by(
            organization_id=membership.organization_id,
            idempotency_key=payload.idempotency_key,
        ).first()
        if replay and replay.application_id == application.id and replay.request_fingerprint == fingerprint:
            return _repayment_out(replay)
        raise HTTPException(409, "A repayment receipt is already pending or the idempotency/reference conflicts")


@router.get("/loan-applications/{application_id}/repayments")
def list_loan_repayments(
    application_id: int,
    membership: Membership = Depends(active_membership),
    db: Session = Depends(get_db),
):
    _require_permission(membership, "read")
    application = _application_for_membership(db, membership, application_id)
    rows = _repayment_query(db, membership).filter(
        SaccoLoanRepayment.application_id == application.id
    ).order_by(SaccoLoanRepayment.created_at.desc(), SaccoLoanRepayment.id.desc()).all()
    items = []
    for row in rows:
        allocations = db.query(SaccoLoanRepaymentAllocation).filter_by(
            organization_id=membership.organization_id, repayment_id=row.id,
        ).order_by(SaccoLoanRepaymentAllocation.id).all()
        journal = db.query(SaccoLoanRepaymentJournalLine).filter_by(
            organization_id=membership.organization_id, repayment_id=row.id,
        ).order_by(SaccoLoanRepaymentJournalLine.line_number).all()
        items.append({
            **_repayment_out(row),
            "allocations": [_repayment_allocation_out(item) for item in allocations],
            "journal_lines": [_repayment_journal_out(item) for item in journal],
        })
    return {"application_id": application.id, "items": items}


@router.post("/loan-repayments/{repayment_id}/verification")
def verify_loan_repayment(
    repayment_id: int,
    payload: SaccoLoanRepaymentVerificationIn,
    user: User = Depends(current_user),
    membership: Membership = Depends(active_membership),
    db: Session = Depends(get_db),
):
    action_permission = "verify_repayment"
    _require_permission(membership, action_permission)
    row = _repayment_for_membership(db, membership, repayment_id, for_update=True)
    application = _application_for_membership(
        db, membership, row.application_id, for_update=True,
    )
    if row.status != "pending_verification":
        raise HTTPException(409, "Only pending repayment evidence can be reviewed")
    if user.id in {
        row.requested_by, application.created_by, application.assessed_by, application.decided_by,
    }:
        raise HTTPException(403, "Repayment reviewer must be independent of receipt preparation and loan approval")

    now = datetime.now(timezone.utc)
    row.reviewed_by = user.id
    row.reviewed_at = now
    row.review_note = payload.note

    if payload.decision == "reject":
        row.status = "rejected"
        action = "sacco.loan_repayment.rejected"
    else:
        if application.status != "active":
            raise HTTPException(409, "Only an active loan can receive a verified repayment")
        disbursement = db.query(SaccoLoanDisbursement).filter_by(
            organization_id=membership.organization_id,
            application_id=application.id, status="verified",
        ).first()
        if not disbursement or row.value_date < disbursement.value_date:
            raise HTTPException(409, "Verified disbursement evidence and a valid repayment value date are required")
        installments = db.query(SaccoLoanInstallment).filter(
            SaccoLoanInstallment.organization_id == membership.organization_id,
            SaccoLoanInstallment.application_id == application.id,
            SaccoLoanInstallment.due_date <= row.value_date,
            SaccoLoanInstallment.status.in_(["projected", "due", "overdue", "partially_paid"]),
        ).order_by(
            SaccoLoanInstallment.due_date.asc(),
            SaccoLoanInstallment.installment_number.asc(),
        ).with_for_update().all()
        try:
            allocations = allocate_due_repayment(row.amount, installments)
        except ValueError as exc:
            raise HTTPException(409, str(exc))
        if not allocations or sum(
            (item["principal_amount"] + item["interest_amount"] for item in allocations),
            Decimal("0.00"),
        ) != row.amount:
            raise HTTPException(409, "The verified receipt cannot be fully allocated to contractual installments")

        row.status = "verified"
        row.updated_at = now
        try:
            db.flush()
            allocation_rows = []
            allocation_by_installment = {}
            principal_total = Decimal("0.00")
            interest_total = Decimal("0.00")
            for item in allocations:
                allocation = SaccoLoanRepaymentAllocation(
                    organization_id=membership.organization_id,
                    repayment_id=row.id, application_id=application.id,
                    installment_id=item["installment_id"],
                    principal_amount=item["principal_amount"],
                    interest_amount=item["interest_amount"],
                    currency=row.currency,
                )
                allocation_rows.append(allocation)
                allocation_by_installment[item["installment_id"]] = item
                principal_total += item["principal_amount"]
                interest_total += item["interest_amount"]
            db.add_all(allocation_rows)
            db.flush()

            for installment in installments:
                item = allocation_by_installment.get(installment.id)
                if not item:
                    continue
                installment.principal_paid += item["principal_amount"]
                installment.interest_paid += item["interest_amount"]
                paid_total = installment.principal_paid + installment.interest_paid
                if paid_total == installment.total_due:
                    installment.status = "paid"
                elif paid_total > 0:
                    installment.status = "partially_paid"
                elif installment.due_date < date.today():
                    installment.status = "overdue"
                else:
                    installment.status = "due"
            db.flush()

            journal_lines = [
                SaccoLoanRepaymentJournalLine(
                    organization_id=membership.organization_id,
                    repayment_id=row.id, line_number=1,
                    account_code="cash_clearing", debit=row.amount,
                    credit=Decimal("0.00"), currency=row.currency,
                    branch_id=application.branch_id,
                )
            ]
            line_number = 2
            if principal_total > 0:
                journal_lines.append(SaccoLoanRepaymentJournalLine(
                    organization_id=membership.organization_id,
                    repayment_id=row.id, line_number=line_number,
                    account_code="loan_principal_receivable",
                    debit=Decimal("0.00"), credit=principal_total,
                    currency=row.currency, branch_id=application.branch_id,
                ))
                line_number += 1
            if interest_total > 0:
                journal_lines.append(SaccoLoanRepaymentJournalLine(
                    organization_id=membership.organization_id,
                    repayment_id=row.id, line_number=line_number,
                    account_code="loan_interest_income",
                    debit=Decimal("0.00"), credit=interest_total,
                    currency=row.currency, branch_id=application.branch_id,
                ))
            db.add_all(journal_lines)
            db.flush()
            general_ledger_journal = _post_sacco_repayment_to_general_ledger(
                db, membership, user, application, row, principal_total, interest_total,
            )
            remaining_installments = db.query(SaccoLoanInstallment).filter(
                SaccoLoanInstallment.organization_id == membership.organization_id,
                SaccoLoanInstallment.application_id == application.id,
                SaccoLoanInstallment.status != "paid",
            ).count()
            if remaining_installments == 0:
                application.status = "settled"
            action = "sacco.loan_repayment.verified"
        except DBAPIError:
            db.rollback()
            raise HTTPException(409, "Repayment allocation or journal posting conflicted with a database constraint or concurrent update")

    row.updated_at = datetime.now(timezone.utc)
    _audit(
        db, user, membership, action, "sacco_loan_repayment", row.id,
        f"application_id={application.id};decision={payload.decision};amount={row.amount};status={row.status}",
    )
    try:
        db.commit()
    except DBAPIError:
        db.rollback()
        raise HTTPException(409, "Repayment evidence could not be committed; refresh the loan balance and retry")
    db.refresh(row)
    return _repayment_out(row)


@router.get("/loan-accounting-mapping")
def get_loan_accounting_mapping(
    membership: Membership = Depends(active_membership),
    db: Session = Depends(get_db),
):
    _require_permission(membership, "read")
    mapping = db.query(SaccoLoanAccountingMapping).filter_by(
        organization_id=membership.organization_id
    ).first()
    if not mapping:
        return {"configured": False, "mapping": None}
    accounts = db.query(AccountingAccount).filter(
        AccountingAccount.organization_id == membership.organization_id,
        AccountingAccount.id.in_([
            mapping.cash_clearing_account_id,
            mapping.loan_principal_receivable_account_id,
            mapping.loan_interest_income_account_id,
        ]),
    ).all()
    by_id = {account.id: account for account in accounts}
    return {
        "configured": len(by_id) == 3,
        "mapping": {
            "currency": mapping.currency,
            "cash_clearing_account": {
                "id": mapping.cash_clearing_account_id,
                "code": by_id[mapping.cash_clearing_account_id].code,
                "name": by_id[mapping.cash_clearing_account_id].name,
            } if mapping.cash_clearing_account_id in by_id else None,
            "loan_principal_receivable_account": {
                "id": mapping.loan_principal_receivable_account_id,
                "code": by_id[mapping.loan_principal_receivable_account_id].code,
                "name": by_id[mapping.loan_principal_receivable_account_id].name,
            } if mapping.loan_principal_receivable_account_id in by_id else None,
            "loan_interest_income_account": {
                "id": mapping.loan_interest_income_account_id,
                "code": by_id[mapping.loan_interest_income_account_id].code,
                "name": by_id[mapping.loan_interest_income_account_id].name,
            } if mapping.loan_interest_income_account_id in by_id else None,
            "updated_at": mapping.updated_at.isoformat() if mapping.updated_at else None,
        },
    }


@router.put("/loan-accounting-mapping")
def put_loan_accounting_mapping(
    payload: SaccoLoanAccountingMappingIn,
    user: User = Depends(current_user),
    membership: Membership = Depends(active_membership),
    db: Session = Depends(get_db),
):
    _require_permission(membership, "manage_products")
    organization = db.query(Organization).filter_by(
        id=membership.organization_id, is_active=True
    ).first()
    if not organization or payload.currency != organization.currency:
        raise HTTPException(422, "SACCO ledger mapping currency must match the organization base currency")

    ids = [
        payload.cash_clearing_account_id,
        payload.loan_principal_receivable_account_id,
        payload.loan_interest_income_account_id,
    ]
    accounts = db.query(AccountingAccount).filter(
        AccountingAccount.organization_id == membership.organization_id,
        AccountingAccount.id.in_(ids),
        AccountingAccount.is_active.is_(True),
    ).all()
    by_id = {account.id: account for account in accounts}
    if len(by_id) != 3:
        raise HTTPException(422, "Every mapped ledger account must exist, be active and belong to this organization")
    expected_types = {
        payload.cash_clearing_account_id: "asset",
        payload.loan_principal_receivable_account_id: "asset",
        payload.loan_interest_income_account_id: "income",
    }
    if any(by_id[account_id].account_type != account_type for account_id, account_type in expected_types.items()):
        raise HTTPException(422, "SACCO cash and principal accounts must be assets; interest income must be an income account")

    mapping = db.query(SaccoLoanAccountingMapping).filter_by(
        organization_id=membership.organization_id
    ).with_for_update().first()
    if mapping is None:
        mapping = SaccoLoanAccountingMapping(
            organization_id=membership.organization_id,
            currency=payload.currency,
            cash_clearing_account_id=payload.cash_clearing_account_id,
            loan_principal_receivable_account_id=payload.loan_principal_receivable_account_id,
            loan_interest_income_account_id=payload.loan_interest_income_account_id,
            updated_by=user.id,
        )
        db.add(mapping)
    else:
        has_posted_repayments = db.query(SaccoLoanRepayment.id).filter(
            SaccoLoanRepayment.organization_id == membership.organization_id,
            SaccoLoanRepayment.general_ledger_journal_id.isnot(None),
        ).first()
        proposed = (
            payload.currency,
            payload.cash_clearing_account_id,
            payload.loan_principal_receivable_account_id,
            payload.loan_interest_income_account_id,
        )
        existing = (
            mapping.currency,
            mapping.cash_clearing_account_id,
            mapping.loan_principal_receivable_account_id,
            mapping.loan_interest_income_account_id,
        )
        if has_posted_repayments and proposed != existing:
            raise HTTPException(409, "Ledger mapping cannot be changed after general-ledger postings exist; historical reconciliation depends on this mapping")
        mapping.currency = payload.currency
        mapping.cash_clearing_account_id = payload.cash_clearing_account_id
        mapping.loan_principal_receivable_account_id = payload.loan_principal_receivable_account_id
        mapping.loan_interest_income_account_id = payload.loan_interest_income_account_id
        mapping.updated_by = user.id
    db.flush()
    _audit(db, user, membership, "sacco.loan_accounting_mapping.updated",
           "sacco_loan_accounting_mapping", mapping.id,
           "currency=" + payload.currency)
    db.commit()
    db.refresh(mapping)
    return {"configured": True, "currency": mapping.currency, "updated_at": mapping.updated_at.isoformat()}


@router.get("/loan-repayments/{repayment_id}/reconciliation")
def reconcile_loan_repayment_general_ledger(
    repayment_id: int,
    membership: Membership = Depends(active_membership),
    db: Session = Depends(get_db),
):
    """Compare a verified repayment's immutable subledger with its exact posted GL journal."""
    _require_permission(membership, "read")
    repayment = _repayment_for_membership(db, membership, repayment_id)
    application = _application_for_membership(db, membership, repayment.application_id)
    if repayment.status != "verified":
        raise HTTPException(409, "Only verified SACCO repayments can be reconciled to the general ledger")
    if not repayment.general_ledger_journal_id:
        return {
            "repayment_id": repayment.id,
            "general_ledger_journal_id": None,
            "status": "unposted",
            "reconciled": False,
            "reason": "No general-ledger journal has been posted",
        }
    journal = db.query(AccountingJournal).filter_by(
        id=repayment.general_ledger_journal_id,
        organization_id=membership.organization_id,
    ).first()
    if not journal:
        return {
            "repayment_id": repayment.id,
            "general_ledger_journal_id": repayment.general_ledger_journal_id,
            "status": "mismatch",
            "reconciled": False,
            "reason": "Linked general-ledger journal is missing",
        }
    subledger = db.query(SaccoLoanRepaymentJournalLine).filter_by(
        organization_id=membership.organization_id, repayment_id=repayment.id,
    ).all()
    mapping = db.query(SaccoLoanAccountingMapping).filter_by(
        organization_id=membership.organization_id,
    ).first()
    gl_lines = db.query(AccountingJournalLine).filter_by(
        organization_id=membership.organization_id, journal_id=journal.id,
    ).all()

    expected = {}
    subledger_debits = sum((line.debit for line in subledger), Decimal("0.00"))
    subledger_credits = sum((line.credit for line in subledger), Decimal("0.00"))
    if mapping:
        account_for_code = {
            "cash_clearing": mapping.cash_clearing_account_id,
            "loan_principal_receivable": mapping.loan_principal_receivable_account_id,
            "loan_interest_income": mapping.loan_interest_income_account_id,
        }
        for line in subledger:
            account_id = account_for_code.get(line.account_code)
            if account_id is None:
                continue
            debit, credit = expected.get(account_id, (Decimal("0.00"), Decimal("0.00")))
            expected[account_id] = (debit + line.debit, credit + line.credit)

    actual = {}
    for line in gl_lines:
        debit, credit = actual.get(line.account_id, (Decimal("0.00"), Decimal("0.00")))
        actual[line.account_id] = (debit + line.debit, credit + line.credit)

    expected_reference = f"SACCO-LOAN-REPAYMENT-{repayment.id}"
    line_branches_match = (all(line.branch_id == application.branch_id for line in gl_lines)
                           and all(line.branch_id == application.branch_id for line in subledger))
    subledger_balanced = (
        bool(subledger)
        and subledger_debits == repayment.amount
        and subledger_credits == repayment.amount
    )
    general_ledger_balanced = (
        bool(gl_lines)
        and sum((line.debit for line in gl_lines), Decimal("0.00")) == repayment.amount
        and sum((line.credit for line in gl_lines), Decimal("0.00")) == repayment.amount
    )
    matches = (
        bool(mapping) and mapping.currency == repayment.currency
        and len(set([mapping.cash_clearing_account_id, mapping.loan_principal_receivable_account_id,
                     mapping.loan_interest_income_account_id])) == 3
        and subledger_balanced
        and general_ledger_balanced
        and bool(expected)
        and expected == actual
        and journal.status == "posted"
        and journal.branch_id == application.branch_id
        and journal.reference == expected_reference
        and journal.entry_date.date() == repayment.value_date
        and line_branches_match
    )
    return {
        "repayment_id": repayment.id,
        "general_ledger_journal_id": journal.id,
        "journal_number": journal.journal_number,
        "status": "matched" if matches else "mismatch",
        "reconciled": bool(matches),
        "expected_accounts": {
            str(key): {"debit": format(value[0], ".2f"), "credit": format(value[1], ".2f")}
            for key, value in expected.items()
        },
        "actual_accounts": {
            str(key): {"debit": format(value[0], ".2f"), "credit": format(value[1], ".2f")}
            for key, value in actual.items()
        },
    }


@router.get("/loan-disbursements/{disbursement_id}/general-ledger-reconciliation")
def reconcile_loan_disbursement_general_ledger(
    disbursement_id: int,
    membership: Membership = Depends(active_membership),
    db: Session = Depends(get_db),
):
    """Compare verified disbursement evidence with its immutable shared-GL journal."""
    _require_permission(membership, "read")
    disbursement = db.query(SaccoLoanDisbursement).filter_by(
        organization_id=membership.organization_id, id=disbursement_id,
    ).first()
    if not disbursement:
        raise HTTPException(404, "SACCO loan disbursement not found")
    application = _application_for_membership(
        db, membership, disbursement.application_id,
    )
    if disbursement.status != "verified":
        raise HTTPException(409, "Only verified SACCO disbursements can be reconciled to the general ledger")

    journal_id = disbursement.general_ledger_journal_id
    if not journal_id:
        return {
            "disbursement_id": disbursement.id,
            "general_ledger_journal_id": None,
            "status": "unposted",
            "reconciled": False,
            "reason": "No general-ledger journal has been posted",
        }

    journal = db.query(AccountingJournal).filter_by(
        id=journal_id, organization_id=membership.organization_id,
    ).first()
    if not journal:
        return {
            "disbursement_id": disbursement.id,
            "general_ledger_journal_id": journal_id,
            "status": "mismatch",
            "reconciled": False,
            "reason": "Linked general-ledger journal is missing",
        }

    mapping = db.query(SaccoLoanAccountingMapping).filter_by(
        organization_id=membership.organization_id,
    ).first()
    gl_lines = db.query(AccountingJournalLine).filter_by(
        organization_id=membership.organization_id, journal_id=journal.id,
    ).all()
    expected = {}
    if mapping:
        expected = {
            mapping.loan_principal_receivable_account_id: (
                disbursement.amount, Decimal("0.00"),
            ),
            mapping.cash_clearing_account_id: (
                Decimal("0.00"), disbursement.amount,
            ),
        }
    actual = {}
    for line in gl_lines:
        debit, credit = actual.get(
            line.account_id, (Decimal("0.00"), Decimal("0.00")),
        )
        actual[line.account_id] = (
            debit + line.debit, credit + line.credit,
        )

    matches = (
        bool(mapping) and mapping.currency == disbursement.currency
        and len(set([
            mapping.cash_clearing_account_id,
            mapping.loan_principal_receivable_account_id,
            mapping.loan_interest_income_account_id,
        ])) == 3
        and len(gl_lines) == 2 and expected == actual
        and sum((line.debit for line in gl_lines), Decimal("0.00")) == disbursement.amount
        and sum((line.credit for line in gl_lines), Decimal("0.00")) == disbursement.amount
        and all(line.branch_id == application.branch_id for line in gl_lines)
        and journal.status == "posted"
        and journal.branch_id == application.branch_id
        and journal.reference == f"SACCO-LOAN-DISBURSEMENT-{disbursement.id}"
        and disbursement.amount == application.principal
        and journal.entry_date.date() == disbursement.value_date
    )
    return {
        "disbursement_id": disbursement.id,
        "general_ledger_journal_id": journal.id,
        "journal_number": journal.journal_number,
        "status": "matched" if matches else "mismatch",
        "reconciled": bool(matches),
        "expected_accounts": {
            str(key): {
                "debit": format(value[0], ".2f"),
                "credit": format(value[1], ".2f"),
            }
            for key, value in expected.items()
        },
        "actual_accounts": {
            str(key): {
                "debit": format(value[0], ".2f"),
                "credit": format(value[1], ".2f"),
            }
            for key, value in actual.items()
        },
    }


@router.get("/loan-portfolio/general-ledger-reconciliation")
def reconcile_sacco_loan_portfolio_general_ledger(
    membership: Membership = Depends(active_membership), db: Session = Depends(get_db),
):
    """Reconcile all mapped SACCO loan control accounts to verified loan subledgers."""
    _require_permission(membership, "read")
    mapping = db.query(SaccoLoanAccountingMapping).filter_by(
        organization_id=membership.organization_id,
    ).first()
    if not mapping:
        return {"status": "not_configured", "reconciled": False,
                "issues": ["sacco_ledger_mapping_missing"]}
    if len({mapping.cash_clearing_account_id, mapping.loan_principal_receivable_account_id,
            mapping.loan_interest_income_account_id}) != 3:
        return {"status": "exception", "reconciled": False,
                "issues": ["sacco_ledger_mapping_accounts_not_distinct"]}
    accounts = db.query(AccountingAccount).filter(
        AccountingAccount.organization_id == membership.organization_id,
        AccountingAccount.id.in_([
            mapping.cash_clearing_account_id, mapping.loan_principal_receivable_account_id,
            mapping.loan_interest_income_account_id,
        ]),
        AccountingAccount.is_active.is_(True),
    ).all()
    account_types = {row.id: row.account_type for row in accounts}
    if (len(account_types) != 3
            or account_types.get(mapping.cash_clearing_account_id) != "asset"
            or account_types.get(mapping.loan_principal_receivable_account_id) != "asset"
            or account_types.get(mapping.loan_interest_income_account_id) != "income"):
        return {"status": "exception", "reconciled": False,
                "issues": ["sacco_ledger_mapping_account_type_or_tenant_mismatch"]}

    applications = _application_query(db, membership).all()
    application_ids = [row.id for row in applications]
    verified_disbursements = []
    verified_repayments = []
    allocations = []
    if application_ids:
        verified_disbursements = db.query(SaccoLoanDisbursement).filter(
            SaccoLoanDisbursement.organization_id == membership.organization_id,
            SaccoLoanDisbursement.application_id.in_(application_ids),
            SaccoLoanDisbursement.status == "verified",
        ).all()
        verified_repayments = db.query(SaccoLoanRepayment).filter(
            SaccoLoanRepayment.organization_id == membership.organization_id,
            SaccoLoanRepayment.application_id.in_(application_ids),
            SaccoLoanRepayment.status == "verified",
        ).all()
        repayment_ids = [row.id for row in verified_repayments]
        if repayment_ids:
            allocations = db.query(SaccoLoanRepaymentAllocation).filter(
                SaccoLoanRepaymentAllocation.organization_id == membership.organization_id,
                SaccoLoanRepaymentAllocation.repayment_id.in_(repayment_ids),
            ).all()

    disbursed_principal = sum((row.amount for row in verified_disbursements), Decimal("0.00"))
    principal_repaid = sum((row.principal_amount for row in allocations), Decimal("0.00"))
    interest_collected = sum((row.interest_amount for row in allocations), Decimal("0.00"))
    repayment_cash = sum((row.amount for row in verified_repayments), Decimal("0.00"))
    cash_expected = repayment_cash - disbursed_principal
    principal_expected = disbursed_principal - principal_repaid
    interest_expected = -interest_collected  # credit-normal income account
    source_currency_mismatches = (
        any(row.currency != mapping.currency for row in verified_disbursements)
        or any(row.currency != mapping.currency for row in verified_repayments)
        or any(row.currency != mapping.currency for row in allocations)
    )

    allowed = branch_scope_ids(membership)
    account_ids = [
        mapping.cash_clearing_account_id,
        mapping.loan_principal_receivable_account_id,
        mapping.loan_interest_income_account_id,
    ]
    gl_query = db.query(AccountingJournalLine).join(
        AccountingJournal,
        (AccountingJournal.id == AccountingJournalLine.journal_id)
        & (AccountingJournal.organization_id == AccountingJournalLine.organization_id),
    ).filter(
        AccountingJournalLine.organization_id == membership.organization_id,
        AccountingJournalLine.account_id.in_(account_ids),
        AccountingJournal.status == "posted",
    )
    if allowed is not None:
        if not allowed:
            gl_query = gl_query.filter(AccountingJournalLine.id == -1)
        else:
            gl_query = gl_query.filter(AccountingJournalLine.branch_id.in_(allowed))
    gl_lines = gl_query.all()
    gl_balances = {
        mapping.cash_clearing_account_id: Decimal("0.00"),
        mapping.loan_principal_receivable_account_id: Decimal("0.00"),
        mapping.loan_interest_income_account_id: Decimal("0.00"),
    }
    for line in gl_lines:
        gl_balances[line.account_id] += Decimal(str(line.debit)) - Decimal(str(line.credit))

    expected_balances = {
        mapping.cash_clearing_account_id: cash_expected,
        mapping.loan_principal_receivable_account_id: principal_expected,
        mapping.loan_interest_income_account_id: interest_expected,
    }
    account_labels = {
        mapping.cash_clearing_account_id: "cash_clearing",
        mapping.loan_principal_receivable_account_id: "loan_principal_receivable",
        mapping.loan_interest_income_account_id: "loan_interest_income",
    }
    account_controls = {}
    issues = []
    for account_id, expected in expected_balances.items():
        actual = gl_balances[account_id]
        matches = actual == expected
        account_controls[account_labels[account_id]] = {
            "account_id": account_id,
            "expected_debit_minus_credit": format(expected, ".2f"),
            "actual_debit_minus_credit": format(actual, ".2f"),
            "matches": matches,
        }
        if not matches:
            issues.append(f"{account_labels[account_id]}_gl_balance_differs_from_subledger")

    source_mismatches = []
    for row in verified_disbursements:
        result = reconcile_loan_disbursement_general_ledger(
            row.id, membership=membership, db=db,
        )
        if not result.get("reconciled"):
            source_mismatches.append({
                "type": "disbursement", "id": row.id, "status": result.get("status"),
            })
    for row in verified_repayments:
        result = reconcile_loan_repayment_general_ledger(
            row.id, membership=membership, db=db,
        )
        if not result.get("reconciled"):
            source_mismatches.append({
                "type": "repayment", "id": row.id, "status": result.get("status"),
            })
    if source_mismatches:
        issues.append("verified_source_journal_mismatches")
    if source_currency_mismatches:
        issues.append("verified_source_currency_differs_from_ledger_mapping")
    if principal_repaid > disbursed_principal:
        issues.append("principal_allocations_exceed_verified_disbursements")

    return {
        "status": "reconciled" if not issues else "exception",
        "reconciled": not issues,
        "currency": mapping.currency,
        "active_or_settled_loan_count": sum(
            1 for row in applications if row.status in {"active", "settled"}
        ),
        "active_loan_count": sum(1 for row in applications if row.status == "active"),
        "verified_disbursement_count": len(verified_disbursements),
        "verified_repayment_count": len(verified_repayments),
        "principal_subledger_outstanding": format(principal_expected, ".2f"),
        "principal_gl_control_balance": format(
            gl_balances[mapping.loan_principal_receivable_account_id], ".2f"
        ),
        "principal_balance_matches": account_controls["loan_principal_receivable"]["matches"],
        "subledger": {
            "principal_disbursed": format(disbursed_principal, ".2f"),
            "principal_repaid": format(principal_repaid, ".2f"),
            "principal_outstanding": format(principal_expected, ".2f"),
            "interest_collected": format(interest_collected, ".2f"),
            "repayments_received": format(repayment_cash, ".2f"),
            "cash_clearing_net": format(cash_expected, ".2f"),
        },
        "control_accounts": account_controls,
        "source_mismatches": source_mismatches,
        "issues": issues,
    }


@router.get("/loan-portfolio/accounting-reconciliation")
def reconcile_loan_portfolio_accounting(
    membership: Membership = Depends(active_membership),
    db: Session = Depends(get_db),
):
    """Reconcile every loan visible in the caller's tenant and branch scope."""
    _require_permission(membership, "read")
    applications = _application_query(db, membership).order_by(
        SaccoLoanApplication.id.asc()
    ).all()
    rows = []
    totals = {
        "applications": len(applications),
        "verified_disbursements": 0,
        "verified_repayments": 0,
        # Monetary totals are grouped by currency; adding KES and USD together
        # would produce a misleading portfolio control total.
        "by_currency": {},
    }
    all_reconciled = True

    for application in applications:
        disbursements = db.query(SaccoLoanDisbursement).filter_by(
            organization_id=membership.organization_id,
            application_id=application.id,
        ).order_by(SaccoLoanDisbursement.id.asc()).all()
        repayments = db.query(SaccoLoanRepayment).filter_by(
            organization_id=membership.organization_id,
            application_id=application.id,
        ).order_by(SaccoLoanRepayment.id.asc()).all()
        installments = db.query(SaccoLoanInstallment).filter_by(
            organization_id=membership.organization_id,
            application_id=application.id,
        ).order_by(SaccoLoanInstallment.installment_number.asc()).all()
        verified_disbursements = [row for row in disbursements if row.status == "verified"]
        verified_repayments = [row for row in repayments if row.status == "verified"]
        verified_repayment_ids = [row.id for row in verified_repayments]
        allocations_query = db.query(SaccoLoanRepaymentAllocation).filter_by(
            organization_id=membership.organization_id,
            application_id=application.id,
        )
        if verified_repayment_ids:
            allocations_query = allocations_query.filter(
                SaccoLoanRepaymentAllocation.repayment_id.in_(verified_repayment_ids)
            )
        else:
            allocations_query = allocations_query.filter(SaccoLoanRepaymentAllocation.id == -1)
        allocations = allocations_query.all()
        pending_disbursements = [row for row in disbursements if row.status == "pending_verification"]
        pending_repayments = [row for row in repayments if row.status == "pending_verification"]
        issues = []
        disbursement_results = []
        repayment_results = []
        product = db.query(SaccoLoanProduct).filter_by(
            organization_id=membership.organization_id,
            id=application.product_id,
        ).first()
        currency = installments[0].currency if installments else (
            product.currency if product else None
        )
        transaction_currencies = {
            row.currency for row in [*disbursements, *repayments]
        }
        if currency:
            transaction_currencies.add(currency)
        if len(transaction_currencies) > 1 or not currency:
            issues.append("loan_currency_missing_or_inconsistent")

        disbursed = sum(
            (row.amount for row in verified_disbursements), Decimal("0.00")
        )
        principal_paid = sum(
            (row.principal_amount for row in allocations), Decimal("0.00")
        )
        interest_paid = sum(
            (row.interest_amount for row in allocations), Decimal("0.00")
        )

        if application.status in {"active", "settled"} and len(verified_disbursements) != 1:
            issues.append("verified_disbursement_count_must_equal_one")
        if pending_disbursements:
            issues.append("disbursements_pending_independent_verification")
        if verified_disbursements and disbursed != application.principal:
            issues.append("verified_disbursement_does_not_match_approved_principal")
        if application.status in {"active", "settled"} and not installments:
            issues.append("active_loan_missing_installment_schedule")

        for disbursement in verified_disbursements:
            result = reconcile_loan_disbursement_general_ledger(
                disbursement.id, membership=membership, db=db
            )
            disbursement_results.append(result)
            if not result.get("reconciled"):
                issues.append(f"disbursement_gl_mismatch:{disbursement.id}")

        for repayment in verified_repayments:
            result = reconcile_loan_repayment_general_ledger(
                repayment.id, membership=membership, db=db
            )
            repayment_results.append(result)
            if not result.get("reconciled"):
                issues.append(f"repayment_gl_mismatch:{repayment.id}")
        if pending_repayments:
            issues.append("repayments_pending_independent_verification")

        allocated_by_installment = {}
        for allocation in allocations:
            principal, interest = allocated_by_installment.get(
                allocation.installment_id, (Decimal("0.00"), Decimal("0.00")),
            )
            allocated_by_installment[allocation.installment_id] = (
                principal + allocation.principal_amount,
                interest + allocation.interest_amount,
            )
        schedule_principal = sum(
            (row.principal_due for row in installments), Decimal("0.00")
        )
        installment_principal_paid = sum(
            (row.principal_paid for row in installments), Decimal("0.00")
        )
        installment_interest_paid = sum(
            (row.interest_paid for row in installments), Decimal("0.00")
        )
        if installments and schedule_principal != application.principal:
            issues.append("installment_principal_schedule_does_not_match_loan_principal")
        if (
            installment_principal_paid != principal_paid
            or installment_interest_paid != interest_paid
        ):
            issues.append("installment_balances_do_not_match_repayment_allocations")
        for installment in installments:
            allocated = allocated_by_installment.get(
                installment.id, (Decimal("0.00"), Decimal("0.00"))
            )
            if allocated != (installment.principal_paid, installment.interest_paid):
                issues.append(f"installment_allocation_mismatch:{installment.id}")

        if principal_paid > disbursed:
            issues.append("principal_repaid_exceeds_verified_disbursement")
        principal_outstanding = max(Decimal("0.00"), disbursed - principal_paid)
        row_reconciled = not issues
        all_reconciled = all_reconciled and row_reconciled
        totals["verified_disbursements"] += len(verified_disbursements)
        totals["verified_repayments"] += len(verified_repayments)
        if currency:
            currency_totals = totals["by_currency"].setdefault(currency, {
                "principal_disbursed": Decimal("0.00"),
                "principal_repaid": Decimal("0.00"),
                "principal_outstanding": Decimal("0.00"),
                "interest_collected": Decimal("0.00"),
            })
            currency_totals["principal_disbursed"] += disbursed
            currency_totals["principal_repaid"] += principal_paid
            currency_totals["principal_outstanding"] += principal_outstanding
            currency_totals["interest_collected"] += interest_paid
        rows.append({
            "application_id": application.id,
            "branch_id": application.branch_id,
            "loan_status": application.status,
            "currency": currency,
            "approved_principal": format(application.principal, ".2f"),
            "principal_disbursed": format(disbursed, ".2f"),
            "principal_repaid": format(principal_paid, ".2f"),
            "principal_outstanding": format(principal_outstanding, ".2f"),
            "interest_collected": format(interest_paid, ".2f"),
            "disbursements": disbursement_results,
            "repayments": repayment_results,
            "issues": issues,
            "reconciled": row_reconciled,
        })

    for currency_totals in totals["by_currency"].values():
        for key, amount in currency_totals.items():
            currency_totals[key] = format(amount, ".2f")
    return {
        "status": "reconciled" if all_reconciled else "exception",
        "reconciled": all_reconciled,
        "scope": "current_membership_tenant_and_branch_scope",
        "totals": totals,
        "loans": rows,
    }

@router.get("/loan-arrears")
def get_loan_arrears(
    as_of: date | None = Query(default=None),
    membership: Membership = Depends(active_membership),
    db: Session = Depends(get_db),
):
    """Read-only ageing report from contractual installments and verified allocations."""
    _require_permission(membership, "read")
    as_of = as_of or date.today()
    applications = _application_query(db, membership).filter(
        SaccoLoanApplication.status == "active"
    ).order_by(SaccoLoanApplication.id.asc()).all()
    buckets = {
        "due_today": Decimal("0.00"),
        "1_30_days": Decimal("0.00"),
        "31_60_days": Decimal("0.00"),
        "61_90_days": Decimal("0.00"),
        "over_90_days": Decimal("0.00"),
    }
    items = []
    for application in applications:
        installments = db.query(SaccoLoanInstallment).filter_by(
            organization_id=membership.organization_id,
            application_id=application.id,
        ).order_by(SaccoLoanInstallment.due_date, SaccoLoanInstallment.installment_number).all()
        loan_buckets = {key: Decimal("0.00") for key in buckets}
        for installment in installments:
            if installment.status == "waived":
                continue
            outstanding = (
                Decimal(str(installment.total_due))
                - Decimal(str(installment.principal_paid))
                - Decimal(str(installment.interest_paid))
            ).quantize(Decimal("0.01"))
            if outstanding <= 0 or installment.due_date > as_of:
                continue
            if installment.due_date == as_of:
                bucket = "due_today"
            else:
                age = (as_of - installment.due_date).days
                bucket = (
                    "1_30_days" if age <= 30 else
                    "31_60_days" if age <= 60 else
                    "61_90_days" if age <= 90 else "over_90_days"
                )
            loan_buckets[bucket] += outstanding
            buckets[bucket] += outstanding
        total_overdue = sum(
            (loan_buckets[key] for key in ("1_30_days", "31_60_days", "61_90_days", "over_90_days")),
            Decimal("0.00"),
        )
        if any(value > 0 for value in loan_buckets.values()):
            member = _member_for_membership(db, membership, application.member_id)
            items.append({
                "application_id": application.id,
                "member_id": member.id,
                "member_number": member.member_number,
                "member_name": member.full_name,
                "currency": _product_for_application(db, membership, application).currency,
                "buckets": {key: format(value, ".2f") for key, value in loan_buckets.items()},
                "amount_due_including_today": format(sum(loan_buckets.values(), Decimal("0.00")), ".2f"),
                "overdue_amount": format(total_overdue, ".2f"),
            })
    return {
        "as_of_date": as_of.isoformat(),
        "currency": db.get(Organization, membership.organization_id).currency,
        "loan_count": len(items),
        "totals": {key: format(value, ".2f") for key, value in buckets.items()},
        "total_due_including_today": format(sum(buckets.values(), Decimal("0.00")), ".2f"),
        "total_overdue": format(sum(
            (buckets[key] for key in ("1_30_days", "31_60_days", "61_90_days", "over_90_days")),
            Decimal("0.00"),
        ), ".2f"),
        "items": items,
        "source": "contractual_installments_after_verified_disbursement",
    }

@router.get("/members/{member_id}/consolidated-statement")
def get_member_consolidated_statement(
    member_id: int,
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    membership: Membership = Depends(active_membership),
    db: Session = Depends(get_db),
):
    """Combine member savings/share activity with current loan balances and schedules."""
    _require_permission(membership, "read")
    member = _member_for_membership(db, membership, member_id)
    if from_date and to_date and from_date > to_date:
        raise HTTPException(422, "Statement start date must not be after its end date")
    start_at = datetime.combine(from_date, datetime.min.time(), tzinfo=timezone.utc) if from_date else None
    end_exclusive = (
        datetime.combine(to_date + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc)
        if to_date else None
    )
    ledger_query = db.query(SaccoLedgerEntry).filter(
        SaccoLedgerEntry.organization_id == membership.organization_id,
        SaccoLedgerEntry.member_id == member.id,
    )
    opening = {"savings": Decimal("0.00"), "shares": Decimal("0.00")}
    if start_at:
        rows = ledger_query.filter(SaccoLedgerEntry.created_at < start_at).with_entities(
            SaccoLedgerEntry.account_type,
            func.coalesce(func.sum(SaccoLedgerEntry.signed_amount), 0),
        ).group_by(SaccoLedgerEntry.account_type).all()
        for account_type, amount in rows:
            opening[account_type] = Decimal(str(amount or "0")).quantize(Decimal("0.01"))
    period_query = ledger_query
    if start_at:
        period_query = period_query.filter(SaccoLedgerEntry.created_at >= start_at)
    if end_exclusive:
        period_query = period_query.filter(SaccoLedgerEntry.created_at < end_exclusive)
    period_totals = period_query.with_entities(
        SaccoLedgerEntry.account_type,
        func.coalesce(func.sum(SaccoLedgerEntry.signed_amount), 0),
    ).group_by(SaccoLedgerEntry.account_type).all()
    closing = dict(opening)
    for account_type, amount in period_totals:
        closing[account_type] += Decimal(str(amount or "0")).quantize(Decimal("0.01"))
    ledger_entries = period_query.order_by(
        SaccoLedgerEntry.created_at.asc(), SaccoLedgerEntry.id.asc()
    ).limit(5001).all()
    truncated = len(ledger_entries) > 5000
    ledger_entries = ledger_entries[:5000]

    loan_apps = _application_query(db, membership).filter(
        SaccoLoanApplication.member_id == member.id,
        SaccoLoanApplication.status.in_(("active", "settled")),
    ).order_by(SaccoLoanApplication.created_at.asc(), SaccoLoanApplication.id.asc()).all()
    loans = []
    totals = {
        "principal_outstanding": Decimal("0.00"),
        "interest_outstanding": Decimal("0.00"),
        "scheduled_total_outstanding": Decimal("0.00"),
        "overdue_amount": Decimal("0.00"),
    }
    for application in loan_apps:
        balance = _loan_balance_values(db, membership, application)
        for key in totals:
            totals[key] += Decimal(balance[key])
        schedule = db.query(SaccoLoanInstallment).filter_by(
            organization_id=membership.organization_id,
            application_id=application.id,
        ).order_by(SaccoLoanInstallment.installment_number.asc()).all()
        loans.append({
            "application": _application_out(application),
            "balance": balance,
            "schedule": [_installment_out(row) for row in schedule],
        })
    organization = db.get(Organization, membership.organization_id)
    if not organization:
        raise HTTPException(404, "Organization not found")
    return {
        "member": {
            "id": member.id, "member_number": member.member_number,
            "full_name": member.full_name, "branch_id": member.branch_id,
        },
        "currency": organization.currency,
        "period": {
            "from": from_date.isoformat() if from_date else None,
            "to": to_date.isoformat() if to_date else None,
        },
        "savings_and_shares": {
            "opening_balances": {key: format(value, ".2f") for key, value in opening.items()},
            "closing_balances": {key: format(value, ".2f") for key, value in closing.items()},
            "entries": [{
                "ledger_entry_id": row.id, "date": row.created_at.isoformat(),
                "account_type": row.account_type, "signed_amount": format(row.signed_amount, ".2f"),
                "currency": row.currency, "reference": row.reference,
            } for row in ledger_entries],
            "entry_count": len(ledger_entries), "truncated": truncated,
        },
        "loans": loans,
        "loan_totals": {key: format(value, ".2f") for key, value in totals.items()},
        "loan_count": len(loans),
        "loan_balance_basis": "current_verified_loan_subledger_not_historical_period_balance",
    }

