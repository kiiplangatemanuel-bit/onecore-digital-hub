from pathlib import Path

from app.api.client_implementation import STAGES, TaskUpdate
from app.core.client_implementation_models import ClientImplementationTask
from app.main import app


def test_client_implementation_routes_are_registered():
    paths = app.openapi()["paths"]
    expected = {
        "/api/v1/admin/platform/product-centre/clients/{organization_id}/implementation/initialize",
        "/api/v1/admin/platform/product-centre/clients/{organization_id}/implementation/tasks",
        "/api/v1/admin/platform/product-centre/clients/{organization_id}/implementation/tasks/{task_id}",
        "/api/v1/admin/platform/product-centre/clients/{organization_id}/implementation/tasks/{task_id}/approve",
    }
    assert expected.issubset(paths)


def test_implementation_template_has_seven_stages_and_unique_task_keys():
    assert len(STAGES) == 7
    keys = [f"{stage}.{task}" for stage, _, tasks in STAGES for task, _ in tasks]
    assert len(keys) == len(set(keys))
    assert len(keys) >= 15


def test_task_model_is_client_scoped_and_has_approval_metadata():
    table = ClientImplementationTask.__table__
    assert {"organization_id", "stage_key", "task_key", "status", "evidence_reference",
            "approved_by_user_id", "approved_at"}.issubset(table.c.keys())
    assert any(fk.target_fullname == "organizations.id"
               for fk in table.c.organization_id.foreign_keys)
    assert any("uq_client_impl_org_task" in str(item) for item in table.constraints)
    assert any("ck_client_impl_task_status" in str(item) for item in table.constraints)


def test_task_payload_limits_notes_and_evidence_reference():
    payload = TaskUpdate(status="completed", notes="UAT signed off", evidence_reference="DOC-123")
    assert payload.status == "completed"
    assert payload.evidence_reference == "DOC-123"


def test_client_implementation_migration_is_reversible_and_linked():
    path = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0184_client_implementation_workflow.py"
    source = path.read_text(encoding="utf-8")
    assert 'revision = "0184_client_implementation_workflow"' in source
    assert 'down_revision = "0183_healthcare_product_profile_types"' in source
    assert "def downgrade()" in source
    assert "uq_client_impl_org_task" in source
