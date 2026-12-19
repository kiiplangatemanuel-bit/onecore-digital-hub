import hashlib
import logging
import secrets
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.models import AuditEvent, Branch, EmailVerification, HealthcareRoleAssignment, Membership, Organization, OrganizationInvitation, PasswordResetToken, PortalAuthorizationCode, PortalWorkflowRecord, User, Record, SchoolLearner
from app.core.identity_models import IdentityEmailDelivery, UserSession
from app.core.platform_catalog_models import PlatformModule, PlatformProduct
from app.core.platform_solution_models import PlatformCommercialPackage
from app.core.platform_commerce_models import OrganizationRegistrationOrder, OrganizationSubscription, SubscriptionPlan
from app.core.platform_product_models import TenantProductProfile
from app.core.schemas import ApplicantRegistrationIn, EmailVerificationIn, OrganizationRegistrationIn, PasswordResetRequestIn, PasswordResetConfirmIn
from app.core.security import hash_password, set_verified_organization_context, set_verified_user_context
from app.services.identity_email import queue_password_reset_email, queue_verification_email, queue_organization_registration_email
from app.services.registration_plans import _price, _bos_explicit_price, BOS_REQUIRED_CAPABILITIES, build_registration_plans, build_bos_packages
from app.api.public_catalog import _commercial_catalogue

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
    set_verified_organization_context(db, invitation.organization_id)
    if invitation.role == "school_student":
        if invitation.learner_id is None:
            raise HTTPException(409, "Student invitation has no learner link.")
        learner = db.query(SchoolLearner).filter_by(
            id=invitation.learner_id,
            organization_id=invitation.organization_id,
        ).with_for_update().first()
        if not learner or learner.status not in {"active", "enrolled"}:
            raise HTTPException(409, "The invited learner is no longer active.")
        if learner.user_id is not None:
            raise HTTPException(409, "The learner is already linked to a student account.")
    elif invitation.learner_id is not None:
        raise HTTPException(409, "Only student invitations may include a learner link.")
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
            profile = db.query(TenantProductProfile).filter_by(
                organization_id=invitation.organization_id
            ).first()
            if not profile:
                raise HTTPException(403, "Organization administrator access must be provisioned by an authorized platform administrator.")
        db.add(Membership(user_id=user.id, organization_id=invitation.organization_id,
            role=invitation.role, branch_scope=invitation.branch_scope, is_active=True))
        if invitation.role == "org_admin" and profile.product_key == "onecore-healthcare":
            set_verified_organization_context(db, invitation.organization_id)
            db.add(HealthcareRoleAssignment(
                organization_id=invitation.organization_id,
                user_id=user.id,
                branch_id=None,
                scope_key="*",
                role="healthcare_admin",
                is_active=True,
                assigned_by=invitation.created_by,
            ))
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
    """Retired public self-service signup; OneCore provisions customer organisations."""
    raise HTTPException(
        status_code=403,
        detail="Customer organisations are provisioned by OneCore after consultation and quotation. Contact OneCore to begin onboarding.",
    )
    email = str(payload.email).strip().lower()
    if db.query(User).filter(func.lower(User.email) == email).first():
        raise HTTPException(409, "An account with this email already exists. Sign in or contact support.")
    if db.query(Organization).filter(Organization.slug == payload.organization_slug).first():
        raise HTTPException(409, "Organization URL is already in use. Choose another slug.")
    plan_discount = Decimal("0")
    selected_plan = None
    if payload.plan_code:
        catalogue_rows = (db.query(PlatformModule, PlatformProduct)
            .join(PlatformProduct, PlatformProduct.id == PlatformModule.product_id)
            .filter(PlatformModule.status == "active", PlatformProduct.status == "active").all())
        eligible = []
        for module, product in catalogue_rows:
            metadata = module.metadata_json if isinstance(module.metadata_json, dict) else {}
            configured_pricing = metadata.get("registration_pricing")
            if isinstance(configured_pricing, dict) and configured_pricing.get("enabled") is False:
                continue
            pricing = configured_pricing if isinstance(configured_pricing, dict) else {}
            monthly, annual = _price(module, pricing, "monthly"), _price(module, pricing, "annual")
            if monthly is None or annual is None or monthly <= 0 or annual <= 0:
                continue
            deps = module.dependencies if isinstance(module.dependencies, list) else []
            eligible.append((module, product, monthly, annual, [str(value) for value in deps]))
        if payload.plan_code in {"starter", "custom", "enterprise"}:
            (catalogue_categories, capability_map, _capability_names, category_pricing,
             category_settings, starter_categories, enterprise_categories, package_discounts) = _commercial_catalogue(db)
            category_names = {row.category_key: row.name for row in catalogue_categories}
            try:
                package_options = build_bos_packages(
                    eligible, selected_categories=payload.solution_categories,
                    category_pricing=category_pricing, category_settings=category_settings,
                    category_capabilities=capability_map, category_names=category_names,
                    starter_categories=starter_categories, enterprise_categories=enterprise_categories,
                    enterprise_discount_percent=package_discounts.get("enterprise", 10),
                    category_required_capabilities=BOS_REQUIRED_CAPABILITIES,
                )
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc
        else:
            package_options = build_registration_plans(eligible)
        selected_plan = next((item for item in package_options if item["code"] == payload.plan_code), None)
        if not selected_plan:
            raise HTTPException(422, "This package is not currently available for the selected solutions. Refresh the catalogue or contact OneCore.")
        requested_keys = list(selected_plan["module_keys"])
        selected_categories = list(selected_plan.get("solution_categories", []))
        plan_discount = Decimal(str(selected_plan["discount_percent"])) / Decimal("100")
        plan_name = selected_plan["name"]
    else:
        requested_keys = list(dict.fromkeys(payload.module_keys))
        selected_categories = list(payload.solution_categories)
        plan_name = "Custom OneCore module subscription"
    if not requested_keys:
        raise HTTPException(422, "Choose a registration plan to continue.")
    rows = (db.query(PlatformModule, PlatformProduct)
        .join(PlatformProduct, PlatformProduct.id == PlatformModule.product_id)
        .filter(PlatformModule.module_key.in_(requested_keys),
                PlatformModule.status == "active", PlatformProduct.status == "active").all())
    by_key = {module.module_key: (module, product) for module, product in rows}
    if set(requested_keys) != set(by_key):
        raise HTTPException(422, "One or more selected modules are no longer available. Refresh the catalogue.")
    selected_set = set(requested_keys)
    for key in requested_keys:
        module, _product = by_key[key]
        missing_dependencies = set(module.dependencies or []) - selected_set
        if missing_dependencies:
            raise HTTPException(422, f"{module.name} requires these additional modules: {', '.join(sorted(missing_dependencies))}.")
    pricing_snapshot = {}
    total = Decimal("0.00")
    for key in requested_keys:
        module, product = by_key[key]
        metadata = module.metadata_json if isinstance(module.metadata_json, dict) else {}
        configured_pricing = metadata.get("registration_pricing")
        if isinstance(configured_pricing, dict) and configured_pricing.get("enabled") is False:
            raise HTTPException(422, f"{module.name} is not currently available for online registration.")
        pricing = configured_pricing if isinstance(configured_pricing, dict) else {}
        module_category = next(
            (category for category, keys in capability_map.items() if key in keys),
            None,
        ) if selected_plan and payload.plan_code in {"starter", "custom", "enterprise"} else None
        category_priced = bool(
            module_category and module_category in selected_categories
            and isinstance(category_pricing.get(module_category), dict)
            and category_pricing[module_category].get("enabled") is True
        ) if selected_plan and payload.plan_code in {"starter", "custom", "enterprise"} else False
        try:
            amount = Decimal("0") if category_priced else (
                _bos_explicit_price(pricing, payload.billing_interval)
                if selected_plan and payload.plan_code in {"starter", "custom", "enterprise"}
                else _price(module, pricing, payload.billing_interval)
            )
            currency = str(
                category_pricing.get(module_category, {}).get("currency")
                if category_priced else pricing.get("currency") or "KES"
            ).upper()
            if currency != "KES" or (not category_priced and (
                amount is None or not amount.is_finite() or amount <= 0
                or amount != amount.quantize(Decimal("1"))
            )):
                raise ValueError()
        except Exception:
            raise HTTPException(422, f"Pricing for {module.name} is incomplete. Contact OneCore.")
        total += amount
        pricing_snapshot[key] = {
            "module_name": module.name, "product_key": product.product_key,
            "product_name": product.name,
            "amount": "0" if category_priced else str(amount),
            "reference_amount": "0" if category_priced else str(amount),
            "pricing_basis": "included_in_solution_category" if category_priced else "capability",
            "solution_category": module_category,
            "currency": currency,
        }
    if selected_plan and payload.plan_code in {"starter", "custom", "enterprise"}:
        total = Decimal(str(selected_plan["annual_amount" if payload.billing_interval == "annual" else "monthly_amount"]))
    else:
        total = (total * (Decimal("1") - plan_discount)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    if selected_plan and payload.plan_code in {"starter", "custom", "enterprise"}:
        package_version = db.query(PlatformCommercialPackage).filter_by(
            package_code=payload.plan_code, status="active"
        ).order_by(PlatformCommercialPackage.version.desc()).first()
        pricing_snapshot["_commercial_snapshot"] = {
            "package_code": payload.plan_code,
            "package_version": package_version.version if package_version else None,
            "solution_categories": sorted(selected_categories),
            "category_prices": {
                key: {
                    "version": value.get("version"),
                    "monthly_amount": str(value.get("monthly_amount")),
                    "annual_amount": str(value.get("annual_amount")),
                    "currency": str(value.get("currency") or "KES"),
                }
                for key, value in category_pricing.items()
                if key in selected_categories or key in selected_plan.get("solution_categories", [])
            },
            "discount_percent": int(selected_plan.get("discount_percent", 0)),
            "quoted_total": str(total),
            "currency": "KES",
        }
    if total <= 0 or total != total.quantize(Decimal("1")):
        raise HTTPException(422, "The selected module total is invalid for M-Pesa.")
    now = datetime.now(timezone.utc)
    payment_token = secrets.token_urlsafe(36)
    payment_token_hash = _token_hash(payment_token)
    verification_token = secrets.token_urlsafe(36)
    verification_token_hash = _token_hash(verification_token)
    user = User(email=email, full_name=payload.full_name.strip(), phone=payload.phone.strip(),
        password_hash=hash_password(payload.password), is_active=False, platform_role="customer")
    organization = Organization(name=payload.organization_name.strip(), slug=payload.organization_slug,
        industry=payload.industry, country=payload.country, currency="KES",
        timezone=payload.timezone, is_active=False)
    try:
        db.add(user)
        db.add(organization)
        db.flush()
        organization.owner_user_id = user.id
        db.flush()
        set_verified_user_context(db, user.id)
        db.add(Membership(user_id=user.id, organization_id=organization.id,
            role="org_admin", branch_scope="*", is_active=True))
        db.add(Record(
            organization_id=organization.id, module_key="customer-admin",
            record_type="company_verification", branch_id=None, created_by=user.id,
            data={"registration_number": payload.company_registration_number.strip(),
                  "legal_name": organization.name, "country": organization.country,
                  "status": "pending_review", "submitted_at": now.isoformat()},
        ))
        price_signature = "|".join(
            f"{key}:{pricing_snapshot[key]['amount']}" for key in sorted(requested_keys)
        ) + f"|{payload.billing_interval}|{payload.plan_code or 'custom'}|discount:{plan_discount}|solutions:{','.join(sorted(selected_categories))}|total:{total}"
        plan_code = f"signup-{payload.billing_interval}-{_token_hash(price_signature)[:24]}"
        plan = db.query(SubscriptionPlan).filter_by(code=plan_code).first()
        if not plan:
            plan = SubscriptionPlan(code=plan_code,
                name=plan_name,
                description=f"{plan_name} plan purchased during organization registration.",
                amount=total, currency="KES", interval=payload.billing_interval,
                entitlements={"modules": sorted(requested_keys), "solution_categories": sorted(selected_categories)}, is_active=True)
            db.add(plan)
            db.flush()
        subscription = OrganizationSubscription(organization_id=organization.id, plan_id=plan.id,
            status="pending_payment", amount=total, currency="KES",
            billing_interval=payload.billing_interval, auto_renew=False, created_by=user.id)
        db.add(subscription)
        db.flush()
        order = OrganizationRegistrationOrder(organization_id=organization.id, user_id=user.id,
            subscription_id=subscription.id, module_keys=requested_keys,
            billing_interval=payload.billing_interval, amount=total, currency="KES",
            pricing_snapshot=pricing_snapshot, payment_token_hash=payment_token_hash,
            payment_status="pending", expires_at=now + timedelta(hours=48))
        db.add(order)
        verification_expires_at = now + timedelta(hours=48)
        db.add(EmailVerification(user_id=user.id, token_hash=verification_token_hash,
            expires_at=verification_expires_at))
        queue_organization_registration_email(db, user_id=user.id, email=email,
            full_name=user.full_name, payment_token=payment_token, amount=str(total),
            currency="KES", interval=payload.billing_interval,
            expires_at=now + timedelta(hours=48))
        queue_verification_email(db, user_id=user.id, email=email, full_name=user.full_name,
            token=verification_token, token_hash=verification_token_hash,
            expires_at=verification_expires_at, validity_hours=48)
        db.add(AuditEvent(actor_user_id=user.id, organization_id=organization.id,
            action="organization.registration.requested", resource_type="organization",
            resource_id=str(organization.id),
            detail=f"solutions={','.join(selected_categories)};modules={','.join(requested_keys)};interval={payload.billing_interval};amount={total};currency=KES"))
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "An account or organization with these details already exists.")
    except RuntimeError as exc:
        db.rollback()
        raise HTTPException(503, "Transactional email is not configured. Please try again later.") from exc
    payment_url = f"{settings.public_site_url.rstrip(chr(47))}/complete-registration?token={payment_token}"
    return {"status": "payment_required",
        "message": "Your business account request is ready. Continue to payment and approve the M-Pesa prompt sent to your registered phone.",
        "payment_url": payment_url,
        "organization": {"name": organization.name, "slug": organization.slug},
        "amount": str(total), "currency": "KES", "billing_interval": payload.billing_interval}




