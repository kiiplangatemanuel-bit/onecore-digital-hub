"""Behavioral PostgreSQL RLS tests under a non-owner NOBYPASSRLS role.

The catalog test proves policies are present. This test proves the runtime role
actually sees and mutates only rows allowed by those policies.
"""
import os
import re
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import delete, insert, select, text, update
from sqlalchemy.exc import DBAPIError

from app.core.database import engine
from app.core.hr_leave_models import HRLeavePolicy
from app.core.models import AuditEvent, AccountingAccount, AccountingJournal, AccountingJournalLine, Branch, InventoryProduct, InventoryStockMovement, Membership, Organization, Record, User, WorkflowNotificationDelivery, PortalWorkflowRecord, DeveloperWebhookEndpoint, DeveloperWebhookDelivery


CI_RUNTIME_ROLE = os.getenv("ONECORE_CI_RLS_ROLE", "").strip()
pytestmark = pytest.mark.skipif(
    engine.dialect.name != "postgresql" or not CI_RUNTIME_ROLE,
    reason="Requires the PostgreSQL CI runtime role provisioned by onecore-ci.yml",
)


def test_runtime_role_enforces_tenant_reads_writes_and_append_only_audit(monkeypatch):
    if not re.fullmatch(r"^[a-z_][a-z0-9_]{0,62}$", CI_RUNTIME_ROLE):
        pytest.fail("ONECORE_CI_RLS_ROLE must be a safe PostgreSQL role identifier")

    from app.core.config import settings
    from app.core.runtime_role import apply_runtime_database_role

    suffix = uuid.uuid4().hex
    now = datetime.now(timezone.utc)

    with engine.begin() as connection:
        user_a_id = connection.execute(
            insert(User).values(
                email=f"rls-a-{suffix}@example.test",
                full_name="RLS tenant A",
                phone="",
                password_hash="not-a-real-login-hash",
                is_active=True,
                platform_role="customer",
                auth_version=0,
                supabase_auth_user_id=None,
                created_at=now,
            ).returning(User.id)
        ).scalar_one()
        user_b_id = connection.execute(
            insert(User).values(
                email=f"rls-b-{suffix}@example.test",
                full_name="RLS tenant B",
                phone="",
                password_hash="not-a-real-login-hash",
                is_active=True,
                platform_role="customer",
                auth_version=0,
                supabase_auth_user_id=None,
                created_at=now,
            ).returning(User.id)
        ).scalar_one()

        # Cleanup respects the immutable audit trigger; never disable it in tests.
        root_cleanup_user_id = connection.execute(
            insert(User).values(
                email=f"rls-root-cleanup-{suffix}@example.test",
                full_name="RLS test cleanup root",
                phone="",
                password_hash="not-a-real-login-hash",
                is_active=True,
                platform_role="root_superadmin",
                auth_version=0,
                supabase_auth_user_id=None,
                created_at=now,
            ).returning(User.id)
        ).scalar_one()

        org_a_id = connection.execute(
            insert(Organization).values(
                name=f"RLS tenant A {suffix}",
                slug=f"rls-a-{suffix}",
                owner_user_id=user_a_id,
                industry="general",
                country="KE",
                currency="KES",
                timezone="Africa/Nairobi",
                is_active=True,
                created_at=now,
            ).returning(Organization.id)
        ).scalar_one()
        org_b_id = connection.execute(
            insert(Organization).values(
                name=f"RLS tenant B {suffix}",
                slug=f"rls-b-{suffix}",
                owner_user_id=user_b_id,
                industry="general",
                country="KE",
                currency="KES",
                timezone="Africa/Nairobi",
                is_active=True,
                created_at=now,
            ).returning(Organization.id)
        ).scalar_one()

        membership_a_id = connection.execute(
            insert(Membership).values(
                user_id=user_a_id,
                organization_id=org_a_id,
                role="org_admin",
                branch_scope="*",
                is_active=True,
            ).returning(Membership.id)
        ).scalar_one()
        membership_b_id = connection.execute(
            insert(Membership).values(
                user_id=user_b_id,
                organization_id=org_b_id,
                role="org_admin",
                branch_scope="*",
                is_active=True,
            ).returning(Membership.id)
        ).scalar_one()

        branch_a1_id = f"a1-{suffix[:32]}"
        branch_a2_id = f"a2-{suffix[:32]}"
        connection.execute(insert(Branch).values(
            id=branch_a1_id, organization_id=org_a_id, code="A1",
            name="Tenant A branch 1", address="", is_active=True, created_at=now,
        ))
        connection.execute(insert(Branch).values(
            id=branch_a2_id, organization_id=org_a_id, code="A2",
            name="Tenant A branch 2", address="", is_active=True, created_at=now,
        ))

        record_a_id = connection.execute(
            insert(Record).values(
                organization_id=org_a_id,
                module_key="rls-test",
                record_type="tenant-probe",
                data={"tenant": "a"},
                branch_id=None,
                created_by=user_a_id,
                created_at=now,
                updated_at=now,
            ).returning(Record.id)
        ).scalar_one()
        record_b_id = connection.execute(
            insert(Record).values(
                organization_id=org_b_id,
                module_key="rls-test",
                record_type="tenant-probe",
                data={"tenant": "b"},
                branch_id=None,
                created_by=user_b_id,
                created_at=now,
                updated_at=now,
            ).returning(Record.id)
        ).scalar_one()

        industry_resources = [
            ("school", "students"), ("hospital", "patients"),
            ("pharmacy", "dispensing"), ("laboratory", "orders"),
            ("sacco", "members"), ("property", "leases"),
            ("hotel", "folios"), ("restaurant", "orders"),
            ("services", "quotations"),
        ]
        industry_record_ids_a = []
        industry_record_ids_b = []
        for domain, resource_type in industry_resources:
            record_type = f"{domain}.{resource_type}"
            industry_record_ids_a.append(connection.execute(
                insert(Record).values(
                    organization_id=org_a_id, module_key="industry_operations",
                    record_type=record_type, data={"tenant": "a", "resource": record_type},
                    branch_id=None, created_by=user_a_id, created_at=now, updated_at=now,
                ).returning(Record.id)
            ).scalar_one())
            industry_record_ids_b.append(connection.execute(
                insert(Record).values(
                    organization_id=org_b_id, module_key="industry_operations",
                    record_type=record_type, data={"tenant": "b", "resource": record_type},
                    branch_id=None, created_by=user_b_id, created_at=now, updated_at=now,
                ).returning(Record.id)
            ).scalar_one())

        branch_a1_record_id = connection.execute(
            insert(Record).values(
                organization_id=org_a_id, module_key="rls-test",
                record_type="branch-probe", data={"branch": "a1"},
                branch_id=branch_a1_id, created_by=user_a_id,
                created_at=now, updated_at=now,
            ).returning(Record.id)
        ).scalar_one()
        branch_a2_record_id = connection.execute(
            insert(Record).values(
                organization_id=org_a_id, module_key="rls-test",
                record_type="branch-probe", data={"branch": "a2"},
                branch_id=branch_a2_id, created_by=user_a_id,
                created_at=now, updated_at=now,
            ).returning(Record.id)
        ).scalar_one()

        inventory_product_a_id = connection.execute(insert(InventoryProduct).values(
            organization_id=org_a_id, sku=f"RLS-A-{suffix[:12]}",
            name="RLS stock item A", created_by=user_a_id, is_active=True,
        ).returning(InventoryProduct.id)).scalar_one()
        inventory_product_b_id = connection.execute(insert(InventoryProduct).values(
            organization_id=org_b_id, sku=f"RLS-B-{suffix[:12]}",
            name="RLS stock item B", created_by=user_b_id, is_active=True,
        ).returning(InventoryProduct.id)).scalar_one()
        inventory_move_a1_id = connection.execute(insert(InventoryStockMovement).values(
            organization_id=org_a_id, product_id=inventory_product_a_id,
            branch_id=branch_a1_id, warehouse_id=None, quantity_delta=10,
            movement_type="receipt", reference="RLS A1 receipt",
            idempotency_key=f"rls-a1-{suffix}", created_by=user_a_id, created_at=now,
        ).returning(InventoryStockMovement.id)).scalar_one()
        inventory_move_a2_id = connection.execute(insert(InventoryStockMovement).values(
            organization_id=org_a_id, product_id=inventory_product_a_id,
            branch_id=branch_a2_id, warehouse_id=None, quantity_delta=20,
            movement_type="receipt", reference="RLS A2 receipt",
            idempotency_key=f"rls-a2-{suffix}", created_by=user_a_id, created_at=now,
        ).returning(InventoryStockMovement.id)).scalar_one()
        inventory_move_b_id = connection.execute(insert(InventoryStockMovement).values(
            organization_id=org_b_id, product_id=inventory_product_b_id,
            branch_id=None, warehouse_id=None, quantity_delta=99,
            movement_type="receipt", reference="RLS tenant B receipt",
            idempotency_key=f"rls-b-{suffix}", created_by=user_b_id, created_at=now,
        ).returning(InventoryStockMovement.id)).scalar_one()

        # Financial journals must obey both tenant RLS and the selected branch.
        journal_a1_id = connection.execute(insert(AccountingJournal).values(
            organization_id=org_a_id, branch_id=branch_a1_id,
            journal_number=f"RLS-A1-{suffix[:12]}", reference="A1", memo="RLS test",
            status="posted", entry_date=now, created_by=user_a_id,
            posted_by=user_a_id, posted_at=now, created_at=now,
        ).returning(AccountingJournal.id)).scalar_one()
        cash_account_id = connection.execute(insert(AccountingAccount).values(
            organization_id=org_a_id, code=f"RLS-CASH-{suffix[:8]}",
            name="RLS cash", account_type="asset", created_by=user_a_id, is_active=True,
        ).returning(AccountingAccount.id)).scalar_one()
        income_account_id = connection.execute(insert(AccountingAccount).values(
            organization_id=org_a_id, code=f"RLS-INCOME-{suffix[:8]}",
            name="RLS income", account_type="income", created_by=user_a_id, is_active=True,
        ).returning(AccountingAccount.id)).scalar_one()
        journal_a2_id = connection.execute(insert(AccountingJournal).values(
            organization_id=org_a_id, branch_id=branch_a2_id,
            journal_number=f"RLS-A2-{suffix[:12]}", reference="A2", memo="RLS test",
            status="posted", entry_date=now, created_by=user_a_id,
            posted_by=user_a_id, posted_at=now, created_at=now,
        ).returning(AccountingJournal.id)).scalar_one()
        connection.execute(insert(AccountingJournalLine).values([
            {
                "organization_id": org_a_id, "journal_id": journal_a1_id,
                "account_id": cash_account_id, "branch_id": branch_a1_id,
                "description": "RLS cash debit", "debit": 100, "credit": 0,
            },
            {
                "organization_id": org_a_id, "journal_id": journal_a1_id,
                "account_id": income_account_id, "branch_id": branch_a1_id,
                "description": "RLS income credit", "debit": 0, "credit": 100,
            },
        ]))
        journal_orgwide_id = connection.execute(insert(AccountingJournal).values(
            organization_id=org_a_id, branch_id=None,
            journal_number=f"RLS-ORG-{suffix[:12]}", reference="ORG", memo="RLS test",
            status="posted", entry_date=now, created_by=user_a_id,
            posted_by=user_a_id, posted_at=now, created_at=now,
        ).returning(AccountingJournal.id)).scalar_one()
        journal_b_id = connection.execute(insert(AccountingJournal).values(
            organization_id=org_b_id, branch_id=None,
            journal_number=f"RLS-B-{suffix[:12]}", reference="B", memo="RLS test",
            status="posted", entry_date=now, created_by=user_b_id,
            posted_by=user_b_id, posted_at=now, created_at=now,
        ).returning(AccountingJournal.id)).scalar_one()

        delivery_orgwide_id = connection.execute(
            insert(WorkflowNotificationDelivery).values(
                organization_id=org_a_id, branch_id=None, recipient_user_id=user_a_id,
                channel="sms", event_key="a" * 64, callback_token_hash="1" * 64,
                payload_ciphertext="encrypted", status="pending", attempts=0,
                next_attempt_at=now, expires_at=now,
            ).returning(WorkflowNotificationDelivery.id)
        ).scalar_one()
        delivery_a1_id = connection.execute(
            insert(WorkflowNotificationDelivery).values(
                organization_id=org_a_id, branch_id=branch_a1_id, recipient_user_id=user_a_id,
                channel="sms", event_key="b" * 64, callback_token_hash="2" * 64,
                payload_ciphertext="encrypted", status="pending", attempts=0,
                next_attempt_at=now, expires_at=now,
            ).returning(WorkflowNotificationDelivery.id)
        ).scalar_one()
        delivery_a2_id = connection.execute(
            insert(WorkflowNotificationDelivery).values(
                organization_id=org_a_id, branch_id=branch_a2_id, recipient_user_id=user_a_id,
                channel="whatsapp", event_key="c" * 64, callback_token_hash="3" * 64,
                payload_ciphertext="encrypted", status="pending", attempts=0,
                next_attempt_at=now, expires_at=now,
            ).returning(WorkflowNotificationDelivery.id)
        ).scalar_one()
        delivery_b_id = connection.execute(
            insert(WorkflowNotificationDelivery).values(
                organization_id=org_b_id, branch_id=None, recipient_user_id=user_b_id,
                channel="sms", event_key="d" * 64, callback_token_hash="4" * 64,
                payload_ciphertext="encrypted", status="pending", attempts=0,
                next_attempt_at=now, expires_at=now,
            ).returning(WorkflowNotificationDelivery.id)
        ).scalar_one()

        audit_a_id = connection.execute(
            insert(AuditEvent).values(
                organization_id=org_a_id,
                actor_user_id=user_a_id,
                action="rls.test",
                resource_type="tenant_probe",
                resource_id=str(record_a_id),
                detail="tenant A audit evidence",
                created_at=now,
            ).returning(AuditEvent.id)
        ).scalar_one()
        webhook_record_a_id = connection.execute(
            insert(PortalWorkflowRecord).values(
                portal_key="developers", record_type="webhook", organization_id=org_a_id,
                owner_user_id=user_a_id, visibility="private", status="active",
                payload={"name": "Tenant A webhook"}, created_at=now, updated_at=now,
            ).returning(PortalWorkflowRecord.id)
        ).scalar_one()
        webhook_record_b_id = connection.execute(
            insert(PortalWorkflowRecord).values(
                portal_key="developers", record_type="webhook", organization_id=org_b_id,
                owner_user_id=user_b_id, visibility="private", status="active",
                payload={"name": "Tenant B webhook"}, created_at=now, updated_at=now,
            ).returning(PortalWorkflowRecord.id)
        ).scalar_one()
        webhook_endpoint_a_id = connection.execute(
            insert(DeveloperWebhookEndpoint).values(
                workflow_record_id=webhook_record_a_id, organization_id=org_a_id,
                endpoint_url="https://a.example.test/hook", events=["organization.updated"],
                secret_encrypted="test-encrypted-secret", active=True, created_at=now, rotated_at=now,
            ).returning(DeveloperWebhookEndpoint.id)
        ).scalar_one()
        webhook_endpoint_b_id = connection.execute(
            insert(DeveloperWebhookEndpoint).values(
                workflow_record_id=webhook_record_b_id, organization_id=org_b_id,
                endpoint_url="https://b.example.test/hook", events=["organization.updated"],
                secret_encrypted="test-encrypted-secret", active=True, created_at=now, rotated_at=now,
            ).returning(DeveloperWebhookEndpoint.id)
        ).scalar_one()
        webhook_delivery_a_id = connection.execute(
            insert(DeveloperWebhookDelivery).values(
                endpoint_id=webhook_endpoint_a_id, organization_id=org_a_id,
                event_id=f"evt-a-{suffix}", event_type="organization.updated",
                payload={"id": f"evt-a-{suffix}"}, status="pending", attempts=0,
                next_attempt_at=now, created_at=now,
            ).returning(DeveloperWebhookDelivery.id)
        ).scalar_one()
        webhook_delivery_b_id = connection.execute(
            insert(DeveloperWebhookDelivery).values(
                endpoint_id=webhook_endpoint_b_id, organization_id=org_b_id,
                event_id=f"evt-b-{suffix}", event_type="organization.updated",
                payload={"id": f"evt-b-{suffix}"}, status="pending", attempts=0,
                next_attempt_at=now, created_at=now,
            ).returning(DeveloperWebhookDelivery.id)
        ).scalar_one()

        audit_b_id = connection.execute(
            insert(AuditEvent).values(
                organization_id=org_b_id,
                actor_user_id=user_b_id,
                action="rls.test",
                resource_type="tenant_probe",
                resource_id=str(record_b_id),
                detail="tenant B audit evidence",
                created_at=now,
            ).returning(AuditEvent.id)
        ).scalar_one()

        # Exercise the same transaction-local role switch used by production
        # SQLAlchemy sessions, rather than simulating the role with SQL alone.
        monkeypatch.setattr(settings, "app_env", "production")
        monkeypatch.setenv("ONECORE_DATABASE_RUNTIME_ROLE", CI_RUNTIME_ROLE)
        assert apply_runtime_database_role(connection) == CI_RUNTIME_ROLE

        role_flags = connection.execute(text("""
            SELECT current_user AS role_name,
                   r.rolsuper AS is_superuser,
                   r.rolbypassrls AS bypasses_rls
            FROM pg_roles r
            WHERE r.rolname = current_user
        """)).mappings().one()
        assert role_flags["role_name"] == CI_RUNTIME_ROLE
        assert role_flags["is_superuser"] is False
        assert role_flags["bypasses_rls"] is False

        # Verify PostgreSQL's actual catalog flags while executing as the
        # restricted role; ENABLE RLS alone is insufficient without FORCE.
        rls_catalog = connection.execute(text("""
            SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity,
                   count(p.oid) AS policy_count
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            LEFT JOIN pg_policy p ON p.polrelid = c.oid
            WHERE n.nspname = 'public'
              AND c.relname IN (
                'memberships', 'organizations', 'branches', 'records',
                'payroll_statutory_batches',
                'procurement_landed_costs', 'procurement_landed_cost_allocations',
                'inventory_products', 'inventory_stock_movements',
                'accounting_accounts', 'accounting_journal_lines',
                'hr_leave_policies', 'hr_leave_ledger_entries'
              )
            GROUP BY c.relname, c.relrowsecurity, c.relforcerowsecurity
        """)).mappings().all()
        rls_by_table = {row["relname"]: row for row in rls_catalog}
        required_rls_tables = {
            "memberships", "organizations", "branches", "records",
            "payroll_statutory_batches",
            "procurement_landed_costs", "procurement_landed_cost_allocations",
            "inventory_products", "inventory_stock_movements",
            "accounting_accounts", "accounting_journal_lines",
            "hr_leave_policies", "hr_leave_ledger_entries",
        }
        assert set(rls_by_table) == required_rls_tables
        assert all(
            row["relrowsecurity"] is True
            and row["relforcerowsecurity"] is True
            and row["policy_count"] > 0
            for row in rls_by_table.values()
        ), rls_by_table

        # No organization override is set: access must be derived from the
        # authenticated user's active tenant membership.
        connection.execute(
            text("SELECT set_config('app.user_id', :user_id, true)"),
            {"user_id": str(user_a_id)},
        )
        connection.execute(
            text("SELECT set_config('app.organization_id', :organization_id, true)"),
            {"organization_id": str(org_a_id)},
        )
        connection.execute(text("SELECT set_config('app.branch_scope', '*', true)"))

        # Account-level MFA audit must be attributable to the verified actor.
        audit_account_id = connection.execute(
            insert(AuditEvent).values(
                organization_id=None, actor_user_id=user_a_id,
                action="account.mfa.challenge_failed", resource_type="user_security",
                resource_id=str(user_a_id), detail="attempt=1", created_at=now,
            ).returning(AuditEvent.id)
        ).scalar_one()
        with pytest.raises(DBAPIError):
            with connection.begin_nested():
                connection.execute(insert(AuditEvent).values(
                    organization_id=None, actor_user_id=user_b_id,
                    action="account.mfa.challenge_failed", resource_type="user_security",
                    resource_id=str(user_b_id), detail="cross-user attempt", created_at=now,
                ))

        visible_webhook_endpoints = set(connection.execute(
            text("SELECT id FROM developer_webhook_endpoints WHERE id IN (:a, :b)"),
            {"a": webhook_endpoint_a_id, "b": webhook_endpoint_b_id},
        ).scalars().all())
        assert visible_webhook_endpoints == {webhook_endpoint_a_id}
        visible_webhook_deliveries = set(connection.execute(
            text("SELECT id FROM developer_webhook_deliveries WHERE id IN (:a, :b)"),
            {"a": webhook_delivery_a_id, "b": webhook_delivery_b_id},
        ).scalars().all())
        assert visible_webhook_deliveries == {webhook_delivery_a_id}

        visible_records = set(connection.execute(
            text("SELECT id FROM records WHERE id IN (:a, :b)"),
            {"a": record_a_id, "b": record_b_id},
        ).scalars().all())
        assert visible_records == {record_a_id}

        visible_industry_records = set(connection.execute(
            select(Record.id).where(Record.id.in_(industry_record_ids_a + industry_record_ids_b))
        ).scalars().all())
        assert visible_industry_records == set(industry_record_ids_a)

        visible_deliveries = set(connection.execute(
            text("SELECT id FROM workflow_notification_deliveries WHERE id IN (:a, :b)"),
            {"a": delivery_orgwide_id, "b": delivery_b_id},
        ).scalars().all())
        assert visible_deliveries == {delivery_orgwide_id}

        # A valid provider receipt token can reach exactly its bound delivery
        # even when the callback arrives without an interactive user session.
        connection.execute(
            text("SELECT set_config('app.branch_scope', :scope, true)"),
            {"scope": branch_a1_id},
        )
        connection.execute(
            text("SELECT set_config('app.provider_callback_token_hash', :token_hash, true)"),
            {"token_hash": "3" * 64},
        )
        callback_visible = set(connection.execute(
            text("SELECT id FROM workflow_notification_deliveries WHERE id = :id"),
            {"id": delivery_a2_id},
        ).scalars().all())
        assert callback_visible == {delivery_a2_id}
        assert connection.execute(
            text("""
                UPDATE workflow_notification_deliveries
                SET status = 'delivered', provider_status = 'delivered', delivered_at = :now
                WHERE id = :id
            """),
            {"id": delivery_a2_id, "now": now},
        ).rowcount == 1
        connection.execute(text("SELECT set_config('app.provider_callback_token_hash', '', true)"))

        visible_memberships = set(connection.execute(
            text("SELECT id FROM memberships WHERE id IN (:a, :b)"),
            {"a": membership_a_id, "b": membership_b_id},
        ).scalars().all())
        assert visible_memberships == {membership_a_id}

        visible_audit = set(connection.execute(
            text("SELECT id FROM audit_events WHERE id IN (:a, :b)"),
            {"a": audit_a_id, "b": audit_b_id},
        ).scalars().all())
        assert visible_audit == {audit_a_id}

        # Restrictive branch policy narrows the existing tenant policy. A
        # selected branch sees its own rows plus organization-wide (NULL) rows.
        connection.execute(
            text("SELECT set_config('app.branch_scope', :scope, true)"),
            {"scope": branch_a1_id},
        )
        visible_branch_records = set(connection.execute(
            text("SELECT id FROM records WHERE id IN (:orgwide, :a1, :a2)"),
            {"orgwide": record_a_id, "a1": branch_a1_record_id, "a2": branch_a2_record_id},
        ).scalars().all())
        assert visible_branch_records == {record_a_id, branch_a1_record_id}
        visible_branch_deliveries = set(connection.execute(
            text("SELECT id FROM workflow_notification_deliveries WHERE id IN (:orgwide, :a1, :a2)"),
            {"orgwide": delivery_orgwide_id, "a1": delivery_a1_id, "a2": delivery_a2_id},
        ).scalars().all())
        assert visible_branch_deliveries == {delivery_orgwide_id, delivery_a1_id}
        visible_inventory_movements = set(connection.execute(
            text("SELECT id FROM inventory_stock_movements WHERE id IN (:a1, :a2, :b)"),
            {"a1": inventory_move_a1_id, "a2": inventory_move_a2_id, "b": inventory_move_b_id},
        ).scalars().all())
        assert visible_inventory_movements == {inventory_move_a1_id}
        branch_stock = connection.execute(
            text("SELECT COALESCE(SUM(quantity_delta), 0) FROM inventory_stock_movements WHERE organization_id=:org AND product_id=:product AND branch_id=:branch"),
            {"org": org_a_id, "product": inventory_product_a_id, "branch": branch_a1_id},
        ).scalar_one()
        assert str(branch_stock) in {"10.000", "10"}
        visible_products = set(connection.execute(
            text("SELECT id FROM inventory_products WHERE id IN (:a, :b)"),
            {"a": inventory_product_a_id, "b": inventory_product_b_id},
        ).scalars().all())
        assert visible_products == {inventory_product_a_id}

        journal_totals = connection.execute(
            text("SELECT COALESCE(SUM(debit), 0), COALESCE(SUM(credit), 0) FROM accounting_journal_lines WHERE journal_id=:id"),
            {"id": journal_a1_id},
        ).one()
        assert journal_totals[0] == journal_totals[1] == 100

        # A branch-limited runtime role cannot append stock movement to another branch.
        with pytest.raises(DBAPIError):
            with connection.begin_nested():
                connection.execute(insert(InventoryStockMovement).values(
                    organization_id=org_a_id, product_id=inventory_product_a_id,
                    branch_id=branch_a2_id, warehouse_id=None, quantity_delta=1,
                    movement_type="receipt", reference="forbidden cross-branch receipt",
                    idempotency_key=f"forbidden-{suffix}", created_by=user_a_id, created_at=now,
                ))

        # Duplicate stock idempotency keys are rejected by the database constraint.
        with pytest.raises(DBAPIError):
            with connection.begin_nested():
                connection.execute(insert(InventoryStockMovement).values(
                    organization_id=org_a_id, product_id=inventory_product_a_id,
                    branch_id=branch_a1_id, warehouse_id=None, quantity_delta=10,
                    movement_type="receipt", reference="duplicate idempotency",
                    idempotency_key=f"rls-a1-{suffix}", created_by=user_a_id, created_at=now,
                ))

        visible_accounting_journals = set(connection.execute(
            text("SELECT id FROM accounting_journals WHERE id IN (:orgwide, :a1, :a2, :b)"),
            {"orgwide": journal_orgwide_id, "a1": journal_a1_id,
             "a2": journal_a2_id, "b": journal_b_id},
        ).scalars().all())
        assert visible_accounting_journals == {journal_orgwide_id, journal_a1_id}

        # Exercise the exact read-only adapter used by OneCore AI under the
        # production-equivalent NOBYPASSRLS runtime role. Tenant A can retrieve
        # its selected-branch journal, but even an explicit Tenant B ID cannot
        # widen the query beyond the verified app.organization_id context.
        from app.api.ai_module_tools import query_module_records
        class _ConnectionReadAdapter:
            def execute(self, statement):
                return connection.execute(statement)
        ai_read_db = _ConnectionReadAdapter()
        tenant_a_ai_rows = query_module_records(
            ai_read_db, org_a_id, "finance", f"RLS-A1-{suffix[:12]}", branch_a1_id, 10,
        )
        assert tenant_a_ai_rows["count"] == 1
        assert tenant_a_ai_rows["records"][0]["record"]["journal_number"].startswith("RLS-A1-")
        tenant_b_ai_rows = query_module_records(
            ai_read_db, org_b_id, "finance", f"RLS-A1-{suffix[:12]}", None, 10,
        )
        assert tenant_b_ai_rows["count"] == 0
        with pytest.raises(DBAPIError):
            with connection.begin_nested():
                connection.execute(insert(WorkflowNotificationDelivery).values(
                    organization_id=org_a_id, branch_id=branch_a2_id,
                    recipient_user_id=user_a_id, channel="sms",
                    event_key="f" * 64, callback_token_hash="6" * 64,
                    payload_ciphertext="encrypted", status="pending", attempts=0,
                    next_attempt_at=now, expires_at=now,
                ))

        with pytest.raises(DBAPIError):
            with connection.begin_nested():
                connection.execute(insert(Record).values(
                    organization_id=org_a_id, module_key="rls-test",
                    record_type="forbidden-branch", data={"branch": "a2"},
                    branch_id=branch_a2_id, created_by=user_a_id,
                    created_at=now, updated_at=now,
                ))

        connection.execute(
            text("SELECT set_config('app.branch_scope', :scope, true)"),
            {"scope": f"{branch_a1_id},{branch_a2_id}"},
        )
        visible_assigned_branches = set(connection.execute(
            text("SELECT id FROM records WHERE id IN (:a1, :a2)"),
            {"a1": branch_a1_record_id, "a2": branch_a2_record_id},
        ).scalars().all())
        assert visible_assigned_branches == {branch_a1_record_id, branch_a2_record_id}

        connection.execute(text("SELECT set_config('app.branch_scope', '', true)"))
        visible_org_wide = set(connection.execute(
            text("SELECT id FROM records WHERE id IN (:orgwide, :a1, :a2)"),
            {"orgwide": record_a_id, "a1": branch_a1_record_id, "a2": branch_a2_record_id},
        ).scalars().all())
        assert visible_org_wide == {record_a_id}
        connection.execute(text("SELECT set_config('app.branch_scope', '*', true)"))

        assert connection.execute(
            text("SELECT count(*) FROM records WHERE organization_id = :org_id"),
            {"org_id": org_b_id},
        ).scalar_one() == 0

        # Cross-tenant writes fail closed. Savepoints keep the test transaction
        # usable after PostgreSQL rejects each statement with an RLS violation.
        with pytest.raises(DBAPIError):
            with connection.begin_nested():
                connection.execute(
                    insert(Record).values(
                        organization_id=org_b_id,
                        module_key="rls-test",
                        record_type="forbidden",
                        data={"tenant": "a"},
                        branch_id=None,
                        created_by=user_a_id,
                        created_at=now,
                        updated_at=now,
                    )
                )

        with pytest.raises(DBAPIError):
            with connection.begin_nested():
                connection.execute(
                    insert(WorkflowNotificationDelivery).values(
                        organization_id=org_b_id, branch_id=None, recipient_user_id=user_a_id,
                        channel="sms", event_key="e" * 64, callback_token_hash="5" * 64,
                        payload_ciphertext="encrypted", status="pending", attempts=0,
                        next_attempt_at=now, expires_at=now,
                    )
                )

        with pytest.raises(DBAPIError):
            with connection.begin_nested():
                connection.execute(
                    insert(Membership).values(
                        user_id=user_a_id,
                        organization_id=org_b_id,
                        role="staff",
                        branch_scope="*",
                        is_active=True,
                    )
                )

        with pytest.raises(DBAPIError):
            with connection.begin_nested():
                connection.execute(
                    insert(AuditEvent).values(
                        organization_id=org_b_id,
                        actor_user_id=user_a_id,
                        action="rls.test.forbidden",
                        resource_type="tenant_probe",
                        resource_id="cross-tenant",
                        detail="must be rejected",
                        created_at=now,
                    )
                )

        assert connection.execute(
            text("UPDATE records SET data = CAST(:data AS json) WHERE id = :id"),
            {"data": '{"tampered": true}', "id": record_b_id},
        ).rowcount == 0
        assert connection.execute(
            text("DELETE FROM records WHERE id = :id"),
            {"id": record_b_id},
        ).rowcount == 0

        # Audit rows are readable only in scope and are append-only even though
        # the test role has table-level UPDATE/DELETE grants.
        assert connection.execute(
            text("UPDATE audit_events SET detail = 'tampered' WHERE id = :id"),
            {"id": audit_a_id},
        ).rowcount == 0
        assert connection.execute(
            text("DELETE FROM audit_events WHERE id = :id"),
            {"id": audit_a_id},
        ).rowcount == 0

        connection.execute(text("RESET ROLE"))
        connection.execute(text("SELECT set_config('app.user_id', :user_id, true)"),
                           {"user_id": str(root_cleanup_user_id)})
        connection.execute(text("SELECT set_config('app.audit_admin_delete', 'on', true)"))
        connection.execute(delete(AuditEvent).where(
            AuditEvent.id.in_([audit_a_id, audit_b_id, audit_account_id])
        ))
        connection.execute(text("SELECT set_config('app.audit_admin_delete', '', true)"))
        connection.execute(delete(WorkflowNotificationDelivery).where(
            WorkflowNotificationDelivery.id.in_([
                delivery_orgwide_id, delivery_a1_id, delivery_a2_id, delivery_b_id,
            ])
        ))
        connection.execute(delete(Record).where(Record.id.in_(
            [record_a_id, record_b_id, branch_a1_record_id, branch_a2_record_id]
            + industry_record_ids_a + industry_record_ids_b
        )))
        connection.execute(delete(InventoryStockMovement).where(
            InventoryStockMovement.id.in_([inventory_move_a1_id, inventory_move_a2_id, inventory_move_b_id])
        ))
        connection.execute(delete(InventoryProduct).where(
            InventoryProduct.id.in_([inventory_product_a_id, inventory_product_b_id])
        ))
        connection.execute(delete(AccountingJournalLine).where(
            AccountingJournalLine.journal_id == journal_a1_id
        ))
        connection.execute(delete(AccountingAccount).where(
            AccountingAccount.id.in_([cash_account_id, income_account_id])
        ))
        connection.execute(delete(AccountingJournal).where(AccountingJournal.id.in_(
            [journal_a1_id, journal_a2_id, journal_orgwide_id, journal_b_id]
        )))
        connection.execute(delete(Membership).where(Membership.id.in_([membership_a_id, membership_b_id])))
        connection.execute(delete(Branch).where(Branch.id.in_([branch_a1_id, branch_a2_id])))
        connection.execute(delete(Organization).where(Organization.id.in_([org_a_id, org_b_id])))
        connection.execute(delete(User).where(User.id.in_([user_a_id, user_b_id, root_cleanup_user_id])))



