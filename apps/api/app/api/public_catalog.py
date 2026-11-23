"""Read-only public product catalogue; deliberately separate from Superadmin APIs."""
from decimal import Decimal
from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.platform_catalog_models import PlatformProduct, PlatformModule, PlatformGlobalConfig
from app.services.registration_plans import _price, build_registration_plans, build_bos_packages, BOS_CATEGORY_NAMES, BOS_CATEGORIES, _bos_category

router = APIRouter(prefix="/api/v1/catalog", tags=["public catalogue"])


def list_public_products(db: Session, limit: int = 100):
    """Return only explicitly published active products and a strict metadata allow-list."""
    rows = (
        db.query(PlatformProduct)
        .filter(
            PlatformProduct.status == "active",
            PlatformProduct.metadata_json["public_listing"].as_boolean().is_(True),
        )
        .order_by(PlatformProduct.name)
        .limit(limit)
        .all()
    )
    public = []
    for row in rows:
        metadata = row.metadata_json if isinstance(row.metadata_json, dict) else {}
        if metadata.get("public_listing") is not True:
            continue
        features = metadata.get("public_features", [])
        if not isinstance(features, list):
            features = []
        public.append({
            "slug": row.product_key,
            "name": row.name,
            "description": str(metadata.get("public_description") or row.description or "")[:2000],
            "category": row.category,
            "version": row.current_version,
            "features": [str(item)[:180] for item in features[:12] if isinstance(item, (str, int, float))],
            "url": str(metadata.get("public_url") or "")[:500],
        })
    return public


BOS_SOLUTION_DETAILS = {
    "finance-accounting": ("Manage the organisation's financial position and accounting lifecycle.", "Invoice → receivable → payment → posting → bank reconciliation → financial statements", ["Finance", "Approvals", "Audit", "Reporting"]),
    "people-workforce": ("Manage the employee lifecycle, attendance, payroll and workforce administration.", "Onboarding → attendance and leave → payroll → approval → payslip → payment → journal", ["Identity", "Approvals", "Documents", "Finance"]),
    "inventory-supply-chain": ("Connect procurement, suppliers, warehouses, stock movements and valuation.", "Requisition → approval → purchase order → receipt → stock → invoice match → payable", ["Approvals", "Documents", "Finance", "Audit"]),
    "sales-customer-operations": ("Manage the complete customer-to-cash lifecycle across CRM, sales orders, billing, collections and service delivery.", "Customer → quotation → approval/acceptance → sales order → invoice → verified payment/allocation → receipt → receivables and GL reconciliation", ["Customer", "Products", "Payments", "Finance"]),
    "education-management": ("Manage the learner lifecycle from application and admission through enrolment, fees, attendance, examinations and results.", "Application → admission decision → enrolment/class allocation → fee assessment/invoice → payment/receipt → attendance → examinations → moderated results/report cards", ["Identity", "Documents", "Finance", "Notifications"]),
    "healthcare-management": ("Connect patient administration, clinical encounters, pharmacy, laboratory and billing.", "Patient → encounter → clinical orders → service fulfilment → billing → claims/payment", ["Identity", "Documents", "Inventory", "Finance"]),
    "hospitality-property": ("Operate accommodation, restaurant services, property units, leases and maintenance.", "Booking/lease → allocation → service charges → invoice → payment → reconciliation", ["Customer", "Products", "Documents", "Finance"]),
    "financial-institutions": ("Manage member identity, savings, shares, credit, loans and repayments.", "Member → savings/shares → loan application → approval → disbursement → repayment", ["Identity", "Approvals", "Finance", "Audit"]),
    "platform-intelligence": ("Provide shared platform services, controlled AI, analytics and integrations.", "Authorised request → policy check → approval → execution job → audit → reporting", ["Identity", "Workflows", "Audit", "Integrations"]),
}


@router.get("/solutions")
def list_bos_solution_categories(db: Session = Depends(get_db)):
    rows = (db.query(PlatformModule, PlatformProduct)
        .join(PlatformProduct, PlatformProduct.id == PlatformModule.product_id)
        .filter(PlatformModule.status == "active", PlatformProduct.status == "active").all())
    grouped = {key: [] for key in BOS_CATEGORY_NAMES}
    for module, product in rows:
        category = _bos_category(module)
        if category in grouped:
            grouped[category].append({"module_key": module.module_key, "name": module.name})
    return [{
        "key": key, "name": name,
        "description": BOS_SOLUTION_DETAILS[key][0],
        "workflow": BOS_SOLUTION_DETAILS[key][1],
        "shared_engines": BOS_SOLUTION_DETAILS[key][2],
        "availability": "configured" if grouped[key] else "not_configured",
        "configured_capabilities": grouped[key],
    } for key, name in BOS_CATEGORY_NAMES.items()]


