"""Real PostgreSQL acceptance for concurrent parallel/quorum workflow decisions.

Set ONECORE_POSTGRES_ACCEPTANCE_URL to a migrated disposable staging database.
This suite intentionally skips on SQLite and refuses production-looking database names.
"""
import os
import re
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.models import AuditEvent, Membership, Organization, Record, User
from app.core.security import (
    set_verified_branch_scope, set_verified_organization_context,
    set_verified_user_context,
)
from app.api.workflow_engine import decide_workflow, INSTANCE_TYPE

POSTGRES_URL = os.getenv("ONECORE_POSTGRES_ACCEPTANCE_URL", "").strip()
pytestmark = pytest.mark.skipif(
    not POSTGRES_URL.startswith(("postgresql://", "postgresql+psycopg://", "postgresql+psycopg2://")),
    reason="Requires the dedicated disposable PostgreSQL acceptance database",
)


def test_postgres_parallel_quorum_decisions_serialize_and_complete_once():
    parsed = make_url(POSTGRES_URL)
    database_name = (parsed.database or "").lower()
    assert re.search(r"(test|staging|acceptance|ci)", database_name), (
        "Refusing workflow concurrency acceptance against a database not named for test/staging/acceptance/CI"
    )
    assert database_name == "onecore_test" or database_name.endswith(("_test", "_staging", "_acceptance")), (
        "Refusing workflow concurrency acceptance against an unapproved database name"
    )
    engine = create_engine(POSTGRES_URL, pool_size=5, max_overflow=0, pool_pre_ping=True)
    assert engine.dialect.name == "postgresql"
    suffix = uuid4().hex[:14]
    db = Session(engine, autoflush=False, expire_on_commit=False)
    state = {}
    try:
        maker = User(email=f"wf-maker-{suffix}@example.test", full_name="Workflow maker",
                     password_hash="test-only", is_active=True)
        approver_a = User(email=f"wf-a-{suffix}@example.test", full_name="Approver A",
                          password_hash="test-only", is_active=True)
        approver_b = User(email=f"wf-b-{suffix}@example.test", full_name="Approver B",
                          password_hash="test-only", is_active=True)
        cleanup_root = User(email=f"wf-cleanup-{suffix}@example.test", full_name="Workflow cleanup",
                            password_hash="test-only", platform_role="root_superadmin", is_active=True)
        db.add_all([maker, approver_a, approver_b, cleanup_root])
        db.flush()
        org = Organization(name=f"Workflow acceptance {suffix}", slug=f"workflow-accept-{suffix}",
                           industry="general", owner_user_id=maker.id)
        db.add(org)
        db.flush()
        members = [
            Membership(user_id=user.id, organization_id=org.id, role="org_admin",
                       branch_scope="*", is_active=True)
            for user in (maker, approver_a, approver_b)
        ]
        db.add_all(members)
        db.flush()
        set_verified_organization_context(db, org.id)
        set_verified_branch_scope(db, "*")
        set_verified_user_context(db, maker.id)
        instance = Record(
            organization_id=org.id, module_key="workflow_engine",
            record_type=INSTANCE_TYPE, branch_id=None, created_by=maker.id,
            data={
                "title": "PostgreSQL quorum race",
                "module_key": "finance",
                "status": "pending",
                "current_step": 0,
                "maker_user_id": maker.id,
                "maker_checker": True,
                "steps": [{
                    "key": "board-quorum", "name": "Board quorum",
                    "approval_mode": "quorum", "required_approvals": 2, "quorum": 2,
                    "eligible_user_ids": sorted([approver_a.id, approver_b.id]),
                    "assignee_user_ids": sorted([approver_a.id, approver_b.id]),
                    "assignee_role": None, "decisions": {}, "sla_hours": 24,
                }],
                "history": [], "step_approvals": {},
            },
        )
        db.add(instance)
        db.commit()
        state.update(
            org_id=org.id, maker_id=maker.id,
            approver_ids=[approver_a.id, approver_b.id],
            instance_id=instance.id, cleanup_root_id=cleanup_root.id,
        )

        def submit_decision(approver_id):
            with Session(engine, autoflush=False, expire_on_commit=False) as session:
                user = session.query(User).filter_by(id=approver_id).one()
                membership = session.query(Membership).filter_by(
                    organization_id=state["org_id"], user_id=approver_id, is_active=True,
                ).one()
                set_verified_organization_context(session, state["org_id"])
                set_verified_branch_scope(session, "*")
                set_verified_user_context(session, approver_id)
                return decide_workflow(
                    state["instance_id"], {"decision": "approve", "comment": "PG concurrent approval"},
                    membership, user, session,
                )

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(submit_decision, state["approver_ids"]))
        assert len(results) == 2
        with Session(engine) as verify:
            set_verified_organization_context(verify, state["org_id"])
            set_verified_branch_scope(verify, "*")
            set_verified_user_context(verify, state["maker_id"])
            row = verify.query(Record).filter_by(
                id=state["instance_id"], organization_id=state["org_id"],
                record_type=INSTANCE_TYPE,
            ).one()
            data = row.data
            assert data["status"] == "approved"
            assert data["steps"][0]["decisions"] == {
                str(state["approver_ids"][0]): "approve",
                str(state["approver_ids"][1]): "approve",
            }
            assert len([event for event in data["history"] if event.get("decision") == "approve"]) == 2
            assert verify.query(AuditEvent).filter_by(
                organization_id=state["org_id"], resource_id=str(state["instance_id"]),
            ).count() >= 2
    finally:
        try:
            db.rollback()
            if state.get("org_id"):
                set_verified_organization_context(db, state["org_id"])
                set_verified_branch_scope(db, "*")
                set_verified_user_context(db, state["cleanup_root_id"])
                db.query(Record).filter_by(organization_id=state["org_id"]).delete(synchronize_session=False)
                db.execute(text("SELECT set_config('app.user_id', :uid, true)"),
                           {"uid": str(state["cleanup_root_id"])})
                db.execute(text("SELECT set_config('app.audit_admin_delete', 'on', true)"))
                db.query(AuditEvent).filter_by(organization_id=state["org_id"]).delete(synchronize_session=False)
                db.execute(text("SELECT set_config('app.audit_admin_delete', '', true)"))
                db.query(Membership).filter_by(organization_id=state["org_id"]).delete(synchronize_session=False)
                db.query(Organization).filter_by(id=state["org_id"]).delete(synchronize_session=False)
                db.query(User).filter(User.id.in_(
                    [state["maker_id"], *state["approver_ids"], state["cleanup_root_id"]]
                )).delete(synchronize_session=False)
                db.commit()
        except Exception:
            db.rollback()
            raise
        db.close()
        engine.dispose()
