"""OneCore Superadmin Product & Client Management Centre APIs.

Provides authoritative product cataloguing, Education and Healthcare module
registries, product-scoped package/dependency validation, guided transactional
client provisioning, and post-provisioning module/package/lifecycle management.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import re
import secrets
from typing import Any, Literal
from uuid import uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import func
from sqlalchemy.orm import Session
from cryptography.fernet import Fernet

from app.core.authorization import ALL_TENANT_MODULES
from app.core.config import settings
from app.core.database import get_db
from app.core.education_academic_models import EducationAcademicYear, EducationSemester
from app.core.education_models import (
    EducationDepartment,
    EducationProgramme,
    EducationStudent,
)
from app.core.models import (
    AuditEvent,
    Branch,
    CustomDomain,
    HealthcareRoleAssignment,
    Membership,
    Organization,
    OrganizationInvitation,
    Record,
    SchoolClass,
    SchoolLearner,
    User,
)
from app.core.platform_catalog_models import TenantEntitlement
from app.core.platform_commerce_models import OrganizationSubscription, SubscriptionPlan
from app.core.platform_product_models import (
    ServicePackage,
    TenantProductProfile,
    TenantProvisioningJob,
)
from app.services.identity_email import queue_organization_invitation_email
from app.core.product_registry import (
    EDUCATION_MODULE_BY_KEY,
    EDUCATION_MODULE_GROUPS,
    EDUCATION_MODULES,
    HEALTHCARE_MODULE_BY_KEY,
    HEALTHCARE_INSTITUTION_TYPES,
    HEALTHCARE_MODULES,
    HEALTHCARE_MODULE_GROUPS,
    INSTITUTION_TYPE_BY_KEY,
    MANDATORY_EDUCATION_MODULES,
    PRODUCT_BY_KEY,
    PRODUCT_CATALOG,
    SERVICE_PACKAGE_DEFAULTS,
    derive_runtime_modules,
    healthcare_mandatory_modules,
    healthcare_runtime_modules,
    resolve_module_selection_with_dependencies,
    resolve_healthcare_module_selection,
    resolve_product_key,
    validate_healthcare_module_deactivation,
    validate_healthcare_module_selection,
    validate_education_module_selection,
    validate_module_deactivation,
)
from app.core.security import (
    current_user,
    platform_permissions_for_user,
    set_verified_organization_context,
    set_verified_user_context,
)

router = APIRouter(
    prefix="/api/v1/admin/platform/product-centre",
    tags=["platform product centre"],
)


def _require_product_centre_permission(permission: str):
    def _dependency(
        user: User = Depends(current_user),
        db: Session = Depends(get_db),
    ) -> User:
        grants = platform_permissions_for_user(user, db)
        if "*" in grants or permission in grants:
            return user
        set_verified_user_context(db, user.id)
        db.add(
            AuditEvent(
                actor_user_id=user.id,
                organization_id=None,
                action="platform.product_centre.unauthorized_attempt",
                resource_type="product_centre",
                resource_id=permission,
                detail=f"Denied platform_role={user.platform_role}",
            )
        )
        db.commit()
        raise HTTPException(
            status_code=403,
            detail=f"OneCore Superadmin permission '{permission}' required",
        )

    return _dependency


def _ensure_default_packages(db: Session) -> list[ServicePackage]:
    existing = {
        pkg.package_code: pkg
        for pkg in db.query(ServicePackage).order_by(ServicePackage.id.asc()).all()
    }
    created = False
    for template in SERVICE_PACKAGE_DEFAULTS:
        if template["package_code"] not in existing:
            pkg = ServicePackage(
                package_code=template["package_code"],
                name=template["name"],
                description=template["description"],
                product_key=template["product_key"],
                included_modules=list(template["included_modules"]),
                permitted_modules=list(template["permitted_modules"]),
                max_users=template["max_users"],
                max_students=template["max_students"],
                storage_limit_gb=template["storage_limit_gb"],
                support_level=template["support_level"],
                subscription_term_months=template["subscription_term_months"],
                is_system=True,
                is_active=True,
                metadata_json={},
            )
            db.add(pkg)
            created = True
    if created:
        db.flush()
    order = {"basic": 1, "standard": 2, "professional": 3, "enterprise": 4, "custom": 5}
    rows = db.query(ServicePackage).order_by(ServicePackage.id.asc()).all()
    rows.sort(key=lambda item: (order.get(item.package_code, 99), item.name))
    return rows


def _serialize_package(pkg: ServicePackage) -> dict[str, Any]:
    return {
        "id": pkg.id,
        "package_code": pkg.package_code,
        "name": pkg.name,
        "description": pkg.description,
        "product_key": pkg.product_key,
        "included_modules": list(pkg.included_modules or []),
        "permitted_modules": list(pkg.permitted_modules or []),
        "max_users": pkg.max_users,
        "max_students": pkg.max_students,
        "storage_limit_gb": pkg.storage_limit_gb,
        "support_level": pkg.support_level,
        "subscription_term_months": pkg.subscription_term_months,
        "is_system": bool(pkg.is_system),
        "is_active": bool(pkg.is_active),
    }


def _slugify_code(value: str, prefix: str = "ITEM", max_len: int = 30) -> str:
    clean = re.sub(r"[^A-Za-z0-9]+", "-", (value or "").strip()).strip("-").upper()
    if not clean:
        clean = prefix
    return clean[:max_len]


def _validate_hex_color(value: str, default: str) -> str:
    clean = (value or "").strip() or default
    if not re.fullmatch(r"#[0-9A-Fa-f]{6}", clean):
        raise HTTPException(422, f"Color '{clean}' must be a valid 6-digit hex color")
    return clean.lower()


def _healthcare_encryption_is_configured() -> bool:
    key = (settings.healthcare_phi_encryption_key or "").strip()
    if not key:
        return False
    try:
        Fernet(key.encode("ascii"))
    except (UnicodeEncodeError, ValueError, TypeError):
        return False
    return True


def _require_healthcare_encryption() -> None:
    if not _healthcare_encryption_is_configured():
        raise HTTPException(
            503,
            "Healthcare provisioning requires a valid HEALTHCARE_PHI_ENCRYPTION_KEY.",
        )


def _resolve_product_modules(
    product_key: str, selected_modules: list[str], institution_type: str
) -> list[str]:
    if product_key == "onecore-healthcare":
        resolved = resolve_healthcare_module_selection(
            selected_modules, institution_type=institution_type
        )
        unknown = {
            str(module).strip().lower()
            for module in selected_modules
            if str(module).strip().lower() not in HEALTHCARE_MODULE_BY_KEY
        }
        return sorted(set(resolved) | unknown)
    available_req = [
        module
        for module in selected_modules
        if module in EDUCATION_MODULE_BY_KEY
        and EDUCATION_MODULE_BY_KEY[module]["availability_status"] == "available"
    ]
    unavailable_req = [module for module in selected_modules if module not in available_req]
    return sorted(
        set(
            resolve_module_selection_with_dependencies(
                available_req, institution_type=institution_type
            )
        )
        | set(unavailable_req)
    )


def _validate_product_modules(
    product_key: str,
    selected_modules: list[str],
    institution_type: str,
    permitted_modules: list[str] | None = None,
) -> dict[str, Any]:
    if product_key == "onecore-healthcare":
        return validate_healthcare_module_selection(
            selected_modules,
            institution_type=institution_type,
            permitted_modules=permitted_modules,
        )
    return validate_education_module_selection(
        selected_modules,
        institution_type=institution_type,
        permitted_modules=permitted_modules,
    ).to_dict()


def _runtime_modules_for_product(product_key: str, modules: list[str]) -> list[str]:
    if product_key == "onecore-healthcare":
        return healthcare_runtime_modules(modules)
    return derive_runtime_modules(modules)


def _product_module_catalog(product_key: str) -> tuple[dict[str, Any], ...]:
    return HEALTHCARE_MODULES if product_key == "onecore-healthcare" else EDUCATION_MODULES


def _product_institution_types(product_key: str) -> tuple[dict[str, Any], ...]:
    return HEALTHCARE_INSTITUTION_TYPES if product_key == "onecore-healthcare" else tuple(INSTITUTION_TYPE_BY_KEY.values())


def _product_module_deactivation(
    product_key: str,
    enabled_modules: list[str],
    target_module: str,
    institution_type: str,
) -> dict[str, Any]:
    if product_key == "onecore-healthcare":
        return validate_healthcare_module_deactivation(
            enabled_modules, target_module, institution_type
        )
    return validate_module_deactivation(enabled_modules, target_module)


def _institution_type_name(product_key: str, institution_type: str, custom_name: str = "") -> str:
    if product_key == "onecore-healthcare":
        return next(
            (item["name"] for item in HEALTHCARE_INSTITUTION_TYPES if item["key"] == institution_type),
            institution_type.replace("_", " ").title(),
        )
    if institution_type == "custom" and custom_name:
        return custom_name
    return INSTITUTION_TYPE_BY_KEY.get(institution_type, {}).get("name", institution_type)


def _upsert_module_activation_record(
    db: Session, organization_id: int, actor_user_id: int, runtime_modules: list[str]
) -> None:
    row = (
        db.query(Record)
        .filter_by(
            organization_id=organization_id,
            module_key="customer-admin",
            record_type="module_activation",
            branch_id=None,
        )
        .first()
    )
    payload = {
        "enabled_modules": sorted(set(runtime_modules)),
        "updated_by_user_id": actor_user_id,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    if row is None:
        db.add(
            Record(
                organization_id=organization_id,
                module_key="customer-admin",
                record_type="module_activation",
                branch_id=None,
                created_by=actor_user_id,
                data=payload,
            )
        )
    else:
        row.data = payload


def _sync_runtime_entitlements(
    db: Session,
    organization_id: int,
    actor_user_id: int,
    runtime_modules: list[str],
    reason: str,
    product_key: str = "onecore-education",
) -> None:
    canonical_product = resolve_product_key(product_key) or "onecore-education"
    product = PRODUCT_BY_KEY[canonical_product]
    # Provision every customer tenant with organisation-specific branding and
    # the custom-domain capability required for its own branded portal.
    desired_enabled = set(runtime_modules) | {"customer-admin", "white-label-branding", "custom-domain"}
    desired_products = {canonical_product, *product.get("legacy_product_keys", [])}
    existing = {
        row.entitlement_key: row
        for row in db.query(TenantEntitlement)
        .filter_by(organization_id=organization_id)
        .all()
    }
    product_entitlements = {
        key
        for item in PRODUCT_CATALOG
        for key in [item["product_key"], *item.get("legacy_product_keys", [])]
    }
    keys_to_sync = sorted(set(ALL_TENANT_MODULES) | product_entitlements | desired_enabled)
    for key in keys_to_sync:
        if key in product_entitlements:
            target_enabled = key in desired_products
        else:
            target_enabled = key in desired_enabled
        row = existing.get(key)
        if row is not None:
            row.enabled = target_enabled
            row.source = "contract"
            row.reason = reason[:500]
        elif target_enabled:
            db.add(
                TenantEntitlement(
                    organization_id=organization_id,
                    entitlement_key=key,
                    enabled=True,
                    source="contract",
                    reason=reason[:500],
                    created_by_user_id=actor_user_id,
                )
            )


def _sync_subscription_for_profile(
    db: Session,
    organization: Organization,
    package: ServicePackage,
    actor_user_id: int,
    runtime_modules: list[str],
) -> None:
    canonical_product = resolve_product_key(package.product_key) or "onecore-education"
    product = PRODUCT_BY_KEY[canonical_product]
    plan_prefix = "onecore-edu" if canonical_product == "onecore-education" else canonical_product
    plan_code = f"{plan_prefix}-{package.package_code}"
    plan = db.query(SubscriptionPlan).filter_by(code=plan_code).first()
    entitlements_payload = {
        "products": [canonical_product, *product.get("legacy_product_keys", [])],
        "modules": sorted(set(runtime_modules)),
        "package_code": package.package_code,
    }
    if plan is None:
        plan = SubscriptionPlan(
            code=plan_code,
            name=f"{product['name']} — {package.name}",
            description=package.description,
            amount=Decimal("0.00"),
            currency=organization.currency or "KES",
            interval="annual",
            entitlements=entitlements_payload,
            is_active=True,
        )
        db.add(plan)
        db.flush()

    now_dt = datetime.now(timezone.utc)
    ends_at = now_dt + timedelta(days=30 * int(package.subscription_term_months or 12))
    active_sub = (
        db.query(OrganizationSubscription)
        .filter(
            OrganizationSubscription.organization_id == organization.id,
            OrganizationSubscription.status.in_(("active", "trialing")),
        )
        .order_by(OrganizationSubscription.id.desc())
        .first()
    )
    if active_sub is None:
        db.add(
            OrganizationSubscription(
                organization_id=organization.id,
                plan_id=plan.id,
                status="active",
                amount=Decimal("0.00"),
                currency=organization.currency or "KES",
                billing_interval="annual",
                starts_at=now_dt,
                ends_at=ends_at,
                auto_renew=True,
                created_by=actor_user_id,
            )
        )
    else:
        active_sub.plan_id = plan.id
        active_sub.ends_at = ends_at


def _seed_initial_education_structure(
    db: Session,
    *,
    organization: Organization,
    branch: Branch,
    institution_type: str,
    academic_year_label: str,
    calendar_cycle_type: str,
    period_names: list[str],
    academic_config: dict[str, Any],
    actor_user_id: int,
) -> dict[str, Any]:
    year_match = re.search(r"(20\d{2})", academic_year_label or "")
    start_year = int(year_match.group(1)) if year_match else datetime.now(timezone.utc).year
    year_start = date(start_year, 1, 1)
    year_end = date(start_year, 12, 31)
    year_code = _slugify_code(academic_year_label or str(start_year), prefix=f"AY{start_year}", max_len=32)

    academic_year = EducationAcademicYear(
        organization_id=organization.id,
        branch_id=branch.id,
        code=year_code,
        name=(academic_year_label or f"Academic Year {start_year}")[:120],
        start_date=year_start,
        end_date=year_end,
        status="active",
        created_by=actor_user_id,
    )
    db.add(academic_year)
    db.flush()

    clean_periods = [p.strip() for p in period_names if isinstance(p, str) and p.strip()]
    if not clean_periods:
        clean_periods = (
            INSTITUTION_TYPE_BY_KEY.get(institution_type, {}).get("default_period_names")
            or ["Term 1", "Term 2", "Term 3"]
        )
    total_days = (year_end - year_start).days
    slice_days = max(2, total_days // max(1, len(clean_periods)))
    periods_created = 0
    for idx, p_name in enumerate(clean_periods[:6]):
        p_start = year_start + timedelta(days=idx * slice_days)
        p_end = year_end if idx == len(clean_periods[:6]) - 1 else min(year_end, p_start + timedelta(days=slice_days - 1))
        if p_end <= p_start:
            p_end = p_start + timedelta(days=1)
        db.add(
            EducationSemester(
                organization_id=organization.id,
                branch_id=branch.id,
                academic_year_id=academic_year.id,
                code=f"P{idx + 1}-{year_code}"[:32],
                name=p_name[:120],
                start_date=p_start,
                end_date=p_end,
                status="open" if idx == 0 else "planned",
                created_by=actor_user_id,
            )
        )
        periods_created += 1

    classes_created = 0
    departments_created = 0
    programmes_created = 0

    grades = [str(g).strip() for g in academic_config.get("grades", []) if str(g).strip()]
    streams = [str(s).strip() for s in academic_config.get("streams", []) if str(s).strip()]
    departments = [str(d).strip() for d in academic_config.get("departments", []) if str(d).strip()]
    programmes = [str(p).strip() for p in academic_config.get("programmes", []) if str(p).strip()]
    faculties = [str(f).strip() for f in academic_config.get("faculties", []) if str(f).strip()]

    if institution_type in {"junior_school", "senior_school", "combined_school"} or (grades and not departments):
        target_grades = grades[:16] or (
            INSTITUTION_TYPE_BY_KEY.get(institution_type, {})
            .get("recommended_structure", {})
            .get("grades", ["Grade 1"])
        )
        target_streams = streams[:6] or [""]
        seen_pairs: set[tuple[str, str]] = set()
        for g_name in target_grades:
            for s_name in target_streams:
                key = (g_name[:100], s_name[:40])
                if key in seen_pairs:
                    continue
                seen_pairs.add(key)
                db.add(
                    SchoolClass(
                        organization_id=organization.id,
                        branch_id=branch.id,
                        name=key[0],
                        stream=key[1],
                        academic_year=start_year,
                        is_active=True,
                        created_by=actor_user_id,
                    )
                )
                classes_created += 1

    if institution_type in {"college", "tvet", "university", "custom"}:
        dept_names = departments[:12] or faculties[:12]
        if not dept_names and institution_type in {"college", "tvet", "university"}:
            dept_names = (
                INSTITUTION_TYPE_BY_KEY.get(institution_type, {})
                .get("recommended_structure", {})
                .get("departments", ["Academic Studies"])
            )
        created_depts: list[EducationDepartment] = []
        used_dept_codes: set[str] = set()
        for idx, d_name in enumerate(dept_names):
            base_code = _slugify_code(d_name, prefix=f"DEPT{idx + 1}", max_len=24)
            code = base_code
            suffix = 1
            while code in used_dept_codes:
                code = f"{base_code[:20]}-{suffix}"
                suffix += 1
            used_dept_codes.add(code)
            dept = EducationDepartment(
                organization_id=organization.id,
                branch_id=branch.id,
                code=code,
                name=d_name[:180],
                description=f"Provisioned for {organization.name}",
                is_active=True,
                created_by=actor_user_id,
            )
            db.add(dept)
            created_depts.append(dept)
            departments_created += 1
        db.flush()

        prog_names = programmes[:12]
        if not prog_names and created_depts and institution_type in {"college", "tvet", "university"}:
            prog_names = (
                INSTITUTION_TYPE_BY_KEY.get(institution_type, {})
                .get("recommended_structure", {})
                .get("programmes", [])
            )
        if prog_names and created_depts:
            default_award = (
                "certificate"
                if institution_type == "tvet"
                else ("diploma" if institution_type == "college" else "bachelor")
            )
            default_unit = "terms" if institution_type == "tvet" else "semesters"
            used_prog_codes: set[str] = set()
            for idx, p_name in enumerate(prog_names):
                base_code = _slugify_code(p_name, prefix=f"PRG{idx + 1}", max_len=32)
                code = base_code
                suffix = 1
                while code in used_prog_codes:
                    code = f"{base_code[:26]}-{suffix}"
                    suffix += 1
                used_prog_codes.add(code)
                dept = created_depts[idx % len(created_depts)]
                db.add(
                    EducationProgramme(
                        organization_id=organization.id,
                        branch_id=branch.id,
                        department_id=dept.id,
                        code=code,
                        name=p_name[:220],
                        award_type=default_award,
                        study_mode="full_time",
                        duration_value=4 if default_award == "bachelor" else 2,
                        duration_unit="years",
                        is_active=True,
                        created_by=actor_user_id,
                    )
                )
                programmes_created += 1
                _ = default_unit

    return {
        "academic_year_id": academic_year.id,
        "periods_created": periods_created,
        "classes_created": classes_created,
        "departments_created": departments_created,
        "programmes_created": programmes_created,
    }


def _client_usage_counts(db: Session, organization_id: int) -> dict[str, int]:
    active_members = (
        db.query(func.count(Membership.id))
        .filter_by(organization_id=organization_id, is_active=True)
        .scalar()
        or 0
    )
    branches_count = (
        db.query(func.count(Branch.id))
        .filter_by(organization_id=organization_id, is_active=True)
        .scalar()
        or 0
    )
    school_learners = (
        db.query(func.count(SchoolLearner.id))
        .filter_by(organization_id=organization_id)
        .scalar()
        or 0
    )
    edu_students = (
        db.query(func.count(EducationStudent.id))
        .filter_by(organization_id=organization_id)
        .scalar()
        or 0
    )
    classes_count = (
        db.query(func.count(SchoolClass.id))
        .filter_by(organization_id=organization_id, is_active=True)
        .scalar()
        or 0
    )
    departments_count = (
        db.query(func.count(EducationDepartment.id))
        .filter_by(organization_id=organization_id, is_active=True)
        .scalar()
        or 0
    )
    programmes_count = (
        db.query(func.count(EducationProgramme.id))
        .filter_by(organization_id=organization_id, is_active=True)
        .scalar()
        or 0
    )
    return {
        "active_users": int(active_members),
        "branches": int(branches_count),
        "students_learners": int(school_learners) + int(edu_students),
        "classes": int(classes_count),
        "departments": int(departments_count),
        "programmes": int(programmes_count),
    }


# ---------------------------------------------------------------------------
# Request Schemas
# ---------------------------------------------------------------------------


class ModuleSelectionValidateIn(BaseModel):
    product_key: str = Field(default="onecore-education", min_length=2, max_length=100)
    institution_type: str = Field(default="junior_school", min_length=2, max_length=40)
    package_code: str | None = Field(default=None, max_length=40)
    selected_modules: list[str] = Field(default_factory=list, max_length=100)
    auto_resolve_dependencies: bool = False


class ServicePackageUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    included_modules: list[str] | None = Field(default=None, max_length=100)
    permitted_modules: list[str] | None = Field(default=None, max_length=100)
    max_users: int | None = Field(default=None, ge=1, le=1000000)
    max_students: int | None = Field(default=None, ge=1, le=10000000)
    storage_limit_gb: int | None = Field(default=None, ge=1, le=100000)
    support_level: Literal["standard", "priority", "dedicated", "custom"] | None = None
    subscription_term_months: int | None = Field(default=None, ge=1, le=120)
    is_active: bool | None = None
    reason: str = Field(default="Service package configuration updated", min_length=3, max_length=500)


class ProvisionClientIn(BaseModel):
    idempotency_key: str | None = Field(default=None, min_length=4, max_length=120)
    # Step 1 & 2
    product_key: str = Field(min_length=2, max_length=100)
    institution_type: str = Field(min_length=2, max_length=40)
    custom_institution_type_name: str = Field(default="", max_length=120)
    # Step 3
    selected_modules: list[str] = Field(default_factory=list, max_length=100)
    auto_resolve_dependencies: bool = True
    # Step 4
    package_code: str = Field(default="standard", min_length=2, max_length=40)
    custom_limits: dict[str, Any] = Field(default_factory=dict)
    # Step 5
    name: str = Field(min_length=2, max_length=200)
    legal_name: str = Field(default="", max_length=200)
    slug: str = Field(min_length=2, max_length=120, pattern=r"^[a-z0-9-]+$")
    registration_number: str = Field(default="", max_length=100)
    country: str = Field(default="KE", pattern=r"^[A-Z]{2}$")
    county_region: str = Field(default="", max_length=120)
    currency: str = Field(default="KES", pattern=r"^[A-Z]{3}$")
    timezone: str = Field(default="Africa/Nairobi", min_length=1, max_length=80)
    contact_email: str = Field(default="", max_length=320)
    contact_phone: str = Field(default="", max_length=40)
    website_url: str = Field(default="", max_length=300)
    custom_domain: str = Field(default="", max_length=253)
    logo_url: str = Field(default="", max_length=500)
    primary_color: str = Field(default="#b91c2b", max_length=20)
    secondary_color: str = Field(default="#0f172a", max_length=20)
    default_language: str = Field(default="en", min_length=2, max_length=16)
    # Step 6
    academic_year_label: str = Field(default="2026", min_length=2, max_length=64)
    calendar_cycle_type: str = Field(default="terms", max_length=32)
    period_names: list[str] = Field(default_factory=list, max_length=12)
    grading_system: str = Field(default="cbc", min_length=2, max_length=32)
    academic_structure_config: dict[str, Any] = Field(default_factory=dict)
    # Step 7
    admin_full_name: str = Field(min_length=2, max_length=180)
    admin_email: EmailStr
    admin_phone: str = Field(default="", max_length=40)
    # Branch override
    primary_branch_code: str = Field(default="MAIN", min_length=2, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    primary_branch_name: str = Field(default="Main Campus", min_length=2, max_length=180)

    @field_validator("slug", "product_key", "institution_type", "package_code", mode="before")
    @classmethod
    def normalize_lower(cls, value):
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("name", "legal_name", "custom_institution_type_name", "timezone", mode="before")
    @classmethod
    def strip_text(cls, value):
        return value.strip() if isinstance(value, str) else value


class ClientModulesUpdateIn(BaseModel):
    enabled_modules: list[str] = Field(default_factory=list, max_length=100)
    auto_resolve_dependencies: bool = False
    reason: str = Field(min_length=3, max_length=500)


class ClientPackageUpdateIn(BaseModel):
    package_code: str = Field(min_length=2, max_length=40)
    custom_limits: dict[str, Any] = Field(default_factory=dict)
    reason: str = Field(min_length=3, max_length=500)


class ClientProfileUpdateIn(BaseModel):
    display_name: str | None = Field(default=None, min_length=2, max_length=200)
    legal_name: str | None = Field(default=None, max_length=200)
    institution_type: str | None = Field(default=None, max_length=40)
    custom_institution_type_name: str | None = Field(default=None, max_length=120)
    registration_number: str | None = Field(default=None, max_length=100)
    county_region: str | None = Field(default=None, max_length=120)
    contact_email: str | None = Field(default=None, max_length=320)
    contact_phone: str | None = Field(default=None, max_length=40)
    website_url: str | None = Field(default=None, max_length=300)
    logo_url: str | None = Field(default=None, max_length=500)
    primary_color: str | None = Field(default=None, max_length=20)
    secondary_color: str | None = Field(default=None, max_length=20)
    default_language: str | None = Field(default=None, min_length=2, max_length=16)
    academic_year_label: str | None = Field(default=None, min_length=2, max_length=64)
    grading_system: str | None = Field(default=None, min_length=2, max_length=32)
    academic_structure_config: dict[str, Any] | None = None
    reason: str = Field(min_length=3, max_length=500)


class ClientStatusUpdateIn(BaseModel):
    status: Literal["active", "suspended"]
    reason: str = Field(min_length=3, max_length=500)


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.get("/catalog")
def get_product_centre_catalog(
    user: User = Depends(_require_product_centre_permission("products.read")),
    db: Session = Depends(get_db),
):
    """Return product-scoped institution, module, and package catalogues."""
    packages = _ensure_default_packages(db)
    db.commit()
    implemented_count = sum(1 for m in EDUCATION_MODULES if m["implementation_status"] == "implemented")
    available_count = sum(1 for m in EDUCATION_MODULES if m["availability_status"] == "available")
    healthcare_ready = _healthcare_encryption_is_configured()
    products = []
    for product in PRODUCT_CATALOG:
        item = dict(product)
        if product["product_key"] == "onecore-healthcare":
            item["configuration_ready"] = healthcare_ready
            item["configuration_blockers"] = (
                [] if healthcare_ready else ["Configure a valid HEALTHCARE_PHI_ENCRYPTION_KEY."]
            )
        products.append(item)
    return {
        "products": products,
        "institution_types": list(INSTITUTION_TYPE_BY_KEY.values()),
        "healthcare_institution_types": [
            {
                **item,
                "mandatory_modules": healthcare_mandatory_modules(item["key"]),
            }
            for item in HEALTHCARE_INSTITUTION_TYPES
        ],
        "education_module_groups": list(EDUCATION_MODULE_GROUPS),
        "education_modules": list(EDUCATION_MODULES),
        "mandatory_education_modules": sorted(MANDATORY_EDUCATION_MODULES),
        "healthcare_module_groups": list(HEALTHCARE_MODULE_GROUPS),
        "healthcare_modules": list(HEALTHCARE_MODULES),
        "service_packages": [_serialize_package(p) for p in packages],
        "summary": {
            "active_products": sum(1 for p in PRODUCT_CATALOG if p["available_for_provisioning"]),
            "planned_products": sum(1 for p in PRODUCT_CATALOG if not p["available_for_provisioning"]),
            "total_education_modules": len(EDUCATION_MODULES),
            "implemented_education_modules": implemented_count,
            "available_education_modules": available_count,
            "unavailable_education_modules": len(EDUCATION_MODULES) - available_count,
        },
    }


@router.post("/validate-modules")
def validate_module_selection_endpoint(
    payload: ModuleSelectionValidateIn,
    user: User = Depends(_require_product_centre_permission("products.read")),
    db: Session = Depends(get_db),
):
    """Validate product availability, package rules, mandatory locks, and dependencies."""
    canonical_product = resolve_product_key(payload.product_key)
    product = PRODUCT_BY_KEY.get(canonical_product or "")
    if not product or not product["available_for_provisioning"]:
        raise HTTPException(
            422,
            f"Product '{payload.product_key}' is not currently available for provisioning.",
        )
    if canonical_product == "onecore-healthcare":
        _require_healthcare_encryption()
    institution_types = _product_institution_types(canonical_product)
    if payload.institution_type not in {item["key"] for item in institution_types}:
        raise HTTPException(422, f"Unsupported institution type '{payload.institution_type}' for {product['name']}")

    _ensure_default_packages(db)
    permitted: list[str] | None = None
    if payload.package_code:
        pkg = db.query(ServicePackage).filter_by(
            package_code=payload.package_code.lower(),
            product_key=canonical_product,
            is_active=True,
        ).first()
        if not pkg:
            raise HTTPException(404, f"Active {product['name']} service package '{payload.package_code}' not found")
        permitted = list(pkg.permitted_modules or [])

    requested = list(payload.selected_modules)
    if payload.auto_resolve_dependencies:
        requested = _resolve_product_modules(
            canonical_product, requested, payload.institution_type
        )

    result = _validate_product_modules(
        canonical_product,
        requested,
        institution_type=payload.institution_type,
        permitted_modules=permitted,
    )
    return result


@router.get("/packages")
def list_service_packages(
    user: User = Depends(_require_product_centre_permission("products.read")),
    db: Session = Depends(get_db),
):
    packages = _ensure_default_packages(db)
    db.commit()
    return [_serialize_package(p) for p in packages]


@router.put("/packages/{package_code}")
def update_service_package(
    package_code: str,
    payload: ServicePackageUpdateIn,
    user: User = Depends(_require_product_centre_permission("products.edit")),
    db: Session = Depends(get_db),
):
    _ensure_default_packages(db)
    pkg = db.query(ServicePackage).filter_by(package_code=package_code.strip().lower()).with_for_update().first()
    if not pkg:
        raise HTTPException(404, f"Service package '{package_code}' not found")

    if payload.permitted_modules is not None:
        if "*" not in payload.permitted_modules:
            package_product = resolve_product_key(pkg.product_key) or "onecore-education"
            resolved_permitted = _resolve_product_modules(
                package_product,
                payload.permitted_modules,
                "hospital" if package_product == "onecore-healthcare" else "junior_school",
            )
            validation = _validate_product_modules(
                package_product,
                resolved_permitted,
                "hospital" if package_product == "onecore-healthcare" else "junior_school",
            )
            if not validation["valid"]:
                raise HTTPException(
                    422,
                    detail={
                        "message": "Invalid permitted_modules configuration",
                        "validation": validation,
                    },
                )
            pkg.permitted_modules = validation["resolved_modules"]
        else:
            pkg.permitted_modules = ["*"]

    if payload.included_modules is not None:
        package_product = resolve_product_key(pkg.product_key) or "onecore-education"
        package_institution_type = (
            "hospital" if package_product == "onecore-healthcare" else "junior_school"
        )
        resolved_included = _resolve_product_modules(
            package_product, payload.included_modules, package_institution_type
        )
        validation = _validate_product_modules(
            package_product,
            resolved_included,
            package_institution_type,
            permitted_modules=list(pkg.permitted_modules or []),
        )
        if not validation["valid"]:
            raise HTTPException(
                422,
                detail={
                    "message": "Included modules violate availability or permitted package boundaries",
                    "validation": validation,
                },
            )
        pkg.included_modules = validation["resolved_modules"]

    for attr in ("name", "description", "max_users", "max_students", "storage_limit_gb", "support_level", "subscription_term_months", "is_active"):
        val = getattr(payload, attr)
        if val is not None:
            setattr(pkg, attr, val.strip() if isinstance(val, str) else val)

    set_verified_user_context(db, user.id)
    db.add(
        AuditEvent(
            actor_user_id=user.id,
            organization_id=None,
            action="platform.service_package_updated",
            resource_type="service_package",
            resource_id=pkg.package_code,
            detail=f"package={pkg.package_code};reason={payload.reason.strip()}",
        )
    )
    db.commit()
    db.refresh(pkg)
    return _serialize_package(pkg)


@router.post("/clients/provision", status_code=201)
def provision_product_client(
    payload: ProvisionClientIn,
    x_idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: User = Depends(_require_product_centre_permission("organizations.manage")),
    db: Session = Depends(get_db),
):
    """Provision a tenant for an available OneCore product."""
    idem_key = (payload.idempotency_key or x_idempotency_key or "").strip() or f"prov-{uuid4().hex}"
    existing_job = db.query(TenantProvisioningJob).filter_by(idempotency_key=idem_key).first()
    if existing_job is not None:
        return existing_job.result_snapshot

    canonical_product = resolve_product_key(payload.product_key)
    product = PRODUCT_BY_KEY.get(canonical_product or "")
    if not product or not product["available_for_provisioning"]:
        raise HTTPException(
            422,
            f"Product '{payload.product_key}' is currently unavailable for provisioning.",
        )
    if canonical_product == "onecore-healthcare":
        _require_healthcare_encryption()

    institution_types = _product_institution_types(canonical_product)
    if payload.institution_type not in {item["key"] for item in institution_types}:
        raise HTTPException(422, f"Unsupported {product['name']} institution type '{payload.institution_type}'")
    if (
        canonical_product == "onecore-education"
        and payload.institution_type == "custom"
        and len(payload.custom_institution_type_name.strip()) < 2
    ):
        raise HTTPException(422, "Custom institution type requires a descriptive name")

    try:
        ZoneInfo(payload.timezone)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise HTTPException(422, "Timezone must be a valid IANA timezone") from exc

    custom_domain = payload.custom_domain.strip().lower().rstrip(".")
    if custom_domain:
        if (len(custom_domain) > 253 or not re.fullmatch(
            r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}",
            custom_domain,
        )):
            raise HTTPException(422, "Enter a valid fully-qualified organisation domain")
        if custom_domain in {"localhost", "onecore.co.ke", "www.onecore.co.ke"} or custom_domain.endswith(".onecore.co.ke"):
            raise HTTPException(409, "This hostname is reserved by OneCore")
        if db.query(CustomDomain).filter_by(hostname=custom_domain).first():
            raise HTTPException(409, "This hostname is already assigned to an organisation")

    primary_color = _validate_hex_color(payload.primary_color, "#b91c2b")
    secondary_color = _validate_hex_color(payload.secondary_color, "#0f172a")

    _ensure_default_packages(db)
    pkg = db.query(ServicePackage).filter_by(
        package_code=payload.package_code,
        product_key=canonical_product,
        is_active=True,
    ).first()
    if not pkg:
        raise HTTPException(404, f"Active {product['name']} service package '{payload.package_code}' not found")

    requested_modules = list(payload.selected_modules or pkg.included_modules or [])
    if payload.auto_resolve_dependencies:
        requested_modules = _resolve_product_modules(
            canonical_product, requested_modules, payload.institution_type
        )

    validation = _validate_product_modules(
        canonical_product,
        requested_modules,
        institution_type=payload.institution_type,
        permitted_modules=list(pkg.permitted_modules or []),
    )
    if not validation["valid"]:
        raise HTTPException(
            422,
            detail={
                "message": f"Selected {product['name']} modules failed dependency, mandatory, availability, or package checks",
                "validation": validation,
            },
        )

    if db.query(Organization).filter(func.lower(Organization.slug) == payload.slug).first():
        raise HTTPException(409, f"Organization slug '{payload.slug}' is already in use")

    admin_email_lower = str(payload.admin_email).strip().lower()
    existing_admin = db.query(User).filter(func.lower(User.email) == admin_email_lower).first()
    if existing_admin is not None:
        if not existing_admin.is_active:
            raise HTTPException(422, "Selected client administrator user is inactive")
        if existing_admin.platform_role == "root_superadmin":
            raise HTTPException(422, "Root Superadmin cannot be provisioned as a tenant client administrator")

    effective_limits = {
        "max_users": payload.custom_limits.get("max_users", pkg.max_users),
        "max_students": payload.custom_limits.get("max_students", pkg.max_students),
        "storage_limit_gb": payload.custom_limits.get("storage_limit_gb", pkg.storage_limit_gb),
        "support_level": payload.custom_limits.get("support_level", pkg.support_level),
        "subscription_term_months": payload.custom_limits.get("subscription_term_months", pkg.subscription_term_months),
    }

    set_verified_user_context(db, user.id)
    now_dt = datetime.now(timezone.utc)

    org = Organization(
        name=payload.name,
        slug=payload.slug,
        owner_user_id=existing_admin.id if existing_admin else None,
        industry=product["category"],
        country=payload.country,
        currency=payload.currency,
        timezone=payload.timezone,
        is_active=True,
    )
    db.add(org)
    db.flush()
    set_verified_organization_context(db, org.id)

    provisioned_domain = None
    if custom_domain:
        verification_token = secrets.token_urlsafe(24)
        provisioned_domain = CustomDomain(
            organization_id=org.id,
            hostname=custom_domain,
            verification_token=verification_token,
            status="pending_verification",
            tls_status="not_provisioned",
            is_primary=False,
        )
        db.add(provisioned_domain)
        db.flush()

    main_branch = Branch(
        id=str(uuid4()),
        organization_id=org.id,
        code=payload.primary_branch_code,
        name=payload.primary_branch_name,
        address=payload.county_region or "",
        is_active=True,
    )
    db.add(main_branch)
    db.flush()

    resolved_modules = validation["resolved_modules"]
    runtime_modules = _runtime_modules_for_product(canonical_product, resolved_modules)
    profile = TenantProductProfile(
        organization_id=org.id,
        product_key=canonical_product,
        institution_type=payload.institution_type,
        custom_institution_type_name=payload.custom_institution_type_name.strip(),
        legal_name=payload.legal_name.strip() or payload.name,
        display_name=payload.name,
        registration_number=payload.registration_number.strip(),
        county_region=payload.county_region.strip(),
        contact_email=payload.contact_email.strip() or admin_email_lower,
        contact_phone=payload.contact_phone.strip() or payload.admin_phone.strip(),
        website_url=payload.website_url.strip(),
        logo_url=payload.logo_url.strip(),
        primary_color=primary_color,
        secondary_color=secondary_color,
        default_language=payload.default_language.strip().lower(),
        academic_year_label=payload.academic_year_label.strip(),
        grading_system=payload.grading_system.strip(),
        academic_structure_config=(
            {
                **payload.academic_structure_config,
                "calendar_cycle_type": payload.calendar_cycle_type,
                "period_names": payload.period_names
                or INSTITUTION_TYPE_BY_KEY[payload.institution_type]["default_period_names"],
            }
            if canonical_product == "onecore-education"
            else dict(payload.academic_structure_config)
        ),
        package_code=pkg.package_code,
        package_limits=effective_limits,
        enabled_education_modules=resolved_modules,
        status="active",
        provisioned_by_user_id=user.id,
        provisioned_at=now_dt,
    )
    db.add(profile)

    _sync_subscription_for_profile(db, org, pkg, user.id, runtime_modules)
    _sync_runtime_entitlements(
        db,
        org.id,
        user.id,
        runtime_modules,
        f"Provisioned {canonical_product} ({pkg.package_code})",
        product_key=canonical_product,
    )
    # Tenant branding is part of managed onboarding, not an optional public
    # signup feature. Grant it at provisioning; custom-domain access is granted
    # only when OneCore has recorded an organisation-owned hostname.
    for entitlement_key, enabled, reason in (
        ("white-label-branding", True, "Included in managed organisation onboarding"),
        ("custom-domain", bool(custom_domain), "Custom domain supplied during managed onboarding"),
    ):
        entitlement = db.query(TenantEntitlement).filter_by(
            organization_id=org.id, entitlement_key=entitlement_key
        ).with_for_update().first()
        if entitlement is None:
            db.add(TenantEntitlement(
                organization_id=org.id,
                entitlement_key=entitlement_key,
                enabled=enabled,
                source="contract",
                reason=reason,
                created_by_user_id=user.id,
            ))
        else:
            entitlement.enabled = enabled
            entitlement.source = "contract"
            entitlement.reason = reason
            entitlement.created_by_user_id = user.id
    _upsert_module_activation_record(db, org.id, user.id, runtime_modules)

    if canonical_product == "onecore-education":
        seeded_structure = _seed_initial_education_structure(
            db,
            organization=org,
            branch=main_branch,
            institution_type=payload.institution_type,
            academic_year_label=payload.academic_year_label,
            calendar_cycle_type=payload.calendar_cycle_type,
            period_names=payload.period_names,
            academic_config=payload.academic_structure_config,
            actor_user_id=user.id,
        )
    else:
        seeded_structure = {
            "academic_year_id": None,
            "periods_created": 0,
            "classes_created": 0,
            "departments_created": 0,
            "programmes_created": 0,
        }

    raw_invitation_token: str | None = None
    admin_status = "existing_user_assigned"
    if existing_admin is not None:
        db.add(
            Membership(
                user_id=existing_admin.id,
                organization_id=org.id,
                role="org_admin",
                branch_scope="*",
                is_active=True,
            )
        )
        if canonical_product == "onecore-healthcare":
            db.add(
                HealthcareRoleAssignment(
                    organization_id=org.id,
                    user_id=existing_admin.id,
                    branch_id=None,
                    scope_key="*",
                    role="healthcare_admin",
                    is_active=True,
                    assigned_by=user.id,
                )
            )
    else:
        raw_invitation_token = secrets.token_urlsafe(24)
        token_hash = hashlib.sha256(raw_invitation_token.encode()).hexdigest()
        invitation = OrganizationInvitation(
            organization_id=org.id,
            email=admin_email_lower,
            role="org_admin",
            branch_scope="*",
            token_hash=token_hash,
            expires_at=now_dt + timedelta(days=7),
            created_by=user.id,
        )
        db.add(invitation)
        db.flush()
        try:
            queue_organization_invitation_email(
                db,
                user_id=user.id,
                email=admin_email_lower,
                full_name=payload.admin_full_name.strip(),
                organization_name=org.name,
                token=raw_invitation_token,
                token_hash=token_hash,
                expires_at=invitation.expires_at,
            )
        except RuntimeError as exc:
            db.rollback()
            raise HTTPException(503, "Secure administrator invitation email could not be queued. Configure identity email delivery and retry provisioning.") from exc
        admin_status = "invitation_email_queued"

    persisted_snapshot = {
        "organization_id": org.id,
        "name": org.name,
        "slug": org.slug,
        "product_key": canonical_product,
        "institution_type": payload.institution_type,
        "package_code": pkg.package_code,
        "enabled_education_modules": resolved_modules,
        "enabled_modules": resolved_modules,
        "runtime_modules": runtime_modules,
        "branch": {"id": main_branch.id, "code": main_branch.code, "name": main_branch.name},
        "seeded_structure": seeded_structure,
        "administrator": {
            "email": admin_email_lower,
            "full_name": payload.admin_full_name.strip(),
            "status": admin_status,
        },
        "domain": ({
            "id": provisioned_domain.id,
            "hostname": provisioned_domain.hostname,
            "status": provisioned_domain.status,
            "tls_status": provisioned_domain.tls_status,
            "dns_record": {
                "type": "TXT",
                "name": f"_onecore-verification.{provisioned_domain.hostname}",
                "value": provisioned_domain.verification_token,
            },
        } if provisioned_domain else None),
        "portal": {
            # Do not send administrators to a custom hostname before DNS and TLS
            # activation. The invitation is accepted on the configured OneCore host.
            "customer_sign_in": (
                f"{settings.public_site_url.rstrip('/')}/login"
                if custom_domain else f"{settings.public_site_url.rstrip('/')}/login"
            ),
            "organization_admin": (
                f"{settings.public_site_url.rstrip('/')}/app/organization-admin"
            ),
            "custom_domain_sign_in": f"https://{custom_domain}/login" if custom_domain else None,
            "custom_domain_admin": f"https://{custom_domain}/app/organization-admin" if custom_domain else None,
            "status": "awaiting_domain_verification" if custom_domain else "platform_domain",
        },
        "status": "active",
        "provisioned_at": now_dt.isoformat(),
    }

    sanitized_request = payload.model_dump(mode="json")
    job = TenantProvisioningJob(
        organization_id=org.id,
        idempotency_key=idem_key,
        product_key=canonical_product,
        institution_type=payload.institution_type,
        package_code=pkg.package_code,
        status="completed",
        request_snapshot=sanitized_request,
        result_snapshot=persisted_snapshot,
        created_by_user_id=user.id,
    )
    db.add(job)
    db.add(
        AuditEvent(
            actor_user_id=user.id,
            organization_id=org.id,
            action="platform.client_provisioned",
            resource_type="organization",
            resource_id=str(org.id),
            detail=(
                f"product={canonical_product};institution_type={payload.institution_type};"
                f"package={pkg.package_code};modules={len(resolved_modules)}"
            ),
        )
    )
    db.commit()

    # The raw invitation secret is delivered only in the encrypted email outbox;
    # never return it in API responses or persist it in provisioning snapshots.
    return dict(persisted_snapshot)


@router.get("/clients")
def list_provisioned_clients(
    q: str = Query(default="", max_length=120),
    institution_type: str | None = Query(default=None, max_length=40),
    status: Literal["active", "suspended"] | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0, le=100000),
    user: User = Depends(_require_product_centre_permission("organizations.read")),
    db: Session = Depends(get_db),
):
    query = db.query(Organization, TenantProductProfile).outerjoin(
        TenantProductProfile, TenantProductProfile.organization_id == Organization.id
    )
    if q.strip():
        term = f"%{q.strip()}%"
        query = query.filter(Organization.name.ilike(term) | Organization.slug.ilike(term))
    if institution_type:
        query = query.filter(TenantProductProfile.institution_type == institution_type.strip().lower())
    if status == "active":
        query = query.filter(Organization.is_active.is_(True))
    elif status == "suspended":
        query = query.filter(Organization.is_active.is_(False))

    rows = (
        query.order_by(Organization.created_at.desc(), Organization.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    org_ids = [org.id for org, _ in rows]
    member_counts = (
        dict(
            db.query(Membership.organization_id, func.count(Membership.id))
            .filter(Membership.is_active.is_(True), Membership.organization_id.in_(org_ids))
            .group_by(Membership.organization_id)
            .all()
        )
        if org_ids
        else {}
    )
    items = []
    for org, profile in rows:
        items.append(
            {
                "organization_id": org.id,
                "name": org.name,
                "slug": org.slug,
                "country": org.country,
                "currency": org.currency,
                "timezone": org.timezone,
                "is_active": bool(org.is_active),
                "product_key": profile.product_key if profile else None,
                "institution_type": profile.institution_type if profile else None,
                "institution_type_label": (
                    _institution_type_name(
                        resolve_product_key(profile.product_key) or "onecore-education",
                        profile.institution_type,
                        profile.custom_institution_type_name,
                    )
                    if profile
                    else "Legacy / Unconfigured"
                ),
                "package_code": profile.package_code if profile else None,
                "enabled_module_count": len(profile.enabled_education_modules or []) if profile else 0,
                "status": profile.status if profile else ("active" if org.is_active else "suspended"),
                "active_users": int(member_counts.get(org.id, 0)),
                "created_at": org.created_at.isoformat(),
            }
        )
    return {"items": items, "total": len(items), "limit": limit, "offset": offset}


@router.get("/clients/{organization_id}")
def get_provisioned_client_detail(
    organization_id: int,
    user: User = Depends(_require_product_centre_permission("organizations.read")),
    db: Session = Depends(get_db),
):
    org = db.get(Organization, organization_id)
    if not org:
        raise HTTPException(404, "Client organization not found")
    profile = db.query(TenantProductProfile).filter_by(organization_id=organization_id).first()
    enabled = list(profile.enabled_education_modules or []) if profile else []
    enabled_set = set(enabled)
    canonical_product = (
        resolve_product_key(profile.product_key) or "onecore-education"
        if profile
        else "onecore-education"
    )

    module_states = []
    for mod in _product_module_catalog(canonical_product):
        module = dict(mod)
        if canonical_product == "onecore-healthcare":
            module["mandatory"] = mod["key"] in healthcare_mandatory_modules(profile.institution_type)
        deactivation_check = (
            _product_module_deactivation(
                canonical_product, enabled, mod["key"], profile.institution_type
            )
            if mod["key"] in enabled_set
            else {"can_deactivate": True, "reason": "", "dependents": []}
        )
        module_states.append(
            {
                **module,
                "enabled": mod["key"] in enabled_set,
                "can_disable": deactivation_check["can_deactivate"],
                "disable_block_reason": deactivation_check["reason"],
            }
        )

    jobs = (
        db.query(TenantProvisioningJob)
        .filter_by(organization_id=organization_id)
        .order_by(TenantProvisioningJob.id.desc())
        .limit(20)
        .all()
    )
    audits = (
        db.query(AuditEvent)
        .filter_by(organization_id=organization_id)
        .order_by(AuditEvent.id.desc())
        .limit(40)
        .all()
    )

    return {
        "organization": {
            "id": org.id,
            "name": org.name,
            "slug": org.slug,
            "industry": org.industry,
            "country": org.country,
            "currency": org.currency,
            "timezone": org.timezone,
            "is_active": bool(org.is_active),
            "created_at": org.created_at.isoformat(),
        },
        "product_profile": (
            {
                "product_key": profile.product_key,
                "institution_type": profile.institution_type,
                "custom_institution_type_name": profile.custom_institution_type_name,
                "legal_name": profile.legal_name,
                "display_name": profile.display_name,
                "registration_number": profile.registration_number,
                "county_region": profile.county_region,
                "contact_email": profile.contact_email,
                "contact_phone": profile.contact_phone,
                "website_url": profile.website_url,
                "logo_url": profile.logo_url,
                "primary_color": profile.primary_color,
                "secondary_color": profile.secondary_color,
                "default_language": profile.default_language,
                "academic_year_label": profile.academic_year_label,
                "grading_system": profile.grading_system,
                "academic_structure_config": profile.academic_structure_config or {},
                "package_code": profile.package_code,
                "package_limits": profile.package_limits or {},
                "enabled_education_modules": enabled,
                "enabled_modules": enabled,
                "enabled_modules": enabled,
                "status": profile.status,
                "provisioned_at": profile.provisioned_at.isoformat() if profile.provisioned_at else None,
            }
            if profile
            else None
        ),
        "modules": module_states,
        "usage": _client_usage_counts(db, organization_id),
        "provisioning_history": [
            {
                "id": job.id,
                "product_key": job.product_key,
                "institution_type": job.institution_type,
                "package_code": job.package_code,
                "status": job.status,
                "result_snapshot": job.result_snapshot,
                "created_at": job.created_at.isoformat(),
            }
            for job in jobs
        ],
        "audit_logs": [
            {
                "id": event.id,
                "actor_user_id": event.actor_user_id,
                "action": event.action,
                "resource_type": event.resource_type,
                "resource_id": event.resource_id,
                "detail": event.detail,
                "created_at": event.created_at.isoformat(),
            }
            for event in audits
        ],
    }


@router.put("/clients/{organization_id}/modules")
def update_client_product_modules(
    organization_id: int,
    payload: ClientModulesUpdateIn,
    user: User = Depends(_require_product_centre_permission("organizations.manage")),
    db: Session = Depends(get_db),
):
    """Enable/disable product modules with dependency & safety validation (zero data deletion)."""
    org = db.query(Organization).filter_by(id=organization_id).with_for_update().first()
    if not org:
        raise HTTPException(404, "Client organization not found")
    profile = (
        db.query(TenantProductProfile)
        .filter_by(organization_id=organization_id)
        .with_for_update()
        .first()
    )
    if not profile:
        raise HTTPException(404, "Client does not have a provisioned product profile")
    canonical_product = resolve_product_key(profile.product_key) or "onecore-education"
    if canonical_product == "onecore-healthcare":
        _require_healthcare_encryption()

    _ensure_default_packages(db)
    pkg = db.query(ServicePackage).filter_by(package_code=profile.package_code).first()
    permitted = list(pkg.permitted_modules or []) if pkg else ["*"]

    requested = [str(m).strip().lower() for m in payload.enabled_modules if str(m).strip()]
    previous = list(profile.enabled_education_modules or [])

    if payload.auto_resolve_dependencies:
        requested = _resolve_product_modules(
            canonical_product, requested, profile.institution_type
        )

    # Explicit deactivation dependency check for clear UX diagnostics
    removed = set(previous) - set(requested)
    for target in sorted(removed):
        check = _product_module_deactivation(
            canonical_product,
            list(set(requested) | {target}),
            target,
            profile.institution_type,
        )
        if not check["can_deactivate"]:
            raise HTTPException(422, detail=check["reason"])

    validation = _validate_product_modules(
        canonical_product,
        requested,
        institution_type=profile.institution_type,
        permitted_modules=permitted,
    )
    if not validation["valid"]:
        raise HTTPException(
            422,
            detail={
                "message": "Module update failed dependency, mandatory, availability, or package checks",
                "validation": validation,
            },
        )

    set_verified_user_context(db, user.id)
    set_verified_organization_context(db, org.id)

    profile.enabled_education_modules = validation["resolved_modules"]
    runtime_modules = _runtime_modules_for_product(
        canonical_product, validation["resolved_modules"]
    )
    if pkg is not None:
        _sync_subscription_for_profile(db, org, pkg, user.id, runtime_modules)
    _sync_runtime_entitlements(
        db,
        org.id,
        user.id,
        runtime_modules,
        f"Updated modules: {payload.reason.strip()}",
        product_key=canonical_product,
    )
    _upsert_module_activation_record(db, org.id, user.id, runtime_modules)

    added = sorted(set(validation["resolved_modules"]) - set(previous))
    disabled = sorted(set(previous) - set(validation["resolved_modules"]))
    db.add(
        AuditEvent(
            actor_user_id=user.id,
            organization_id=org.id,
            action="platform.client_modules_updated",
            resource_type="tenant_product_profile",
            resource_id=str(profile.id),
            detail=(
                f"added={added};disabled={disabled};"
                f"historical_data_preserved=True;reason={payload.reason.strip()}"
            ),
        )
    )
    db.commit()
    return {
        "organization_id": org.id,
        "enabled_education_modules": validation["resolved_modules"],
        "enabled_modules": validation["resolved_modules"],
        "runtime_modules": runtime_modules,
        "added": added,
        "disabled": disabled,
        "historical_data_preserved": True,
    }


@router.put("/clients/{organization_id}/package")
def update_client_package(
    organization_id: int,
    payload: ClientPackageUpdateIn,
    user: User = Depends(_require_product_centre_permission("organizations.manage")),
    db: Session = Depends(get_db),
):
    org = db.query(Organization).filter_by(id=organization_id).with_for_update().first()
    if not org:
        raise HTTPException(404, "Client organization not found")
    profile = (
        db.query(TenantProductProfile)
        .filter_by(organization_id=organization_id)
        .with_for_update()
        .first()
    )
    if not profile:
        raise HTTPException(404, "Client product profile not found")

    _ensure_default_packages(db)
    pkg = db.query(ServicePackage).filter_by(package_code=payload.package_code.strip().lower(), is_active=True).first()
    if not pkg:
        raise HTTPException(404, f"Service package '{payload.package_code}' not found")
    canonical_product = resolve_product_key(profile.product_key) or "onecore-education"
    if resolve_product_key(pkg.product_key) != canonical_product:
        raise HTTPException(422, "A client can only use a service package for its provisioned product")
    if canonical_product == "onecore-healthcare":
        _require_healthcare_encryption()

    permitted = set(pkg.permitted_modules or [])
    module_candidate = list(profile.enabled_education_modules or [])
    if "*" not in permitted:
        module_candidate = _resolve_product_modules(
            canonical_product,
            [module for module in module_candidate if module in permitted],
            profile.institution_type,
        )
    module_validation = _validate_product_modules(
        canonical_product,
        module_candidate,
        profile.institution_type,
        list(permitted),
    )
    if not module_validation["valid"]:
        raise HTTPException(
            422,
            detail={
                "message": "The selected package cannot satisfy this client's required modules",
                "validation": module_validation,
            },
        )

    set_verified_user_context(db, user.id)
    set_verified_organization_context(db, org.id)

    previous_pkg = profile.package_code
    profile.package_code = pkg.package_code
    profile.package_limits = {
        "max_users": payload.custom_limits.get("max_users", pkg.max_users),
        "max_students": payload.custom_limits.get("max_students", pkg.max_students),
        "storage_limit_gb": payload.custom_limits.get("storage_limit_gb", pkg.storage_limit_gb),
        "support_level": payload.custom_limits.get("support_level", pkg.support_level),
        "subscription_term_months": payload.custom_limits.get("subscription_term_months", pkg.subscription_term_months),
    }

    profile.enabled_education_modules = module_validation["resolved_modules"]
    runtime_modules = _runtime_modules_for_product(
        canonical_product, profile.enabled_education_modules or []
    )
    _sync_subscription_for_profile(db, org, pkg, user.id, runtime_modules)
    _sync_runtime_entitlements(
        db,
        org.id,
        user.id,
        runtime_modules,
        f"Package changed {previous_pkg} -> {pkg.package_code}",
        product_key=canonical_product,
    )
    _upsert_module_activation_record(db, org.id, user.id, runtime_modules)

    db.add(
        AuditEvent(
            actor_user_id=user.id,
            organization_id=org.id,
            action="platform.client_package_updated",
            resource_type="tenant_product_profile",
            resource_id=str(profile.id),
            detail=f"from={previous_pkg};to={pkg.package_code};reason={payload.reason.strip()}",
        )
    )
    db.commit()
    return {
        "organization_id": org.id,
        "package_code": profile.package_code,
        "package_limits": profile.package_limits,
        "enabled_education_modules": profile.enabled_education_modules,
        "enabled_modules": profile.enabled_education_modules,
    }


@router.put("/clients/{organization_id}/profile")
def update_client_profile_and_branding(
    organization_id: int,
    payload: ClientProfileUpdateIn,
    user: User = Depends(_require_product_centre_permission("organizations.manage")),
    db: Session = Depends(get_db),
):
    org = db.query(Organization).filter_by(id=organization_id).with_for_update().first()
    if not org:
        raise HTTPException(404, "Client organization not found")
    profile = (
        db.query(TenantProductProfile)
        .filter_by(organization_id=organization_id)
        .with_for_update()
        .first()
    )
    if not profile:
        raise HTTPException(404, "Client product profile not found")

    canonical_product = resolve_product_key(profile.product_key) or "onecore-education"
    requested_type = payload.institution_type or profile.institution_type
    valid_types = {item["key"] for item in _product_institution_types(canonical_product)}
    if requested_type not in valid_types:
        raise HTTPException(422, f"Unsupported institution type '{requested_type}' for {canonical_product}")
    if requested_type != profile.institution_type:
        _ensure_default_packages(db)
        package = db.query(ServicePackage).filter_by(package_code=profile.package_code).first()
        module_validation = _validate_product_modules(
            canonical_product,
            list(profile.enabled_education_modules or []),
            requested_type,
            list(package.permitted_modules or []) if package else ["*"],
        )
        if not module_validation["valid"]:
            raise HTTPException(
                422,
                detail={
                    "message": "Institution type change requires a compatible enabled module selection",
                    "validation": module_validation,
                },
            )
    if payload.primary_color is not None:
        profile.primary_color = _validate_hex_color(payload.primary_color, profile.primary_color)
    if payload.secondary_color is not None:
        profile.secondary_color = _validate_hex_color(payload.secondary_color, profile.secondary_color)

    for attr in (
        "display_name",
        "legal_name",
        "institution_type",
        "custom_institution_type_name",
        "registration_number",
        "county_region",
        "contact_email",
        "contact_phone",
        "website_url",
        "logo_url",
        "default_language",
        "academic_year_label",
        "grading_system",
        "academic_structure_config",
    ):
        val = getattr(payload, attr)
        if val is not None:
            setattr(profile, attr, val.strip() if isinstance(val, str) else val)

    if payload.display_name is not None:
        org.name = payload.display_name.strip()

    set_verified_user_context(db, user.id)
    set_verified_organization_context(db, org.id)
    db.add(
        AuditEvent(
            actor_user_id=user.id,
            organization_id=org.id,
            action="platform.client_profile_updated",
            resource_type="tenant_product_profile",
            resource_id=str(profile.id),
            detail=f"institution_type={profile.institution_type};reason={payload.reason.strip()}",
        )
    )
    db.commit()
    return {"organization_id": org.id, "updated": True, "institution_type": profile.institution_type}


@router.patch("/clients/{organization_id}/status")
def update_client_status(
    organization_id: int,
    payload: ClientStatusUpdateIn,
    user: User = Depends(_require_product_centre_permission("organizations.manage")),
    db: Session = Depends(get_db),
):
    org = db.query(Organization).filter_by(id=organization_id).with_for_update().first()
    if not org:
        raise HTTPException(404, "Client organization not found")
    profile = (
        db.query(TenantProductProfile)
        .filter_by(organization_id=organization_id)
        .with_for_update()
        .first()
    )
    org.is_active = payload.status == "active"
    if profile:
        profile.status = payload.status

    set_verified_user_context(db, user.id)
    set_verified_organization_context(db, org.id)
    db.add(
        AuditEvent(
            actor_user_id=user.id,
            organization_id=org.id,
            action=f"platform.client_{payload.status}",
            resource_type="organization",
            resource_id=str(org.id),
            detail=f"status={payload.status};reason={payload.reason.strip()}",
        )
    )
    db.commit()
    return {"organization_id": org.id, "status": payload.status, "is_active": bool(org.is_active)}
