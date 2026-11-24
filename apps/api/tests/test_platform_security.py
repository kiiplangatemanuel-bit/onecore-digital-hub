import pytest
from app.core.platform_security import LoginRateLimiter


def test_login_limiter_allows_configured_attempts_then_blocks():
    limiter = LoginRateLimiter(max_attempts=3, window_seconds=60)
    assert limiter.allow("203.0.113.1")
    assert limiter.allow("203.0.113.1")
    assert limiter.allow("203.0.113.1")
    assert not limiter.allow("203.0.113.1")


def test_login_limiter_isolates_clients_and_resets_successful_login():
    limiter = LoginRateLimiter(max_attempts=1, window_seconds=60)
    assert limiter.allow("client-a")
    assert not limiter.allow("client-a")
    assert limiter.allow("client-b")
    limiter.reset("client-a")
    assert limiter.allow("client-a")


def test_login_limiter_rejects_invalid_configuration():
    import pytest
    with pytest.raises(ValueError):
        LoginRateLimiter(max_attempts=0)

from fastapi.testclient import TestClient
from app.main import app


def test_security_headers_and_request_id_are_present():
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["x-request-id"]
    assert response.headers["content-security-policy"]


def test_login_route_enforces_rate_limit():
    original = app.state.login_rate_limiter
    app.state.login_rate_limiter = LoginRateLimiter(max_attempts=2, window_seconds=60)
    try:
        with TestClient(app) as client:
            assert client.post("/api/v1/auth/login", data={}).status_code == 422
            assert client.post("/api/v1/auth/login", data={}).status_code == 422
            blocked = client.post("/api/v1/auth/login", data={})
            assert blocked.status_code == 429
            assert blocked.headers["retry-after"] == "60"
    finally:
        app.state.login_rate_limiter = original


def test_readiness_endpoint_checks_database():
    with TestClient(app) as client:
        response = client.get("/ready")
    assert response.status_code == 200
    assert response.json()["status"] == "ready"

def test_production_settings_require_secure_values():
    from pydantic import ValidationError
    from app.core.config import Settings

    safe = dict(
        app_env="production",
        debug=False,
        secret_key="s" * 48,
        supabase_db_url="postgresql://postgres:pass@db.project-ref.supabase.co:5432/postgres",
        cors_origins="https://app.example.com",
        portal_redirect_origins="https://support.example.com,https://docs.example.com",
        trusted_hosts="api.example.com",
        force_https=True,
    )
    Settings(_env_file=None, **safe)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **{**safe, "secret_key": "unsafe-development-key-change-me"})
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **{**safe, "cors_origins": "*"})
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **{**safe, "supabase_db_url": "sqlite:///./onecore.db"})


def test_bootstrap_credentials_must_be_explicit_and_strong():
    from pydantic import ValidationError
    from app.core.config import Settings

    with pytest.raises(ValidationError):
        Settings(_env_file=None, bootstrap_admin_email="admin@example.com")
    with pytest.raises(ValidationError):
        Settings(_env_file=None, bootstrap_admin_email="admin@example.com",
                 bootstrap_admin_password="short")



def test_production_requires_supabase_managed_postgresql():
    from pydantic import ValidationError
    from app.core.config import Settings

    safe = dict(
        app_env="production",
        debug=False,
        secret_key="s" * 48,
        database_url="postgresql+psycopg://user:pass@db.example/onecore",
        cors_origins="https://app.example.com",
        trusted_hosts="api.example.com",
        force_https=True,
    )
    with pytest.raises(ValidationError, match="Supabase|configured Render PostgreSQL"):
        Settings(_env_file=None, **safe)


def test_supabase_database_url_takes_precedence_over_local_database_url():
    from app.core.config import Settings

    settings = Settings(
        _env_file=None,
        database_url="sqlite:///./onecore.db",
        supabase_db_url="postgresql://postgres:secret@db.project-ref.supabase.co:5432/postgres",
    )
    assert settings.database_connection_url.startswith("postgresql://")


def test_supabase_connection_url_uses_psycopg_and_enforces_tls():
    from app.core.database import normalized_database_url

    url = normalized_database_url(
        "postgresql://postgres:secret@db.project-ref.supabase.co:5432/postgres"
    )
    assert url.drivername == "postgresql+psycopg"
    assert url.query["sslmode"] == "require"


