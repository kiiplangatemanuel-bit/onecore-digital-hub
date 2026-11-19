from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory


def test_alembic_migrations_have_one_merged_head():
    api_root = Path(__file__).resolve().parents[1]
    config = Config(str(api_root / "alembic.ini"))
    config.set_main_option("script_location", str(api_root / "migrations"))
    script = ScriptDirectory.from_config(config)

    assert script.get_heads() == ["0134_merge_support_runtime_grant_heads"]
    merge_revision = script.get_revision("0134_merge_support_runtime_grant_heads")
    assert set(merge_revision.down_revision) == {
        "0133_mpesa_refund_receipt_unique",
        "0131_support_verification_runtime_grants",
    }
