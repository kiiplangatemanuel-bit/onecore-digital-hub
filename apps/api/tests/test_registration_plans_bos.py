from types import SimpleNamespace

import pytest

from app.services.registration_plans import BOS_CATEGORY_NAMES, BOS_REQUIRED_CAPABILITIES, build_bos_packages


def _eligible(module_key, name, monthly, annual):
    module = SimpleNamespace(
        module_key=module_key, name=name, description="",
        metadata_json={"registration_pricing": {
            "enabled": True, "monthly_amount": str(monthly),
            "annual_amount": str(annual), "currency": "KES",
        }},
        dependencies=[],
    )
    product = SimpleNamespace(product_key="onecore-suite", name="OneCore")
    return (module, product, monthly, annual, [])


def test_custom_package_uses_superadmin_category_price_instead_of_capability_sum():
    eligible = [
        _eligible("finance", "General Ledger", 100, 1000),
        _eligible("billing", "Invoicing", 150, 1500),
    ]
    packages = build_bos_packages(
        eligible,
        selected_categories=["finance-accounting"],
        category_pricing={
            "finance-accounting": {
                "enabled": True, "monthly_amount": "300",
                "annual_amount": "3000", "currency": "KES",
            }
        },
    )
    custom = next(item for item in packages if item["code"] == "custom")
    assert custom["monthly_amount"] == "300"
    assert custom["annual_amount"] == "3000"
    assert custom["category_names"] == [BOS_CATEGORY_NAMES["finance-accounting"]]
    assert set(custom["module_keys"]) == {"finance", "billing"}


def test_disabled_category_price_falls_back_to_internal_capability_prices():
    eligible = [
        _eligible("finance", "General Ledger", 100, 1000),
        _eligible("billing", "Invoicing", 150, 1500),
    ]
    packages = build_bos_packages(
        eligible,
        selected_categories=["finance-accounting"],
        category_pricing={
            "finance-accounting": {
                "enabled": False, "monthly_amount": "300",
                "annual_amount": "3000", "currency": "KES",
            }
        },
    )
    custom = next(item for item in packages if item["code"] == "custom")
    assert custom["monthly_amount"] == "250"
    assert custom["annual_amount"] == "2500"



def test_superadmin_category_settings_control_custom_and_enterprise_composition():
    eligible = [
        _eligible("finance", "General Ledger", 100, 1000),
        _eligible("inventory", "Stock Control", 200, 2000),
    ]
    settings = {
        "finance-accounting": {"enabled": True, "starter_included": False, "enterprise_included": True},
        "inventory-supply-chain": {"enabled": False, "starter_included": False, "enterprise_included": False},
    }
    packages = build_bos_packages(
        eligible, category_settings=settings,
        category_required_capabilities={"finance-accounting": {"finance"}},
    )
    enterprise = next(item for item in packages if item["code"] == "enterprise")
    assert enterprise["module_keys"] == ["finance"]
    assert enterprise["solution_categories"] == ["finance-accounting"]


def test_disabled_solution_category_cannot_be_selected_for_custom_subscription():
    eligible = [_eligible("inventory", "Stock Control", 200, 2000)]
    with pytest.raises(ValueError, match="not currently available"):
        build_bos_packages(
            eligible,
            selected_categories=["inventory-supply-chain"],
            category_settings={"inventory-supply-chain": {"enabled": False}},
        )


def test_explicit_category_ownership_does_not_use_display_name_substrings():
    eligible = [
        _eligible("unknown_finance_dashboard", "Finance and Accounting", 100, 1000),
        _eligible("finance", "General Ledger", 200, 2000),
    ]
    packages = build_bos_packages(
        eligible,
        selected_categories=["finance-accounting"],
        category_capabilities={"finance-accounting": {"finance"}},
        category_names={"finance-accounting": "Finance & Accounting"},
        starter_categories=("finance-accounting",),
        enterprise_categories=("finance-accounting",),
    )
    custom = next(item for item in packages if item["code"] == "custom")
    assert custom["module_keys"] == ["finance"]


def test_enterprise_discount_comes_from_commercial_package_configuration():
    eligible = [
        _eligible("finance", "General Ledger", 100, 1000),
        _eligible("inventory", "Stock Control", 200, 2000),
    ]
    packages = build_bos_packages(
        eligible,
        category_capabilities={
            "finance-accounting": {"finance"},
            "inventory-supply-chain": {"inventory"},
        },
        category_names={
            "finance-accounting": "Finance & Accounting",
            "inventory-supply-chain": "Inventory & Supply Chain",
        },
        starter_categories=("finance-accounting",),
        enterprise_categories=("finance-accounting", "inventory-supply-chain"),
        enterprise_discount_percent=25,
    )
    enterprise = next(item for item in packages if item["code"] == "enterprise")
    assert enterprise["discount_percent"] == 25
    assert enterprise["monthly_amount"] == "225"
    assert enterprise["annual_amount"] == "2250"