def test_supabase_transaction_pooler_url_is_normalized():
    from app.core.database import normalized_database_url

    url = normalized_database_url(
        "postgresql://postgres.project:secret@aws-0-us-east-1.pooler.supabase.com:6543/postgres"
    )
    assert url.drivername == "postgresql+psycopg"
    assert url.port == 6543
    assert url.query["sslmode"] == "require"


def test_supabase_connection_refuses_ssl_disable():
    from app.core.database import normalized_database_url

    url = normalized_database_url(
        "postgresql://postgres:secret@db.project-ref.supabase.co:5432/postgres?sslmode=disable"
    )
    assert url.query["sslmode"] == "require"


def test_database_url_is_the_application_orm_url_and_supabase_is_legacy_fallback():
    from app.core.config import Settings

    settings = Settings(
        _env_file=None,
        database_url="postgresql://orm-user:secret@db.project-ref.supabase.co:5432/postgres",
        supabase_db_url="postgresql://legacy-user:secret@db.project-ref.supabase.co:5432/postgres",
    )
    assert settings.database_connection_url.startswith("postgresql://orm-user:")
    fallback = Settings(
        _env_file=None,
        database_url="sqlite:///./onecore.db",
        supabase_db_url="postgresql://legacy-user:secret@db.project-ref.supabase.co:5432/postgres",
    )
    assert fallback.database_connection_url.startswith("postgresql://legacy-user:")


def test_alembic_database_url_has_priority_and_falls_back_safely():
    from app.core.config import Settings

    settings = Settings(
        _env_file=None,
        database_url="postgresql://orm-user:secret@db.project-ref.supabase.co:5432/postgres",
        alembic_database_url="postgresql://migration-user:secret@db.project-ref.supabase.co:5432/postgres",
        supabase_db_url="postgresql://legacy-user:secret@db.project-ref.supabase.co:5432/postgres",
    )
    assert settings.alembic_connection_url.startswith("postgresql://migration-user:")
    fallback = Settings(
        _env_file=None,
        database_url="postgresql://orm-user:secret@db.project-ref.supabase.co:5432/postgres",
        # CI defines SUPABASE_DB_URL for its disposable PostgreSQL service.
        # Clear it here so this assertion exercises the no-legacy-override fallback.
        supabase_db_url="",
    )
    assert fallback.alembic_connection_url == fallback.database_connection_url


def test_production_validates_both_shared_pooler_urls():
    from pydantic import ValidationError
    from app.core.config import Settings

    common = dict(
        _env_file=None,
        app_env="production",
        debug=False,
        secret_key="s" * 48,
        cors_origins="https://app.example.com",
        portal_redirect_origins="https://support.example.com",
        trusted_hosts="api.example.com",
        force_https=True,
    )
    with pytest.raises(ValidationError, match="project-qualified username"):
        Settings(
            **common,
            database_url="postgresql://postgres:secret@aws-1-eu-west-1.pooler.supabase.com:5432/postgres",
        )
    with pytest.raises(ValidationError, match="project-qualified username"):
        Settings(
            **common,
            database_url="postgresql://postgres.project-ref:secret@aws-1-eu-west-1.pooler.supabase.com:5432/postgres",
            alembic_database_url="postgresql://postgres:secret@aws-1-eu-west-1.pooler.supabase.com:5432/postgres",
        )


def test_production_accepts_separate_project_qualified_pooler_urls():
    from app.core.config import Settings

    Settings(
        _env_file=None,
        app_env="production",
        debug=False,
        secret_key="s" * 48,
        database_url="postgresql://postgres.project-ref:secret@aws-1-eu-west-1.pooler.supabase.com:5432/postgres",
        alembic_database_url="postgresql://postgres.project-ref:secret@aws-1-eu-west-1.pooler.supabase.com:5432/postgres",
        cors_origins="https://app.example.com",
        portal_redirect_origins="https://support.example.com",
        trusted_hosts="api.example.com",
        force_https=True,
    )


def test_production_rejects_unqualified_shared_pooler_username():
    from pydantic import ValidationError
    from app.core.config import Settings

    with pytest.raises(ValidationError, match="project-qualified username"):
        Settings(
            _env_file=None,
            app_env="production",
            debug=False,
            secret_key="s" * 48,
            supabase_db_url="postgresql://postgres:secret@aws-1-eu-west-1.pooler.supabase.com:5432/postgres",
            cors_origins="https://app.example.com",
            portal_redirect_origins="https://support.example.com",
            trusted_hosts="api.example.com",
            force_https=True,
        )