def test_postgres_webhook_worker_claim_uses_skip_locked_for_concurrent_workers():
    """A second worker must not claim a delivery locked by the first worker."""
    if engine.dialect.name != "postgresql":
        pytest.skip("Requires PostgreSQL row-level locking")
    suffix = uuid.uuid4().hex
    now = datetime.now(timezone.utc)
    with engine.begin() as setup:
        user_id = setup.execute(insert(User).values(
            email=f"hook-lock-{suffix}@example.test", full_name="Webhook lock test",
            phone="", password_hash="not-a-login", is_active=True,
            platform_role="customer", auth_version=0, supabase_auth_user_id=None,
            created_at=now,
        ).returning(User.id)).scalar_one()
        org_id = setup.execute(insert(Organization).values(
            name=f"Webhook lock {suffix}", slug=f"hook-lock-{suffix}",
            owner_user_id=user_id, industry="general", country="KE", currency="KES",
            timezone="Africa/Nairobi", is_active=True, created_at=now,
        ).returning(Organization.id)).scalar_one()
        setup.execute(insert(Membership).values(
            user_id=user_id, organization_id=org_id, role="org_admin",
            branch_scope="*", is_active=True,
        ))
        record_id = setup.execute(insert(PortalWorkflowRecord).values(
            portal_key="developers", record_type="webhook", organization_id=org_id,
            owner_user_id=user_id, visibility="private", status="active",
            payload={}, created_at=now, updated_at=now,
        ).returning(PortalWorkflowRecord.id)).scalar_one()
        endpoint_id = setup.execute(insert(DeveloperWebhookEndpoint).values(
            workflow_record_id=record_id, organization_id=org_id,
            endpoint_url="https://lock.example.test/hook", events=["organization.updated"],
            secret_encrypted="opaque", active=True, created_at=now, rotated_at=now,
        ).returning(DeveloperWebhookEndpoint.id)).scalar_one()
        delivery_id = setup.execute(insert(DeveloperWebhookDelivery).values(
            endpoint_id=endpoint_id, organization_id=org_id,
            event_id=f"evt-lock-{suffix}", event_type="organization.updated",
            payload={"id": f"evt-lock-{suffix}"}, status="pending", attempts=0,
            next_attempt_at=now, created_at=now,
        ).returning(DeveloperWebhookDelivery.id)).scalar_one()

    try:
        with engine.connect() as worker_one, engine.connect() as worker_two:
            tx_one = worker_one.begin()
            tx_two = worker_two.begin()
            try:
                first = worker_one.execute(text(
                    "SELECT id FROM developer_webhook_deliveries WHERE id=:id FOR UPDATE"
                ), {"id": delivery_id}).scalar_one()
                second = worker_two.execute(text(
                    "SELECT id FROM developer_webhook_deliveries WHERE id=:id FOR UPDATE SKIP LOCKED"
                ), {"id": delivery_id}).scalar_one_or_none()
                assert first == delivery_id
                assert second is None
                tx_one.commit()
                second_after_release = worker_two.execute(text(
                    "SELECT id FROM developer_webhook_deliveries WHERE id=:id FOR UPDATE SKIP LOCKED"
                ), {"id": delivery_id}).scalar_one_or_none()
                assert second_after_release == delivery_id
            finally:
                if tx_one.is_active:
                    tx_one.rollback()
                if tx_two.is_active:
                    tx_two.rollback()
    finally:
        with engine.begin() as cleanup:
            cleanup.execute(text("DELETE FROM developer_webhook_deliveries WHERE id=:id"), {"id": delivery_id})
            cleanup.execute(text("DELETE FROM developer_webhook_endpoints WHERE id=:id"), {"id": endpoint_id})
            cleanup.execute(text("DELETE FROM portal_workflow_records WHERE id=:id"), {"id": record_id})
            cleanup.execute(text("DELETE FROM memberships WHERE user_id=:id"), {"id": user_id})
            cleanup.execute(text("DELETE FROM organizations WHERE id=:id"), {"id": org_id})
            cleanup.execute(text("DELETE FROM users WHERE id=:id"), {"id": user_id})


