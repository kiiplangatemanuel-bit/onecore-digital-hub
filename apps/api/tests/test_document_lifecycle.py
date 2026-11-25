from datetime import date

from app.workers.document_lifecycle import _events_for_document


def test_contract_expiry_reminders_are_scheduled_at_30_7_and_1_days():
    data = {"contract_terms": {"end_date": "2026-12-25"}}
    assert _events_for_document(data, date(2026, 11, 25)) == [
        ("contract_expiry_30d", "2026-12-25")
    ]
    assert _events_for_document(data, date(2026, 12, 18)) == [
        ("contract_expiry_7d", "2026-12-25")
    ]
    assert _events_for_document(data, date(2026, 12, 24)) == [
        ("contract_expiry_1d", "2026-12-25")
    ]


def test_expired_contract_and_overdue_acknowledgement_events_are_detected():
    data = {
        "contract_terms": {"end_date": "2026-11-24"},
        "recipient_assignment": {"due_at": "2026-11-24T12:00:00+00:00", "status": "viewed"},
    }
    assert _events_for_document(data, date(2026, 11, 25)) == [
        ("contract_expired", "2026-11-24"),
        ("acknowledgement_due", "2026-11-24"),
    ]


def test_acknowledged_contract_does_not_generate_acknowledgement_reminder():
    data = {
        "recipient_assignment": {"due_at": "2026-11-24", "status": "acknowledged"}
    }
    assert _events_for_document(data, date(2026, 11, 25)) == []


def test_non_due_contract_does_not_generate_reminders():
    data = {
        "contract_terms": {"end_date": "2027-02-01"},
        "recipient_assignment": {"due_at": "2027-01-01", "status": "assigned"},
    }
    assert _events_for_document(data, date(2026, 11, 25)) == []

from app.workers.document_lifecycle import _recipient_marker


def test_overdue_contract_still_emits_one_expired_event_until_recorded():
    data = {"contract_terms": {"end_date": "2026-11-20"}}
    assert _events_for_document(data, date(2026, 11, 25)) == [
        ("contract_expired", "2026-11-20")
    ]


def test_reminder_markers_are_recipient_specific():
    first = _recipient_marker("acknowledgement_due", "2026-11-24", 101)
    second = _recipient_marker("acknowledgement_due", "2026-11-24", 202)
    assert first != second
    assert first.endswith(":user:101")
    assert second.endswith(":user:202")
