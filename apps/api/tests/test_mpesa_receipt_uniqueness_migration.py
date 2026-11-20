from pathlib import Path


def test_mpesa_refund_receipt_migration_is_fail_closed_and_unique():
    migration = Path(__file__).parents[1] / "migrations" / "versions" / "0133_mpesa_refund_receipt_unique.py"
    source = migration.read_text(encoding="utf-8")
    assert 'revision = "0133_mpesa_refund_receipt_unique"' in source
    assert 'down_revision = "0132_organization_mfa_policy"' in source
    assert "HAVING COUNT(*) > 1" in source
    assert '"uq_mpesa_refund_receipt_nonempty"' in source
    assert "unique=True" in source
    assert 'mpesa_receipt_number <> \'\'' in source
