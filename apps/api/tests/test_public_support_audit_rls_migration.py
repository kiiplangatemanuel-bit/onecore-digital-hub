from pathlib import Path


def test_public_support_audit_policy_is_limited_to_the_guest_ticket():
    migration = (
        Path(__file__).parents[1]
        / "migrations"
        / "versions"
        / "0130_public_support_audit_rls.py"
    ).read_text()

    assert 'revision = "0130_public_support_audit_rls"' in migration
    assert 'down_revision = "0129_hr_employee_department"' in migration
    assert "FOR INSERT TO onecore_api" in migration
    assert "actor_user_id IS NULL" in migration
    assert "organization_id IS NULL" in migration
    assert "action = 'support.ticket.created'" in migration
    assert "resource_type = 'support_ticket'" in migration
    assert "app.support_guest_token_hash" in migration
    assert "app.support_guest_ticket_number" in migration
    assert "resource_id =" in migration
    assert "FROM public.support_tickets" not in migration


def test_public_support_audit_policy_has_a_reversible_downgrade():
    migration = (
        Path(__file__).parents[1]
        / "migrations"
        / "versions"
        / "0130_public_support_audit_rls.py"
    ).read_text()

    assert "DROP POLICY IF EXISTS audit_event_public_support_ticket_insert" in migration


def test_public_ticket_sets_exact_ticket_context_before_audit_insert():
    source = (
        Path(__file__).parents[1] / "app" / "api" / "support.py"
    ).read_text()

    assert "app.support_guest_ticket_number" in source
    assert '"ticket_number": ticket.ticket_number' in source
    assert "db.flush()" in source
