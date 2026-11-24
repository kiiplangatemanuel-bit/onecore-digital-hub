"""Effective workspace access: subscription modules intersected with membership role and branch scope.

This endpoint is the UI's source of truth. It does not replace endpoint-level
authorization; business APIs must continue enforcing their own permissions.
"""
from datetime import date, datetime, timedelta, timezone
import re
import uuid
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import AccountingFiscalPeriod, AuditEvent, Branch, Organization, Record, User
from app.core.platform_commerce_models import OrganizationSubscription, SubscriptionPlan
from app.core.platform_catalog_models import PlatformModule
from app.core.module_registry import grouped_module_catalog, missing_module_dependencies
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.core.authorization import ALL_TENANT_MODULES, ROLE_PERMISSIONS, branch_scope_ids, has_effective_permission
from app.core.tenancy import _has_active_module_entitlement

router = APIRouter(prefix="/api/v1/workspace", tags=["workspace access"])

ALWAYS_AVAILABLE = {"support", "customer-admin"}
PLATFORM_ROLES = {"root_superadmin", "platform_admin"}


def _entitled_modules(entitlements: dict | None) -> set[str]:
    """Read an explicit module allow-list; absent/invalid lists fail closed."""
    value = (entitlements or {}).get("modules", (entitlements or {}).get("module_keys"))
    if value == "*":
        return set(ALL_TENANT_MODULES)
    if isinstance(value, dict):
        return {str(key).strip().lower() for key, enabled in value.items() if enabled is True}
    if isinstance(value, list):
        return {str(item).strip().lower() for item in value if isinstance(item, str) and item.strip()}
    return set()


def _active_subscription(db: Session, organization_id: int):
    """Use the shared tenant lifecycle decision for workspace capability discovery."""
    from app.services.organization_access import resolve_organization_access
    state = resolve_organization_access(db, organization_id)
    if not state["allowed"]:
        return None, None
    return state["subscription"], state["plan"]



class OrganizationProfileUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    industry: str | None = Field(default=None, min_length=2, max_length=100)
    country: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    timezone: str | None = Field(default=None, min_length=1, max_length=80)
    mfa_required: bool | None = None

    @field_validator("name", "industry", "country", "currency", "timezone", mode="before")
    @classmethod
    def normalize_profile_strings(cls, value):
        if value is None:
            return value
        if not isinstance(value, str):
            raise ValueError("Organization profile fields must be strings")
        value = value.strip()
        if not value:
            raise ValueError("Organization profile fields cannot be blank")
        return value

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value):
        if value is None:
            return value
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("Timezone must be a valid IANA timezone") from exc
        return value


@router.get("/organization")
def get_organization_profile(membership=Depends(active_membership), db: Session = Depends(get_db)):
    _require_org_admin(membership)
    organization = db.get(Organization, membership.organization_id)
    if organization is None or not organization.is_active:
        raise HTTPException(404, "Organization not found")
    return {
        "id": organization.id, "name": organization.name, "slug": organization.slug,
        "industry": organization.industry, "country": organization.country,
        "currency": organization.currency, "timezone": organization.timezone,
        "mfa_required": bool(organization.mfa_required),
        "created_at": organization.created_at.isoformat(),
    }