def test_production_accepts_project_qualified_shared_pooler_username():
    from app.core.config import Settings

    Settings(
        _env_file=None,
        app_env="production",
        debug=False,
        secret_key="s" * 48,
        supabase_db_url="postgresql://postgres.project-ref:secret@aws-1-eu-west-1.pooler.supabase.com:5432/postgres",
        cors_origins="https://app.example.com",
        portal_redirect_origins="https://support.example.com",
        trusted_hosts="api.example.com",
        force_https=True,
    )


def test_alembic_url_rendering_preserves_password_and_qualified_username():
    from sqlalchemy.engine import make_url
    from app.core.database import normalized_database_url

    parsed = normalized_database_url(
        "postgresql://postgres.qeazbjdhteklkpkchllf:p%40ss%2Fword@aws-0-eu-west-1.pooler.supabase.com:5432/postgres"
    )
    rendered = parsed.render_as_string(hide_password=False)
    reparsed = make_url(rendered)

    assert reparsed.username == "postgres.qeazbjdhteklkpkchllf"
    assert reparsed.password == "p@ss/word"
    assert "***" not in rendered


def test_legacy_supabase_url_does_not_override_explicit_database_url_for_alembic():
    from app.core.config import Settings

    settings = Settings(
        _env_file=None,
        database_url="postgresql://postgres.qeazbjdhteklkpkchllf:runtime-secret@aws-0-eu-west-1.pooler.supabase.com:5432/postgres",
        supabase_db_url="postgresql://postgres:legacy-secret@aws-0-eu-west-1.pooler.supabase.com:5432/postgres",
    )
    assert settings.alembic_connection_url.startswith(
        "postgresql://postgres.qeazbjdhteklkpkchllf:"
    )


def test_internal_health_probes_bypass_https_enforcement(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "force_https", True)
    with TestClient(app, base_url="http://testserver") as client:
        health = client.get("/health")
        ready = client.get("/ready")
        public_page = client.get("/")

    assert health.status_code == 200
    assert ready.status_code == 200
    assert public_page.status_code == 400


def test_health_probe_host_middleware_only_exempts_health_paths():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.main import HealthProbeTrustedHostMiddleware

    probe_app = FastAPI()
    probe_app.add_middleware(
        HealthProbeTrustedHostMiddleware,
        allowed_hosts=["onecore-digital-hub.onrender.com"],
    )

    @probe_app.get("/ready")
    def ready_probe():
        return {"status": "ready"}

    @probe_app.get("/private")
    def private_route():
        return {"status": "private"}

    with TestClient(probe_app, base_url="http://127.0.0.1:10000") as client:
        assert client.get("/ready").status_code == 200
        assert client.get("/private").status_code == 400


def test_render_runtime_requires_explicit_production_app_env(monkeypatch):
    from pydantic import ValidationError
    from app.core.config import Settings

    monkeypatch.setenv("RENDER", "true")
    with pytest.raises(ValidationError, match="APP_ENV must be production"):
        Settings(_env_file=None, app_env="development")


def test_worker_engine_normalizes_supabase_transaction_pooler_connection(monkeypatch):
    import app.core.database as database

    captured = {}

    def fake_create_engine(url, **kwargs):
        captured["url"] = url
        captured["kwargs"] = kwargs
        return "engine"

    monkeypatch.setattr(database, "create_engine", fake_create_engine)
    result = database.create_worker_engine(
        "postgresql://onecore_worker.project-ref:p%40ss@aws-0-eu-west-1.pooler.supabase.com:6543/postgres",
        "onecore-test-worker",
    )

    assert result == "engine"
    assert captured["url"].drivername == "postgresql+psycopg"
    assert captured["url"].query["sslmode"] == "require"
    assert captured["kwargs"]["connect_args"]["application_name"] == "onecore-test-worker"
    assert captured["kwargs"]["connect_args"]["prepare_threshold"] is None
    assert captured["kwargs"]["pool_pre_ping"] is True


