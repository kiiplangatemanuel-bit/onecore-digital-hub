from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.models import User
from app.core.platform_catalog_models import PlatformModule, PlatformProduct
from app.core.platform_solution_models import PlatformSolutionCategory, PlatformSolutionCategoryPrice
from app.api.solution_catalog import SOLUTION_CATEGORIES, list_solution_categories


def _create_catalog_tables(engine):
    for table in (
        User.__table__, PlatformProduct.__table__, PlatformModule.__table__,
        PlatformSolutionCategory.__table__, PlatformSolutionCategoryPrice.__table__,
    ):
        table.create(engine)


def test_solution_catalog_always_returns_nine_integrated_categories():
    engine = create_engine("sqlite://")
    _create_catalog_tables(engine)
    with Session(engine) as db:
        result = list_solution_categories(db)
    assert len(result) == 9
    assert [item["key"] for item in result] == [item["key"] for item in SOLUTION_CATEGORIES]
    assert all("shared_engines" in item and "workflow" in item for item in result)
    assert all(item["availability"] == "not_configured" for item in result)
    engine.dispose()


def test_legacy_modules_are_grouped_inside_integrated_categories():
    engine = create_engine("sqlite://")
    _create_catalog_tables(engine)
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
    _create_catalog_tables(engine)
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


def test_valid_category_price_covers_all_active_capabilities_for_publication_readiness():
    engine = create_engine("sqlite://")
    _create_catalog_tables(engine)
    try:
        with Session(engine) as db:
            actor = User(email="catalogue-price@example.test", full_name="Catalogue Admin", password_hash="x")
            product = PlatformProduct(product_key="onecore-business-suite", name="OneCore", status="active")
            category = PlatformSolutionCategory(category_key="finance-accounting", name="Finance & Accounting", status="active")
            db.add_all([actor, product, category]); db.flush()
            db.add_all([
                PlatformModule(product_id=product.id, module_key="finance", name="Finance", status="active", metadata_json={}),
                PlatformModule(product_id=product.id, module_key="billing", name="Billing", status="active", metadata_json={}),
            ])
            db.flush()
            db.add(PlatformSolutionCategoryPrice(
                category_id=category.id, version=1, monthly_amount=300, annual_amount=3000,
                currency="KES", is_current=True,
                effective_from=datetime.now(timezone.utc) - timedelta(days=1),
                created_by_user_id=actor.id, change_reason="Approved category subscription price",
                approval_status="approved", approved_by_user_id=actor.id,
                approved_at=datetime.now(timezone.utc), approval_reason="Approved for catalogue",
            ))
            db.commit()
            result = {item["key"]: item for item in list_solution_categories(db)}
        finance = result["finance-accounting"]
        assert finance["publication_readiness"] == "ready"
        assert finance["pricing_readiness"] == "ready"
        assert finance["missing_required_capabilities"] == []
        assert finance["missing_pricing_capabilities"] == []
        assert finance["category_price"] == {
            "monthly_amount": "300.00", "annual_amount": "3000.00", "currency": "KES",
        }
    finally:
        engine.dispose()


def test_unpriced_active_capabilities_block_publication_when_no_category_price_exists():
    engine = create_engine("sqlite://")
    _create_catalog_tables(engine)
    try:
        with Session(engine) as db:
            product = PlatformProduct(product_key="onecore-business-suite", name="OneCore", status="active")
            db.add(product); db.flush()
            db.add_all([
                PlatformModule(product_id=product.id, module_key="finance", name="Finance", status="active", metadata_json={}),
                PlatformModule(product_id=product.id, module_key="billing", name="Billing", status="active", metadata_json={}),
            ])
            db.commit()
            result = {item["key"]: item for item in list_solution_categories(db)}
        finance = result["finance-accounting"]
        assert finance["publication_readiness"] == "blocked"
        assert finance["pricing_readiness"] == "blocked"
        assert finance["missing_pricing_capabilities"] == ["billing", "finance"]
    finally:
        engine.dispose()

def test_custom_solution_groups_are_included_in_public_catalogue():
    engine = create_engine("sqlite://")
    _create_catalog_tables(engine)
    try:
        with Session(engine) as db:
            group = PlatformSolutionCategory(
                category_key="digital-transformation", name="Digital Transformation",
                description="Custom OneCore services", workflow="Assess → design → deliver",
                status="active", is_custom=True, sort_order=100,
            )
            product = PlatformProduct(
                product_key="onecore-digital-services", name="Digital Services",
                category="digital-transformation", status="active",
            )
            db.add_all([group, product])
            db.flush()
            db.add(PlatformModule(
                product_id=product.id, module_key="automation-studio",
                name="Automation Studio", status="active",
            ))
            db.commit()
            result = list_solution_categories(db)
        custom = next(item for item in result if item["key"] == "digital-transformation")
        assert custom["is_custom"] is True
        assert custom["name"] == "Digital Transformation"
        assert custom["availability"] == "configured"
        assert [item["key"] for item in custom["configured_capabilities"]] == ["automation-studio"]
    finally:
        engine.dispose()