def test_postgres_api_enforces_two_tenant_and_multi_branch_isolation(monkeypatch):
    """Exercise the real FastAPI branch endpoint through PostgreSQL RLS."""
    from fastapi.testclient import TestClient
    from sqlalchemy import delete, insert
    from app.core.config import settings
    from app.core.security import create_access_token
    from app.main import app

    if not re.fullmatch(r"^[a-z_][a-z0-9_]{0,62}$", CI_RUNTIME_ROLE):
        pytest.fail("ONECORE_CI_RLS_ROLE must be a safe PostgreSQL role identifier")
    suffix = uuid.uuid4().hex
    now = datetime.now(timezone.utc)
    with engine.begin() as connection:
        user_a = connection.execute(insert(User).values(
            email=f"api-rls-a-{suffix}@example.test", full_name="API tenant A", phone="",
            password_hash="not-a-login-hash", is_active=True, platform_role="customer",
            auth_version=0, supabase_auth_user_id=None, created_at=now,
        ).returning(User.id)).scalar_one()
        user_b = connection.execute(insert(User).values(
            email=f"api-rls-b-{suffix}@example.test", full_name="API tenant B", phone="",
            password_hash="not-a-login-hash", is_active=True, platform_role="customer",
            auth_version=0, supabase_auth_user_id=None, created_at=now,
        ).returning(User.id)).scalar_one()
        org_a = connection.execute(insert(Organization).values(
            name=f"API tenant A {suffix}", slug=f"api-a-{suffix}", owner_user_id=user_a,
            industry="general", country="KE", currency="KES", timezone="Africa/Nairobi",
            is_active=True, created_at=now,
        ).returning(Organization.id)).scalar_one()
        org_b = connection.execute(insert(Organization).values(
            name=f"API tenant B {suffix}", slug=f"api-b-{suffix}", owner_user_id=user_b,
            industry="general", country="KE", currency="KES", timezone="Africa/Nairobi",
            is_active=True, created_at=now,
        ).returning(Organization.id)).scalar_one()
        connection.execute(insert(Membership).values(
            user_id=user_a, organization_id=org_a, role="org_admin",
            branch_scope=f"api-a1-{suffix[:20]}", is_active=True,
        ))
        connection.execute(insert(Membership).values(
            user_id=user_b, organization_id=org_b, role="org_admin",
            branch_scope="*", is_active=True,
        ))
        branch_a1 = f"api-a1-{suffix[:20]}"
        branch_a2 = f"api-a2-{suffix[:20]}"
        branch_b1 = f"api-b1-{suffix[:20]}"
        for branch_id, organization_id, code in (
            (branch_a1, org_a, "A1"), (branch_a2, org_a, "A2"), (branch_b1, org_b, "B1"),
        ):
            connection.execute(insert(Branch).values(
                id=branch_id, organization_id=organization_id, code=code,
                name=f"API test branch {code}", address="", is_active=True, created_at=now,
            ))

    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setenv("ONECORE_DATABASE_RUNTIME_ROLE", CI_RUNTIME_ROLE)
    client = TestClient(app, base_url="http://localhost")
    token_a = create_access_token(user_a, auth_version=0)
    token_b = create_access_token(user_b, auth_version=0)
    try:
        headers_a = {
            "X-Organization-ID": str(org_a),
            "Authorization": f"Bearer {token_a}",
        }
        response = client.get("/api/v1/branches", headers=headers_a)
        assert response.status_code == 200, response.text
        assert {row["id"] for row in response.json()} == {branch_a1}

        # An assigned multi-branch membership may see both assigned branches.
        with engine.begin() as connection:
            connection.execute(
                update(Membership)
                .where(Membership.user_id == user_a, Membership.organization_id == org_a)
                .values(branch_scope=f"{branch_a1},{branch_a2}")
            )
        response = client.get("/api/v1/branches", headers=headers_a)
        assert response.status_code == 200, response.text
        assert {row["id"] for row in response.json()} == {branch_a1, branch_a2}

        # Selecting a branch outside the authenticated membership is denied.
        with engine.begin() as connection:
            connection.execute(
                update(Membership)
                .where(Membership.user_id == user_a, Membership.organization_id == org_a)
                .values(branch_scope=branch_a1)
            )
        denied_branch = client.get("/api/v1/branches", headers={
            **headers_a, "X-Branch-ID": branch_a2,
        })
        assert denied_branch.status_code == 403, denied_branch.text

        # A tenant A user cannot switch to tenant B, even with B's organization ID.
        denied_tenant = client.get("/api/v1/branches", headers={
            "X-Organization-ID": str(org_b),
            "Authorization": f"Bearer {token_a}",
        })
        assert denied_tenant.status_code == 403, denied_tenant.text

        visible_b = client.get("/api/v1/branches", headers={
            "X-Organization-ID": str(org_b),
            "Authorization": f"Bearer {token_b}",
        })
        assert visible_b.status_code == 200, visible_b.text
        assert {row["id"] for row in visible_b.json()} == {branch_b1}
    finally:
        with engine.begin() as connection:
            connection.execute(delete(Membership).where(Membership.organization_id.in_([org_a, org_b])))
            connection.execute(delete(Branch).where(Branch.id.in_([branch_a1, branch_a2, branch_b1])))
            connection.execute(delete(Organization).where(Organization.id.in_([org_a, org_b])))
            connection.execute(delete(User).where(User.id.in_([user_a, user_b])))


