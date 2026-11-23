from types import SimpleNamespace

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api.workspace_access import OrganizationFirstLoginSetupIn, save_organization_first_login_setup
from app.core.database import Base
from app.core.models import AuditEvent, Branch, Organization, Record, User


def test_first_login_setup_is_tenant_scoped_and_safe_to_retry():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, Branch.__table__,
        Record.__table__, AuditEvent.__table__,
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
            db.commit()
            membership = SimpleNamespace(role="org_admin", organization_id=organization.id)
            payload = OrganizationFirstLoginSetupIn(
                branch_code="HQ", branch_name="Head Office", branch_address="Nairobi",
                currency="KES", timezone="Africa/Nairobi",
                financial_year_start_month=7, financial_year_start_day=1,
                departments=["Administration", "Finance", "Operations"],
                mfa_required=True,
            )

            first = save_organization_first_login_setup(payload, membership, owner, db)
            second = save_organization_first_login_setup(payload, membership, owner, db)

            assert first["completed"] is True
            assert second["completed"] is True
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
            ).count() == 2
    finally:
        engine.dispose()
