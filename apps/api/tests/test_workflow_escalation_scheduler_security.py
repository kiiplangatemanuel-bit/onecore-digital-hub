from app.workers.workflow_escalation_scheduler import verify_scheduler_runtime_role


class _ScalarResult:
    def scalar_one(self):
        return "onecore_api"


class _FlagsResult:
    def __init__(self, flags):
        self.flags = flags

    def mappings(self):
        return self

    def one_or_none(self):
        return self.flags


class _Database:
    def __init__(self, role="onecore_api", *, superuser=False, bypasses_rls=False):
        self.role = role
        self.flags = {"is_superuser": superuser, "bypasses_rls": bypasses_rls}
        self.calls = 0

    def execute(self, _statement):
        self.calls += 1
        if self.calls == 1:
            result = _ScalarResult()
            result.scalar_one = lambda: self.role
            return result
        return _FlagsResult(self.flags)


def test_staging_scheduler_requires_onecore_api_nobypassrls_role(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "app_env", "staging")
    db = _Database()
    verify_scheduler_runtime_role(db)
    assert db.calls == 2


def test_staging_scheduler_rejects_superuser_or_bypassrls_role(monkeypatch):
    import pytest
    from app.core.config import settings

    monkeypatch.setattr(settings, "app_env", "staging")
    for db in (_Database(superuser=True), _Database(bypasses_rls=True), _Database(role="postgres")):
        with pytest.raises(RuntimeError, match="onecore_api NOBYPASSRLS"):
            verify_scheduler_runtime_role(db)


def test_production_scheduler_keeps_the_same_restricted_role_requirement(monkeypatch):
    import pytest
    from app.core.config import settings

    monkeypatch.setattr(settings, "app_env", "production")
    with pytest.raises(RuntimeError, match="onecore_api NOBYPASSRLS"):
        verify_scheduler_runtime_role(_Database(role="postgres"))


def test_development_scheduler_does_not_require_hosted_runtime_role(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "app_env", "development")
    db = _Database()
    verify_scheduler_runtime_role(db)
    assert db.calls == 0
