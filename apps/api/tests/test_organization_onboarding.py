from types import SimpleNamespace

from app.core.models import Branch, Membership, Organization, OrganizationRolePermission, Record
from app.services import organization_onboarding as onboarding


class _Query:
    def __init__(self, model, db):
        self.model = model
        self.db = db
        self.filters = {}

    def filter_by(self, **kwargs):
        self.filters.update(kwargs)
        return self

    def order_by(self, *_args):
        return self

    def first(self):
        if self.model is Record:
            return self.db.records.get(self.filters.get("record_type"))
        if self.model is Membership:
            return self.db.membership
        return None

    def all(self):
        if self.model is Branch:
            return self.db.branches
        return []

    def count(self):
        return self.db.permission_count if self.model is OrganizationRolePermission else 0


class _DB:
    def __init__(self, organization):
        self.organization = organization
        self.records = {
            "organization_provisioning": SimpleNamespace(data={"completed": True, "default_branch_id": "main"}),
            "organization_setup": SimpleNamespace(data={"completed": True}),
        }
        self.branches = [SimpleNamespace(id="main")]
        self.membership = SimpleNamespace(id=17)
        self.permission_count = 5

    def get(self, model, _identity):
        return self.organization if model is Organization else None

    def query(self, model):
        return _Query(model, self)


def test_onboarding_readiness_reports_all_nine_categories_and_only_requires_purchased_ones(monkeypatch):
    from app.core.platform_commerce_models import OrganizationSubscription

    selected = ["finance-accounting", "people-workforce", "healthcare-management"]
    organization = SimpleNamespace(id=12, owner_user_id=44)
    db = _DB(organization)
    subscription = SimpleNamespace(commercial_snapshot={"solution_categories": selected})
    plan = SimpleNamespace(entitlements={})
    monkeypatch.setattr(
        onboarding, "resolve_organization_access",
        lambda *_args: {"allowed": True, "state": "active", "subscription": subscription, "plan": plan},
    )
    calls = []
    monkeypatch.setattr(
        onboarding, "resolve_tenant_entitlement",
        lambda _db, _org, key: calls.append(key) or {"enabled": True, "source": "subscription_contract"},
    )

    result = onboarding.organization_onboarding_readiness(db, 12)

    assert result["ready"] is True
    assert len(result["categories"]) == 9
    assert len(calls) == len(selected)
    assert set(calls) == set(selected)
    assert all(item["ready"] for item in result["categories"] if item["included"])
    assert all(item["state"] == "not_selected" for item in result["categories"] if not item["included"])
    assert result["gates"]["owner_role_permissions_seeded"] is True


def test_onboarding_readiness_blocks_selected_category_without_entitlement(monkeypatch):
    organization = SimpleNamespace(id=12, owner_user_id=44)
    db = _DB(organization)
    subscription = SimpleNamespace(commercial_snapshot={"solution_categories": ["finance-accounting"]})
    plan = SimpleNamespace(entitlements={})
    monkeypatch.setattr(
        onboarding, "resolve_organization_access",
        lambda *_args: {"allowed": True, "state": "active", "subscription": subscription, "plan": plan},
    )
    monkeypatch.setattr(
        onboarding, "resolve_tenant_entitlement",
        lambda *_args: {"enabled": False, "source": "not_in_subscription"},
    )

    result = onboarding.organization_onboarding_readiness(db, 12)

    assert result["ready"] is False
    assert "selected_categories_entitled" in result["missing_gates"]
    assert result["missing_categories"] == ["finance-accounting"]
