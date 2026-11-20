def test_platform_dashboard_overview_uses_persisted_database_records(monkeypatch):
    from datetime import datetime, timezone
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.api import platform_admin
    from app.core.database import Base
    from app.core.models import AuditEvent, Membership, Organization, User
    from app.core.platform_catalog_models import PlatformModule, PlatformProduct, TenantEntitlement
    from app.core.platform_commerce_models import OrganizationSubscription, SubscriptionPlan

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, Membership.__table__,
        AuditEvent.__table__, PlatformProduct.__table__, PlatformModule.__table__, TenantEntitlement.__table__,
        SubscriptionPlan.__table__, OrganizationSubscription.__table__,
    ])
    now = datetime.now(timezone.utc)
    try:
        with Session(engine) as db:
            root = User(email="dashboard-root@example.test", full_name="Dashboard Root",
                        password_hash="unused", platform_role="root_superadmin", created_at=now)
            customer = User(email="dashboard-customer@example.test", full_name="Customer",
                            password_hash="unused", platform_role="customer", created_at=now)
            organization = Organization(name="Live Hospital", slug="live-hospital",
                industry="healthcare", country="KE", currency="KES", is_active=True, created_at=now)
            db.add_all([root, customer, organization])
            db.flush()
            db.add(Membership(user_id=customer.id, organization_id=organization.id,
                              role="org_admin", is_active=True))
            product = PlatformProduct(product_key="core", name="Core", status="active")
            db.add(product)
            db.flush()
            db.add_all([
                PlatformModule(product_id=product.id, module_key="finance",
                               name="Finance", status="active"),
                PlatformModule(product_id=product.id, module_key="inventory",
                               name="Inventory", status="active"),
            ])
            db.add(TenantEntitlement(
                organization_id=organization.id, entitlement_key="finance", enabled=True,
                source="manual", reason="Dashboard adoption fixture", created_by_user_id=root.id,
            ))
            plan = SubscriptionPlan(
                code="dashboard-test", name="Dashboard Test", amount=0, currency="KES",
                interval="monthly", entitlements={"modules": ["inventory"]}, is_active=True,
            )
            db.add(plan)
            db.flush()
            db.add(OrganizationSubscription(
                organization_id=organization.id, plan_id=plan.id, status="active",
                amount=0, currency="KES", created_by=root.id, created_at=now,
            ))
            db.add(AuditEvent(actor_user_id=root.id, organization_id=None,
                action="platform.dashboard.test", resource_type="test",
                resource_id="1", detail="Persisted test event", created_at=now))
            db.commit()

            monkeypatch.setattr(platform_admin, "platform_permissions_for_user",
                                lambda user, session: {"dashboard.read", "audit.read", "modules.read"})
            result = platform_admin.platform_overview(
                date_from=None, date_to=None, user=root, db=db
            )

            assert result["users"] == 2
            assert result["active_users"] == 2
            assert result["organizations"] == 1
            assert result["active_organizations"] == 1
            assert result["memberships"] == 1
            assert result["enabled_modules"] == 2
            assert result["total_products"] == 1
            assert result["module_adoption"] == [
                {"module_key": "finance", "name": "Finance",
                 "enabled_organizations": 1, "eligible_organizations": 1, "percentage": 100},
                {"module_key": "inventory", "name": "Inventory",
                 "enabled_organizations": 1, "eligible_organizations": 1, "percentage": 100},
            ]
            assert result["organizations_by_industry"] == [{"industry": "healthcare", "count": 1}]
            assert result["recent_activity"][0]["action"] == "platform.dashboard.test"
            assert result["recent_activity"][0]["actor"] == "Dashboard Root"
            assert len(result["registration_trend"]) == 7
            assert result["registration_trend"][-1]["organizations"] == 1
            assert result["registration_trend"][-1]["users"] == 2
            assert {item["service"] for item in result["system_services"]} == {
                "OneCore API", "Connected database", "AI worker"
            }
            assert next(item for item in result["system_services"] if item["service"] == "AI worker")["status"] == "unknown"
            assert "active_subscriptions" not in result
            monkeypatch.setattr(platform_admin, "platform_permissions_for_user", lambda user, session: {"dashboard.read"})
            restricted = platform_admin.platform_overview(
                date_from=None, date_to=None, user=root, db=db
            )
            assert "recent_activity" not in restricted
            assert "recent_audit_events" not in restricted
    finally:
        engine.dispose()
