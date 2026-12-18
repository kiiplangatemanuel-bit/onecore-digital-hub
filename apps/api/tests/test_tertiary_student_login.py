from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

import app.api.routes as auth_routes
from app.api.education_management import issue_student_login_credentials
from app.core.database import Base
from app.core.education_models import EducationDepartment, EducationProgramme, EducationStudent
from app.core.identity_models import UserSession
from app.core.models import (
    AuditEvent,
    Membership,
    Organization,
    User,
    UserMFAFactor,
)
from app.core.security import hash_password, verify_password


def _engine():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(
        engine,
        tables=[
            User.__table__,
            Organization.__table__,
            Membership.__table__,
            AuditEvent.__table__,
            UserSession.__table__,
            UserMFAFactor.__table__,
            EducationDepartment.__table__,
            EducationProgramme.__table__,
            EducationStudent.__table__,
        ],
    )
    return engine


def _institution(db, slug, student_number, email):
    organization = Organization(name=slug.title(), slug=slug, is_active=True)
    staff = User(
        email=f"registrar-{slug}@example.test",
        full_name="Institution Registrar",
        password_hash=hash_password("registrar-password"),
    )
    db.add_all([organization, staff])
    db.flush()
    department = EducationDepartment(
        organization_id=organization.id,
        code="SCI",
        name="Science",
        created_by=staff.id,
    )
    db.add(department)
    db.flush()
    programme = EducationProgramme(
        organization_id=organization.id,
        department_id=department.id,
        code="BSC",
        name="Bachelor of Science",
        award_type="bachelor",
        created_by=staff.id,
    )
    db.add(programme)
    db.flush()
    student = EducationStudent(
        organization_id=organization.id,
        programme_id=programme.id,
        department_id=department.id,
        student_number=student_number,
        first_name="Sam",
        last_name="Student",
        email=email,
        intake_code="2026-01",
        admission_year=2026,
        created_by=staff.id,
    )
    membership = Membership(
        user_id=staff.id,
        organization_id=organization.id,
        role="org_admin",
        branch_scope="*",
        is_active=True,
    )
    db.add_all([student, membership])
    db.commit()
    return organization, staff, membership, student


def test_issued_temporary_password_requires_rotation_before_mfa_login(monkeypatch):
    engine = _engine()
    try:
        with Session(engine) as db:
            organization, staff, staff_membership, student = _institution(
                db, "north-university", "REG-1001", "sam@example.test"
            )
            issued = issue_student_login_credentials(student.id, staff_membership, staff, db)
            account = db.query(User).filter_by(id=student.user_id).one()
            assert issued["institution_slug"] == organization.slug
            assert issued["student_number"] == student.student_number
            assert issued["must_change_password"] is True
            assert verify_password(issued["temporary_password"], account.password_hash)

            sign_in = OAuth2PasswordRequestForm(
                username=f"student:{organization.slug}:{student.student_number}",
                password=issued["temporary_password"],
                scope="customer",
            )
            result = auth_routes.login(sign_in, db)
            assert result == {
                "password_change_required": True,
                "organization_id": organization.id,
            }
            assert db.query(UserSession).filter_by(user_id=account.id).count() == 0

            with pytest.raises(HTTPException) as unchanged_password:
                auth_routes.change_student_temporary_password(
                    auth_routes.StudentFirstPasswordChangeIn(
                        institution_slug=organization.slug,
                        student_number=student.student_number,
                        temporary_password=issued["temporary_password"],
                        new_password=issued["temporary_password"],
                    ),
                    db,
                )
            assert unchanged_password.value.status_code == 422

            session = UserSession(
                id="existing-session",
                user_id=account.id,
                auth_version=account.auth_version,
                expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
            )
            db.add(session)
            db.commit()
            auth_routes.change_student_temporary_password(
                auth_routes.StudentFirstPasswordChangeIn(
                    institution_slug=organization.slug,
                    student_number=student.student_number,
                    temporary_password=issued["temporary_password"],
                    new_password="secure-new-student-pass-1",
                ),
                db,
            )
            db.refresh(account)
            db.refresh(session)
            assert account.must_change_password is False
            assert verify_password("secure-new-student-pass-1", account.password_hash)
            assert account.auth_version == 2
            assert session.revoked_reason == "student_temporary_password_changed"
            assert session.refresh_token_hash is None

            db.add(UserMFAFactor(
                user_id=account.id,
                secret_ciphertext="encrypted-seed",
                enabled_at=datetime.now(timezone.utc),
            ))
            db.commit()
            monkeypatch.setattr(
                auth_routes,
                "issue_mfa_challenge",
                lambda db, user: {"mfa_required": True, "challenge_token": "student-challenge"},
            )
            rotated_login = OAuth2PasswordRequestForm(
                username=f"student:{organization.slug}:{student.student_number}",
                password="secure-new-student-pass-1",
                scope="customer",
            )
            challenge = auth_routes.login(rotated_login, db)
            assert challenge["mfa_required"] is True
            assert challenge["organization_id"] == organization.id
    finally:
        engine.dispose()


def test_student_number_is_resolved_inside_the_institution():
    engine = _engine()
    try:
        with Session(engine) as db:
            first, _, _, first_student = _institution(
                db, "first-university", "REG-7", "first@example.test"
            )
            second, _, _, second_student = _institution(
                db, "second-university", "REG-7", "second@example.test"
            )
            first_account = User(
                email="first@example.test",
                full_name="First Student",
                password_hash=hash_password("first-temporary-password"),
                must_change_password=True,
            )
            second_account = User(
                email="second@example.test",
                full_name="Second Student",
                password_hash=hash_password("second-temporary-password"),
                must_change_password=True,
            )
            db.add_all([first_account, second_account])
            db.flush()
            first_student.user_id = first_account.id
            second_student.user_id = second_account.id
            db.add_all([
                Membership(
                    user_id=first_account.id,
                    organization_id=first.id,
                    role="student",
                    branch_scope="*",
                    is_active=True,
                ),
                Membership(
                    user_id=second_account.id,
                    organization_id=second.id,
                    role="student",
                    branch_scope="*",
                    is_active=True,
                ),
            ])
            db.commit()

            for organization, password in (
                (first, "first-temporary-password"),
                (second, "second-temporary-password"),
            ):
                result = auth_routes.login(
                    OAuth2PasswordRequestForm(
                        username=f"student:{organization.slug}:REG-7",
                        password=password,
                        scope="customer",
                    ),
                    db,
                )
                assert result["organization_id"] == organization.id
                assert result["password_change_required"] is True

            with pytest.raises(HTTPException) as wrong_tenant:
                auth_routes.login(
                    OAuth2PasswordRequestForm(
                        username="student:first-university:REG-7",
                        password="second-temporary-password",
                        scope="customer",
                    ),
                    db,
                )
            assert wrong_tenant.value.status_code == 401
    finally:
        engine.dispose()
