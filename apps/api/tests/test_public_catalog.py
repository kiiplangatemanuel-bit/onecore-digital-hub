from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.models import User
from app.core.platform_catalog_models import PlatformProduct, PlatformModule
from app.core.platform_solution_models import (
    PlatformSolutionCategory, PlatformSolutionCapability, PlatformSolutionCategoryPrice,
)
from app.api.public_catalog import list_public_products, list_bos_solution_categories


def test_public_catalog_only_returns_explicitly_published_active_products():
    engine = create_engine("sqlite://")
    PlatformProduct.__table__.create(engine)
    with Session(engine) as db:
        db.add_all([
            PlatformProduct(product_key="published-suite", name="Published Suite",
                            description="Internal description", category="business", status="active",
                            current_version="2.1.0", metadata_json={
                                "public_listing": True,
                                "public_description": "Public summary",
                                "public_features": ["Feature one", "Feature two"],
                                "public_url": "/products/published-suite",
                                "internal_cost": 99999,
                                "tenant_entitlements": ["private-module"],
                            }),
            PlatformProduct(product_key="draft-suite", name="Draft Suite", status="draft",
                            metadata_json={"public_listing": True}),
            PlatformProduct(product_key="hidden-suite", name="Hidden Suite", status="active",
                            metadata_json={"public_listing": False}),
        ])
        db.commit()
        result = list_public_products(db)
        assert len(result) == 1
        assert result[0] == {
            "slug": "published-suite",
            "name": "Published Suite",
            "description": "Public summary",
            "category": "business",
            "version": "2.1.0",
            "features": ["Feature one", "Feature two"],
            "url": "/products/published-suite",
        }
        assert "internal_cost" not in result[0]
        assert "tenant_entitlements" not in result[0]
    engine.dispose()


def test_public_catalog_route_is_registered():
    from app.main import app
    assert "/api/v1/catalog/products" in app.openapi()["paths"]



def test_public_solution_catalogue_route_is_registered_once_from_commercial_catalogue():
    from app.main import app

    matching = [
        route for route in app.routes
        if getattr(route, "path", None) == "/api/v1/catalog/solutions"
        and "GET" in (getattr(route, "methods", set()) or set())
    ]
    assert len(matching) == 1
    assert matching[0].endpoint.__module__ == "app.api.public_catalog"
    assert "/api/v1/catalog/solutions" in app.openapi()["paths"]


def test_public_catalog_limit_applies_after_publication_filter():
    engine = create_engine("sqlite://")
    PlatformProduct.__table__.create(engine)
    with Session(engine) as db:
        db.add_all([
            PlatformProduct(product_key="hidden-first", name="A Hidden", status="active",
                            metadata_json={"public_listing": False}),
            PlatformProduct(product_key="public-second", name="B Public", status="active",
                            metadata_json={"public_listing": True, "public_description": "Visible"}),
        ])
        db.commit()
        result = list_public_products(db, limit=1)
        assert [item["slug"] for item in result] == ["public-second"]
    engine.dispose()



def test_public_solution_catalogue_exposes_only_published_configured_capabilities_and_approved_price():
    from datetime import datetime, timedelta, timezone

    engine = create_engine("sqlite://")
    for table in (
        User.__table__, PlatformProduct.__table__, PlatformModule.__table__,
        PlatformSolutionCategory.__table__, PlatformSolutionCapability.__table__,
        PlatformSolutionCategoryPrice.__table__,
    ):
        table.create(engine)
    try:
        with Session(engine) as db:
            actor = User(email="public-catalogue-reviewer@example.test", full_name="Reviewer", password_hash="x")
            product = PlatformProduct(product_key="onecore-finance", name="Finance Suite", status="active")
            category = PlatformSolutionCategory(
                category_key="finance-accounting", name="Finance & Accounting", status="active",
            )
            draft_category = PlatformSolutionCategory(
                category_key="draft-category", name="Draft Category", status="draft",
            )
            db.add_all([actor, product, category, draft_category])
            db.flush()
            finance = PlatformModule(product_id=product.id, module_key="finance", name="Finance", status="active")
            billing = PlatformModule(product_id=product.id, module_key="billing", name="Billing", status="active")
            hidden = PlatformModule(product_id=product.id, module_key="accounting", name="Draft Accounting", status="draft")
            db.add_all([finance, billing, hidden])
            db.flush()
            db.add_all([
                PlatformSolutionCapability(category_id=category.id, module_key="finance", is_required=True),
                PlatformSolutionCapability(category_id=category.id, module_key="billing", is_required=True),
                PlatformSolutionCapability(category_id=draft_category.id, module_key="accounting", is_required=True),
            ])
            db.add(PlatformSolutionCategoryPrice(
                category_id=category.id, version=1, monthly_amount=1200, annual_amount=12000,
                currency="KES", is_current=True,
                effective_from=datetime.now(timezone.utc) - timedelta(days=1),
                created_by_user_id=actor.id, change_reason="Initial approved price",
                approval_status="approved", approved_by_user_id=actor.id,
                approved_at=datetime.now(timezone.utc), approval_reason="Independent approval",
            ))
            db.commit()

            result = list_bos_solution_categories(db)
            finance_solution = next(item for item in result if item["key"] == "finance-accounting")
            assert {item["module_key"] for item in finance_solution["configured_capabilities"]} == {"finance", "billing"}
            assert finance_solution["publication_readiness"] == "ready"
            assert finance_solution["category_price"] == {
                "enabled": True, "monthly_amount": "1200.00", "annual_amount": "12000.00",
                "currency": "KES", "version": 1,
            }
            assert all(item["key"] != "draft-category" for item in result)
    finally:
        engine.dispose()
