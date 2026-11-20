from app.core.authorization import ALL_TENANT_MODULES
from app.core.module_registry import MODULE_CATALOG, MODULE_GROUPS, TENANT_MODULE_KEYS, grouped_module_catalog, missing_module_dependencies


def test_registry_is_the_authoritative_tenant_module_set():
    keys = {item["key"] for item in MODULE_CATALOG}
    assert keys == set(TENANT_MODULE_KEYS)
    assert keys == ALL_TENANT_MODULES
    assert len(keys) == len(MODULE_CATALOG)


def test_every_module_has_a_valid_group_and_dependencies():
    group_keys = {item["key"] for item in MODULE_GROUPS}
    keys = set(TENANT_MODULE_KEYS)
    for item in MODULE_CATALOG:
        assert item["group"] in group_keys
        assert set(item["dependencies"]).issubset(keys)


def test_grouped_catalog_keeps_entitlement_activation_and_user_access_separate():
    groups = grouped_module_catalog(
        entitled={"finance", "inventory"},
        enabled={"finance", "inventory"},
        readable={"finance"},
    )
    items = {module["key"]: module for group in groups for module in group["modules"]}
    assert items["finance"]["available"] is True
    assert items["inventory"]["entitled"] is True
    assert items["inventory"]["organization_enabled"] is True
    assert items["inventory"]["user_can_read"] is False
    assert items["inventory"]["available"] is False
    assert items["pos"]["available"] is False


def test_shared_dependencies_are_required_but_never_automatically_enabled():
    assert missing_module_dependencies({"school"}) == ["billing", "finance"]
    assert missing_module_dependencies({"school", "billing", "finance"}) == []
    assert missing_module_dependencies({"finance"}) == []


def test_grouped_catalog_route_is_membership_scoped_not_customer_admin_only():
    from app.core.authorization import module_for_request_path
    assert module_for_request_path("/api/v1/workspace/modules/catalog") is None
