from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory


def test_alembic_migrations_have_one_merged_head():
    api_root = Path(__file__).resolve().parents[1]
    config = Config(str(api_root / "alembic.ini"))
    config.set_main_option("script_location", str(api_root / "migrations"))
    script = ScriptDirectory.from_config(config)

    # Preserve both inventory/workflow branches and append BOS catalogue after
    # the current single migration head.
    assert script.get_heads() == ["0151_kra_etims_tax_management"]
    current = script.get_revision("0151_kra_etims_tax_management")
    assert current.down_revision == "0150_bos_commercial_catalogue"
    catalogue = script.get_revision(current.down_revision)
    assert catalogue.down_revision == "0149_inventory_cost_allocations_branch_scope"
    branch_scope = script.get_revision(catalogue.down_revision)
    assert branch_scope.down_revision == "0148_merge_workflow_inventory_cost_heads"
    merge_revision = script.get_revision(branch_scope.down_revision)
    assert set(merge_revision.down_revision) == {
        "0148_inventory_adjustment_transfer_costs",
        "0147_workflow_notification_dead_letter",
    }
    inventory_revision = script.get_revision("0147_inventory_cost_allocations")
    workflow_revision = script.get_revision("0147_workflow_notification_dead_letter")
    assert inventory_revision.down_revision == "0146_restrict_developer_api_admin_execute"
    assert workflow_revision.down_revision == "0146_restrict_developer_api_admin_execute"
    revision_0146 = script.get_revision("0146_restrict_developer_api_admin_execute")
    assert revision_0146.down_revision == "0145_global_organization_knowledge"
    merge_0141 = script.get_revision("0141_merge_inventory_landed_costs_head")
    assert set(merge_0141.down_revision) == {
        "0110_inventory_landed_costs",
        "0140_merge_platform_api_and_knowledge_heads",
    }
}