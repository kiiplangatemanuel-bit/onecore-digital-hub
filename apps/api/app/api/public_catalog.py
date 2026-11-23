"""Read-only public product catalogue; deliberately separate from Superadmin APIs."""
from decimal import Decimal
from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.platform_catalog_models import PlatformProduct, PlatformModule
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
    category_pricing = pricing_config.value if pricing_config and isinstance(pricing_config.value, dict) else {}
    try:
        packages = build_bos_packages(
            eligible, selected_categories=selected_categories,
            category_pricing=category_pricing,
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    category_rows = []
    for key, name in BOS_CATEGORY_NAMES.items():
        category_modules = [row for row in eligible if _bos_category(row[0]) == key]
        category_rows.append({
            "key": key, "name": name, "available": bool(category_modules),
            "pricing": category_pricing.get(key, {}),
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
