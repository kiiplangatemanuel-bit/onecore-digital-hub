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
from app.services.registration_plans import (
    _price, _bos_explicit_price, BOS_REQUIRED_CAPABILITIES,
    build_registration_plans, build_bos_packages,
)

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
            metadata = module.metadata_json if isinstance(module.metadata_json, dict) else {}
            pricing = metadata.get("registration_pricing") if isinstance(metadata.get("registration_pricing"), dict) else {}
            capability_names[category][module.module_key] = {
                "module_key": module.module_key, "name": module.name,
                "description": module.description or "", "product_key": product.product_key,
                "pricing_ready": _bos_explicit_price(pricing, "monthly") is not None
                    and _bos_explicit_price(pricing, "annual") is not None,
            }
    active_packages = (db.query(PlatformCommercialPackage)
        .filter(PlatformCommercialPackage.status == "active")
        .order_by(PlatformCommercialPackage.package_code, PlatformCommercialPackage.version.desc()).all())
    latest_packages = {}
    for package in active_packages:
        latest_packages.setdefault(package.package_code, package)
    latest_package_ids = [package.id for package in latest_packages.values()]
    package_rows = (db.query(PlatformCommercialPackage, PlatformPackageCategory, PlatformSolutionCategory)
        .join(PlatformPackageCategory, PlatformPackageCategory.package_id == PlatformCommercialPackage.id)
        .join(PlatformSolutionCategory, PlatformSolutionCategory.id == PlatformPackageCategory.category_id)
        .filter(PlatformCommercialPackage.id.in_(latest_package_ids)).all()) if latest_package_ids else []
    starter_categories = tuple(category.category_key for package, _link, category in package_rows
                                if package.package_code == "starter" and _link.selection_mode == "included")
    enterprise_categories = tuple(category.category_key for package, _link, category in package_rows
                                   if package.package_code == "enterprise" and _link.selection_mode == "included")
    package_discounts = {code: package.discount_percent for code, package in latest_packages.items()}
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)
    price_rows = (db.query(PlatformSolutionCategoryPrice)
        .filter(
            PlatformSolutionCategoryPrice.approval_status == "approved",
            PlatformSolutionCategoryPrice.effective_from <= now,
            (PlatformSolutionCategoryPrice.effective_to.is_(None)
             | (PlatformSolutionCategoryPrice.effective_to > now)),
        ).all())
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


def _valid_category_price(price):
    if not isinstance(price, dict) or price.get("enabled") is not True:
        return False
    try:
        monthly = Decimal(str(price.get("monthly_amount", "")))
        annual = Decimal(str(price.get("annual_amount", "")))
        return bool(
            str(price.get("currency", "KES")).upper() == "KES"
            and monthly.is_finite() and annual.is_finite()
            and monthly > 0 and annual > 0
            and monthly == monthly.quantize(Decimal("1"))
            and annual == annual.quantize(Decimal("1"))
        )
    except Exception:
        return False


@router.get("/solutions")
def list_bos_solution_categories(db: Session = Depends(get_db)):
    categories, capability_map, capability_names, prices, _settings, _starter, _enterprise, _discounts = _commercial_catalogue(db)
    result = []
    for row in categories:
        key = row.category_key
        configured = capability_map.get(key, set())
        missing_required = sorted(BOS_REQUIRED_CAPABILITIES.get(key, set()) - configured)
        category_price = prices.get(key) if _valid_category_price(prices.get(key)) else None
        missing_pricing = [] if category_price else sorted(
            module_key for module_key, capability in capability_names.get(key, {}).items()
            if not capability.get("pricing_ready")
        )
        result.append({
            "key": key, "name": row.name, "description": row.description,
            "workflow": row.workflow, "shared_engines": row.shared_engines or [],
            "availability": "configured" if configured else "not_configured",
            "configured_capabilities": list(capability_names.get(key, {}).values()),
            "publication_readiness": "ready" if not missing_required and not missing_pricing else "blocked",
            "missing_required_capabilities": missing_required,
            "pricing_readiness": "ready" if category_price or not missing_pricing else "blocked",
            "missing_pricing_capabilities": missing_pricing,
            "category_price": category_price,
        })
    return result