def test_postgres_leave_policy_rls_allows_only_shared_and_selected_branch_rows(monkeypatch):
    """The leave policy table must honor tenant and branch RLS under the CI runtime role."""
    if engine.dialect.name != "postgresql" or not CI_RUNTIME_ROLE:
        pytest.skip("Requires the PostgreSQL CI runtime role provisioned by onecore-ci.yml")
    if not re.fullmatch(r"^[a-z_][a-z0-9_]{0,62}$", CI_RUNTIME_ROLE):
        pytest.fail("ONECORE_CI_RLS_ROLE must be a safe PostgreSQL role identifier")

    from app.core.config import settings
    from app.core.runtime_role import apply_runtime_database_role

    suffix = uuid.uuid4().hex
    now = datetime.now(timezone.utc)
    with engine.begin() as setup:
        user_a = setup.execute(insert(User).values(
            email=f"leave-rls-a-{suffix}@example.test", full_name="Leave RLS A",
            phone="", password_hash="not-a-login-hash", is_active=True,
            platform_role="customer", auth_version=0, supabase_auth_user_id=None,
            created_at=now,
        ).returning(User.id)).scalar_one()
        user_b = setup.execute(insert(User).values(
            email=f"leave-rls-b-{suffix}@example.test", full_name="Leave RLS B",
            phone="", password_hash="not-a-login-hash", is_active=True,
            platform_role="customer", auth_version=0, supabase_auth_user_id=None,
            created_at=now,
        ).returning(User.id)).scalar_one()
        org_a = setup.execute(insert(Organization).values(
            name=f"Leave RLS A {suffix}", slug=f"leave-rls-a-{suffix}",
            owner_user_id=user_a, industry="general", country="KE",
            currency="KES", timezone="Africa/Nairobi", is_active=True, created_at=now,
        ).returning(Organization.id)).scalar_one()
        org_b = setup.execute(insert(Organization).values(
            name=f"Leave RLS B {suffix}", slug=f"leave-rls-b-{suffix}",
            owner_user_id=user_b, industry="general", country="KE",
            currency="KES", timezone="Africa/Nairobi", is_active=True, created_at=now,
        ).returning(Organization.id)).scalar_one()
        branch_a1 = f"leave-a1-{suffix[:24]}"
        branch_a2 = f"leave-a2-{suffix[:24]}"
        setup.execute(insert(Branch).values(
            id=branch_a1, organization_id=org_a, code="A1", name="Leave A1",
            address="", is_active=True, created_at=now,
        ))
        setup.execute(insert(Branch).values(
            id=branch_a2, organization_id=org_a, code="A2", name="Leave A2",
            address="", is_active=True, created_at=now,
        ))
        policies = [
            {"organization_id": org_a, "branch_id": branch_a1, "leave_type": "annual"},
            {"organization_id": org_a, "branch_id": branch_a2, "leave_type": "annual"},
            {"organization_id": org_a, "branch_id": None, "leave_type": "sick"},
            {"organization_id": org_b, "branch_id": None, "leave_type": "annual"},
        ]
        policy_ids = []
        for index, item in enumerate(policies):
            policy_ids.append(setup.execute(insert(HRLeavePolicy).values(
                **item, annual_entitlement_days=Decimal("24.00"),
                carry_forward_limit_days=Decimal("0.00"), maximum_balance_days=None,
                allow_negative_balance=False, effective_from=date(2026, 1, 1),
                effective_to=None, proration_basis="calendar_days", status="approved",
                created_by=user_a if item["organization_id"] == org_a else user_b,
            ).returning(HRLeavePolicy.id)).scalar_one())

    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                monkeypatch.setattr(settings, "app_env", "production")
                monkeypatch.setenv("ONECORE_DATABASE_RUNTIME_ROLE", CI_RUNTIME_ROLE)
                assert apply_runtime_database_role(connection) == CI_RUNTIME_ROLE
                connection.execute(text("SELECT set_config('app.user_id', :v, true)"), {"v": str(user_a)})
                connection.execute(text("SELECT set_config('app.organization_id', :v, true)"), {"v": str(org_a)})
                connection.execute(text("SELECT set_config('app.branch_scope', :v, true)"), {"v": branch_a1})
                visible = set(connection.execute(
                    select(HRLeavePolicy.id).where(HRLeavePolicy.id.in_(policy_ids))
                ).scalars().all())
                assert visible == {policy_ids[0], policy_ids[2]}

                with pytest.raises(DBAPIError):
                    with connection.begin_nested():
                        connection.execute(insert(HRLeavePolicy).values(
                            organization_id=org_a, branch_id=branch_a2, leave_type="other",
                            annual_entitlement_days=Decimal("10.00"), carry_forward_limit_days=Decimal("0.00"),
                            maximum_balance_days=None, allow_negative_balance=False,
                            effective_from=date(2026, 1, 1), effective_to=None,
                            proration_basis="calendar_days", status="approved", created_by=user_a,
                        ))
                transaction.rollback()
            finally:
                if transaction.is_active:
                    transaction.rollback()
    finally:
        with engine.begin() as cleanup:
            cleanup.execute(delete(HRLeavePolicy).where(HRLeavePolicy.id.in_(policy_ids)))
            cleanup.execute(delete(Branch).where(Branch.id.in_([branch_a1, branch_a2])))
            cleanup.execute(delete(Organization).where(Organization.id.in_([org_a, org_b])))
            cleanup.execute(delete(User).where(User.id.in_([user_a, user_b])))