def test_production_readiness_assumes_onecore_api_runtime_role(monkeypatch):
    from sqlalchemy import text
    from app.core.config import settings
    from app.core.database import engine
    from app.main import _verify_rls_database_boundary

    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setenv("ONECORE_DATABASE_RUNTIME_ROLE", "onecore_api")
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
        _verify_rls_database_boundary(connection)


def test_email_worker_does_not_require_or_receive_mfa_encryption_key(monkeypatch):
    from app.core.config import Settings

    monkeypatch.setenv("ONECORE_PROCESS_ROLE", "identity_email_worker")
    safe = dict(
        app_env="production",
        debug=False,
        secret_key="w" * 48,
        database_url="postgresql://login:pass@db.project-ref.supabase.co:5432/postgres",
        alembic_database_url="postgresql://login:pass@db.project-ref.supabase.co:5432/postgres",
        cors_origins="https://onecore.co.ke",
        portal_redirect_origins="https://onecore.co.ke",
        trusted_hosts="worker.onrender.com",
        force_https=True,
        mfa_encryption_key="",
    )
    Settings(_env_file=None, **safe)


def test_api_process_still_requires_a_valid_mfa_encryption_key(monkeypatch):
    from pydantic import ValidationError
    from app.core.config import Settings

    monkeypatch.delenv("ONECORE_PROCESS_ROLE", raising=False)
    safe = dict(
        app_env="production",
        debug=False,
        secret_key="a" * 48,
        database_url="postgresql://login:pass@db.project-ref.supabase.co:5432/postgres",
        alembic_database_url="postgresql://login:pass@db.project-ref.supabase.co:5432/postgres",
        cors_origins="https://onecore.co.ke",
        portal_redirect_origins="https://onecore.co.ke",
        trusted_hosts="api.onrender.com",
        force_https=True,
        mfa_encryption_key="",
    )
    with pytest.raises(ValidationError, match="MFA_ENCRYPTION_KEY"):
        Settings(_env_file=None, **safe)



def test_render_staging_accepts_isolated_render_postgresql_and_requires_secure_values(monkeypatch):
    from app.core.config import Settings
    from cryptography.fernet import Fernet

    monkeypatch.setenv("RENDER", "true")
    Settings(
        _env_file=None,
        app_env="staging",
        debug=False,
        secret_key="s" * 48,
        database_url="postgresql+psycopg://onecore_login:secret@dpg-staging.internal:5432/onecore_staging",
        alembic_database_url="postgresql+psycopg://owner:secret@dpg-staging.internal:5432/onecore_staging",
        cors_origins="https://onecore-digital-hub.vercel.app",
        portal_redirect_origins="https://onecore-digital-hub.vercel.app",
        trusted_hosts="onecore-staging-api.onrender.com",
        force_https=True,
        mfa_encryption_key=Fernet.generate_key().decode(),
    )


def test_render_staging_rejects_untrusted_external_database_host(monkeypatch):
    from pydantic import ValidationError
    from app.core.config import Settings
    from cryptography.fernet import Fernet

    monkeypatch.setenv("RENDER", "true")
    with pytest.raises(ValidationError, match="Render-managed PostgreSQL hostname"):
        Settings(
            _env_file=None,
            app_env="staging",
            debug=False,
            secret_key="s" * 48,
            database_url="postgresql+psycopg://onecore_login:secret@attacker.example:5432/onecore_staging",
            alembic_database_url="postgresql+psycopg://owner:secret@attacker.example:5432/onecore_staging",
            cors_origins="https://onecore-digital-hub.vercel.app",
            portal_redirect_origins="https://onecore-digital-hub.vercel.app",
            trusted_hosts="onecore-staging-api.onrender.com",
            force_https=True,
            mfa_encryption_key=Fernet.generate_key().decode(),
        )


def test_render_staging_rejects_database_url_pointing_at_a_different_database(monkeypatch):
    from pydantic import ValidationError
    from app.core.config import Settings
    from cryptography.fernet import Fernet

    monkeypatch.setenv("RENDER", "true")
    with pytest.raises(ValidationError, match="same PostgreSQL database"):
        Settings(
            _env_file=None,
            app_env="staging",
            debug=False,
            secret_key="s" * 48,
            database_url="postgresql+psycopg://onecore_login:secret@dpg-staging.internal:5432/onecore_staging",
            alembic_database_url="postgresql+psycopg://owner:secret@dpg-other.internal:5432/onecore_staging",
            cors_origins="https://onecore-digital-hub.vercel.app",
            portal_redirect_origins="https://onecore-digital-hub.vercel.app",
            trusted_hosts="onecore-staging-api.onrender.com",
            force_https=True,
            mfa_encryption_key=Fernet.generate_key().decode(),
        )


