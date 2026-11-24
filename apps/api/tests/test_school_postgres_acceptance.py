"""School-specific PostgreSQL concurrency acceptance.

Runs only against a dedicated migrated disposable database. No production URL is
accepted and cleanup is limited to uniquely tagged fixtures created by this test.
"""
import os
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.api.school_advanced import enrol_approved_admission_application
from app.core.models import (
    AuditEvent, Membership, Organization, Record, SchoolClass,
    SchoolEnrollmentHistory, SchoolLearner, User,
)
from app.core.security import (
    set_verified_organization_context, set_verified_branch_scope, set_verified_user_context,
)


POSTGRES_URL = os.getenv("ONECORE_POSTGRES_ACCEPTANCE_URL", "").strip()
pytestmark = pytest.mark.skipif(
    not POSTGRES_URL.startswith(("postgresql://", "postgresql+psycopg://", "postgresql+psycopg2://")),
    reason="Requires a dedicated migrated PostgreSQL acceptance database",
)


def test_concurrent_admissions_cannot_overbook_last_school_place():
    database_name = (make_url(POSTGRES_URL).database or "").lower()
    assert re.search(r"(test|staging|acceptance|ci)", database_name)
    assert database_name == "onecore_test" or database_name.endswith(("_test", "_staging", "_acceptance")), (
        "Refusing school acceptance against a database not explicitly named test/staging/acceptance"
    )
    engine = create_engine(POSTGRES_URL, pool_size=5, max_overflow=0, pool_pre_ping=True)
    assert engine.dialect.name == "postgresql"
    SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    suffix = uuid4().hex[:14]
    user = User(email=f"school-capacity-{suffix}@example.test",
                full_name="School capacity acceptance", password_hash="test-only")
    org = Organization(name=f"School capacity {suffix}", slug=f"school-capacity-{suffix}",
                       industry="education", currency="KES", owner_user_id=None)
    db = SessionLocal()
    state = {}
    try:
        db.add_all([user, org])
        db.flush()
        org.owner_user_id = user.id
        membership = Membership(user_id=user.id, organization_id=org.id,
                                role="org_admin", branch_scope="*", is_active=True)
        school_class = SchoolClass(organization_id=org.id, branch_id=None,
            name=f"Capacity-{suffix}", stream="A", academic_year=2027,
            is_active=True, created_by=user.id)
        db.add_all([membership, school_class])
        db.flush()
        capacity = Record(organization_id=org.id, module_key="school_advanced",
            record_type="class_capacity", branch_id=None, created_by=user.id,
            data={"class_id":school_class.id,"academic_year":2027,"capacity":1})
        db.add(capacity)
        db.flush()
        applications=[]
        for index in (1,2):
            application=Record(organization_id=org.id,module_key="school_advanced",
                record_type="admission_application",branch_id=None,created_by=user.id,
                data={"status":"approved","requested_class_id":school_class.id,
                    "academic_year":2027,"date_of_birth":"2012-05-10",
                    "first_name":f"Applicant{index}","last_name":"Acceptance",
                    "guardian_name":"Guardian","guardian_phone":"+254700000000",
                    "application_reference":f"ADM-{suffix}-{index}",
                    "safeguarding_status":"cleared",
                    "evidence":[{"category":"birth_certificate","verification_status":"verified"},
                                {"category":"consent","verification_status":"verified"}]})
            db.add(application)
            applications.append(application)
        db.commit()
        state.update(org_id=org.id,user_id=user.id,membership_id=membership.id,
            class_id=school_class.id,application_ids=[x.id for x in applications])

        def enrol(application_id):
            with SessionLocal() as session:
                set_verified_organization_context(session,state["org_id"])
                set_verified_branch_scope(session,"*")
                set_verified_user_context(session,state["user_id"])
                actor=session.query(User).filter_by(id=state["user_id"]).one()
                member=session.query(Membership).filter_by(id=state["membership_id"]).one()
                try:
                    result=enrol_approved_admission_application(application_id,member,actor,session)
                    return ("success",result)
                except HTTPException as exc:
                    session.rollback()
                    return ("http",exc.status_code)

        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(enrol,state["application_ids"]))
        assert sum(result[0]=="success" for result in results)==1, results
        assert sum(result==("http",409) for result in results)==1, results
        with SessionLocal() as verify:
            set_verified_organization_context(verify,state["org_id"])
            set_verified_branch_scope(verify,"*")
            set_verified_user_context(verify,state["user_id"])
            learners=verify.query(SchoolLearner).filter_by(
                organization_id=state["org_id"],class_id=state["class_id"],status="active").all()
            assert len(learners)==1
            assert verify.query(SchoolEnrollmentHistory).filter_by(
                organization_id=state["org_id"],change_type="admission").count()==1
            waitlisted=verify.query(Record).filter_by(
                organization_id=state["org_id"],module_key="school_advanced",
                record_type="admission_application").filter(
                    Record.data["status"].as_string()=="waitlisted").count()
            assert waitlisted==1
    finally:
        try:
            db.rollback()
            if state.get("org_id"):
                set_verified_organization_context(db,state["org_id"])
                set_verified_branch_scope(db,"*")
                set_verified_user_context(db,state["user_id"])
                db.query(SchoolEnrollmentHistory).filter_by(organization_id=state["org_id"]).delete(synchronize_session=False)
                db.query(SchoolLearner).filter_by(organization_id=state["org_id"]).delete(synchronize_session=False)
                db.query(Record).filter_by(organization_id=state["org_id"]).delete(synchronize_session=False)
                db.query(SchoolClass).filter_by(organization_id=state["org_id"]).delete(synchronize_session=False)
                db.query(Membership).filter_by(organization_id=state["org_id"]).delete(synchronize_session=False)
                db.query(AuditEvent).filter_by(organization_id=state["org_id"]).delete(synchronize_session=False)
                db.query(Organization).filter_by(id=state["org_id"]).delete(synchronize_session=False)
                db.query(User).filter_by(id=state["user_id"]).delete(synchronize_session=False)
                db.commit()
        except Exception:
            db.rollback()
            raise
        db.close()
        engine.dispose()
