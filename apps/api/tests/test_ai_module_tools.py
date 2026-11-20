from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import Column, Integer, MetaData, String, Table

from app.api.ai_module_tools import (
    BLOCKED_COLUMNS, MODULE_TABLE_PREFIXES, _module_tables,
    _safe_columns, is_sensitive_execution_request, query_module_records, route_module,
)


def test_ai_module_router_resolves_expected_business_domains():
    assert route_module("Show me unpaid supplier invoices") == "finance"
    assert route_module("Generate payroll for this month") == "hr"
    assert route_module("Which inventory items are running low?") == "inventory"
    assert route_module("Show school fee arrears") == "school"
    assert route_module("Show SACCO member loans") == "sacco"
    assert route_module("Show supplier purchase orders") == "procurement"
    assert route_module("Anything", "inventory") == "inventory"


def test_ai_module_router_rejects_ambiguous_and_unrecognized_requests():
    with pytest.raises(HTTPException) as ambiguous:
        route_module("Show school inventory stock")
    assert ambiguous.value.status_code == 422
    with pytest.raises(HTTPException) as unknown:
        route_module("Tell me a joke")
    assert unknown.value.status_code == 422


def test_module_tables_require_org_key_and_module_prefix():
    metadata = MetaData()
    allowed = Table("payroll_run", metadata,
                    Column("id", Integer), Column("organization_id", Integer),
                    Column("gross_pay", Integer))
    unsafe = Table("payroll_secret", metadata, Column("id", Integer), Column("gross_pay", Integer))
    unrelated = Table("inventory_item", metadata,
                      Column("id", Integer), Column("organization_id", Integer))
    tables = _module_tables(metadata, "hr")
    assert allowed in tables
    assert unsafe not in tables
    assert unrelated not in tables


def test_sensitive_fields_are_never_exposed_to_ai():
    metadata = MetaData()
    table = Table("payroll_run", metadata,
                  Column("id", Integer), Column("organization_id", Integer),
                  Column("gross_pay", Integer), Column("employee_email", String),
                  Column("bank_account_number", String), Column("status", String))
    fields = _safe_columns(table)
    assert "gross_pay" in fields and "status" in fields
    assert "employee_email" not in fields
    assert "bank_account_number" not in fields
    assert "employee_id" not in fields
    assert "organization_id" not in fields


def test_read_only_query_adds_tenant_predicate_and_never_commits(monkeypatch):
    from app.core.database import Base

    metadata = MetaData()
    table = Table("inventory_items", metadata,
                  Column("id", Integer), Column("organization_id", Integer),
                  Column("branch_id", String), Column("sku", String),
                  Column("quantity", Integer))
    monkeypatch.setattr(Base, "metadata", metadata)

    class Result:
        def mappings(self):
            return self
        def all(self):
            return [{"id": 1, "organization_id": 7, "branch_id": "b1",
                     "sku": "LOW-1", "quantity": 2}]

    class DB:
        def __init__(self):
            self.statements = []
        def execute(self, statement):
            self.statements.append(statement)
            return Result()
        def commit(self):
            raise AssertionError("AI read-only module tools must never commit")

    db = DB()
    result = query_module_records(db, 7, "inventory", "low stock", "b1", 10)
    assert result["read_only"] is True
    assert result["count"] == 1
    sql = str(db.statements[0])
    assert "organization_id" in sql
    assert "branch_id" in sql
    assert "inventory_items.organization_id = :organization_id_1" in sql


def test_module_query_checks_entitlement_and_read_permission_before_retrieval(monkeypatch):
    from app.api import ai_module_tools as tools
    from fastapi import HTTPException

    membership = SimpleNamespace(organization_id=7, _active_branch_id=None)
    user = SimpleNamespace(id=11)
    called = []
    monkeypatch.setattr(tools, "enforce_ai_access", lambda db, org_id: None)
    monkeypatch.setattr(tools, "_has_active_module_entitlement", lambda db, org_id, module: True)
    monkeypatch.setattr(tools, "has_effective_permission", lambda db, member, module, action: False)
    monkeypatch.setattr(tools, "query_module_records", lambda *args: called.append(args))
    with pytest.raises(HTTPException) as denied:
        tools.query_onecore_module(
            tools.ModuleQueryIn(question="Show low inventory", module="inventory"),
            membership=membership, user=user, db=object(),
        )
    assert denied.value.status_code == 403
    assert called == []


def test_module_query_does_not_retrieve_when_module_entitlement_is_disabled(monkeypatch):
    from app.api import ai_module_tools as tools
    from fastapi import HTTPException

    membership = SimpleNamespace(organization_id=7, _active_branch_id=None)
    user = SimpleNamespace(id=11)
    called = []
    monkeypatch.setattr(tools, "enforce_ai_access", lambda db, org_id: None)
    monkeypatch.setattr(tools, "_has_active_module_entitlement", lambda db, org_id, module: False)
    monkeypatch.setattr(tools, "has_effective_permission", lambda db, member, module, action: True)
    monkeypatch.setattr(tools, "query_module_records", lambda *args: called.append(args))
    with pytest.raises(HTTPException) as denied:
        tools.query_onecore_module(
            tools.ModuleQueryIn(question="Show low inventory", module="inventory"),
            membership=membership, user=user, db=object(),
        )
    assert denied.value.status_code == 403
    assert called == []


def test_sensitive_business_operations_are_never_treated_as_read_only_queries():
    assert is_sensitive_execution_request("Generate payroll for this month")
    assert is_sensitive_execution_request("Approve purchase order 123")
    assert is_sensitive_execution_request("Disburse this SACCO loan")
    assert is_sensitive_execution_request("Post a journal entry")
    assert not is_sensitive_execution_request("Show unpaid supplier invoices")
    assert not is_sensitive_execution_request("Which inventory items are low?")


def test_authenticated_ai_module_query_route_is_registered():
    from app.main import app
    operation = app.openapi()["paths"]["/api/v1/ai-platform/module-tools/query"]["post"]
    assert operation["responses"]["200"]
