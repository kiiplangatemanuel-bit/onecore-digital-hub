from pathlib import Path


def test_bos_core_category_requirements_are_versioned_and_fail_closed():
    migration = (
        Path(__file__).resolve().parents[1]
        / "migrations" / "versions" / "0159_bos_category_core_requirements.py"
    )
    source = migration.read_text(encoding="utf-8")
    assert 'revision = "0159_bos_category_core_requirements"' in source
    assert 'down_revision = "0158_merge_sacco_workforce_healthcare_heads"' in source
    assert "is_required = TRUE" in source
    assert "Cannot mark BOS core capabilities required" in source
    for key in (
        "finance-accounting", "people-workforce", "inventory-supply-chain",
        "sales-customer-operations", "education-management",
        "healthcare-management", "hospitality-property",
        "financial-institutions", "platform-intelligence",
    ):
        assert key in source
