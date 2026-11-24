from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.platform_catalog_models import PlatformModule, PlatformProduct
from app.api.solution_catalog import SOLUTION_CATEGORIES, list_solution_categories


def test_solution_catalog_always_returns_nine_integrated_categories():
    engine = create_engine("sqlite://")
    PlatformProduct.__table__.create(engine)
    PlatformModule.__table__.create(engine)
    with Session(engine) as db:
        result = list_solution_categories(db)
    assert len(result) == 9
    assert [item["key"] for item in result] == [item["key"] for item in SOLUTION_CATEGORIES]
    assert all("shared_engines" in item and "workflow" in item for item in result)
    assert all(item["availability"] == "not_configured" for item in result)
    engine.dispose()


def test_legacy_modules_are_grouped_inside_integrated_categories():
    engine = create_engine("sqlite://")
    PlatformProduct.__table__.create(engine)
    PlatformModule.__table__.create(engine)
    try:
        with Session(engine) as db:
            finance = PlatformProduct(product_key="onecore-business-suite", name="Legacy suite", status="active")
            health = PlatformProduct(product_key="onecore-healthcare", name="Healthcare", status="active")
            db.add_all([finance, health])
            db.flush()
            db.add_all([
                PlatformModule(product_id=finance.id, module_key="finance", name="General Ledger", status="active"),
                PlatformModule(product_id=finance.id, module_key="billing", name="Invoicing", status="active"),
                PlatformModule(product_id=health.id, module_key="pharmacy", name="Pharmacy", status="active"),
                PlatformModule(product_id=health.id, module_key="hospital", name="Hospital", status="disabled"),
            ])
            db.commit()
            result = {item["key"]: item for item in list_solution_categories(db)}

            finance_caps = result["finance-accounting"]["configured_capabilities"]
            assert {item["key"] for item in finance_caps} == {"finance", "billing"}
            assert result["finance-accounting"]["availability"] == "configured"

            healthcare_caps = result["healthcare-management"]["configured_capabilities"]
            assert [item["key"] for item in healthcare_caps] == ["pharmacy"]
            assert result["healthcare-management"]["availability"] == "configured"

            assert result["people-workforce"]["configured_capabilities"] == []
            assert result["people-workforce"]["availability"] == "not_configured"
    finally:
        engine.dispose()


def test_shared_platform_services_are_not_individual_solution_categories():
    category_keys = {item["key"] for item in SOLUTION_CATEGORIES}
    assert category_keys == {
        "finance-accounting", "people-workforce", "inventory-supply-chain",
        "sales-customer-operations", "education-management", "healthcare-management",
        "hospitality-property", "financial-institutions", "platform-intelligence",
    }
    assert "identity" not in category_keys
    assert "workflow" not in category_keys
    assert "documents" not in category_keys


def test_solution_catalog_includes_supporting_capabilities_and_blocks_incomplete_publication():
    engine = create_engine("sqlite://")
    PlatformProduct.__table__.create(engine)
    PlatformModule.__table__.create(engine)
    try:
        with Session(engine) as db:
            product = PlatformProduct(product_key="onecore-workforce", name="Workforce", status="active")
            db.add(product)
            db.flush()
            db.add(PlatformModule(product_id=product.id, module_key="payroll", name="Payroll", status="active"))
            db.flush()
            result = list_solution_categories(db)
        workforce = next(item for item in result if item["key"] == "people-workforce")
        assert [item["key"] for item in workforce["configured_capabilities"]] == ["payroll"]
        assert workforce["availability"] == "configured"
        assert workforce["publication_readiness"] == "blocked"
        assert workforce["missing_required_capabilities"] == ["hr"]
    finally:
        engine.dispose()
