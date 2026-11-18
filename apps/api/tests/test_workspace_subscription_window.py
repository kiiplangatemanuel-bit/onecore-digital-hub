from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.api.workspace_access import _active_subscription
from app.core.platform_commerce_models import OrganizationSubscription, SubscriptionPlan


class _Query:
    def __init__(self, rows):
        self.rows = rows

    def filter(self, *_args):
        return self

    def order_by(self, *_args):
        return self

    def all(self):
        return self.rows


class _DB:
    def __init__(self, rows):
        self.rows = rows

    def query(self, model):
        assert model is OrganizationSubscription
        return _Query(self.rows)

    def get(self, model, plan_id):
        assert model is SubscriptionPlan
        return SimpleNamespace(id=plan_id, is_active=True)


def test_future_dated_subscription_is_not_reported_as_active():
    row = SimpleNamespace(
        id=1, plan_id=7,
        starts_at=datetime.now(timezone.utc) + timedelta(days=1),
        ends_at=None,
    )
    assert _active_subscription(_DB([row]), 12) == (None, None)


def test_subscription_start_boundary_is_inclusive_and_end_boundary_is_exclusive():
    now = datetime.now(timezone.utc)
    active = SimpleNamespace(id=2, plan_id=8, starts_at=now - timedelta(seconds=1), ends_at=now + timedelta(days=1))
    expired = SimpleNamespace(id=1, plan_id=7, starts_at=None, ends_at=now - timedelta(seconds=1))
    subscription, plan = _active_subscription(_DB([active, expired]), 12)
    assert subscription is active
    assert plan.id == 8


def test_expired_subscription_is_not_reported_as_active():
    row = SimpleNamespace(
        id=4, plan_id=10,
        starts_at=None,
        ends_at=datetime.now(timezone.utc) - timedelta(seconds=1),
    )
    assert _active_subscription(_DB([row]), 12) == (None, None)


def test_naive_database_subscription_timestamps_are_treated_as_utc():
    row = SimpleNamespace(
        id=3, plan_id=9,
        starts_at=datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=1),
        ends_at=None,
    )
    subscription, plan = _active_subscription(_DB([row]), 12)
    assert subscription is row
    assert plan.id == 9
