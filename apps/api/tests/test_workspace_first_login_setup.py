from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api.workspace_access import OrganizationFirstLoginSetupIn, save_organization_first_login_setup
from app.core.database import Base
from app.core.models import AccountingFiscalPeriod, AuditEvent, Branch, Organization, Record, User

def _ready_onboarding(_db, organization_id):
    return {
        "ready": True, "state": "ready", "organization_id": organization_id,
        "categories": [], "gates": {}, "missing_gates": [], "missing_categories": [],
    }



def test_first_login_setup_is_tenant_scoped_and_safe_to_retry(monkeypatch):
    monkeypatch.setattr("app.services.organization_onboarding.organization_onboarding_readiness", _ready_onboarding)
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, Branch.__table__,
        AccountingFiscalPeriod.__table__, Record.__table__, AuditEvent.__table__,
    ])
    try:
        with Session(engine) as db:
            owner = User(email="bos-owner@example.test", full_name="Owner", password_hash="test")
            db.add(owner)
            db.flush()
            organization = Organization(
                name="BOS Test", slug="bos-first-login-test", owner_user_id=owner.id,
                currency="KES", timezone="Africa/Nairobi", is_active=True,
            )
            db.add(organization)
            db.flush()
            provisioned_branch = Branch(
                id="provisioned-main", organization_id=organization.id,
                code="MAIN", name="Head Office", address="Nairobi", is_active=True,
            )
            db.add(provisioned_branch)
            db.add(Record(
                organization_id=organization.id, module_key="customer-admin",
                record_type="organization_provisioning", branch_id=None,
                created_by=owner.id, data={"completed": True, "default_branch_id": provisioned_branch.id},
            ))
            db.commit()
            membership = SimpleNamespace(role="org_admin", organization_id=organization.id)
            payload = OrganizationFirstLoginSetupIn(
                branch_id=provisioned_branch.id,
                branch_code="MAIN", branch_name="Head Office", branch_address="Nairobi",
                currency="KES", timezone="Africa/Nairobi",
                financial_year_start_month=7, financial_year_start_day=1,
                departments=["Administration", "Finance", "Operations"],
                mfa_required=True,
            )

            first = save_organization_first_login_setup(payload, membership, owner, db)
            second = save_organization_first_login_setup(payload, membership, owner, db)

            assert first["completed"] is True
            assert first["updated"] is True
            assert second["completed"] is True
            assert second["updated"] is False
            assert first["branch"]["id"] == provisioned_branch.id
            assert first["fiscal_period"]["action"] == "created"
            assert second["fiscal_period"]["action"] == "reused"
            assert db.query(AccountingFiscalPeriod).filter_by(organization_id=organization.id).count() == 1
            assert db.query(Branch).filter_by(organization_id=organization.id).count() == 1
            departments = db.query(Record).filter_by(
                organization_id=organization.id, module_key="hr", record_type="department"
            ).all()
            assert {row.data["code"] for row in departments} == {"ADMINISTRATION", "FINANCE", "OPERATIONS"}
            setup_rows = db.query(Record).filter_by(
                organization_id=organization.id, module_key="customer-admin",
                record_type="organization_setup",
            ).all()
            assert len(setup_rows) == 1
            db.refresh(organization)
            assert organization.currency == "KES"
            assert organization.mfa_required is True
            assert setup_rows[0].data["financial_year_start_month"] == 7
            assert db.query(AuditEvent).filter_by(
                organization_id=organization.id,
                action="workspace.organization_first_login_setup_completed",
            ).count() == 1
    finally:
        engine.dispose()



def test_first_login_setup_rejects_branch_from_another_organization(monkeypatch):
    monkeypatch.setattr("app.services.organization_onboarding.organization_onboarding_readiness", _ready_onboarding)
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, Branch.__table__,
        AccountingFiscalPeriod.__table__, Record.__table__, AuditEvent.__table__,
    ])
    try:
        with Session(engine) as db:
            owner = User(email="tenant-owner@example.test", full_name="Owner", password_hash="test")
            db.add(owner)
            db.flush()
            organization = Organization(
                name="Tenant A", slug="tenant-a-setup", owner_user_id=owner.id,
                currency="KES", timezone="Africa/Nairobi", is_active=True,
            )
            other = Organization(
                name="Tenant B", slug="tenant-b-setup", owner_user_id=owner.id,
                currency="KES", timezone="Africa/Nairobi", is_active=True,
            )
            db.add_all([organization, other])
            db.flush()
            foreign_branch = Branch(
                id="tenant-b-branch", organization_id=other.id,
                code="HQ", name="Other Tenant HQ", is_active=True,
            )
            db.add(foreign_branch)
            db.commit()
            payload = OrganizationFirstLoginSetupIn(
                branch_id=foreign_branch.id, branch_code="HQ", branch_name="Other Tenant HQ",
                currency="KES", timezone="Africa/Nairobi",
                financial_year_start_month=1, financial_year_start_day=1,
                departments=[], mfa_required=False,
            )
            membership = SimpleNamespace(role="org_admin", organization_id=organization.id)
            with pytest.raises(HTTPException) as error:
                save_organization_first_login_setup(payload, membership, owner, db)
            assert error.value.status_code == 404
            db.rollback()
            assert db.query(Record).filter_by(
                organization_id=organization.id, record_type="organization_setup"
            ).count() == 0
    finally:
        engine.dispose()
