from pathlib import Path
import importlib.util


def test_organization_mfa_policy_migration_is_additive_and_defaults_off():
    migration_path = Path(__file__).parents[1] / "migrations" / "versions" / "0132_organization_mfa_policy.py"
    spec = importlib.util.spec_from_file_location("organization_mfa_policy_migration", migration_path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)

    assert module.revision == "0132_organization_mfa_policy"
    assert module.down_revision == "0131_support_api_grants"
    # The policy is opt-in so existing organizations retain their current login behaviour.
    source = migration_path.read_text(encoding="utf-8")
    assert "server_default=sa.false()" in source
    assert 'op.add_column("organizations"' in source or '        "organizations",' in source
    assert "op.drop_column" in source
