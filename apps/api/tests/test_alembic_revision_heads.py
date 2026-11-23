from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory


def test_alembic_migrations_have_one_merged_head():
    api_root = Path(__file__).resolve().parents[1]
    config = Config(str(api_root / "alembic.ini"))
    config.set_main_option("script_location", str(api_root / "migrations"))
    script = ScriptDirectory.from_config(config)

    # The platform merge at 0141 is followed by the maintenance, homepage
    # metadata and knowledge-base policy migrations through the current head.
    assert script.get_heads() == ["0145_global_organization_knowledge"]

    current = script.get_revision("0145_global_organization_knowledge")
    assert current.down_revision == "0144_knowledge_root_superadmin_audience_rls"
    assert script.get_revision(current.down_revision).down_revision == "0143_public_homepage_image_read"
    assert script.get_revision("0143_public_homepage_image_read").down_revision == "0142_superadmin_maintenance_no_approval"

    merge_revision = script.get_revision("0141_merge_inventory_landed_costs_head")
    assert set(merge_revision.down_revision) == {
        "0110_inventory_landed_costs",
        "0140_merge_platform_api_and_knowledge_heads",
    }
