from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.models import User
from app.core.identity_models import PlatformStaffInvitation
from app.core.security import require_root_superadmin
from app.api.platform_admin import router, PlatformStaffInviteIn


def test_platform_invitation_token_is_unique_and_stored_as_digest_only():
    assert "token" not in PlatformStaffInvitation.__table__.columns
    assert "token_hash" in PlatformStaffInvitation.__table__.columns
    engine = create_engine("sqlite://")
    User.__table__.create(engine)
    PlatformStaffInvitation.__table__.create(engine)
    try:
        with Session(engine) as db:
            actor = User(email="root@example.test", full_name="Root", password_hash="hash", platform_role="root_superadmin")
            invited = User(email="staff@example.test", full_name="Staff", password_hash="hash", is_active=False)
            db.add_all([actor, invited])
            db.flush()
            base = dict(
                email=invited.email, user_id=invited.id, platform_role="product_developer",
                token_hash="a" * 64, status="pending",
                expires_at=__import__("datetime").datetime.now(__import__("datetime").timezone.utc),
                created_by_user_id=actor.id,
            )
            db.add(PlatformStaffInvitation(**base))
            db.commit()
            db.add(PlatformStaffInvitation(**base))
            try:
                db.commit()
                assert False, "duplicate invitation token digest must be rejected"
            except IntegrityError:
                db.rollback()
    finally:
        engine.dispose()


def test_staff_invite_and_solution_group_mutations_are_root_only():
    guarded = {
        ("POST", "/api/v1/admin/platform/staff-invitations"),
        ("POST", "/api/v1/admin/platform/staff-invitations/{invitation_id}/revoke"),
        ("POST", "/api/v1/admin/platform/solution-groups"),
        ("PATCH", "/api/v1/admin/platform/solution-groups/{group_id}"),
        ("POST", "/api/v1/admin/platform/solution-groups/{group_id}/archive"),
        ("DELETE", "/api/v1/admin/platform/solution-groups/{group_id}"),
    }
    routes = {(method, route.path): route for route in router.routes for method in getattr(route, "methods", set())}
    for key in guarded:
        route = routes[key]
        dependency_calls = {dependency.call for dependency in route.dependant.dependencies}
        assert require_root_superadmin in dependency_calls


def test_invitation_acceptance_routes_are_separate_for_new_and_existing_accounts():
    paths = {route.path for route in router.routes}
    assert "/api/v1/admin/platform/staff-invitations/accept" in paths
    assert "/api/v1/admin/platform/staff-invitations/accept-authenticated" in paths

def test_root_superadmin_role_cannot_be_granted_by_staff_invitation():
    from pydantic import ValidationError

    try:
        PlatformStaffInviteIn(
            email="new-staff@example.test",
            platform_role="root_superadmin",
            reason="Approved staffing request",
        )
        assert False, "Root Superadmin must not be assignable through invitation"
    except ValidationError:
        pass
