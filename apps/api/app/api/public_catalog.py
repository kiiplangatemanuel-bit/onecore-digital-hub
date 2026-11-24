"""Read-only public product catalogue; deliberately separate from Superadmin APIs."""
from decimal import Decimal
from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.platform_catalog_models import PlatformProduct, PlatformModule
from app.core.platform_solution_models import (
    PlatformSolutionCategory, PlatformSolutionCapability, PlatformSolutionCategoryPrice,
    PlatformCommercialPackage, PlatformPackageCategory,
)
from app.services.registration_plans import _price, build_registration_plans, build_bos_packages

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


def _commercial_catalogue(db: Session):
    """Load the published commercial structure and explicit capability ownership."""
    categories = (db.query(PlatformSolutionCategory)
        .filter(PlatformSolutionCategory.status == "active")
        .order_by(PlatformSolutionCategory.sort_order, PlatformSolutionCategory.category_key).all())
    category_ids = {row.category_key: row.id for row in categories}
    names = {row.category_key: row.name for row in categories}
    capability_rows = (db.query(PlatformSolutionCapability, PlatformModule, PlatformProduct)
        .join(PlatformModule, PlatformModule.module_key == PlatformSolutionCapability.module_key)
        .join(PlatformProduct, PlatformProduct.id == PlatformModule.product_id)
        .filter(PlatformModule.status == "active", PlatformProduct.status == "active").all())
    capability_map = {row.category_key: set() for row in categories}
    capability_names = {row.category_key: {} for row in categories}
    for ownership, module, product in capability_rows:
        category = next((item.category_key for item in categories if item.id == ownership.category_id), None)
        if category:
            capability_map[category].add(module.module_key)
            capability_names[category][module.module_key] = {
                "module_key": module.module_key, "name": module.name,
                "description": module.description or "", "product_key": product.product_key,
            }
    package_rows = (db.query(PlatformCommercialPackage, PlatformPackageCategory, PlatformSolutionCategory)
        .join(PlatformPackageCategory, PlatformPackageCategory.package_id == PlatformCommercialPackage.id)
        .join(PlatformSolutionCategory, PlatformSolutionCategory.id == PlatformPackageCategory.category_id)
        .filter(PlatformCommercialPackage.status == "active").all())
    starter_categories = tuple(category.category_key for package, _link, category in package_rows
                                if package.package_code == "starter" and _link.selection_mode == "included")
    enterprise_categories = tuple(category.category_key for package, _link, category in package_rows
                                   if package.package_code == "enterprise" and _link.selection_mode == "included")
    package_discounts = {package.package_code: package.discount_percent for package, _link, _category in package_rows}
    price_rows = (db.query(PlatformSolutionCategoryPrice)
        .filter(PlatformSolutionCategoryPrice.is_current.is_(True)).all())
    category_pricing = {}
    for price in price_rows:
        category = next((key for key, value in category_ids.items() if value == price.category_id), None)
        if category:
            category_pricing[category] = {
                "enabled": True, "monthly_amount": str(price.monthly_amount),
                "annual_amount": str(price.annual_amount), "currency": price.currency,
                "version": price.version,
            }
    category_settings = {
        row.category_key: {
            "enabled": row.status == "active",
            "starter_included": row.category_key in starter_categories,
            "enterprise_included": row.category_key in enterprise_categories,
        } for row in categories
    }
    return categories, capability_map, capability_names, category_pricing, category_settings, starter_categories, enterprise_categories, package_discounts


@router.get("/solutions")
def list_bos_solution_categories(db: Session = Depends(get_db)):
    categories, capability_map, capability_names, _prices, _settings, _starter, _enterprise, _discounts = _commercial_catalogue(db)
    return [{
        "key": row.category_key, "name": row.name, "description": row.description,
        "workflow": row.workflow, "shared_engines": row.shared_engines or [],
        "availability": "configured" if capability_map.get(row.category_key) else "not_configured",
        "configured_capabilities": list(capability_names.get(row.category_key, {}).values()),
    } for row in categories]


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
    (categories, capability_map, capability_names, category_pricing, category_settings,
     starter_categories, enterprise_categories, package_discounts) = _commercial_catalogue(db)
    category_names = {row.category_key: row.name for row in categories}
    # The persisted package catalogue is authoritative for package availability
    # and category composition. The builder applies the persisted enterprise
    # discount rather than carrying a second hard-coded commercial rule.
    enterprise_discount = package_discounts.get("enterprise", 10)
    try:
        packages = build_bos_packages(
            eligible, selected_categories=selected_categories,
            category_pricing=category_pricing, category_settings=category_settings,
            category_capabilities=capability_map, category_names=category_names,
            starter_categories=starter_categories, enterprise_categories=enterprise_categories,
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    for package in packages:
        if package["code"] == "enterprise":
            package["discount_percent"] = enterprise_discount
            factor = Decimal("1") - Decimal(str(enterprise_discount)) / Decimal("100")
            # The package builder's existing default discount is replaced by
            # the authoritative persisted discount in the public quote.
            raw_monthly = Decimal(package["monthly_amount"]) / Decimal("0.90") if enterprise_discount != 10 else Decimal(package["monthly_amount"])
            raw_annual = Decimal(package["annual_amount"]) / Decimal("0.90") if enterprise_discount != 10 else Decimal(package["annual_amount"])
            package["monthly_amount"] = str((raw_monthly * factor).quantize(Decimal("1")))
            package["annual_amount"] = str((raw_annual * factor).quantize(Decimal("1")))
    category_rows = []
    for category in categories:
        key = category.category_key
        category_modules = [row for row in eligible if row[0].module_key in capability_map.get(key, set())]
        category_rows.append({
            "key": key, "name": category.name, "available": bool(category_modules),
            "pricing": category_pricing.get(key, {}),
            "settings": category_settings.get(key, {}),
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