class OrganizationRegistrationRecoveryIn(BaseModel):
    email: EmailStr
    organization_slug: str = Field(min_length=2, max_length=120, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


@router.post("/registration/recover", status_code=202)
def recover_organization_registration(payload: OrganizationRegistrationRecoveryIn, db: Session = Depends(get_db)):
    """Resend safe verification/payment links for an existing incomplete signup; never create another tenant."""
    generic = {
        "status": "accepted",
        "message": "If an incomplete registration matches those details, recovery instructions will be sent to its registered email.",
    }
    email = str(payload.email).strip().lower()
    organization = db.query(Organization).filter_by(slug=payload.organization_slug).first()
    if not organization or organization.is_active:
        return generic
    user = db.query(User).filter(
        func.lower(User.email) == email,
        User.id == organization.owner_user_id,
        User.is_active.is_(False),
    ).first()
    if not user:
        return generic
    set_verified_user_context(db, user.id)
    order = db.query(OrganizationRegistrationOrder).filter_by(
        organization_id=organization.id, user_id=user.id
    ).with_for_update().first()
    if not order:
        return generic
    now = datetime.now(timezone.utc)
    recent_recoveries = db.query(AuditEvent).filter(
        AuditEvent.actor_user_id == user.id,
        AuditEvent.action == "organization.registration.recovery_requested",
        AuditEvent.created_at >= now - timedelta(hours=1),
    ).count()
    if recent_recoveries >= 3:
        db.rollback()
        return generic
    verification = db.query(EmailVerification).filter_by(
        user_id=user.id
    ).order_by(EmailVerification.id.desc()).first()
    email_verified = bool(verification and verification.consumed_at is not None)
    payment_token = None
    verification_token = None
    try:
        if not email_verified:
            verification_token = secrets.token_urlsafe(36)
            verification_hash = _token_hash(verification_token)
            db.query(EmailVerification).filter(
                EmailVerification.user_id == user.id,
                EmailVerification.consumed_at.is_(None),
            ).update({"consumed_at": now}, synchronize_session=False)
            db.add(EmailVerification(
                user_id=user.id, token_hash=verification_hash,
                expires_at=now + timedelta(hours=48),
            ))
            queue_verification_email(
                db, user_id=user.id, email=email, full_name=user.full_name,
                token=verification_token, token_hash=verification_hash,
                expires_at=now + timedelta(hours=48), validity_hours=48,
            )
        if order.payment_status in {"pending", "failed", "expired"}:
            payment_token = secrets.token_urlsafe(36)
            order.payment_token_hash = _token_hash(payment_token)
            order.payment_status = "pending"
            order.result_description = "Registration payment link reissued."
            order.expires_at = now + timedelta(hours=48)
            order.checkout_request_id = None
            order.merchant_request_id = ""
            order.callback_token_hash = None
            order.phone_number = ""
            queue_organization_registration_email(
                db, user_id=user.id, email=email, full_name=user.full_name,
                payment_token=payment_token, amount=str(order.amount),
                currency=order.currency, interval=order.billing_interval,
                expires_at=order.expires_at,
            )
        elif order.payment_status in {"initiating", "pending_provider", "exception"}:
            db.rollback()
            return generic
        elif order.payment_status != "paid":
            db.rollback()
            return generic
        db.add(AuditEvent(
            actor_user_id=user.id, organization_id=organization.id,
            action="organization.registration.recovery_requested",
            resource_type="organization_registration_order", resource_id=str(order.id),
            detail=f"email_verification_resent={bool(verification_token)};payment_link_resent={bool(payment_token)}",
        ))
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("Organization registration recovery failed for organization_id=%s", organization.id)
        raise HTTPException(503, "Registration recovery is temporarily unavailable. Please try again later.")
    return generic


class CompletePlatformStaffInvitationIn(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    full_name: str = Field(min_length=2, max_length=180)
    password: str = Field(min_length=12, max_length=128)


@router.post("/complete-platform-staff-invitation")
def complete_platform_staff_invitation(
    payload: CompletePlatformStaffInvitationIn,
    db: Session = Depends(get_db),
):
    """Verify the invited address and activate a pre-authorized platform staff account."""
    if not any(char.isalpha() for char in payload.password) or not any(char.isdigit() for char in payload.password):
        raise HTTPException(422, "Password must contain at least one letter and one number.")
    invitation_hash = _token_hash(payload.token)
    # Set the token-scoped context before querying EmailVerification. This is
    # required when FORCE ROW LEVEL SECURITY is enabled on the identity table.
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(
            text("SELECT set_config('app.invitation_token_hash', :token_hash, true)"),
            {"token_hash": invitation_hash},
        )
    verification = db.query(EmailVerification).filter_by(
        token_hash=invitation_hash
    ).with_for_update().first()
    if not verification or verification.consumed_at is not None:
        raise HTTPException(400, "Staff invitation is invalid or has already been used.")
    expires_at = verification.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= datetime.now(timezone.utc):
        raise HTTPException(400, "Staff invitation has expired. Ask the Superadmin to send a new invitation.")
    account = db.get(User, verification.user_id)
    if not account or account.is_active or account.platform_role in {"customer", "root_superadmin"}:
        raise HTTPException(409, "This invitation is not for a pending platform staff account.")
    from app.core.security import PLATFORM_ROLE_PERMISSIONS
    if account.platform_role not in PLATFORM_ROLE_PERMISSIONS:
        raise HTTPException(409, "The assigned platform role is no longer valid.")
    set_verified_user_context(db, account.id)
    account.full_name = payload.full_name.strip()
    account.password_hash = hash_password(payload.password)
    account.is_active = True
    account.auth_version = (account.auth_version or 0) + 1
    verification.consumed_at = datetime.now(timezone.utc)
    db.add(AuditEvent(
        actor_user_id=account.id,
        action="platform.staff_invitation.accepted",
        resource_type="user",
        resource_id=str(account.id),
        detail=f"email={account.email};role={account.platform_role}",
    ))
    db.commit()
    return {
        "status": "verified",
        "message": "Your OneCore staff account is verified and ready. Sign in through the Staff Portal.",
        "staff_login_url": "/staffs/login",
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
    membership = db.query(Membership).filter_by(user_id=user.id, is_active=True).first()
    organization = db.get(Organization, membership.organization_id) if membership else None
    registration_order = (
        db.query(OrganizationRegistrationOrder).filter_by(organization_id=organization.id).first()
        if organization else None
    )
    # Business registrations stay disabled until both email verification and M-Pesa settlement complete.
    payment_complete = bool(not registration_order or registration_order.payment_status == "paid")
    company_review = (
        db.query(Record).filter_by(
            organization_id=organization.id, module_key="customer-admin",
            record_type="company_verification", branch_id=None,
        ).order_by(Record.id.desc()).first()
        if organization else None
    )
    company_verified = bool(not registration_order or (company_review and (company_review.data or {}).get("status") == "verified"))
    if organization and registration_order and payment_complete and company_verified:
        organization.is_active = True
    user.is_active = bool(not organization or (organization.is_active and payment_complete and company_verified))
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
    db.add(AuditEvent(
        actor_user_id=user.id,
        organization_id=membership.organization_id if membership else None,
        action="account.email_verified", resource_type="user", resource_id=str(user.id),
    ))
    db.commit()
    if user.is_active:
        return {"status": "verified", "message": "Email verified. You can now sign in to OneCore."}
    return {"status": "verified_activation_pending", "message": "Email verified. Your business account will be activated after M-Pesa settlement and company registration review are complete."}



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
