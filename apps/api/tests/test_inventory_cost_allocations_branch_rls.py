"""Catalog-level regression test for inventory cost allocation branch RLS."""
import pytest
from sqlalchemy import text

from app.core.database import engine


@pytest.mark.skipif(
    engine.dialect.name != "postgresql",
    reason="PostgreSQL policy catalog is required",
)
def test_inventory_cost_allocations_has_restrictive_branch_scope_policy():
    with engine.connect() as connection:
        policy = connection.execute(text("""
            SELECT permissive, roles, cmd, qual, with_check
            FROM pg_policies
            WHERE schemaname = 'public'
              AND tablename = 'inventory_cost_allocations'
              AND policyname = 'onecore_branch_scope_restrictive'
        """)).mappings().one_or_none()

    assert policy is not None, "inventory_cost_allocations is missing branch-scope RLS"
    assert policy["permissive"] == "RESTRICTIVE"
    assert "onecore_api" in policy["roles"]
    assert policy["cmd"] == "ALL"
    assert "app.branch_scope" in policy["qual"]
    assert "branch_id" in policy["qual"]
    assert "app.branch_scope" in policy["with_check"]
    assert "branch_id" in policy["with_check"]