def test_render_hosted_app_env_accepts_staging_and_rejects_development(monkeypatch):
    from pydantic import ValidationError
    from app.core.config import Settings

    monkeypatch.setenv("RENDER", "true")
    with pytest.raises(ValidationError, match="APP_ENV must be production or staging"):
        Settings(_env_file=None, app_env="development")


class _FakeRedisRateLimitClient:
    def __init__(self):
        self.values = {}
        self.deleted = []

    def eval(self, script, numkeys, key, window_seconds):
        assert numkeys == 1
        assert "INCR" in script and "EXPIRE" in script
        assert int(window_seconds) > 0
        self.values[key] = self.values.get(key, 0) + 1
        return self.values[key]

    def delete(self, key):
        self.deleted.append(key)
        self.values.pop(key, None)


def test_redis_login_limiter_shares_attempts_and_resets_client_bucket():
    from app.core.platform_security import RedisLoginRateLimiter

    client = _FakeRedisRateLimitClient()
    limiter = RedisLoginRateLimiter(
        "redis://unused", max_attempts=2, window_seconds=60,
        key_prefix="onecore:test-login", client=client,
    )
    assert limiter.allow("198.51.100.8")
    assert limiter.allow("198.51.100.8")
    assert not limiter.allow("198.51.100.8")
    assert limiter.allow("198.51.100.9")
    limiter.reset("198.51.100.8")
    assert limiter.allow("198.51.100.8")
    assert all("198.51.100.8" not in key for key in client.values)


def test_redis_login_limiter_fails_closed_when_store_is_unavailable():
    from app.core.platform_security import RedisLoginRateLimiter

    class UnavailableRedis:
        def eval(self, *args, **kwargs):
            raise OSError("redis unavailable")

        def delete(self, *args, **kwargs):
            raise OSError("redis unavailable")

    limiter = RedisLoginRateLimiter(
        "redis://unused", client=UnavailableRedis()
    )
    assert limiter.allow("client") is False
    limiter.reset("client")  # Reset errors must not crash the request middleware.


def test_redis_login_limiter_requires_store_configuration():
    from app.core.platform_security import RedisLoginRateLimiter

    with pytest.raises(ValueError, match="REDIS_URL"):
        RedisLoginRateLimiter("")

def test_configured_bootstrap_repairs_existing_root_account_and_invalidates_sessions(monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.core.models import User, AuditEvent
    from app.core.config import settings
    from app.main import _bootstrap_root_superadmin

    engine = create_engine("sqlite://")
    User.__table__.create(engine)
    AuditEvent.__table__.create(engine)
    Session = sessionmaker(bind=engine)
    db = Session()
    original_password_hash = "existing-password-hash"
    user = User(
        email="emanuelkirui1@gmail.com",
        full_name="Existing administrator",
        password_hash=original_password_hash,
        platform_role="customer",
        auth_version=7,
    )
    db.add(user)
    db.commit()

    monkeypatch.setattr(settings, "bootstrap_admin_email", " EmanuelKirui1@gmail.com ")
    monkeypatch.setattr(settings, "bootstrap_admin_password", "temporary-bootstrap-secret")

    try:
        _bootstrap_root_superadmin(db)
        db.refresh(user)
        assert user.platform_role == "root_superadmin"
        assert user.auth_version == 8
        assert user.password_hash == original_password_hash
        event = db.query(AuditEvent).filter_by(
            action="platform.root_superadmin.role_repaired",
            resource_id=str(user.id),
        ).one()
        assert "sessions invalidated" in event.detail
    finally:
        db.close()
        engine.dispose()



def test_platform_security_overview_exposes_only_safe_configuration(monkeypatch):
    from app.api.platform_admin import platform_security_overview
    from app.core.config import settings

    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "mfa_encryption_key", "configured-secret")
    monkeypatch.setattr(settings, "force_https", True)
    monkeypatch.setattr(settings, "trusted_hosts", "api.onecore.co.ke,onecore.co.ke")
    monkeypatch.setattr(settings, "cors_origins", "https://onecore-digital-hub.vercel.app")
    monkeypatch.setattr(settings, "redis_url", "redis://private.example")
    monkeypatch.setattr(settings, "login_rate_limit_attempts", 5)
    monkeypatch.setattr(settings, "login_rate_limit_window_seconds", 60)

    result = platform_security_overview(user=None)

    assert result["environment"] == "production"
    assert result["mfa_enforced_for_platform_admins"] is True
    assert result["mfa_encryption_key_configured"] is True
    assert result["force_https"] is True
    assert result["trusted_hosts_configured"] is True
    assert result["trusted_host_count"] == 2
    assert result["cors_origins_configured"] is True
    assert result["cors_origin_count"] == 1
    assert result["shared_login_rate_limiter"] is True
    assert result["login_rate_limit_attempts"] == 5
    assert result["login_rate_limit_window_seconds"] == 60
    assert "configured-secret" not in str(result)
    assert "redis://private.example" not in str(result)