@router.get("/registration-options")
def get_registration_options(solution_categories: str = Query(default="", max_length=500), db: Session = Depends(get_db)):
    """Public signup catalogue with only complete, explicitly priced BOS categories."""
    (categories, capability_map, capability_names, category_pricing, category_settings,
     starter_categories, enterprise_categories, package_discounts) = _commercial_catalogue(db)
    category_names = {row.category_key: row.name for row in categories}
    ready_categories = set()
    for category in categories:
        key = category.category_key
        configured = capability_map.get(key, set())
        missing_required = BOS_REQUIRED_CAPABILITIES.get(key, set()) - configured
        category_price_ready = _valid_category_price(category_pricing.get(key))
        capability_prices_ready = all(
            capability_names.get(key, {}).get(module_key, {}).get("pricing_ready", False)
            for module_key in configured
        )
        if not missing_required and (category_price_ready or capability_prices_ready):
            ready_categories.add(key)

    rows = (
        db.query(PlatformModule, PlatformProduct)
        .join(PlatformProduct, PlatformProduct.id == PlatformModule.product_id)
        .filter(PlatformModule.status == "active", PlatformProduct.status == "active")
        .order_by(PlatformProduct.name, PlatformModule.name).all()
    )
    eligible = []
    legacy_eligible = []
    for module, product in rows:
        module_category = next(
            (key for key, keys in capability_map.items() if module.module_key in keys),
            None,
        )
        if module_category not in ready_categories:
            continue
        metadata = module.metadata_json if isinstance(module.metadata_json, dict) else {}
        configured_pricing = metadata.get("registration_pricing")
        pricing = configured_pricing if isinstance(configured_pricing, dict) else {}
        category_priced = _valid_category_price(category_pricing.get(module_category))
        if category_priced:
            monthly = annual = Decimal("0")
        else:
            monthly = _bos_explicit_price(pricing, "monthly")
            annual = _bos_explicit_price(pricing, "annual")
            if monthly is None or annual is None:
                continue
        dependencies = module.dependencies if isinstance(module.dependencies, list) else []
        row = (module, product, monthly, annual, [str(value) for value in dependencies])
        eligible.append(row)
        if not category_priced:
            legacy_eligible.append(row)

    while True:
        eligible_keys = {module.module_key for module, _product, _monthly, _annual, _dependencies in eligible}
        valid_rows = [row for row in eligible if set(row[4]).issubset(eligible_keys)]
        if len(valid_rows) == len(eligible):
            break
        eligible = valid_rows
    eligible_keys = {module.module_key for module, _product, _monthly, _annual, _dependencies in eligible}
    products = {}
    for module, product, monthly, annual, dependencies in eligible:
        if not set(dependencies).issubset(eligible_keys):
            continue
        module_category = next((key for key, keys in capability_map.items() if module.module_key in keys), None)
        category_priced = _valid_category_price(category_pricing.get(module_category))
        item = {"module_key": module.module_key, "name": module.name, "description": module.description,
                "product_key": product.product_key, "product_name": product.name, "currency": "KES",
                "monthly_amount": str(monthly), "annual_amount": str(annual),
                "pricing_source": "solution_category" if category_priced else "capability",
                "solution_category": module_category, "dependencies": dependencies}
        products.setdefault(product.product_key, {"product_key": product.product_key, "name": product.name,
            "description": product.description, "modules": []})["modules"].append(item)

    selected_categories = [value.strip() for value in solution_categories.split(",") if value.strip()]
    try:
        packages = build_bos_packages(
            eligible, selected_categories=selected_categories,
            category_pricing=category_pricing, category_settings=category_settings,
            category_capabilities=capability_map, category_names=category_names,
            starter_categories=starter_categories, enterprise_categories=enterprise_categories,
            enterprise_discount_percent=package_discounts.get("enterprise", 10),
            category_required_capabilities=BOS_REQUIRED_CAPABILITIES,
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    category_rows = []
    for category in categories:
        key = category.category_key
        configured = capability_map.get(key, set())
        missing_required = sorted(BOS_REQUIRED_CAPABILITIES.get(key, set()) - configured)
        category_price_ready = _valid_category_price(category_pricing.get(key))
        missing_pricing = [] if category_price_ready else sorted(
            module_key for module_key in configured
            if not capability_names.get(key, {}).get(module_key, {}).get("pricing_ready", False)
        )
        category_modules = [row for row in eligible if row[0].module_key in configured]
        category_rows.append({
            "key": key, "name": category.name, "available": key in ready_categories,
            "publication_readiness": "ready" if not missing_required and not missing_pricing else "blocked",
            "missing_required_capabilities": missing_required,
            "pricing_readiness": "ready" if category_price_ready or not missing_pricing else "blocked",
            "missing_pricing_capabilities": missing_pricing,
            "pricing": category_pricing.get(key, {}),
            "settings": category_settings.get(key, {}),
            "modules": [{"module_key": row[0].module_key, "name": row[0].name,
                         "monthly_amount": str(row[2]), "annual_amount": str(row[3]),
                         "pricing_source": "solution_category" if category_price_ready else "capability"}
                        for row in category_modules],
        })
    return {"products": list(products.values()), "solutions": category_rows,
            "plans": packages, "legacy_plans": build_registration_plans(legacy_eligible)}


@router.get("/products")
def get_public_products(limit: int = Query(default=100, ge=1, le=200), db: Session = Depends(get_db)):
    """Public catalogue. No tenant, subscription, entitlement, internal metadata or cost fields."""
    return list_public_products(db, limit)
