from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.core.platform_catalog_models import PlatformModule, PlatformProduct, TenantEntitlement
from app.core.platform_commerce_models import OrganizationSubscription, SubscriptionPlan
from app.core.models import Record
from app.core.tenancy import _has_active_module_entitlement


class FakeQuery:
    def __init__(self, db, model):
        self.db = db
        self.model = model
        self.filters = {}

    def filter_by(self, **kwargs):
        self.filters.update(kwargs)
        return self

    def filter(self, *args):
        return self

    def order_by(self, *args):
        return self

    def first(self):
        if self.model is PlatformModule:
            return self.db.module
        if self.model is TenantEntitlement:
            return self.db.overrides.get(self.filters.get("entitlement_key"), self.db.override)
        if self.model is Record:
            return self.db.activation
        return None

    def all(self):
        if self.model is OrganizationSubscription:
            return self.db.subscriptions
        return []


class FakeDB:
    def __init__(self, *, module=None, product=None, override=None, overrides=None, subscriptions=None, plan=None, activation=None):
        self.module = module or SimpleNamespace(id=10, product_id=20, status="active")
        self.product = product or SimpleNamespace(id=20, product_key="onecore-school", status="active")
        self.override = override
        self.overrides = overrides or {}
        self.subscriptions = subscriptions or []
        self.plan = plan
        self.activation = activation

    def query(self, model):
        return FakeQuery(self, model)

    def get(self, model, ident):
        if model is PlatformProduct:
            return self.product
        if model is SubscriptionPlan:
            return self.plan
        return None


def test_active_tenant_override_grants_module_without_plan_subscription():
    db = FakeDB(override=SimpleNamespace(
        enabled=True, starts_at=None, expires_at=None, limit_value=25, source="contract"
    ))
    assert _has_active_module_entitlement(db, 7, "school") is True


def test_explicit_tenant_deny_overrides_a_plan_license():
    db = FakeDB(
        override=SimpleNamespace(enabled=False, starts_at=None, expires_at=None),
        subscriptions=[SimpleNamespace(plan_id=3, starts_at=None, ends_at=None)],
        plan=SimpleNamespace(is_active=True, entitlements={"modules": ["school"]}),
    )
    assert _has_active_module_entitlement(db, 7, "school") is False


def test_expired_or_future_tenant_override_fails_closed():
    now = datetime.now(timezone.utc)
    expired = FakeDB(override=SimpleNamespace(
        enabled=True, starts_at=None, expires_at=now - timedelta(seconds=1)
    ))
    future = FakeDB(override=SimpleNamespace(
        enabled=True, starts_at=now + timedelta(days=1), expires_at=None
    ))
    assert _has_active_module_entitlement(expired, 7, "school") is False
    assert _has_active_module_entitlement(future, 7, "school") is False


def test_disabled_module_or_parent_product_blocks_even_a_tenant_grant():
    grant = SimpleNamespace(enabled=True, starts_at=None, expires_at=None)
    disabled_module = FakeDB(
        module=SimpleNamespace(id=10, product_id=20, status="disabled"),
        override=grant,
    )
    disabled_product = FakeDB(
        product=SimpleNamespace(id=20, status="disabled"),
        override=grant,
    )
    assert _has_active_module_entitlement(disabled_module, 7, "school") is False
    assert _has_active_module_entitlement(disabled_product, 7, "school") is False


def test_active_plan_license_requires_module_activation_if_configured():
    db = FakeDB(
        subscriptions=[SimpleNamespace(plan_id=3, starts_at=None, ends_at=None)],
        plan=SimpleNamespace(is_active=True, entitlements={"modules": ["school"]}),
        activation=SimpleNamespace(data={"enabled_modules": ["crm"]}),
    )
    assert _has_active_module_entitlement(db, 7, "school") is False


def test_active_plan_license_grants_only_licensed_modules():
    db = FakeDB(
        subscriptions=[SimpleNamespace(plan_id=3, starts_at=None, ends_at=None)],
        plan=SimpleNamespace(is_active=True, entitlements={"modules": ["school"]}),
    )
    assert _has_active_module_entitlement(db, 7, "school") is True
    assert _has_active_module_entitlement(db, 7, "hospital") is False



def test_product_contract_override_grants_all_modules_in_that_product():
    db = FakeDB(overrides={
        "onecore-school": SimpleNamespace(enabled=True, starts_at=None, expires_at=None)
    })
    assert _has_active_module_entitlement(db, 7, "school") is True


