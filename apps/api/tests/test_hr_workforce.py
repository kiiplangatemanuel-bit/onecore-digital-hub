from app.main import app
from app.core.hr_workforce_models import HRWorkforceRecord
from app.api.hr_workforce import KINDS, RecordIn, TransitionIn


def test_workforce_model_is_tenant_scoped_and_indexed():
    assert HRWorkforceRecord.__tablename__ == "hr_workforce_records"
    indexes={i.name for i in HRWorkforceRecord.__table__.indexes}
    assert "ix_hr_workforce_org_type_status" in indexes
    assert "ix_hr_workforce_employee_type" in indexes


def test_all_requested_hr_lifecycle_routes_are_registered():
    paths=app.openapi()["paths"]
    expected={
      "/api/v1/hr/workforce/{collection}",
      "/api/v1/hr/workforce/{collection}/{record_id}/transition",
      "/api/v1/hr/workforce/candidates/{record_id}/hire",
      "/api/v1/hr/self-service/me",
      "/api/v1/hr/self-service/requests",
      "/api/v1/hr/self-service/payslips",
      "/api/v1/hr/self-service/leave",
      "/api/v1/hr/statutory-filings/from-payroll/{run_id}",
    }
    assert expected.issubset(paths)


def test_workflow_collections_cover_all_requested_domains():
    assert set(KINDS)=={
      "candidates","contracts","onboarding","shifts","reviews","training",
      "disciplinary","statutory-filings","payment-instructions"
    }
    assert KINDS["candidates"][1] >= {"applied","screening","shortlisted","interview","offered","hired","rejected"}
    assert KINDS["contracts"][1] >= {"draft","pending_signature","active","renewal_due","expired","terminated"}
    assert KINDS["statutory-filings"][1] >= {"draft","review","approved","ready_to_submit","submitted","accepted","rejected","paid","reconciled"}


def test_workforce_input_rejects_empty_titles_and_transition_reasons():
    try:
        RecordIn(title=" ")
        assert False, "blank title should be rejected"
    except ValueError:
        pass
    try:
        TransitionIn(status="active",reason="x")
        assert False, "short reason should be rejected"
    except ValueError:
        pass


def test_employee_leave_overlap_uses_inclusive_dates_and_allows_adjacent_periods():
    from datetime import datetime, timezone
    from app.api.hr_workforce import _leave_periods_overlap

    existing_start = datetime(2026, 12, 10, tzinfo=timezone.utc)
    existing_end = datetime(2026, 12, 12, tzinfo=timezone.utc)
    assert _leave_periods_overlap(
        existing_start, existing_end,
        datetime(2026, 12, 12, tzinfo=timezone.utc),
        datetime(2026, 12, 14, tzinfo=timezone.utc),
    )
    assert not _leave_periods_overlap(
        existing_start, existing_end,
        datetime(2026, 12, 13, tzinfo=timezone.utc),
        datetime(2026, 12, 15, tzinfo=timezone.utc),
    )


def test_self_service_leave_route_is_registered_with_employee_scoped_endpoint():
    from app.main import app
    operation = app.openapi()["paths"]["/api/v1/hr/self-service/leave"]["post"]
    assert operation["operationId"] == "self_service_submit_leave_api_v1_hr_self_service_leave_post"
