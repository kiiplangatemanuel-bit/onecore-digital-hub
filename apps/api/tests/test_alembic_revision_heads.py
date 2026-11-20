from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory


def test_alembic_migrations_have_one_merged_head():
    api_root = Path(__file__).resolve().parents[1]
    config = Config(str(api_root / "alembic.ini"))
    config.set_main_option("script_location", str(api_root / "migrations"))
    script = ScriptDirectory.from_config(config)

    assert script.get_heads() == ["0141_merge_inventory_landed_costs_head"]
    merge_revision = script.get_revision("0141_merge_inventory_landed_costs_head")
    assert set(merge_revision.down_revision) == {
        "0110_inventory_landed_costs",
        "0140_merge_platform_api_and_knowledge_heads",
    }
