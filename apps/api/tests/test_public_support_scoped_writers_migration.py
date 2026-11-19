from pathlib import Path


def test_public_support_scoped_writers_keep_rls_and_validate_exact_ticket():
    migration = (
        Path(__file__).parents[1]
        / "migrations"
        / "versions"
        / "0135_public_support_scoped_writers.py"
    ).read_text()

    assert 'revision = "0135_public_support_scoped_writers"' in migration
    assert 'down_revision = ("0134_merge_support_runtime_grant_heads", "0132_public_support_audit_writer")' in migration
    assert "onecore_insert_public_support_verification" in migration
    assert "onecore_insert_public_support_notification" in migration
    assert "t.ticket_number = p_ticket_number" in migration
    assert "t.guest_token_hash = p_guest_token_hash" in migration
    assert "t.created_by_user_id IS NULL" in migration
    assert "t.organization_id IS NULL" in migration
    assert "u.is_active = true" in migration
    assert "support_admin" in migration
    assert "REVOKE ALL ON FUNCTION" in migration
    assert "GRANT EXECUTE ON FUNCTION" in migration
    assert "DISABLE ROW LEVEL SECURITY" not in migration
    assert "BYPASSRLS" not in migration
    assert "GRANT INSERT ON TABLE" not in migration


def test_public_support_guest_inserts_use_scoped_writers_on_postgresql():
    source = (Path(__file__).parents[1] / "app" / "api" / "support.py").read_text()

    assert "public.onecore_insert_public_support_verification" in source
    assert "public.onecore_insert_public_support_notification" in source
    assert "ticket.guest_token_hash" in source
    assert "db.add(verification)" in source  # non-PostgreSQL fallback remains