def test_module_deny_takes_precedence_over_parent_product_grant():
    db = FakeDB(overrides={
        "onecore-school": SimpleNamespace(enabled=True, starts_at=None, expires_at=None),
        "school": SimpleNamespace(enabled=False, starts_at=None, expires_at=None),
    })
    assert _has_active_module_entitlement(db, 7, "school") is False



def test_real_product_api_prefixes_resolve_to_entitlement_modules():
    from app.core.authorization import module_for_request_path
    paths = {
        "/api/v1/crm/contacts": "crm",
        "/api/v1/accounting/journals": "finance",
        "/api/v1/inventory/products": "inventory",
        "/api/v1/procurement/orders": "procurement",
        "/api/v1/pos/sales": "pos",
        "/api/v1/school/classes": "school",
        "/api/v1/healthcare/admissions": "hospital",
        "/api/v1/pharmacy-lab/dispenses": "pharmacy",
        "/api/v1/lab/results": "laboratory",
        "/api/v1/sacco/loans": "sacco",
        "/api/v1/property/leases": "property",
        "/api/v1/hotel/folios": "hotel",
        "/api/v1/restaurant/orders": "restaurant",
        "/api/v1/industry/records": "industry",
        "/api/v1/hr/employees": "hr",
        "/api/v1/workflows/tasks": "workflows",
        "/api/v1/ai/sessions": None,
        "/api/v1/developer/v1/organization": "developer",
        "/api/v1/files": "documents",
        "/api/v1/reports/summary": "reports",
    }
    for path, expected in paths.items():
        assert module_for_request_path(path) == expected, path
    from app.core.authorization import ALL_TENANT_MODULES
    assert "ai" not in ALL_TENANT_MODULES



def test_product_level_plan_entitlement_licenses_its_modules():
    db = FakeDB(
        subscriptions=[SimpleNamespace(plan_id=3, starts_at=None, ends_at=None)],
        plan=SimpleNamespace(is_active=True, entitlements={"products": ["onecore-school"]}),
    )
    assert _has_active_module_entitlement(db, 7, "school") is True



def test_structured_plan_module_and_product_entitlements_honor_enabled_flags():
    module_plan = FakeDB(
        subscriptions=[SimpleNamespace(plan_id=3, starts_at=None, ends_at=None)],
        plan=SimpleNamespace(is_active=True, entitlements={"modules": {"school": {"enabled": True, "limit": 20}}}),
    )
    product_plan = FakeDB(
        subscriptions=[SimpleNamespace(plan_id=3, starts_at=None, ends_at=None)],
        plan=SimpleNamespace(is_active=True, entitlements={"products": {"onecore-school": {"enabled": True}}}),
    )
    denied_plan = FakeDB(
        subscriptions=[SimpleNamespace(plan_id=3, starts_at=None, ends_at=None)],
        plan=SimpleNamespace(is_active=True, entitlements={"modules": {"school": {"enabled": False}}}),
    )
    assert _has_active_module_entitlement(module_plan, 7, "school") is True
    assert _has_active_module_entitlement(product_plan, 7, "school") is True
    assert _has_active_module_entitlement(denied_plan, 7, "school") is False



def test_solution_category_subscription_entitles_all_internal_capabilities():
    db = FakeDB(
        subscriptions=[SimpleNamespace(plan_id=3, starts_at=None, ends_at=None)],
        plan=SimpleNamespace(is_active=True, entitlements={
            "solution_categories": ["healthcare-management"]
        }),
    )
    assert _has_active_module_entitlement(db, 7, "hospital") is True
    assert _has_active_module_entitlement(db, 7, "pharmacy") is True
    assert _has_active_module_entitlement(db, 7, "laboratory") is True
    assert _has_active_module_entitlement(db, 7, "school") is False


def test_solution_category_override_can_grant_or_deny_its_integrated_capabilities():
    grant = SimpleNamespace(enabled=True, starts_at=None, expires_at=None)
    deny = SimpleNamespace(enabled=False, starts_at=None, expires_at=None)
    granted = FakeDB(overrides={"people-workforce": grant})
    denied = FakeDB(overrides={"people-workforce": deny})
    assert _has_active_module_entitlement(granted, 7, "hr") is True
    assert _has_active_module_entitlement(granted, 7, "payroll") is True
    assert _has_active_module_entitlement(denied, 7, "hr") is False
