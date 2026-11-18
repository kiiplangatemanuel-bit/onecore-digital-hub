from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.database import Base
from app.core.models import AuditEvent, Organization, Record, User
from app.api import workspace_access


def _db_engine():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, Record.__table__, AuditEvent.__table__,
    ])
    return engine


def _seed(db):
    user = User(email="module-admin@example.test", full_name="Module Admin", password_hash="x")
    db.add(user)
    db.flush()
    org = Organization(name="Module Test Org", slug="module-test-org", owner_user_id=user.id)
    db.add(org)
    db.commit()
    return user, org


def _patch_entitlements(monkeypatch, modules):
    monkeypatch.setattr(workspace_access, "_active_subscription", lambda db, org_id: (
        SimpleNamespace(status="active"), SimpleNamespace(code="test-plan")
    ))
    monkeypatch.setattr(
        workspace_access, "_has_active_module_entitlement",
        lambda db, org_id, module: module in modules,
    )


def test_org_admin_can_enable_entitled_modules_and_change_is_persisted_and_audited(monkeypatch):
    engine = _db_engine()
    try:
        with Session(engine) as db:
            user, org = _seed(db)
            _patch_entitlements(monkeypatch, {"finance", "hr", "inventory"})
            membership = SimpleNamespace(organization_id=org.id, role="org_admin")
            result = workspace_access.replace_organization_modules(
                workspace_access.ModuleActivationIn(modules=["finance", "hr"]),
                membership=membership, user=user, db=db,
            )
            assert result == {
                "enabled_modules": ["finance", "hr"],
                "entitled_modules": ["finance", "hr", "inventory"],
                "updated": True,
            }
            stored = db.query(Record).filter_by(
                organization_id=org.id, module_key="customer-admin",
                record_type="module_activation", branch_id=None,
            ).one()
            assert stored.data["enabled_modules"] == ["finance", "hr"]
            event = db.query(AuditEvent).filter_by(
                organization_id=org.id, action="workspace.organization_modules_updated",
            ).one()
            assert event.actor_user_id == user.id
            assert "finance,hr" in event.detail

            listed = workspace_access.list_organization_modules(membership=membership, db=db)
            assert listed["enabled_modules"] == ["finance", "hr"]
            assert listed["available_to_activate"] == ["inventory"]
    finally:
        engine.dispose()


def test_org_admin_cannot_activate_modules_outside_current_plan(monkeypatch):
    engine = _db_engine()
    try:
        with Session(engine) as db:
            user, org = _seed(db)
            _patch_entitlements(monkeypatch, {"finance"})
            membership = SimpleNamespace(organization_id=org.id, role="org_admin")
            with pytest.raises(HTTPException) as denied:
                workspace_access.replace_organization_modules(
                    workspace_access.ModuleActivationIn(modules=["finance", "payroll"]),
                    membership=membership, user=user, db=db,
                )
            assert denied.value.status_code == 403
            assert db.query(Record).filter_by(
                organization_id=org.id, record_type="module_activation",
            ).count() == 0
    finally:
        engine.dispose()


def test_non_admin_cannot_change_module_activation(monkeypatch):
    engine = _db_engine()
    try:
        with Session(engine) as db:
            user, org = _seed(db)
            _patch_entitlements(monkeypatch, {"finance"})
            membership = SimpleNamespace(organization_id=org.id, role="staff")
            with pytest.raises(HTTPException) as denied:
                workspace_access.replace_organization_modules(
                    workspace_access.ModuleActivationIn(modules=["finance"]),
                    membership=membership, user=user, db=db,
                )
            assert denied.value.status_code == 403
            assert db.query(Record).filter_by(
                organization_id=org.id, record_type="module_activation",
            ).count() == 0
    finally:
        engine.dispose()


def test_duplicate_or_blank_module_keys_are_rejected_before_persistence(monkeypatch):
    engine = _db_engine()
    try:
        with Session(engine) as db:
            user, org = _seed(db)
            _patch_entitlements(monkeypatch, {"finance"})
            membership = SimpleNamespace(organization_id=org.id, role="org_admin")
            for modules in (["finance", "finance"], ["finance", " "]):
                with pytest.raises(HTTPException) as rejected:
                    workspace_access.replace_organization_modules(
                        workspace_access.ModuleActivationIn(modules=modules),
                        membership=membership, user=user, db=db,
                    )
                assert rejected.value.status_code == 422
            assert db.query(Record).filter_by(
                organization_id=org.id, record_type="module_activation",
            ).count() == 0
    finally:
        engine.dispose()
