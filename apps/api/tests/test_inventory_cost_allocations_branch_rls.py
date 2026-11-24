"""Catalog-level regression test for inventory cost allocation branch RLS."""
import pytest
from sqlalchemy import text

from app.core.database import engine


@pytest.mark.skipif(
    engine.dialect.name != "postgresql",
    reason="PostgreSQL policy catalog is required",
)
@pytest.mark.parametrize("table", ["inventory_cost_allocations", "inventory_adjustment_cost_allocations", "hr_leave_policies", "hr_leave_ledger_entries"])
def test_inventory_cost_allocations_have_restrictive_branch_scope_policy(table):
    with engine.connect() as connection:
        policy = connection.execute(text("""
            SELECT permissive, roles, cmd, qual, with_check
            FROM pg_policies
            WHERE schemaname = 'public'
              AND tablename = :table
              AND policyname = 'onecore_branch_scope_restrictive'
        """), {"table": table}).mappings().one_or_none()

    assert policy is not None, f"{table} is missing branch-scope RLS"
    assert policy["permissive"] == "RESTRICTIVE"
    assert "onecore_api" in policy["roles"]
    assert policy["cmd"] == "ALL"
    assert "app.branch_scope" in policy["qual"]
    assert "branch_id" in policy["qual"]
    assert "app.branch_scope" in policy["with_check"]
    assert "branch_id" in policy["with_check"]


def test_leave_branch_rls_does_not_treat_null_branch_as_visible_to_restricted_scope():
    if engine.dialect.name != "postgresql":
        pytest.skip("PostgreSQL policy catalog is required")
    with engine.connect() as connection:
        rows = connection.execute(text("""
            SELECT tablename, qual, with_check
            FROM pg_policies
            WHERE schemaname = 'public'
              AND tablename IN ('hr_leave_policies', 'hr_leave_ledger_entries')
              AND policyname = 'onecore_branch_scope_restrictive'
        """)).mappings().all()
    assert {row["tablename"] for row in rows} == {"hr_leave_policies", "hr_leave_ledger_entries"}
    for row in rows:
        assert "app.branch_scope" in row["qual"]
        assert "app.branch_scope" in row["with_check"]
        if row["tablename"] == "hr_leave_policies":
            assert "branch_id IS NULL" in row["qual"]
            assert "branch_id IS NULL" not in row["with_check"]
        else:
            assert "branch_id IS NOT NULL" in row["qual"]
            assert "branch_id IS NOT NULL" in row["with_check"]
