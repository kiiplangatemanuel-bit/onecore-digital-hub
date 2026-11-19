from pathlib import Path


def test_support_api_privileges_migration_is_ordered_and_keeps_rls_narrow():
    migration = (
        Path(__file__).parents[1]
        / "migrations"
        / "versions"
        / "0131_support_api_table_privileges.py"
    ).read_text()

    assert 'revision = "0131_support_api_table_privileges"' in migration
    assert 'down_revision = "0130_public_support_audit_rls"' in migration
    assert "GRANT SELECT, INSERT, UPDATE" in migration
    assert "public.support_ticket_verifications" in migration
    assert "public.support_notifications" in migration
    assert "public.support_attachments" in migration
    assert "GRANT SELECT, INSERT" in migration
    assert "public.support_ticket_events" in migration
    assert "GRANT DELETE" not in migration
    assert "FORCE ROW LEVEL SECURITY" not in migration
