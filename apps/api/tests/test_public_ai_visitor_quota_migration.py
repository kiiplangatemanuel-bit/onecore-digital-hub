from pathlib import Path


def test_public_ai_visitor_quota_migration_follows_current_merged_head():
    migration = (
        Path(__file__).resolve().parents[1]
        / "migrations"
        / "versions"
        / "0135_public_ai_visitor_quota.py"
    ).read_text(encoding="utf-8")

    assert 'revision = "0135_public_ai_visitor_quota"' in migration
    assert 'down_revision = "0134_merge_support_runtime_grant_heads"' in migration
    assert '"public_ai_visitors"' in migration
    assert "ENABLE ROW LEVEL SECURITY" in migration
    assert "FORCE ROW LEVEL SECURITY" in migration
    assert "GRANT SELECT, INSERT, UPDATE" in migration
