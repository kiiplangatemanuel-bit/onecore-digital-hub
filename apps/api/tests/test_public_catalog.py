from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.platform_catalog_models import PlatformProduct
from app.api.public_catalog import list_public_products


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
