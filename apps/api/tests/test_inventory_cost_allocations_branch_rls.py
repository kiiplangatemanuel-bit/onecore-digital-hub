"""Catalog-level regression test for inventory cost allocation branch RLS."""
import pytest
from sqlalchemy import text

from app.core.database import engine


@pytest.mark.skipif(
    engine.dialect.name != "postgresql",
    reason="PostgreSQL policy catalog is required",
)
@pytest.mark.parametrize("table", ["inventory_cost_allocations", "inventory_adjustment_cost_allocations"])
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
