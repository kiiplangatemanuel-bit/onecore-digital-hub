"""PostgreSQL behavior tests for leave policy inheritance and ledger branch isolation."""
import os
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import delete, insert, select, text, update
from sqlalchemy.exc import DBAPIError

from app.core.database import engine
from app.core.models import Branch, Membership, Organization, User
from app.core.hr_payroll_models import HREmployee
from app.core.hr_leave_models import HRLeavePolicy, HRLeaveLedgerEntry

CI_RUNTIME_ROLE = os.getenv("ONECORE_CI_RLS_ROLE", "").strip()
pytestmark = pytest.mark.skipif(
    engine.dialect.name != "postgresql" or not CI_RUNTIME_ROLE,
    reason="Requires disposable PostgreSQL and the onecore CI NOBYPASSRLS role",
)


def test_leave_policy_inheritance_and_ledger_branch_rls_are_enforced(monkeypatch):
    from app.core.config import settings
    from app.core.runtime_role import apply_runtime_database_role

    suffix = uuid.uuid4().hex
    now = datetime.now(timezone.utc)
    branch_a1, branch_a2, branch_b1 = (
        f"lv-a1-{suffix[:24]}", f"lv-a2-{suffix[:24]}", f"lv-b1-{suffix[:24]}"
    )
    with engine.begin() as connection:
        user_a = connection.execute(insert(User).values(
            email=f"leave-rls-a-{suffix}@example.test", full_name="Leave RLS A",
            phone="", password_hash="not-a-login", is_active=True,
            platform_role="customer", auth_version=0, supabase_auth_user_id=None,
            created_at=now,
        ).returning(User.id)).scalar_one()
        user_b = connection.execute(insert(User).values(
            email=f"leave-rls-b-{suffix}@example.test", full_name="Leave RLS B",
            phone="", password_hash="not-a-login", is_active=True,
            platform_role="customer", auth_version=0, supabase_auth_user_id=None,
            created_at=now,
        ).returning(User.id)).scalar_one()
        org_a = connection.execute(insert(Organization).values(
            name=f"Leave RLS A {suffix}", slug=f"leave-rls-a-{suffix}",
            owner_user_id=user_a, industry="general", country="KE", currency="KES",
            timezone="Africa/Nairobi", is_active=True, created_at=now,
        ).returning(Organization.id)).scalar_one()
        org_b = connection.execute(insert(Organization).values(
            name=f"Leave RLS B {suffix}", slug=f"leave-rls-b-{suffix}",
            owner_user_id=user_b, industry="general", country="KE", currency="KES",
            timezone="Africa/Nairobi", is_active=True, created_at=now,
        ).returning(Organization.id)).scalar_one()
        connection.execute(insert(Membership).values(
            user_id=user_a, organization_id=org_a, role="hr_admin",
            branch_scope=branch_a1, is_active=True,
        ))
        connection.execute(insert(Membership).values(
            user_id=user_b, organization_id=org_b, role="hr_admin",
            branch_scope="*", is_active=True,
        ))
        for branch_id, org_id, code in (
            (branch_a1, org_a, "A1"), (branch_a2, org_a, "A2"), (branch_b1, org_b, "B1")
        ):
            connection.execute(insert(Branch).values(
                id=branch_id, organization_id=org_id, code=code,
                name=f"Leave branch {code}", address="", is_active=True, created_at=now,
            ))
        employee_a1 = connection.execute(insert(HREmployee).values(
            organization_id=org_a, branch_id=branch_a1, employee_number=f"EA1-{suffix[:8]}",
            first_name="Leave", last_name="A1", email="", phone="", department="HR",
            job_title="Test", employment_type="permanent", employment_status="active",
            hire_date=now, base_salary=Decimal("1000"), currency="KES",
            recurring_allowances={}, recurring_benefits={}, tax_profile={},
            pension_contribution=Decimal("0"), scheduled_minutes_per_day=480,
            created_by=user_a, created_at=now, updated_at=now,
        ).returning(HREmployee.id)).scalar_one()
        employee_a2 = connection.execute(insert(HREmployee).values(
            organization_id=org_a, branch_id=branch_a2, employee_number=f"EA2-{suffix[:8]}",
            first_name="Leave", last_name="A2", email="", phone="", department="HR",
            job_title="Test", employment_type="permanent", employment_status="active",
            hire_date=now, base_salary=Decimal("1000"), currency="KES",
            recurring_allowances={}, recurring_benefits={}, tax_profile={},
            pension_contribution=Decimal("0"), scheduled_minutes_per_day=480,
            created_by=user_a, created_at=now, updated_at=now,
        ).returning(HREmployee.id)).scalar_one()
        employee_b1 = connection.execute(insert(HREmployee).values(
            organization_id=org_b, branch_id=branch_b1, employee_number=f"EB1-{suffix[:8]}",
            first_name="Leave", last_name="B1", email="", phone="", department="HR",
            job_title="Test", employment_type="permanent", employment_status="active",
            hire_date=now, base_salary=Decimal("1000"), currency="KES",
            recurring_allowances={}, recurring_benefits={}, tax_profile={},
            pension_contribution=Decimal("0"), scheduled_minutes_per_day=480,
            created_by=user_b, created_at=now, updated_at=now,
        ).returning(HREmployee.id)).scalar_one()

        shared_policy = connection.execute(insert(HRLeavePolicy).values(
            organization_id=org_a, branch_id=None, leave_type="annual",
            annual_entitlement_days=Decimal("24"), carry_forward_limit_days=Decimal("6"),
            maximum_balance_days=None, allow_negative_balance=False,
            effective_from=date(2026, 1, 1), effective_to=None,
            proration_basis="calendar_days", status="approved", created_by=user_a,
            approved_by=user_a, approved_at=now, created_at=now,
        ).returning(HRLeavePolicy.id)).scalar_one()
        branch_policy = connection.execute(insert(HRLeavePolicy).values(
            organization_id=org_a, branch_id=branch_a1, leave_type="annual",
            annual_entitlement_days=Decimal("30"), carry_forward_limit_days=Decimal("6"),
            maximum_balance_days=None, allow_negative_balance=False,
            effective_from=date(2026, 1, 1), effective_to=None,
            proration_basis="calendar_days", status="approved", created_by=user_a,
            approved_by=user_a, approved_at=now, created_at=now,
        ).returning(HRLeavePolicy.id)).scalar_one()
        other_branch_policy = connection.execute(insert(HRLeavePolicy).values(
            organization_id=org_a, branch_id=branch_a2, leave_type="annual",
            annual_entitlement_days=Decimal("20"), carry_forward_limit_days=Decimal("0"),
            maximum_balance_days=None, allow_negative_balance=False,
            effective_from=date(2026, 1, 1), effective_to=None,
            proration_basis="calendar_days", status="approved", created_by=user_a,
            approved_by=user_a, approved_at=now, created_at=now,
        ).returning(HRLeavePolicy.id)).scalar_one()
        tenant_b_policy = connection.execute(insert(HRLeavePolicy).values(
            organization_id=org_b, branch_id=branch_b1, leave_type="annual",
            annual_entitlement_days=Decimal("20"), carry_forward_limit_days=Decimal("0"),
            maximum_balance_days=None, allow_negative_balance=False,
            effective_from=date(2026, 1, 1), effective_to=None,
            proration_basis="calendar_days", status="approved", created_by=user_b,
            approved_by=user_b, approved_at=now, created_at=now,
        ).returning(HRLeavePolicy.id)).scalar_one()
        ledger_a1 = connection.execute(insert(HRLeaveLedgerEntry).values(
            organization_id=org_a, branch_id=branch_a1, employee_id=employee_a1,
            policy_id=branch_policy, leave_type="annual", entry_type="accrual",
            days_delta=Decimal("5"), effective_date=date(2026, 1, 31),
            source_type="accrual_period", source_id=f"a1-{suffix}",
            idempotency_key=f"leave-a1-{suffix}", created_by=user_a, created_at=now,
        ).returning(HRLeaveLedgerEntry.id)).scalar_one()
        ledger_a2 = connection.execute(insert(HRLeaveLedgerEntry).values(
            organization_id=org_a, branch_id=branch_a2, employee_id=employee_a2,
            policy_id=other_branch_policy, leave_type="annual", entry_type="accrual",
            days_delta=Decimal("9"), effective_date=date(2026, 1, 31),
            source_type="accrual_period", source_id=f"a2-{suffix}",
            idempotency_key=f"leave-a2-{suffix}", created_by=user_a, created_at=now,
        ).returning(HRLeaveLedgerEntry.id)).scalar_one()
        ledger_b1 = connection.execute(insert(HRLeaveLedgerEntry).values(
            organization_id=org_b, branch_id=branch_b1, employee_id=employee_b1,
            policy_id=tenant_b_policy, leave_type="annual", entry_type="accrual",
            days_delta=Decimal("11"), effective_date=date(2026, 1, 31),
            source_type="accrual_period", source_id=f"b1-{suffix}",
            idempotency_key=f"leave-b1-{suffix}", created_by=user_b, created_at=now,
        ).returning(HRLeaveLedgerEntry.id)).scalar_one()
        null_branch_ledger = connection.execute(insert(HRLeaveLedgerEntry).values(
            organization_id=org_a, branch_id=None, employee_id=employee_a1,
            policy_id=shared_policy, leave_type="annual", entry_type="adjustment",
            days_delta=Decimal("1"), effective_date=date(2026, 1, 31),
            source_type="test_null_branch", source_id=f"null-{suffix}",
            idempotency_key=f"leave-null-{suffix}", created_by=user_a, created_at=now,
        ).returning(HRLeaveLedgerEntry.id)).scalar_one()

    lock_one = engine.connect()
    lock_two = engine.connect()
    lock_tx_one = lock_one.begin()
    lock_tx_two = lock_two.begin()
    try:
        lock_one.execute(select(HREmployee.id).where(HREmployee.id == employee_a1).with_for_update())
        with pytest.raises(DBAPIError):
            lock_two.execute(select(HREmployee.id).where(HREmployee.id == employee_a1).with_for_update(nowait=True))
    finally:
        lock_tx_two.rollback()
        lock_tx_one.rollback()
        lock_two.close()
        lock_one.close()

    from app.core.config import settings
    from app.core.runtime_role import apply_runtime_database_role
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setenv("ONECORE_DATABASE_RUNTIME_ROLE", CI_RUNTIME_ROLE)
    try:
        with engine.begin() as connection:
            assert apply_runtime_database_role(connection) == CI_RUNTIME_ROLE
            connection.execute(text("SELECT set_config('app.user_id', :id, true)"), {"id": str(user_a)})
            connection.execute(text("SELECT set_config('app.organization_id', :id, true)"), {"id": str(org_a)})
            connection.execute(text("SELECT set_config('app.branch_scope', :scope, true)"), {"scope": branch_a1})
            visible_policies = set(connection.execute(select(HRLeavePolicy.id)).scalars().all())
            assert visible_policies == {shared_policy, branch_policy}
            visible_ledger = set(connection.execute(select(HRLeaveLedgerEntry.id)).scalars().all())
            assert visible_ledger == {ledger_a1}
            with pytest.raises(DBAPIError):
                with connection.begin_nested():
                    connection.execute(update(HRLeaveLedgerEntry).where(
                        HRLeaveLedgerEntry.id == ledger_a1
                    ).values(days_delta=Decimal("99")))
            with pytest.raises(DBAPIError):
                with connection.begin_nested():
                    connection.execute(delete(HRLeaveLedgerEntry).where(
                        HRLeaveLedgerEntry.id == ledger_a1
                    ))
            with pytest.raises(DBAPIError):
                with connection.begin_nested():
                    connection.execute(insert(HRLeavePolicy).values(
                        organization_id=org_a, branch_id=None, leave_type="sick",
                        annual_entitlement_days=Decimal("10"), carry_forward_limit_days=Decimal("0"),
                        maximum_balance_days=None, allow_negative_balance=False,
                        effective_from=date(2026, 1, 1), effective_to=None,
                        proration_basis="calendar_days", status="draft", created_by=user_a,
                    ))
            with pytest.raises(DBAPIError):
                with connection.begin_nested():
                    connection.execute(insert(HRLeaveLedgerEntry).values(
                        organization_id=org_a, branch_id=branch_a2, employee_id=employee_a2,
                        policy_id=other_branch_policy, leave_type="annual", entry_type="accrual",
                        days_delta=Decimal("1"), effective_date=date(2026, 2, 28),
                        source_type="forbidden_branch", source_id=f"forbid-{suffix}",
                        idempotency_key=f"forbid-{suffix}", created_by=user_a, created_at=now,
                    ))
            with pytest.raises(DBAPIError):
                with connection.begin_nested():
                    connection.execute(insert(HRLeaveLedgerEntry).values(
                        organization_id=org_b, branch_id=branch_b1, employee_id=employee_b1,
                        policy_id=tenant_b_policy, leave_type="annual", entry_type="accrual",
                        days_delta=Decimal("1"), effective_date=date(2026, 2, 28),
                        source_type="forbidden_tenant", source_id=f"forbid-b-{suffix}",
                        idempotency_key=f"forbid-b-{suffix}", created_by=user_a, created_at=now,
                    ))
    finally:
        with engine.begin() as cleanup:
            cleanup.execute(delete(HRLeaveLedgerEntry).where(HRLeaveLedgerEntry.id.in_(
                [ledger_a1, ledger_a2, ledger_b1, null_branch_ledger]
            )))
            cleanup.execute(delete(HRLeavePolicy).where(HRLeavePolicy.id.in_(
                [shared_policy, branch_policy, other_branch_policy, tenant_b_policy]
            )))
            cleanup.execute(delete(HREmployee).where(HREmployee.id.in_(
                [employee_a1, employee_a2, employee_b1]
            )))
            cleanup.execute(delete(Membership).where(Membership.organization_id.in_([org_a, org_b])))
            cleanup.execute(delete(Branch).where(Branch.id.in_([branch_a1, branch_a2, branch_b1])))
            cleanup.execute(delete(Organization).where(Organization.id.in_([org_a, org_b])))
            cleanup.execute(delete(User).where(User.id.in_([user_a, user_b])))
