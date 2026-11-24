from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory


def test_alembic_migrations_have_one_merged_head():
    api_root = Path(__file__).resolve().parents[1]
    config = Config(str(api_root / "alembic.ini"))
    config.set_main_option("script_location", str(api_root / "migrations"))
    script = ScriptDirectory.from_config(config)

    # BOS commercial contract and finance bank-allocation migrations remain one linear head.
    assert script.get_heads() == ["0148_accounting_bank_match_allocations"]

    latest = script.get_revision("0148_accounting_bank_match_allocations")
    assert latest.down_revision == "0147_subscription_commercial_snapshot"
    previous = script.get_revision("0147_subscription_commercial_snapshot")
    assert previous.down_revision == "0146_bos_commercial_catalogue"
    current = script.get_revision("0146_bos_commercial_catalogue")
    assert current.down_revision == "0145_global_organization_knowledge"
    assert script.get_revision(current.down_revision).down_revision == "0144_knowledge_root_superadmin_audience_rls"
    assert script.get_revision("0144_knowledge_root_superadmin_audience_rls").down_revision == "0143_public_homepage_image_read"
    assert script.get_revision("0143_public_homepage_image_read").down_revision == "0142_superadmin_maintenance_no_approval"

    merge_revision = script.get_revision("0141_merge_inventory_landed_costs_head")
    assert set(merge_revision.down_revision) == {
        "0110_inventory_landed_costs",
        "0140_merge_platform_api_and_knowledge_heads",
    }
