from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.database import Base
from app.core.models import AuditEvent, DeveloperApiKey, DeveloperApiKeyUsage, Organization, User
from app.api.platform_admin import platform_api_management_overview, platform_revoke_developer_api_key


def _db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, AuditEvent.__table__,
        DeveloperApiKey.__table__, DeveloperApiKeyUsage.__table__,
    ])
    return engine


def test_platform_api_inventory_aggregates_usage_without_exposing_key_material():
    engine = _db()
    with Session(engine) as db:
        actor = User(email="root@example.com", full_name="Root", password_hash="unused")
        org = Organization(name="Tenant A", slug="tenant-a")
        db.add_all([actor, org])
        db.flush()
        key = DeveloperApiKey(
            organization_id=org.id, created_by_user_id=actor.id, name="Production integration",
            key_prefix="oc_live_abcdefgh", secret_hash="a" * 64,
            scopes=["organization:read"], environment="production",
            expires_at=datetime.now(timezone.utc) + timedelta(days=30),
        )
        db.add(key)
        db.flush()
        db.add_all([
            DeveloperApiKeyUsage(api_key_id=key.id, organization_id=org.id,
                endpoint="/api/v1/developer/v1/organization", method="GET", status_code=200),
            DeveloperApiKeyUsage(api_key_id=key.id, organization_id=org.id,
                endpoint="/api/v1/developer/v1/organization", method="GET", status_code=429),
        ])
        db.commit()
        request = SimpleNamespace(app=SimpleNamespace(routes=[
            SimpleNamespace(path="/api/v1/developer/v1/organization", methods={"GET"}, tags=["developer"], name="organization"),
        ]))
        result = platform_api_management_overview(request, actor, db)
        assert result["inventory"]["route_count"] == 1
        assert result["usage_last_24h"]["requests"] == 2
        assert result["usage_last_24h"]["errors"] == 1
        item = result["keys"]["items"][0]
        assert item["organization_name"] == "Tenant A"
        assert item["requests_last_24h"] == 2
        assert "secret" not in item and "secret_hash" not in item
        assert result["access_policy"]["rate_limit_policy"] == "not_configured"
    engine.dispose()


def test_platform_api_key_revocation_requires_reason_and_writes_audit_event():
    engine = _db()
    with Session(engine) as db:
        actor = User(email="root@example.com", full_name="Root", password_hash="unused")
        org = Organization(name="Tenant A", slug="tenant-a")
        db.add_all([actor, org])
        db.flush()
        key = DeveloperApiKey(
            organization_id=org.id, created_by_user_id=actor.id, name="Key",
            key_prefix="oc_test_abcdefgh", secret_hash="b" * 64,
            scopes=["organization:read"], environment="sandbox",
        )
        db.add(key)
        db.commit()
        result = platform_revoke_developer_api_key(key.id, {"reason": "Security incident review"}, actor, db)
        assert result["revoked"] is True
        assert db.query(DeveloperApiKey).filter_by(id=key.id).one().revoked_at is not None
        audit = db.query(AuditEvent).filter_by(action="platform.developer_api_key.revoked").one()
        assert audit.organization_id == org.id
        assert "Security incident review" in audit.detail
    engine.dispose()


def test_platform_api_management_rls_is_additive_and_role_scoped():
    from pathlib import Path

    migration = Path(__file__).parents[1] / "migrations" / "versions" / "0138_platform_developer_api_admin_rls.py"
    source = migration.read_text()
    assert 'revision = "0138_platform_developer_api_admin_rls"' in source
    assert 'down_revision = "0137_developer_access_approval"' in source
    assert "platform_developer_api_key_select" in source
    assert "platform_developer_api_key_update" in source
    assert "platform_developer_api_key_usage_select" in source
    assert "'root_superadmin', 'developer_api_admin'" in source
    assert "DISABLE ROW LEVEL SECURITY" not in source
    assert "SECURITY DEFINER" in source
    assert "onecore_is_developer_api_admin" in source
    assert "SET search_path = pg_catalog, public" in source
