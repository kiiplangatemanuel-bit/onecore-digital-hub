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