def test_designated_root_account_is_repaired_without_bootstrap_password(monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.core.models import Base, User, AuditEvent
    from app.core.config import settings
    from app.main import _bootstrap_root_superadmin

    engine = create_engine("sqlite://")
    User.__table__.create(engine)
    AuditEvent.__table__.create(engine)
    Session = sessionmaker(bind=engine)
    db = Session()
    original_password_hash = "preserve-this-existing-password-hash"
    user = User(
        email="emanuelkirui1@gmail.com",
        full_name="Existing account",
        password_hash=original_password_hash,
        platform_role="platform_admin",
        auth_version=12,
    )
    db.add(user)
    db.commit()

    monkeypatch.setattr(settings, "root_superadmin_email", " EmanuelKirui1@gmail.com ")
    monkeypatch.setattr(settings, "bootstrap_admin_email", "")
    monkeypatch.setattr(settings, "bootstrap_admin_password", "")

    try:
        _bootstrap_root_superadmin(db)
        db.refresh(user)
        assert user.platform_role == "root_superadmin"
        assert user.auth_version == 13
        assert user.password_hash == original_password_hash
        event = db.query(AuditEvent).filter_by(
            action="platform.root_superadmin.role_repaired",
            resource_id=str(user.id),
        ).one()
        assert "prior sessions invalidated" in event.detail
    finally:
        db.close()
        engine.dispose()


def test_catalogue_permissions_are_split_by_action_and_maker_checker_role():
    from app.core.security import PLATFORM_PERMISSION_CATALOG, platform_permissions_for_role

    product_actions = {
        "products.create", "products.edit", "products.publish", "products.approve",
    }
    module_actions = {
        "modules.create", "modules.edit", "modules.publish", "modules.approve",
    }
    assert product_actions | module_actions <= PLATFORM_PERMISSION_CATALOG

    platform_admin = platform_permissions_for_role("platform_admin")
    release_manager = platform_permissions_for_role("release_manager")
    root = platform_permissions_for_role("root_superadmin")

    assert {"products.create", "products.edit", "products.publish",
            "modules.create", "modules.edit", "modules.publish"} <= platform_admin
    assert not ({"products.approve", "modules.approve"} & platform_admin)
    assert {"products.approve", "modules.approve"} <= release_manager
    assert "*" in root


def test_catalogue_publication_routes_require_independent_approval_and_rejection():
    from app.api.platform_admin import router

    routes = {
        route.path: route for route in router.routes
        if getattr(route, "methods", None)
    }
    assert "/api/v1/admin/platform/products/{product_id}/publish-request" in routes
    assert "/api/v1/admin/platform/products/{product_id}/publish" in routes
    assert "/api/v1/admin/platform/catalogue/publish-ready" in routes
    assert "/api/v1/admin/platform/products/{product_id}/publish-approval" in routes
    assert "/api/v1/admin/platform/products/{product_id}/publish-rejection" in routes
    assert "/api/v1/admin/platform/modules/{module_id}/publish-request" in routes
    assert "/api/v1/admin/platform/modules/{module_id}/publish" in routes
    assert "/api/v1/admin/platform/modules/{module_id}/publish-approval" in routes
    assert "/api/v1/admin/platform/modules/{module_id}/publish-rejection" in routes
    assert "/api/v1/admin/platform/maintenance-windows/{window_id}" in routes
    assert "/api/v1/admin/platform/maintenance-windows/{window_id}/complete" in routes
