from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from fastapi import HTTPException
import pytest

from app.core.database import Base
from app.core.models import AuditEvent, Membership, Organization, User
from app.core.platform_catalog_models import TenantEntitlement
from app.core.developer_access_models import DeveloperAccessRequest
from app.api.developer_access import DeveloperAccessReviewIn, review_developer_access_request
from app.api.developer_api_keys import DeveloperApiKeyCreate, create_developer_api_key


def _db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, Membership.__table__,
        AuditEvent.__table__, TenantEntitlement.__table__, DeveloperAccessRequest.__table__,
    ])
    return engine


def _seed(db):
    org = Organization(name="Developer tenant", slug="developer-tenant")
    admin = User(email="root@example.com", full_name="Root", password_hash="unused", platform_role="root_superadmin")
    requestor = User(email="developer@example.com", full_name="Developer", password_hash="unused")
    db.add_all([org, admin, requestor])
    db.flush()
    db.add(Membership(user_id=requestor.id, organization_id=org.id, role="developer", is_active=True))
    row = DeveloperAccessRequest(
        organization_id=org.id, requested_by_user_id=requestor.id,
        status="pending", requested_scopes=["organization:read", "inventory:read"],
        requested_environment="sandbox", business_justification="Connect our inventory system.",
    )
    db.add(row)
    db.commit()
    return org, admin, row


def test_developer_access_approval_grants_only_explicit_tenant_entitlement():
    engine = _db()
    with Session(engine) as db:
        org, admin, row = _seed(db)
        result = review_developer_access_request(
            row.id, DeveloperAccessReviewIn(decision="approve", reason="Verified integration request", expires_in_days=90),
            admin, db,
        )
        entitlement = db.query(TenantEntitlement).filter_by(
            organization_id=org.id, entitlement_key="developer",
        ).one()
        assert result["status"] == "approved"
        assert entitlement.enabled is True
        assert entitlement.source == "manual"
        assert entitlement.expires_at is not None
        assert db.query(AuditEvent).filter_by(action="developer.access_approved").count() == 1
    engine.dispose()


def test_rejected_request_does_not_disable_a_separate_existing_entitlement():
    engine = _db()
    with Session(engine) as db:
        org, admin, row = _seed(db)
        entitlement = TenantEntitlement(
            organization_id=org.id, entitlement_key="developer", enabled=True,
            source="contract", reason="Existing contract", created_by_user_id=admin.id,
        )
        db.add(entitlement)
        db.commit()
        review_developer_access_request(
            row.id, DeveloperAccessReviewIn(decision="reject", reason="Insufficient evidence"),
            admin, db,
        )
        db.refresh(entitlement)
        assert entitlement.enabled is True
        assert entitlement.source == "contract"
    engine.dispose()


def test_only_pending_requests_can_be_approved():
    engine = _db()
    with Session(engine) as db:
        org, admin, row = _seed(db)
        row.status = "rejected"
        db.commit()
        with pytest.raises(HTTPException) as error:
            review_developer_access_request(
                row.id, DeveloperAccessReviewIn(decision="approve", reason="Retry"),
                admin, db,
            )
        assert error.value.status_code == 409
    engine.dispose()


def test_developer_access_approval_routes_are_registered():
    from app.main import app
    paths = set(app.openapi()["paths"])
    assert "/api/v1/developer/access-requests" in paths
    assert "/api/v1/admin/platform/developer-access-requests" in paths
    assert "/api/v1/admin/platform/developer-access-requests/{request_id}/review" in paths

def test_api_key_issuance_is_denied_until_request_is_approved():
    engine = _db()
    with Session(engine) as db:
        org, admin, row = _seed(db)
        requestor = db.get(User, row.requested_by_user_id)
        with pytest.raises(HTTPException) as error:
            create_developer_api_key(
                DeveloperApiKeyCreate(organization_id=org.id, name="Pre-approval key"),
                requestor, db,
            )
        assert error.value.status_code == 403
    engine.dispose()


def test_api_key_scope_cannot_exceed_approved_request():
    engine = _db()
    with Session(engine) as db:
        org, admin, row = _seed(db)
        row.status = "approved"
        row.requested_environment = "sandbox"
        row.requested_scopes = ["organization:read"]
        db.add(TenantEntitlement(organization_id=org.id, entitlement_key="developer", enabled=True,
            source="manual", reason="Test approval", created_by_user_id=admin.id))
        db.commit()
        requestor = db.get(User, row.requested_by_user_id)
        with pytest.raises(HTTPException) as error:
            create_developer_api_key(
                DeveloperApiKeyCreate(
                    organization_id=org.id, name="Excess scope",
                    scopes=["inventory:read"],
                ),
                requestor, db,
            )
        assert error.value.status_code == 403
    engine.dispose()


def test_production_key_requires_explicit_production_approval():
    engine = _db()
    with Session(engine) as db:
        org, admin, row = _seed(db)
        row.status = "approved"
        row.requested_environment = "sandbox"
        row.requested_scopes = ["organization:read"]
        db.add(TenantEntitlement(organization_id=org.id, entitlement_key="developer", enabled=True,
            source="manual", reason="Test approval", created_by_user_id=admin.id))
        db.commit()
        requestor = db.get(User, row.requested_by_user_id)
        with pytest.raises(HTTPException) as error:
            create_developer_api_key(
                DeveloperApiKeyCreate(
                    organization_id=org.id, name="Production key",
                    environment="production", scopes=["organization:read"],
                ),
                requestor, db,
            )
        assert error.value.status_code == 403
    engine.dispose()


def test_suspension_by_a_different_superadmin_disables_manual_entitlement():
    engine = _db()
    with Session(engine) as db:
        org, approver, row = _seed(db)
        second_admin = User(email="second-root@example.com", full_name="Second Root",
            password_hash="unused", platform_role="root_superadmin")
        db.add(second_admin)
        db.commit()
        review_developer_access_request(
            row.id, DeveloperAccessReviewIn(decision="approve", reason="Approved"), approver, db,
        )
        entitlement = db.query(TenantEntitlement).filter_by(
            organization_id=org.id, entitlement_key="developer",
        ).one()
        review_developer_access_request(
            row.id, DeveloperAccessReviewIn(decision="suspend", reason="Security review"),
            second_admin, db,
        )
        db.refresh(entitlement)
        assert entitlement.enabled is False
        assert row.status == "suspended"
        assert db.query(AuditEvent).filter_by(action="developer.access_suspended").count() == 1
    engine.dispose()


def test_developer_access_migration_merges_production_heads_and_keeps_rls_forced():
    from pathlib import Path

    migration = Path(__file__).parents[1] / "migrations" / "versions" / "0137_developer_access_approval.py"
    source = migration.read_text()
    for head in (
        "0086_integration_registry", "0131_payroll_payslip_email",
        "0135_onecore_knowledge_base", "0135_public_support_scoped_writers",
    ):
        assert head in source
    assert "ENABLE ROW LEVEL SECURITY" in source
    assert "FORCE ROW LEVEL SECURITY" in source
    assert "CREATE POLICY developer_access_tenant_select" in source
    assert "CREATE POLICY developer_access_tenant_insert" in source
    assert "DISABLE ROW LEVEL SECURITY" not in source
