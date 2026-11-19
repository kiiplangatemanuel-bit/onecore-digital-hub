from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.services import ai_usage_policy as policy


def _install_policy(monkeypatch, *, platform_enabled=True, subscription=True,
                   plan_enabled=True, plan_limit=1000, override=None, used=100):
    monkeypatch.setattr(policy, "platform_controls", lambda _db: {
        "enabled": platform_enabled, "default_monthly_tokens": None,
        "reason": "", "version": 1,
    })
    plan = SimpleNamespace(
        code="starter", is_active=True,
        entitlements={"onecore_ai": {"enabled": plan_enabled, "monthly_tokens": plan_limit}},
    )
    sub = SimpleNamespace(status="active")
    monkeypatch.setattr(policy, "_active_subscription_and_plan",
        lambda _db, _org: (sub, plan) if subscription else (None, None))
    monkeypatch.setattr(policy, "_org_override", lambda _db, _org: override or (None, None))
    monkeypatch.setattr(policy, "_monthly_usage", lambda _db, _org: (4, used))


def test_ai_policy_allows_active_entitled_subscription(monkeypatch):
    _install_policy(monkeypatch)
    result = policy.effective_ai_policy(None, 12)
    assert result["enabled"] is True
    assert result["monthly_token_limit"] == 1000
    assert result["remaining_tokens"] == 900
    assert result["requests_this_month"] == 4


def test_ai_policy_blocks_expired_or_missing_subscription(monkeypatch):
    _install_policy(monkeypatch, subscription=False)
    result = policy.effective_ai_policy(None, 12)
    assert result["enabled"] is False
    assert result["subscription_status"] == "inactive"
    assert "active subscription" in result["reason"]


def test_ai_policy_blocks_plan_without_ai_entitlement(monkeypatch):
    _install_policy(monkeypatch, plan_enabled=False)
    result = policy.effective_ai_policy(None, 12)
    assert result["enabled"] is False
    assert "does not include AI" in result["reason"]


def test_ai_policy_blocks_when_monthly_token_limit_is_reached(monkeypatch):
    _install_policy(monkeypatch, plan_limit=100, used=100)
    result = policy.effective_ai_policy(None, 12)
    assert result["enabled"] is False
    assert result["remaining_tokens"] == 0


def test_superadmin_override_can_raise_monthly_allowance(monkeypatch):
    _install_policy(monkeypatch, plan_limit=100, override=(True, 500), used=150)
    result = policy.effective_ai_policy(None, 12)
    assert result["enabled"] is True
    assert result["monthly_token_limit"] == 500
    assert result["remaining_tokens"] == 350


def test_platform_kill_switch_blocks_ai(monkeypatch):
    _install_policy(monkeypatch, platform_enabled=False)
    result = policy.effective_ai_policy(None, 12)
    assert result["enabled"] is False
    assert result["platform_enabled"] is False
    with pytest.raises(HTTPException) as error:
        policy.enforce_ai_access(None, 12)
    assert error.value.status_code == 503


def test_superadmin_ai_mutations_are_root_superadmin_only():
    from pathlib import Path
    source = (Path(__file__).parents[1] / "app" / "api" / "ai_usage_admin_routes.py").read_text()
    assert source.count("Depends(require_root_superadmin)") == 3
    assert "onecore_ai.platform_controls_updated" in source
    assert "onecore_ai.organization_controls_updated" in source


def test_ai_usage_policy_rls_exposes_only_safe_config_and_own_org_override():
    from pathlib import Path
    source = (Path(__file__).parents[1] / "migrations" / "versions" / "0136_ai_usage_control_read_policies.py").read_text()
    assert "config_key = 'onecore_ai_controls'" in source
    assert "entitlement_key = 'onecore_ai_access'" in source
    assert "m.user_id = NULLIF(current_setting('app.user_id', true), '')::integer" in source
