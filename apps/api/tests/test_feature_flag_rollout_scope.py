from datetime import datetime, timezone
from types import SimpleNamespace

from app.core.feature_flags import is_feature_enabled


class _Query:
    def __init__(self, flags):
        self.flags = flags

    def filter_by(self, **_kwargs):
        return self

    def all(self):
        return self.flags


class _DB:
    def __init__(self, flags):
        self.flags = flags

    def query(self, _model):
        return _Query(self.flags)


def _flag(scope_type, scope_id, percentage=37):
    now = datetime.now(timezone.utc)
    return SimpleNamespace(
        flag_key="cohort.test", scope_type=scope_type, scope_id=str(scope_id),
        is_enabled=True, rollout_percentage=percentage, conditions={},
        starts_at=None, expires_at=None, updated_at=now, created_at=now,
    )


def test_tenant_rollout_is_stable_for_all_users_in_the_same_tenant():
    flag = _flag("tenant", "42")
    db = _DB([flag])
    outcomes = {
        is_feature_enabled(db, "cohort.test", tenant_id=42, user_id=user_id)
        for user_id in range(1, 100)
    }
    assert len(outcomes) == 1


def test_developer_rollout_is_stable_for_all_users_in_the_same_developer_account():
    flag = _flag("developer", "700")
    db = _DB([flag])
    outcomes = {
        is_feature_enabled(db, "cohort.test", developer_id=700, user_id=user_id)
        for user_id in range(1, 100)
    }
    assert len(outcomes) == 1


def test_user_rollout_is_individual_even_inside_the_same_tenant():
    flag = _flag("user", "17", percentage=100)
    db = _DB([flag])
    assert is_feature_enabled(db, "cohort.test", tenant_id=42, user_id=17) is True
    assert is_feature_enabled(db, "cohort.test", tenant_id=42, user_id=18) is False


def test_tenant_scoped_flag_fails_closed_without_tenant_identifier():
    assert is_feature_enabled(_DB([_flag("tenant", "42")]), "cohort.test", user_id=17) is False


def test_global_rollout_uses_user_cohort_when_user_context_is_available():
    flag = _flag("global", "", percentage=100)
    db = _DB([flag])
    assert is_feature_enabled(db, "cohort.test", user_id=17) is True