@router.put("/organization")
def update_organization_profile(
    payload: OrganizationProfileUpdateIn,
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    _require_org_admin(membership)
    organization = db.query(Organization).filter_by(
        id=membership.organization_id, is_active=True
    ).with_for_update().first()
    if organization is None:
        raise HTTPException(404, "Organization not found")
    changes = payload.model_dump(exclude_unset=True, exclude_none=True)
    if not changes:
        raise HTTPException(422, "Provide at least one organization profile field to update")
    before = {key: getattr(organization, key) for key in changes}
    for key, value in changes.items():
        setattr(organization, key, value.strip() if isinstance(value, str) else value)
    db.flush()
    after = {key: getattr(organization, key) for key in changes}
    changed = {key: {"from": before[key], "to": after[key]} for key in changes if before[key] != after[key]}
    if changed:
        db.add(AuditEvent(
            actor_user_id=user.id, organization_id=organization.id,
            action="workspace.organization_security_setting_updated" if "mfa_required" in changed else "workspace.organization_profile_updated",
            resource_type="organization", resource_id=str(organization.id),
            detail=str(changed),
        ))
    db.commit()
    db.refresh(organization)
    return {
        "id": organization.id, "name": organization.name, "slug": organization.slug,
        "industry": organization.industry, "country": organization.country,
        "currency": organization.currency, "timezone": organization.timezone,
        "mfa_required": bool(organization.mfa_required),
        "updated": bool(changed),
    }


class OrganizationFirstLoginSetupIn(BaseModel):
    branch_id: str | None = Field(default=None, min_length=1, max_length=80)
    branch_code: str = Field(min_length=2, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    branch_name: str = Field(min_length=2, max_length=180)
    branch_address: str = Field(default="", max_length=500)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    timezone: str = Field(min_length=1, max_length=80)
    financial_year_start_month: int = Field(ge=1, le=12)
    financial_year_start_day: int = Field(ge=1, le=31)
    departments: list[str] = Field(default_factory=list, max_length=30)
    mfa_required: bool = False


@router.get("/setup")
def get_organization_first_login_setup(
    membership=Depends(active_membership), db: Session = Depends(get_db),
):
    _require_org_admin(membership)
    setup = db.query(Record).filter_by(
        organization_id=membership.organization_id, module_key="customer-admin",
        record_type="organization_setup", branch_id=None,
    ).order_by(Record.id.desc()).first()
    provisioning = db.query(Record).filter_by(
        organization_id=membership.organization_id, module_key="customer-admin",
        record_type="organization_provisioning", branch_id=None,
    ).order_by(Record.id.asc()).first()
    branches = db.query(Branch).filter_by(
        organization_id=membership.organization_id, is_active=True
    ).order_by(Branch.created_at.asc()).all()
    departments = db.query(Record).filter_by(
        organization_id=membership.organization_id, module_key="hr",
        record_type="department",
    ).order_by(Record.id.asc()).all()
    organization = db.get(Organization, membership.organization_id)
    settings = setup.data or {} if setup else {}
    provisioned_branch_id = (provisioning.data or {}).get("default_branch_id") if provisioning else None
    now = datetime.now(timezone.utc)
    current_fiscal_period = db.query(AccountingFiscalPeriod).filter(
        AccountingFiscalPeriod.organization_id == membership.organization_id,
        AccountingFiscalPeriod.status == "open",
        AccountingFiscalPeriod.start_date <= now,
        AccountingFiscalPeriod.end_date >= now,
    ).order_by(AccountingFiscalPeriod.start_date.desc()).first()
    from app.services.organization_onboarding import organization_onboarding_readiness
    readiness = organization_onboarding_readiness(db, membership.organization_id)
    return {
        "completed": bool(readiness["ready"]), 
        "onboarding_readiness": readiness,
        "settings": settings,
        "provisioned_default_branch_id": provisioned_branch_id,
        "fiscal_period": ({
            "id": current_fiscal_period.id, "code": current_fiscal_period.code,
            "start_date": current_fiscal_period.start_date.date().isoformat(),
            "end_date": current_fiscal_period.end_date.date().isoformat(),
        } if current_fiscal_period else None),
        "organization": {
            "currency": organization.currency, "timezone": organization.timezone,
            "mfa_required": bool(organization.mfa_required),
        },
        "branches": [{"id": item.id, "code": item.code, "name": item.name, "address": item.address} for item in branches],
        "departments": [{"id": item.id, "name": (item.data or {}).get("name"), "code": (item.data or {}).get("code")} for item in departments],
    }


@router.put("/setup")
def save_organization_first_login_setup(
    payload: OrganizationFirstLoginSetupIn,
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Save initial tenant configuration atomically and reuse the provisioned branch."""
    _require_org_admin(membership)
    from app.services.organization_onboarding import organization_onboarding_readiness
    readiness = organization_onboarding_readiness(db, membership.organization_id)
    blocking_gates = [key for key in readiness["missing_gates"] if key != "first_login_setup_saved"]
    if blocking_gates:
        raise HTTPException(
            409,
            detail={
                "code": "ORGANIZATION_PROVISIONING_INCOMPLETE",
                "message": "Complete organisation activation and provisioning before first-login setup.",
                "missing_gates": blocking_gates,
                "missing_categories": readiness["missing_categories"],
            },
        )
    try:
        ZoneInfo(payload.timezone)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise HTTPException(422, "Timezone must be a valid IANA timezone") from exc
    import calendar
    if payload.financial_year_start_day > calendar.monthrange(2024, payload.financial_year_start_month)[1]:
        raise HTTPException(422, "Financial year start day is invalid for the selected month")
    local_today = datetime.now(ZoneInfo(payload.timezone)).date()
    configured_start = (payload.financial_year_start_month, payload.financial_year_start_day)
    fiscal_start_year = local_today.year if configured_start <= (local_today.month, local_today.day) else local_today.year - 1

    def fiscal_anniversary(year: int) -> date:
        day = min(payload.financial_year_start_day, calendar.monthrange(year, payload.financial_year_start_month)[1])
        return date(year, payload.financial_year_start_month, day)

    fiscal_start = fiscal_anniversary(fiscal_start_year)
    next_fiscal_start = fiscal_anniversary(fiscal_start_year + 1)
    fiscal_end = next_fiscal_start - timedelta(days=1)
    fiscal_code = f"FY{fiscal_start.year}-{next_fiscal_start.year}"
    normalized_departments = []
    seen = set()
    for name in payload.departments:
        clean = name.strip()
        if len(clean) < 2:
            raise HTTPException(422, "Department names must contain at least two characters")
        code = re.sub(r"[^A-Za-z0-9]+", "-", clean).strip("-").upper()[:30]
        if not code or code in seen:
            raise HTTPException(422, "Department names must produce unique department codes")
        seen.add(code)
        normalized_departments.append((clean, code))

    organization = db.query(Organization).filter_by(
        id=membership.organization_id, is_active=True
    ).with_for_update().first()
    if not organization:
        raise HTTPException(404, "Organization not found")

    fiscal_start_at = datetime.combine(fiscal_start, datetime.min.time(), tzinfo=timezone.utc)
    fiscal_end_at = datetime.combine(fiscal_end, datetime.max.time(), tzinfo=timezone.utc)
    coded_period = db.query(AccountingFiscalPeriod).filter_by(
        organization_id=organization.id, code=fiscal_code
    ).with_for_update().first()
    if coded_period and (
        (coded_period.start_date.replace(tzinfo=timezone.utc) if coded_period.start_date.tzinfo is None else coded_period.start_date) != fiscal_start_at
        or (coded_period.end_date.replace(tzinfo=timezone.utc) if coded_period.end_date.tzinfo is None else coded_period.end_date) != fiscal_end_at
    ):
        raise HTTPException(409, "The configured fiscal-year code is already assigned to a different date range")
    matching_period = db.query(AccountingFiscalPeriod).filter(
        AccountingFiscalPeriod.organization_id == organization.id,
        AccountingFiscalPeriod.start_date == fiscal_start_at,
        AccountingFiscalPeriod.end_date == fiscal_end_at,
    ).with_for_update().first()
    if matching_period:
        if matching_period.status != "open":
            raise HTTPException(409, "The configured financial year already exists but is not open")
        fiscal_period = matching_period
        fiscal_period_action = "reused"
    else:
        overlapping_period = db.query(AccountingFiscalPeriod).filter(
            AccountingFiscalPeriod.organization_id == organization.id,
            AccountingFiscalPeriod.start_date <= fiscal_end_at,
            AccountingFiscalPeriod.end_date >= fiscal_start_at,
        ).with_for_update().first()
        if overlapping_period:
            raise HTTPException(
                409,
                "Existing accounting periods overlap the configured financial year. Resolve the period calendar before changing first-login financial-year settings.",
            )
        fiscal_period = AccountingFiscalPeriod(
            organization_id=organization.id,
            code=fiscal_code,
            start_date=fiscal_start_at,
            end_date=fiscal_end_at,
            status="open",
            created_by=user.id,
        )
        db.add(fiscal_period)
        db.flush()
        fiscal_period_action = "created"

    changed = (
        fiscal_period_action == "created"
        or organization.currency != payload.currency
        or organization.timezone != payload.timezone
        or bool(organization.mfa_required) != payload.mfa_required
    )
    organization.currency = payload.currency
    organization.timezone = payload.timezone
    organization.mfa_required = payload.mfa_required

    if payload.branch_id:
        branch = db.query(Branch).filter_by(
            id=payload.branch_id, organization_id=organization.id
        ).with_for_update().first()
        if branch is None:
            raise HTTPException(404, "Selected branch was not found in this organization")
        if not branch.is_active:
            raise HTTPException(409, "The selected default branch is inactive")
    else:
        branch = db.query(Branch).filter_by(
            organization_id=organization.id, code=payload.branch_code.strip()
        ).with_for_update().first()
        if branch is None:
            branch = Branch(
                id=str(uuid.uuid4()), organization_id=organization.id,
                code=payload.branch_code.strip(), name=payload.branch_name.strip(),
                address=payload.branch_address.strip(), is_active=True,
            )
            db.add(branch)
            db.flush()
            changed = True
        elif not branch.is_active:
            raise HTTPException(409, "The selected default branch code belongs to an inactive branch")
        else:
            branch_changes = (
                branch.name != payload.branch_name.strip()
                or (branch.address or "") != payload.branch_address.strip()
            )
            if branch_changes:
                branch.name = payload.branch_name.strip()
                branch.address = payload.branch_address.strip()
                changed = True

    existing_departments = db.query(Record).filter_by(
        organization_id=organization.id, module_key="hr", record_type="department"
    ).all()
    existing_codes = {(row.data or {}).get("code") for row in existing_departments}
    departments_created = 0
    for name, code in normalized_departments:
        if code in existing_codes:
            continue
        db.add(Record(
            organization_id=organization.id, module_key="hr", record_type="department",
            branch_id=branch.id, created_by=user.id,
            data={"name": name, "code": code, "description": "Created during OneCore first-login setup",
                  "manager_user_ids": [], "is_active": True},
        ))
        existing_codes.add(code)
        departments_created += 1
    if departments_created:
        changed = True

    setup = db.query(Record).filter_by(
        organization_id=organization.id, module_key="customer-admin",
        record_type="organization_setup", branch_id=None,
    ).with_for_update().first()
    candidate = {
        "completed": True,
        "financial_year_start_month": payload.financial_year_start_month,
        "financial_year_start_day": payload.financial_year_start_day,
        "default_branch_code": branch.code,
        "default_branch_id": branch.id,
        "departments": [{"name": name, "code": code} for name, code in normalized_departments],
    }
    previous = dict(setup.data or {}) if setup else {}
    previous_comparable = {key: value for key, value in previous.items() if key != "updated_at"}
    if previous_comparable != candidate:
        changed = True
    if changed:
        candidate["updated_at"] = datetime.now(timezone.utc).isoformat()
        if setup is None:
            setup = Record(
                organization_id=organization.id, module_key="customer-admin",
                record_type="organization_setup", branch_id=None, created_by=user.id,
                data=candidate,
            )
            db.add(setup)
        else:
            setup.data = candidate
        db.add(AuditEvent(
            actor_user_id=user.id, organization_id=organization.id,
            action="workspace.organization_first_login_setup_completed",
            resource_type="organization", resource_id=str(organization.id),
            detail=f"branch={branch.code};currency={organization.currency};financial_year={payload.financial_year_start_month:02d}-{payload.financial_year_start_day:02d};fiscal_period_id={fiscal_period.id};fiscal_period_action={fiscal_period_action};departments_created={departments_created};mfa_required={organization.mfa_required}",
        ))
    db.commit()
    readiness_after_save = organization_onboarding_readiness(db, organization.id)
    return {
        "completed": bool(readiness_after_save["ready"]),
        "onboarding_readiness": readiness_after_save,
        "updated": changed,
        "branch": {"id": branch.id, "code": branch.code, "name": branch.name},
        "currency": organization.currency,
        "timezone": organization.timezone,
        "financial_year_start_month": payload.financial_year_start_month,
        "financial_year_start_day": payload.financial_year_start_day,
        "fiscal_period": {"id": fiscal_period.id, "code": fiscal_period.code, "start_date": fiscal_start.isoformat(), "end_date": fiscal_end.isoformat(), "action": fiscal_period_action},
        "departments_created": departments_created,
        "mfa_required": organization.mfa_required,
    }


class ModuleActivationIn(BaseModel):
    modules: list[str] = Field(default_factory=list, max_length=100)


def _organization_module_activation(db: Session, organization_id: int, entitled: set[str]) -> set[str]:
    row = db.query(Record).filter_by(
        organization_id=organization_id, module_key="customer-admin",
        record_type="module_activation", branch_id=None,
    ).first()
    if row is None:
        return set(entitled)
    configured = (row.data or {}).get("enabled_modules", [])
    if not isinstance(configured, list):
        return set()
    return set(configured) & set(entitled)


def _role_administration_modules(role: str) -> set[str]:
    """Organization-wide administration screens belong only to org_admin."""
    if (role or "").lower() == "org_admin":
        return {"customer-admin", "permissions"}
    return set()


def _require_org_admin(membership):
    if (membership.role or "").lower() != "org_admin":
        raise HTTPException(403, "Organization administrator role required")


@router.get("/audit")
def get_organization_audit(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0, le=100000),
    action: str | None = Query(default=None, max_length=120),
    resource_type: str | None = Query(default=None, max_length=80),
    membership=Depends(active_membership),
    db: Session = Depends(get_db),
):
    _require_org_admin(membership)
    query = db.query(AuditEvent).filter_by(organization_id=membership.organization_id)
    if action:
        query = query.filter(AuditEvent.action == action.strip())
    if resource_type:
        query = query.filter(AuditEvent.resource_type == resource_type.strip())
    rows = query.order_by(AuditEvent.id.desc()).offset(offset).limit(limit).all()
    return [
        {
            "id": row.id, "actor_user_id": row.actor_user_id, "action": row.action,
            "resource_type": row.resource_type, "resource_id": row.resource_id,
            "detail": row.detail, "created_at": row.created_at.isoformat(),
        }
        for row in rows
    ]


@router.get("/modules/catalog")
def get_organization_module_catalog(
    membership=Depends(active_membership),
    db: Session = Depends(get_db),
):
    """Return canonical groups with independent entitlement, activation and user access flags."""
    entitled = {
        module for module in ALL_TENANT_MODULES
        if _has_active_module_entitlement(db, membership.organization_id, module)
    }
    enabled = _organization_module_activation(db, membership.organization_id, entitled)
    readable = {
        module for module in enabled
        if has_effective_permission(db, membership, module, "read")
    }
    platform_rows = db.query(PlatformModule).filter(
        PlatformModule.module_key.in_(list(ALL_TENANT_MODULES))
    ).all()
    platform_status = {row.module_key: row.status for row in platform_rows}
    return {
        "groups": grouped_module_catalog(entitled, enabled, readable, platform_status),
        "access_model": {
            "entitlement": "platform_subscription_or_superadmin_grant",
            "organization_activation": "organization_admin_configuration",
            "user_permission": "membership_role_and_individual_override",
            "module_activation_grants_user_access": False,
        },
    }


@router.get("/modules")
def list_organization_modules(membership=Depends(active_membership), db: Session = Depends(get_db)):
    _require_org_admin(membership)
    subscription, plan = _active_subscription(db, membership.organization_id)
    entitled = {
        module for module in ALL_TENANT_MODULES
        if _has_active_module_entitlement(db, membership.organization_id, module)
    }
    enabled = _organization_module_activation(db, membership.organization_id, entitled)
    return {
        "subscription_status": subscription.status if subscription else "no_active_subscription",
        "plan_code": plan.code if plan else None,
        "entitled_modules": sorted(entitled),
        "enabled_modules": sorted(enabled),
        "available_to_activate": sorted(entitled - enabled),
        "not_entitled": sorted(set(ALL_TENANT_MODULES) - entitled),
    }


@router.put("/modules")
def replace_organization_modules(payload: ModuleActivationIn, membership=Depends(active_membership),
                                 user: User = Depends(current_user), db: Session = Depends(get_db)):
    _require_org_admin(membership)
    normalized = [value.strip().lower() for value in payload.modules]
    if any(not value for value in normalized) or len(normalized) != len(set(normalized)):
        raise HTTPException(422, "Module keys must be non-empty and unique")
    subscription, plan = _active_subscription(db, membership.organization_id)
    entitled = {
        module for module in ALL_TENANT_MODULES
        if _has_active_module_entitlement(db, membership.organization_id, module)
    }
    requested = set(normalized)
    unsupported = requested - entitled
    if unsupported:
        raise HTTPException(403, f"Modules are not included in the active subscription: {', '.join(sorted(unsupported))}")
    missing_dependencies = missing_module_dependencies(requested)
    if missing_dependencies:
        raise HTTPException(422, f"Enable required shared modules first: {', '.join(sorted(missing_dependencies))}")
    # Serialize first-write and update operations per organization.
    db.query(Organization).filter_by(id=membership.organization_id).with_for_update().first()
    row = db.query(Record).filter_by(
        organization_id=membership.organization_id, module_key="customer-admin",
        record_type="module_activation", branch_id=None,
    ).with_for_update().first()
    if row is None:
        row = Record(organization_id=membership.organization_id, module_key="customer-admin",
                     record_type="module_activation", branch_id=None, created_by=user.id,
                     data={"enabled_modules": sorted(requested), "updated_by_user_id": user.id,
                           "updated_at": datetime.now(timezone.utc).isoformat()})
        db.add(row)
    else:
        row.data = {"enabled_modules": sorted(requested), "updated_by_user_id": user.id,
                    "updated_at": datetime.now(timezone.utc).isoformat()}
    db.flush()
    db.add(AuditEvent(actor_user_id=user.id, organization_id=membership.organization_id,
                      action="workspace.organization_modules_updated", resource_type="module_activation",
                      resource_id=str(row.id or "new"), detail=f"enabled={','.join(sorted(requested))}"))
    db.commit()
    return {"enabled_modules": sorted(requested), "entitled_modules": sorted(entitled), "updated": True}


@router.get("/access")
def workspace_access(
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    role = (membership.role or "").lower()
    subscription, plan = _active_subscription(db, membership.organization_id)
    entitlements = {
        module for module in ALL_TENANT_MODULES
        if _has_active_module_entitlement(db, membership.organization_id, module)
    }
    enabled_modules = _organization_module_activation(db, membership.organization_id, entitlements)
    allowed_modules = {
        module for module in ALL_TENANT_MODULES
        if module in enabled_modules and has_effective_permission(db, membership, module, "read")
    }
    allowed_modules.update(_role_administration_modules(role))
    allowed = sorted(allowed_modules | {"support"})

    if user.platform_role in PLATFORM_ROLES:
        allowed = sorted(set(allowed) | {"platform-admin"})

    branch_ids = branch_scope_ids(membership, include_selected=False)
    branch_query = db.query(Branch).filter_by(
        organization_id=membership.organization_id, is_active=True
    )
    if branch_ids is not None:
        branch_query = branch_query.filter(Branch.id.in_(branch_ids)) if branch_ids else branch_query.filter(False)
    branches = branch_query.order_by(Branch.name).all()

    from app.services.organization_access import resolve_organization_access
    lifecycle = resolve_organization_access(db, membership.organization_id)

    return {
        "organization_id": membership.organization_id,
        "membership_id": membership.id,
        "access_state": lifecycle["state"],
        "access_allowed": lifecycle["allowed"],
        "role": role,
        "platform_role": user.platform_role,
        "subscription": {
            "status": subscription.status if subscription else "no_active_subscription",
            "plan_code": plan.code if plan else None,
            "ends_at": subscription.ends_at.isoformat() if subscription and subscription.ends_at else None,
        },
        "modules": allowed,
        "module_count": len(allowed),
        "branch_scope": "*" if branch_ids is None else branch_ids,
        "branches": [{"id": item.id, "code": item.code, "name": item.name} for item in branches],
        "actions": sorted(ROLE_PERMISSIONS.get(role, set())),
        "workflow_actions": sorted(action for action in ("read", "create", "update", "manage") if "workflows" in allowed and has_effective_permission(db, membership, "workflows", action)),
        "policy": "subscription_entitlements_intersected_with_org_module_activation_role_and_member_permissions",
    }