@router.get("/registration-options")
def get_registration_options(solution_categories: str = Query(default="", max_length=500), db: Session = Depends(get_db)):
    """Public signup catalogue with only active, priced modules and satisfiable dependencies."""
    rows = (
        db.query(PlatformModule, PlatformProduct)
        .join(PlatformProduct, PlatformProduct.id == PlatformModule.product_id)
        .filter(PlatformModule.status == "active", PlatformProduct.status == "active")
        .order_by(PlatformProduct.name, PlatformModule.name).all()
    )
    eligible = []
    for module, product in rows:
        metadata = module.metadata_json if isinstance(module.metadata_json, dict) else {}
        configured_pricing = metadata.get("registration_pricing")
        if isinstance(configured_pricing, dict) and configured_pricing.get("enabled") is False:
            continue
        pricing = configured_pricing if isinstance(configured_pricing, dict) else {}
        try:
            monthly = _price(module, pricing, "monthly")
            annual = _price(module, pricing, "annual")
            if (monthly is None or annual is None or not monthly.is_finite() or not annual.is_finite()
                    or monthly <= 0 or annual <= 0 or monthly != monthly.quantize(Decimal("1"))
                    or annual != annual.quantize(Decimal("1"))):
                continue
        except Exception:
            continue
        dependencies = module.dependencies if isinstance(module.dependencies, list) else []
        eligible.append((module, product, monthly, annual, [str(value) for value in dependencies]))
    while True:
        eligible_keys = {module.module_key for module, _product, _monthly, _annual, _dependencies in eligible}
        valid_rows = [row for row in eligible if set(row[4]).issubset(eligible_keys)]
        if len(valid_rows) == len(eligible):
            break
        eligible = valid_rows
    eligible_keys = {module.module_key for module, _product, _monthly, _annual, _dependencies in eligible}
    products = {}
    for module, product, monthly, annual, dependencies in eligible:
        # Do not advertise a module whose dependencies cannot also be selected and priced.
        if not set(dependencies).issubset(eligible_keys):
            continue
        item = {"module_key": module.module_key, "name": module.name, "description": module.description,
                "product_key": product.product_key, "product_name": product.name, "currency": "KES",
                "monthly_amount": str(monthly), "annual_amount": str(annual),
                "dependencies": dependencies}
        products.setdefault(product.product_key, {"product_key": product.product_key, "name": product.name,
            "description": product.description, "modules": []})["modules"].append(item)
    selected_categories = [value.strip() for value in solution_categories.split(",") if value.strip()]
    pricing_config = db.query(PlatformGlobalConfig).filter_by(
        config_key="solution_category_pricing", is_current=True
    ).first()
    settings_config = db.query(PlatformGlobalConfig).filter_by(
        config_key="solution_category_settings", is_current=True
    ).first()
    category_pricing = pricing_config.value if pricing_config and isinstance(pricing_config.value, dict) else {}
    category_settings = settings_config.value if settings_config and isinstance(settings_config.value, dict) else {}
    try:
        packages = build_bos_packages(
            eligible, selected_categories=selected_categories,
            category_pricing=category_pricing, category_settings=category_settings,
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    category_rows = []
    for key, name in BOS_CATEGORY_NAMES.items():
        category_modules = [row for row in eligible if _bos_category(row[0]) == key]
        category_rows.append({
            "key": key, "name": name, "available": bool(category_modules),
            "pricing": category_pricing.get(key, {}),
            "settings": category_settings.get(key, {"enabled": True, "starter_included": key in {"finance-accounting", "sales-customer-operations"}, "enterprise_included": True}),
            "modules": [{"module_key": row[0].module_key, "name": row[0].name,
                         "monthly_amount": str(row[2]), "annual_amount": str(row[3])}
                        for row in category_modules],
        })
    return {"products": list(products.values()), "solutions": category_rows,
            "plans": packages, "legacy_plans": build_registration_plans(eligible)}


@router.get("/products")
def get_public_products(limit: int = Query(default=100, ge=1, le=200), db: Session = Depends(get_db)):
    """Public catalogue. No tenant, subscription, entitlement, internal metadata or cost fields."""
    return list_public_products(db, limit)
