from pathlib import Path


def test_staff_messaging_migration_has_private_postgres_rls_policies():
    migration = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0188_platform_staff_messaging.py"
    source = migration.read_text(encoding="utf-8")
    assert 'revision = "0188_platform_staff_messaging"' in source
    assert 'down_revision = "0187_alembic_version_outside_rls"' in source
    assert 'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY' in source
    assert "platform_conversation_read" in source
    assert "platform_member_read" in source
    assert "platform_member_update_read_cursor" in source
    assert "platform_message_read" in source
    assert "platform_message_send" in source
    assert "platform_mention_read" in source
    assert "platform_mention_create" in source
    assert "platform_is_conversation_member" in source
    assert "GRANT EXECUTE ON FUNCTION public.platform_is_conversation_member(integer, integer) TO onecore_api" in source
    assert "mentioned_user_id)))" in source
