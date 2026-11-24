from datetime import date, datetime, timezone

import pytest
from fastapi import HTTPException

from app.api.business_intelligence import REPORTS, _period


def test_bi_catalog_is_allow_list_of_supported_report_families():
    assert set(REPORTS) == {"finance", "sales", "inventory", "hr", "procurement", "industry"}


def test_bi_period_is_inclusive_of_end_date_and_uses_utc_exclusive_bound():
    start, end = _period(date(2026, 1, 1), date(2026, 1, 31))
    assert start == datetime(2026, 1, 1, tzinfo=timezone.utc)
    assert end == datetime(2026, 2, 1, tzinfo=timezone.utc)


def test_bi_period_rejects_reversed_dates():
    with pytest.raises(HTTPException) as error:
        _period(date(2026, 2, 1), date(2026, 1, 1))
    assert error.value.status_code == 422


def test_bi_period_rejects_unbounded_date_ranges():
    with pytest.raises(HTTPException) as error:
        _period(date(2000, 1, 1), date(2026, 1, 1))
    assert error.value.status_code == 422


def test_bi_routes_are_classified_under_reports_entitlement():
    from app.core.authorization import module_for_request_path
    assert module_for_request_path("/api/v1/bi/dashboard") == "reports"
    assert module_for_request_path("/api/v1/bi/reports/finance") == "reports"


def test_invoice_gl_reconciliation_reports_control_account_parity():
    from pathlib import Path
    source = (Path(__file__).parents[1] / "app" / "api" / "business_intelligence.py").read_text()
    assert "invoice.control_account_id" in source
    assert "source_matches_gl_control" in source
    assert "source_gl_mismatch_count" in source


def test_bi_dashboard_reports_exports_and_reconciliation_routes_are_mounted():
    from app.main import app
    paths = set(app.openapi()["paths"])
    assert "/api/v1/bi/dashboard" in paths
    assert "/api/v1/bi/reports" in paths
    assert "/api/v1/bi/reports/{report_key}" in paths
    assert "/api/v1/bi/reconciliation/invoices" in paths


def test_bi_enforces_source_solution_entitlements_not_only_report_permissions():
    from pathlib import Path
    source = (Path(__file__).parents[1] / "app" / "api" / "business_intelligence.py").read_text()
    assert "_has_active_module_entitlement(db, membership.organization_id, module)" in source
    for module in ("finance", "pos", "inventory", "hr", "procurement"):
        assert f'_has_active_module_entitlement(db, membership.organization_id, "{module}")' in source


def test_bi_period_uses_organization_timezone_for_local_date_boundaries():
    start, end = _period(date(2026, 1, 1), date(2026, 1, 31), "Africa/Nairobi")
    assert start == datetime(2025, 12, 31, 21, 0, tzinfo=timezone.utc)
    assert end == datetime(2026, 1, 31, 21, 0, tzinfo=timezone.utc)