def test_category_price_covers_every_capability_even_without_capability_level_price():
    module = SimpleNamespace(
        module_key="custom_gl", name="General Ledger", description="",
        metadata_json={}, dependencies=[],
    )
    product = SimpleNamespace(product_key="onecore-suite", name="OneCore")
    packages = build_bos_packages(
        [(module, product, None, None, [])],
        selected_categories=["finance-accounting"],
        category_capabilities={"finance-accounting": {"custom_gl"}},
        category_names={"finance-accounting": "Finance & Accounting"},
        starter_categories=(), enterprise_categories=("finance-accounting",),
        category_pricing={"finance-accounting": {
            "enabled": True, "monthly_amount": "300",
            "annual_amount": "3000", "currency": "KES",
        }},
    )
    custom = next(item for item in packages if item["code"] == "custom")
    assert custom["module_keys"] == ["custom_gl"]
    assert custom["monthly_amount"] == "300"
    assert custom["modules"][0]["monthly_amount"] is None
    assert custom["modules"][0]["pricing_source"] == "solution_category"


def test_enterprise_discount_rejects_non_finite_and_out_of_range_values():
    eligible = [_eligible("finance", "General Ledger", 100, 1000)]
    for discount in (-1, 100, 101, "NaN", "Infinity"):
        with pytest.raises(ValueError, match="Enterprise discount"):
            build_bos_packages(eligible, enterprise_discount_percent=discount)


def test_enterprise_is_not_offered_when_only_some_categories_have_core_capabilities():
    eligible = [
        _eligible("hr", "People & Workforce", 100, 1000),
        _eligible("inventory", "Inventory", 200, 2000),
    ]
    packages = build_bos_packages(eligible)
    assert not any(item["code"] == "enterprise" for item in packages)
    assert not any(item["code"] == "starter" for item in packages)


def test_custom_category_is_not_offered_when_its_required_core_capability_is_missing():
    eligible = [_eligible("inventory", "Inventory", 200, 2000)]
    packages = build_bos_packages(eligible, selected_categories=["inventory-supply-chain"])
    assert not any(item["code"] == "custom" for item in packages)


def test_bos_packages_never_use_legacy_heuristic_prices_when_superadmin_price_is_missing():
    module = SimpleNamespace(
        module_key="finance", name="General Ledger", description="",
        metadata_json={}, dependencies=[],
    )
    product = SimpleNamespace(product_key="onecore-suite", name="OneCore")
    packages = build_bos_packages(
        [(module, product, Decimal("100"), Decimal("1000"), [])],
        selected_categories=["finance-accounting"],
        category_capabilities={"finance-accounting": {"finance"}},
        category_names={"finance-accounting": "Finance & Accounting"},
        starter_categories=(), enterprise_categories=(),
    )
    assert not any(item["code"] == "custom" for item in packages)


def test_dynamic_active_capability_map_cannot_weaken_integrated_category_requirements():
    eligible = [
        _eligible("hr", "People & Workforce", 100, 1000),
        _eligible("inventory", "Inventory", 200, 2000),
    ]
    capability_map = {
        "people-workforce": {"hr"},
        "inventory-supply-chain": {"inventory"},
    }
    complete_people = build_bos_packages(
        eligible, selected_categories=["people-workforce"],
        category_capabilities=capability_map,
        category_names={"people-workforce": "People & Workforce", "inventory-supply-chain": "Inventory & Supply Chain"},
        starter_categories=(), enterprise_categories=(),
        category_required_capabilities=BOS_REQUIRED_CAPABILITIES,
    )
    assert any(item["code"] == "custom" for item in complete_people)
    incomplete_inventory = build_bos_packages(
        eligible, selected_categories=["inventory-supply-chain"],
        category_capabilities=capability_map,
        category_names={"people-workforce": "People & Workforce", "inventory-supply-chain": "Inventory & Supply Chain"},
        starter_categories=(), enterprise_categories=(),
        category_required_capabilities=BOS_REQUIRED_CAPABILITIES,
    )
    assert not any(item["code"] == "custom" for item in incomplete_inventory)
