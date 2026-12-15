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


from app.workers.document_lifecycle import _archive_due_document


def test_document_is_archived_after_category_retention_period():
    data = {
        "status": "published", "category": "employment_contract",
        "published_at": "2020-01-01T10:00:00+00:00",
    }
    policies = {"employment_contract": {
        "retention_days": 2555, "archive_on_expiry": True,
        "updated_at": "2026-01-01T00:00:00+00:00",
    }}
    result = _archive_due_document(data, policies, date(2027, 1, 1))
    assert result["eligible_on"] == "2026-12-30"
    assert result["archived_on"] == "2027-01-01"
    assert result["file_versions_preserved"] is True


def test_document_is_not_archived_before_retention_period_expires():
    data = {"status": "published", "category": "policy", "published_at": "2026-01-01"}
    policies = {"policy": {"retention_days": 365, "archive_on_expiry": True}}
    assert _archive_due_document(data, policies, date(2026, 12, 31)) is None


def test_legal_hold_blocks_automatic_archive():
    data = {
        "status": "published", "category": "employment_contract",
        "published_at": "2010-01-01", "retention_hold": True,
    }
    policies = {"employment_contract": {"retention_days": 30, "archive_on_expiry": True}}
    assert _archive_due_document(data, policies, date(2026, 12, 1)) is None


def test_archive_is_idempotent_and_respects_disabled_policy():
    data = {
        "status": "published", "category": "policy", "published_at": "2010-01-01",
        "archive": {"archived_on": "2026-01-01"},
    }
    policies = {"policy": {"retention_days": 30, "archive_on_expiry": True}}
    assert _archive_due_document(data, policies, date(2026, 12, 1)) is None
    data.pop("archive")
    policies["policy"]["archive_on_expiry"] = False
    assert _archive_due_document(data, policies, date(2026, 12, 1)) is None


def test_only_published_or_expired_documents_are_archived():
    data = {"status": "draft", "category": "policy", "published_at": "2010-01-01"}
    policies = {"policy": {"retention_days": 30, "archive_on_expiry": True}}
    assert _archive_due_document(data, policies, date(2026, 12, 1)) is None


def test_archive_uses_creation_date_when_publish_date_is_unavailable():
    data = {"status": "expired", "category": "policy", "created_at": "2020-03-01T08:30:00+00:00"}
    policies = {"policy": {"retention_days": 365, "archive_on_expiry": True}}
    result = _archive_due_document(data, policies, date(2026, 12, 1))
    assert result["retention_start_date"] == "2020-03-01"
    assert result["file_versions_preserved"] is True
    assert "archive" not in data
