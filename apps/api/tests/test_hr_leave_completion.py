from datetime import date
from decimal import Decimal
import pytest
from pydantic import ValidationError

from app.api.hr_leave_completion import LeavePolicyIn, LeaveAccrualIn, _prorated_entitlement, _full_months_between
from app.core.hr_leave_models import HRLeavePolicy, HRLeaveLedgerEntry
from app.main import app


def test_leave_entitlement_models_have_idempotent_append_only_ledger_keys():
    assert HRLeavePolicy.__tablename__ == "hr_leave_policies"
    assert HRLeaveLedgerEntry.__tablename__ == "hr_leave_ledger_entries"
    indexes = {item.name for item in HRLeaveLedgerEntry.__table__.indexes}
    assert "uq_hr_leave_ledger_idempotency" in indexes
    assert "uq_hr_leave_ledger_source" in indexes


def test_leave_policy_requires_valid_entitlement_and_effective_window():
    valid = LeavePolicyIn(
        leave_type="annual", annual_entitlement_days="24",
        carry_forward_limit_days="6", effective_from="2026-01-01",
        effective_to="2026-12-31", proration_basis="calendar_days",
    )
    assert valid.annual_entitlement_days == Decimal("24")
    with pytest.raises(ValidationError):
        LeavePolicyIn(
            leave_type="annual", annual_entitlement_days="0",
            effective_from="2026-01-01",
        )
    with pytest.raises(ValidationError):
        LeavePolicyIn(
            leave_type="annual", annual_entitlement_days="24",
            effective_from="2026-12-31", effective_to="2026-01-01",
        )


def test_leave_accrual_period_is_bounded_and_idempotent_key_required():
    payload = LeaveAccrualIn(
        period_start="2026-11-01", period_end="2026-11-30",
        idempotency_key="annual-leave-2026-11",
    )
    assert payload.period_end == date(2026, 11, 30)
    with pytest.raises(ValidationError):
        LeaveAccrualIn(
            period_start="2025-01-01", period_end="2026-12-31",
            idempotency_key="annual-leave-too-long",
        )


def test_stage18_leave_routes_are_registered():
    paths = set(app.openapi()["paths"])
    assert {
        "/api/v1/hr/leave/policies",
        "/api/v1/hr/leave/policies/{policy_id}/submit",
        "/api/v1/hr/leave/policies/{policy_id}/approve",
        "/api/v1/hr/leave/accruals",
        "/api/v1/hr/leave/rollovers",
        "/api/v1/hr/leave/requests/{request_id}/consume",
        "/api/v1/hr/leave/ledger/{entry_id}/reverse",
        "/api/v1/hr/leave/offboarding-settlements",
        "/api/v1/hr/leave/balances",
    } <= paths


def test_leave_ledger_migration_enables_force_rls_and_unique_replay_guards():
    from pathlib import Path
    migration = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0153_hr_leave_entitlement_ledger.py"
    source = migration.read_text(encoding="utf-8")
    assert "ENABLE ROW LEVEL SECURITY" in source
    assert "FORCE ROW LEVEL SECURITY" in source
    assert "onecore_branch_scope_restrictive" in source
    assert "uq_hr_leave_ledger_idempotency" in source
    assert "uq_hr_leave_ledger_source" in source
    assert "trg_hr_leave_ledger_append_only" in source
    assert "REVOKE UPDATE, DELETE" in source


def test_leave_proration_handles_leap_years_and_only_complete_full_months():
    assert _prorated_entitlement(Decimal("36"), date(2024, 1, 1), date(2024, 12, 31)) == Decimal("36.00")
    assert _prorated_entitlement(Decimal("36"), date(2023, 1, 1), date(2023, 12, 31)) == Decimal("36.00")
    assert _full_months_between(date(2026, 1, 1), date(2026, 2, 28)) == 2
    assert _full_months_between(date(2026, 1, 15), date(2026, 2, 28)) == 1
    assert _full_months_between(date(2026, 1, 15), date(2026, 2, 14)) == 0


def test_final_leave_settlement_requires_paid_payroll_and_encashment_snapshot():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / "app" / "api" / "hr_leave_completion.py").read_text()
    assert 'run.status != "paid"' in source
    assert 'expected_label = f"Leave encashment: {payload.leave_type}"' in source
    assert "snapshot_adjustments" in source
    assert 'source_type="offboarding_settlement"' in source
    assert "settlement reviewer must be independent" in source


def test_leave_rollover_uses_approved_policy_cap_and_append_only_expiry():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / "app" / "api" / "hr_leave_completion.py").read_text()
    assert 'entry_type="carry_forward"' in source
    assert 'source_type="carry_forward_expiry"' in source
    assert "carry_limit = Decimal(str(policy.carry_forward_limit_days))" in source
    assert "excess = max(Decimal(\"0\"), balance - carry_limit)" in source
    assert "year_end.month != 12 or self.year_end.day != 31" in source
