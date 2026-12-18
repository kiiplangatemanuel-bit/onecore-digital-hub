from decimal import Decimal

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.core.models import SchoolClass, SchoolLearner, SchoolSubject, SchoolAssessment, SchoolMark, SchoolGradeBand
from app.core.schemas import SchoolClassIn, SchoolLearnerIn, SchoolAssessmentIn, SchoolMarksIn, SchoolGradeBandIn, SchoolAttendanceIn
from app.main import app


def test_school_schemas_validate_admissions_and_assessment_limits():
    assert SchoolClassIn(name="Grade 4", academic_year=2026).academic_year == 2026
    assert SchoolLearnerIn(admission_number="A-001", first_name="Ada", last_name="Learner").admission_number == "A-001"
    with pytest.raises(ValidationError):
        SchoolAssessmentIn(class_id=1, subject_id=1, title="Exam", academic_year=2026,
                           term="Term 1", maximum_score=0)
    with pytest.raises(ValidationError):
        SchoolMarksIn(marks=[{"learner_id": 1, "score": -1}])


def test_school_models_are_tenant_scoped():
    assert SchoolClass.__tablename__ == "school_classes"
    assert SchoolLearner.__tablename__ == "school_learners"
    assert SchoolSubject.__tablename__ == "school_subjects"
    assert SchoolAssessment.__tablename__ == "school_assessments"
    assert SchoolMark.__tablename__ == "school_marks"
    assert SchoolGradeBand.__tablename__ == "school_grade_bands"


def test_school_api_routes_are_registered():
    paths = set(app.openapi()["paths"])
    assert "/api/v1/school/classes" in paths
    assert "/api/v1/school/admissions" in paths
    assert "/api/v1/school/learners/{learner_id}/admit" in paths
    assert "/api/v1/school/learners/{learner_id}/enrol" in paths
    assert "/api/v1/school/subjects" in paths
    assert "/api/v1/school/assessments" in paths
    assert "/api/v1/school/assessments/{assessment_id}/marks" in paths
    assert "/api/v1/school/assessments/{assessment_id}/publish" in paths
    assert "/api/v1/school/assessments/{assessment_id}/results" in paths
    assert "/api/v1/school/classes/{class_id}/report-cards" in paths
    assert "/school" in paths


def test_school_attendance_payload_rejects_duplicate_learners_and_bad_status():
    from pydantic import ValidationError
    payload = SchoolAttendanceIn(
        class_id=1, attendance_date="2026-11-07",
        entries=[{"learner_id": 1, "status": "present"},
                 {"learner_id": 2, "status": "late", "note": "Arrived after assembly"}])
    assert len(payload.entries) == 2
    with pytest.raises(ValidationError):
        SchoolAttendanceIn(class_id=1, attendance_date="2026-11-07",
            entries=[{"learner_id": 1, "status": "present"},
                     {"learner_id": 1, "status": "absent"}])
    with pytest.raises(ValidationError):
        SchoolAttendanceIn(class_id=1, attendance_date="2026-11-07",
            entries=[{"learner_id": 1, "status": "unknown"}])


def test_school_attendance_model_and_api_routes_are_registered():
    from app.core.models import SchoolAttendance
    assert SchoolAttendance.__tablename__ == "school_attendance"
    assert "/api/v1/school/attendance" in app.openapi()["paths"]
    operation = app.openapi()["paths"]["/api/v1/school/attendance"]
    assert "post" in operation and "get" in operation


def test_school_workspace_exposes_daily_attendance_controls():
    from pathlib import Path
    page = Path(__file__).resolve().parents[1] / "app" / "web" / "school.html"
    html = page.read_text(encoding="utf-8")
    assert 'id="attendanceLoad"' in html
    assert 'id="attendanceSave"' in html
    assert "/school/attendance" in html
    assert all(status in html for status in ("present", "absent", "late", "excused"))



def test_school_learner_placement_schema_and_routes():
    from app.core.models import SchoolEnrollmentHistory
    from app.core.schemas import SchoolLearnerPlacementIn

    promotion = SchoolLearnerPlacementIn(
        target_class_id=22, effective_date="2027-01-01",
        change_type="promotion", reason="Completed the previous academic year")
    assert promotion.target_class_id == 22
    assert promotion.reason == "Completed the previous academic year"
    transfer = SchoolLearnerPlacementIn(
        target_class_id=23, effective_date="2026-11-08",
        change_type="transfer", reason="Family moved to another school branch")
    assert transfer.change_type == "transfer"
    with pytest.raises(ValidationError):
        SchoolLearnerPlacementIn(
            target_class_id=0, effective_date="2027-01-01",
            change_type="promotion", reason="Valid reason")
    with pytest.raises(ValidationError):
        SchoolLearnerPlacementIn(
            target_class_id=23, effective_date="2027-01-01",
            change_type="graduation", reason="Invalid change type")
    with pytest.raises(ValidationError):
        SchoolLearnerPlacementIn(
            target_class_id=23, effective_date="2027-01-01",
            change_type="transfer", reason="    ")
    assert SchoolEnrollmentHistory.__tablename__ == "school_enrollment_history"
    paths = app.openapi()["paths"]
    assert "/api/v1/school/learners/{learner_id}/placements" in paths
    assert "post" in paths["/api/v1/school/learners/{learner_id}/placements"]
    assert "get" in paths["/api/v1/school/learners/{learner_id}/placements"]


def test_advanced_school_schemas_validate_ranking_exam_and_bulk_promotion():
    from app.api.school_advanced import RankingConfigIn, ExamSessionIn, BulkPromotionIn, FeePaymentIn
    assert RankingConfigIn(academic_year=2026, grouping="subject",
                           ranking_method="dense").ranking_method == "dense"
    with pytest.raises(ValidationError):
        ExamSessionIn(timetable_id=1, subject_id=2, exam_date="2026-11-10",
                      starts_at="14:00", ends_at="13:00", venue="Hall")
    with pytest.raises(ValidationError):
        BulkPromotionIn(source_class_id=1, target_class_id=2, effective_date="2027-01-01",
                        learner_ids=[1, 1], reason="Completed academic year")
    payment=FeePaymentIn(learner_id=1, amount="1500.00", payment_date="2026-11-08",
                         method="mpesa", reference="QWERTY123", idempotency_key="mpesa-QWERTY123")
    assert str(payment.amount) == "1500.00"


def test_school_fee_payment_idempotency_binds_all_receipt_fields():
    from app.api.school_advanced import _fee_payment_fingerprint

    base = {
        "learner_id": 17, "amount": "1500.00", "payment_date": "2026-11-08",
        "method": "mpesa", "reference": "QWERTY123",
    }
    assert _fee_payment_fingerprint(base) == _fee_payment_fingerprint(dict(base))
    for field, value in (
        ("learner_id", 18), ("amount", "1500.01"),
        ("payment_date", "2026-11-09"), ("method", "cash"),
        ("reference", "OTHER123"),
    ):
        changed = {**base, field: value}
        assert _fee_payment_fingerprint(base) != _fee_payment_fingerprint(changed)


def test_school_fee_payment_lock_key_is_stable_and_tenant_scoped():
    from app.api.school_advanced import _fee_payment_lock_key

    first = _fee_payment_lock_key(1, "receipt-key-123", "idempotency")
    assert first == _fee_payment_lock_key(1, "receipt-key-123", "idempotency")
    assert first != _fee_payment_lock_key(2, "receipt-key-123", "idempotency")
    assert first != _fee_payment_lock_key(1, "receipt-key-124", "idempotency")
    assert first != _fee_payment_lock_key(1, "receipt-key-123", "reference")


def test_advanced_school_routes_are_registered():
    paths=app.openapi()["paths"]
    expected={
        "/api/v1/school/advanced/ranking-config",
        "/api/v1/school/rankings",
        "/api/v1/school/exam-timetables",
        "/api/v1/school/exam-timetables/{timetable_id}/sessions/{session_index}/seating",
        "/api/v1/school/assessments/{assessment_id}/moderation",
        "/api/v1/school/curriculum/nodes",
        "/api/v1/school/competencies",
        "/api/v1/school/promotions/bulk",
        "/api/v1/school/fees/charges",
        "/api/v1/school/fees/charges/{charge_id}/post",
        "/api/v1/school/fees/payments",
        "/api/v1/school/fees/payments/{payment_id}/allocate",
        "/api/v1/school/fees/payments/{payment_id}/post",
        "/api/v1/school/fees/payments/{payment_id}/verify-bank",
        "/api/v1/school/fees/payments/{payment_id}/verify-cash",
        "/api/v1/school/fees/learners/{learner_id}/accounting-reconciliation",
        "/api/v1/school/fees/learners/{learner_id}/statement",
        "/api/v1/school/guardian/portal",
        "/api/v1/school/teacher/portal",
        "/api/v1/school/staff/portal",
        "/api/v1/school/report-cards",
        "/api/v1/school/transcripts/{learner_id}",
        "/api/v1/school/dashboard",
        "/api/v1/school/reconciliation",
    }
    assert expected.issubset(paths.keys())


def test_school_guardian_and_teacher_roles_are_least_privilege():
    from app.core.authorization import ROLE_PERMISSIONS
    assert ROLE_PERMISSIONS["guardian"] == {"read"}
    assert "manage" not in ROLE_PERMISSIONS["teacher"]
    assert "manage" in ROLE_PERMISSIONS["school_admin"]


def test_advanced_school_workspace_is_registered_and_linked():
    from pathlib import Path
    paths=app.openapi()["paths"]
    assert "/school/advanced" in paths
    page=Path(__file__).resolve().parents[1]/"app"/"web"/"school_advanced.html"
    assert page.exists()
    html=page.read_text(encoding="utf-8")
    assert "/school/guardian/portal" in html
    assert "/school/teacher/portal" in html
    assert "/school/fees/payments" in html
    assert "X-Transcript-Digest" in html



def test_school_fee_verification_schemas_require_independent_evidence():
    from app.api.school_advanced import FeePaymentVerifyBankIn, FeePaymentVerifyCashIn
    assert FeePaymentVerifyBankIn(bank_statement_line_id=12).bank_statement_line_id == 12
    assert FeePaymentVerifyCashIn(reason="Cash count independently witnessed").reason.startswith("Cash count")
    with pytest.raises(ValidationError):
        FeePaymentVerifyBankIn(bank_statement_line_id=0)
    with pytest.raises(ValidationError):
        FeePaymentVerifyCashIn(reason="bad")


def test_sales_order_invoice_and_school_enrolment_routes_are_registered():
    paths = app.openapi()["paths"]
    assert "/api/v1/crm/orders/{order_id}/invoice" in paths
    assert "post" in paths["/api/v1/crm/orders/{order_id}/invoice"]
    assert "/api/v1/school/learners/{learner_id}/enrol" in paths
    assert "post" in paths["/api/v1/school/learners/{learner_id}/enrol"]


def test_mark_changes_supersede_prior_approved_moderation():
    from types import SimpleNamespace
    from app.api.routes import _invalidate_approved_assessment_moderation

    current = SimpleNamespace(data={"assessment_id": 41, "decision": "approve", "mark_ids": [1, 2]})
    other_assessment = SimpleNamespace(data={"assessment_id": 42, "decision": "approve", "mark_ids": [3]})
    already_returned = SimpleNamespace(data={"assessment_id": 41, "decision": "return_for_revision", "mark_ids": [1]})

    changed = _invalidate_approved_assessment_moderation(
        [current, other_assessment, already_returned], assessment_id=41, actor_id=900
    )

    assert changed == 1
    assert current.data["decision"] == "superseded"
    assert current.data["superseded_by"] == 900
    assert current.data["superseded_at"]
    assert other_assessment.data["decision"] == "approve"
    assert already_returned.data["decision"] == "return_for_revision"



def test_school_fee_allocation_rejects_unverified_receipts(monkeypatch):
    from types import SimpleNamespace
    from app.api import school_advanced
    from app.api.school_advanced import FeeAllocationIn

    pending = SimpleNamespace(data={"status": "pending_verification", "allocations": []})
    monkeypatch.setattr(school_advanced, "require_permission", lambda *args: None)
    monkeypatch.setattr(school_advanced, "_get", lambda *args, **kwargs: pending)

    with pytest.raises(HTTPException) as exc:
        school_advanced.allocate_fee_payment(
            9, FeeAllocationIn(allocations=[{"charge_id": 3, "amount": "100.00"}]),
            SimpleNamespace(), SimpleNamespace(id=22), object()
        )
    assert exc.value.status_code == 409
    assert "independently verified" in str(exc.value.detail)


def test_school_fee_reconciliation_excludes_pending_receipts_from_collections():
    from pathlib import Path

    source = (Path(__file__).resolve().parents[1] / "app" / "api" / "school_advanced.py").read_text(encoding="utf-8")
    assert 'x.data.get("status") in {"verified","posted"}' in source
    assert '"pending_verification":str(pending_total)' in source
    assert '"fee_pending_verification":str(pending)' in source


def test_stage21_school_completion_routes_and_payloads_are_registered():
    from app.api.school_advanced import (
        AdmissionApplicationIn, AdmissionEvidenceIn, AdmissionEvidenceReviewIn,
        AdmissionSafeguardingIn, AdmissionDecisionIn, FinancialAssistanceIn,
        FeeAdjustmentIn, SchoolRefundIn, SchoolBankMatchIn,
    )
    paths=app.openapi()["paths"]
    expected={
        "/api/v1/school/admissions/applications",
        "/api/v1/school/admissions/applications/{application_id}/evidence",
        "/api/v1/school/admissions/applications/{application_id}/evidence/{managed_file_id}/review",
        "/api/v1/school/admissions/applications/{application_id}/evidence/review",
        "/api/v1/school/admissions/applications/{application_id}/safeguarding",
        "/api/v1/school/admissions/applications/{application_id}/decision",
        "/api/v1/school/admissions/applications/{application_id}/enrol",
        "/api/v1/school/admissions/waitlist",
        "/api/v1/school/fees/financial-assistance",
        "/api/v1/school/fees/financial-assistance/{assistance_id}/approve",
        "/api/v1/school/fees/adjustments",
        "/api/v1/school/fees/adjustments/{adjustment_id}/approve",
        "/api/v1/school/fees/refunds",
        "/api/v1/school/fees/refunds/{refund_id}/approve",
        "/api/v1/school/fees/refunds/{refund_id}/verify-bank",
        "/api/v1/school/fees/refunds/{refund_id}/verify-cash",
        "/api/v1/school/fees/refunds/{refund_id}/post",
        "/api/v1/school/reconciliation/bank",
        "/api/v1/school/reconciliation/bank/match",
        "/api/v1/school/report-cards/{report_card_id}/pdf",
        "/api/v1/school/transcripts/{learner_id}/pdf",
        "/api/v1/school/notifications/{notification_id}/deliveries",
    }
    assert expected.issubset(paths.keys())
    app_payload=AdmissionApplicationIn(first_name="Ada",last_name="Learner",
        date_of_birth="2012-05-10",guardian_name="Parent Name",guardian_phone="+254700000000",
        requested_class_id=1,academic_year=2027)
    assert app_payload.academic_year==2027
    with pytest.raises(ValidationError):
        AdmissionDecisionIn(decision="accept",reason="not valid")
    with pytest.raises(ValidationError):
        AdmissionEvidenceIn(category="birth_certificate",managed_file_id=0)
    assert AdmissionEvidenceReviewIn(managed_file_id=1,decision="verify",reason="Original checked").decision=="verify"
    assert AdmissionSafeguardingIn(decision="clear",reason="Safeguarding checks independently completed").decision=="clear"
    with pytest.raises(ValidationError):
        FinancialAssistanceIn(learner_id=1,charge_id=1,kind="bursary",
            amount="-1",reason="valid enough reason",evidence_reference="BURSARY-001",evidence_file_id=1)
    with pytest.raises(ValidationError):
        FeeAdjustmentIn(charge_id=1,amount="0",direction="credit",
            reason="valid enough reason",evidence_reference="ADJ-001",evidence_file_id=1)
    with pytest.raises(ValidationError):
        SchoolRefundIn(payment_id=1,amount="10",method="crypto",
            reason="refund reason",destination_reference="REF-001",evidence_file_id=1)
    assert SchoolBankMatchIn(statement_line_id=1,payment_id=2).payment_id==2


def test_school_private_evidence_and_pdf_exports_are_not_public_upload_links():
    from pathlib import Path
    source=(Path(__file__).resolve().parents[1]/"app"/"api"/"school_advanced.py").read_text(encoding="utf-8")
    assert 'scan_status="clean"' in source
    assert "ManagedFile" in source
    assert 'media_type="application/pdf"' in source
    assert 'status")!="published"' in source
    assert 'Cache-Control":"no-store, private"' in source


def test_school_mpesa_stk_route_is_provider_callback_bound():
    from pathlib import Path
    source=(Path(__file__).resolve().parents[1]/"app"/"api"/"mpesa.py").read_text(encoding="utf-8")
    assert '/school/fees/payments/{payment_id}/stk-push' in source
    assert '"verification_method": "daraja_stk_callback"' in source
    assert "school_fee_payment_id=payment.id" in source
    assert "intent.school_fee_payment_id is not None" in source


def test_school_refund_b2c_provider_callback_and_ledger_post_routes_are_registered():
    paths=app.openapi()["paths"]
    assert "/api/v1/integrations/mpesa/school/fees/refunds/{refund_id}/b2c" in paths
    assert "/api/v1/school/fees/refunds/{refund_id}/post" in paths
    source=(__import__("pathlib").Path(__file__).resolve().parents[1]/"app"/"api"/"mpesa.py").read_text(encoding="utf-8")
    assert "school_fee_refund_id=refund.id" in source
    assert "intent.school_fee_refund_id is not None" in source
    assert "provider_confirmed_pending_ledger" in source


def test_school_mpesa_callbacks_use_token_bound_branch_scope_before_lookup():
    from pathlib import Path
    source=(Path(__file__).resolve().parents[1]/"app"/"api"/"mpesa.py").read_text(encoding="utf-8")
    assert source.count("set_verified_branch_scope(db, intent.branch_id)") >= 2
    assert "school_fee_payment_id=payment.id" in source
    assert "school_fee_refund_id=refund.id" in source
    assert '"verification_method": "daraja_stk_callback"' in source
    assert "provider_confirmed_pending_ledger" in source
    paths=app.openapi()["paths"]
    assert "/api/v1/integrations/mpesa/school/fees/payments/{payment_id}/stk-push" in paths
    assert "/api/v1/integrations/mpesa/school/fees/refunds/{refund_id}/b2c" in paths


def test_school_fee_adjustment_debit_increases_gross_billed_amount_and_receivable():
    from pathlib import Path
    source=(Path(__file__).resolve().parents[1]/"app"/"api"/"school_advanced.py").read_text(encoding="utf-8")
    assert 'new_gross=gross-amount if data["direction"]=="credit" else gross+amount' in source
    assert 'charge_data["amount"]=str(new_gross)' in source
    assert 'expected_outstanding=charge_total-allocated' in source


def test_school_admission_approval_requires_verified_documents_and_safeguarding():
    from pathlib import Path
    source=(Path(__file__).resolve().parents[1]/"app"/"api"/"school_advanced.py").read_text(encoding="utf-8")
    assert 'required_categories={"birth_certificate","consent"}' in source
    assert 'data.get("safeguarding_status")!="cleared"' in source
    assert 'evidence.get("uploaded_by")==u.id' in source
    assert 'row.created_by==u.id' in source


def test_school_financial_assistance_adjustments_and_refunds_post_balanced_ledger_entries():
    from pathlib import Path
    source=(Path(__file__).resolve().parents[1]/"app"/"api"/"school_advanced.py").read_text(encoding="utf-8")
    assert 'SCH-FEE-ASSIST-' in source
    assert 'SCH-FEE-ADJ-' in source
    assert 'evidence_verified_by_storage_scan' in source
    assert 'SCH-FEE-REF-' in source
    assert 'status") not in {"verified","posted"}' in source


def test_school_bank_reconciliation_reports_missing_journals_and_unmatched_statement_lines():
    from pathlib import Path
    source=(Path(__file__).resolve().parents[1]/"app"/"api"/"school_advanced.py").read_text(encoding="utf-8")
    assert '"receipts_missing_journals"' in source
    assert '"unmatched_incoming_statement_lines"' in source
    assert 'A non-empty exact bank reference must match' in source
    assert 'permitted seven-day matching window' in source


def test_school_guardian_delivery_reports_provider_confirmed_delivery_state():
    from pathlib import Path
    source=(Path(__file__).resolve().parents[1]/"app"/"api"/"school_advanced.py").read_text(encoding="utf-8")
    assert 'delivery_status="delivered"' in source
    assert 'delivery_status="partially_delivered"' in source
    assert 'provider_status' in source


def test_school_refunds_reduce_allocated_or_unallocated_receipt_balances():
    from pathlib import Path
    source=(Path(__file__).resolve().parents[1]/"app"/"api"/"school_advanced.py").read_text(encoding="utf-8")
    assert 'restored_unallocated=min(remaining,unallocated)' in source
    assert 'pdata["allocations"]=net_allocations' in source
    assert 'pdata["unallocated"]=str(unallocated-restored_unallocated)' in source
    assert 'payment_total=payment_gross-refund_total' in source
    assert 'expected_outstanding=charge_total-allocated' in source


def test_school_mpesa_fee_receipts_require_safaricom_settlement_statement_match():
    from pathlib import Path
    source=(Path(__file__).resolve().parents[1]/"app"/"api"/"school_advanced.py").read_text(encoding="utf-8")
    assert "from app.core.mpesa_settlement_models import MpesaSettlementLine" in source
    assert 'matched_type="collection"' in source
    assert 'provider_confirmed_mpesa_receipt_missing_settlement_statement_match' in source
    assert '"mpesa_settlement_reconciliation"' in source


def test_school_dashboard_and_learner_statement_report_net_refunds():
    from pathlib import Path
    source=(Path(__file__).resolve().parents[1]/"app"/"api"/"school_advanced.py").read_text(encoding="utf-8")
    assert 'payment_total=payment_gross-refund_total' in source
    assert 'fee_refunds' in source
    assert '"adjustments":[_data(x) for x in adjustments]' in source
    assert '"refunds":[_data(x) for x in refunds]' in source


def test_school_mpesa_refund_payout_must_match_approved_destination():
    from pathlib import Path
    source=(Path(__file__).resolve().parents[1]/"app"/"api"/"mpesa.py").read_text(encoding="utf-8")
    assert 'expected_phone=normalize_phone(str(data.get("destination_reference","")))' in source
    assert 'if phone != expected_phone:' in source
    assert 'M-Pesa payout phone must match the approved refund destination' in source


def test_school_guardian_access_is_limited_to_linked_learner_permissions():
    from pathlib import Path
    from app.api.school_advanced import _guardian_permission_for_record
    assert _guardian_permission_for_record("fee_charge")=="fees"
    assert _guardian_permission_for_record("report_card")=="academic"
    assert _guardian_permission_for_record("guardian_notification") is None
    assert _guardian_permission_for_record("attendance") is None
    assert _guardian_permission_for_record("admission_application") is None
    source=(Path(__file__).resolve().parents[1]/"app"/"api"/"school_advanced.py").read_text(encoding="utf-8")
    assert "def _guardian_has_learner_permission" in source
    assert "guardian_permission=\"academic\"" in source
    assert "guardian_permission=\"fees\"" in source
    assert 'Use the linked learner guardian portal for school information' in source



def test_school_mpesa_receipt_requires_callback_and_settlement_statement_before_posting():
    from pathlib import Path
    source=(Path(__file__).resolve().parents[1]/"app"/"api"/"school_advanced.py").read_text(encoding="utf-8")
    assert 'id=data.get("provider_intent_id"),organization_id=m.organization_id' in source
    assert 'school_fee_payment_id=payment.id,status="success"' in source
    assert 'matched_type="collection",' in source
    assert 'matched_id=intent.id,status="matched"' in source
    assert 'M-Pesa receipt must match a Safaricom settlement statement before ledger posting' in source


def test_school_bank_reconciliation_requires_finalized_statement_not_only_line_match():
    from pathlib import Path
    source=(Path(__file__).resolve().parents[1]/"app"/"api"/"school_advanced.py").read_text(encoding="utf-8")
    assert 'or not statement or statement.status!="reconciled"' in source
    assert '"unreconciled_statements":statement_unreconciled' in source
    assert '"statements":statement_summaries' in source


def test_school_finance_frontend_exposes_statement_and_provider_reconciliation_steps():
    from pathlib import Path
    source=(Path(__file__).resolve().parents[3]/"apps"/"web"/"src"/"routes"/"app.$module.tsx").read_text(encoding="utf-8")
    assert '"/integrations/mpesa/school/fees/payments/{id}/stk-push"' in source
    assert '"/integrations/mpesa/settlements/{id}/reconcile"' in source
    assert '"/school/reconciliation/bank/match"' in source
    assert '"/accounting/bank-statements/{id}/reconcile"' in source
    assert '"/school/fees/refunds/{id}/post"' in source
    assert '"/school/notifications/{id}/deliveries"' in source


def test_school_mpesa_verification_requires_independent_operator_and_reconciled_batch():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / "app" / "api" / "school_advanced.py").read_text(encoding="utf-8")
    assert '@router.post("/school/fees/payments/{payment_id}/verify-mpesa")' in source
    assert 'payment.created_by == u.id' in source
    assert 'intent.requested_by == u.id' in source
    assert 'status="reconciled"' in source
    assert 'daraja_callback_and_reconciled_settlement' in source


def test_school_mpesa_callbacks_preserve_collection_verification_and_refund_idempotency():
    from pathlib import Path

    source = (Path(__file__).resolve().parents[1] / "app" / "api" / "mpesa.py").read_text(encoding="utf-8")
    assert "if intent.school_fee_payment_id is not None:" in source
    assert '"verification_method": "daraja_stk_callback"' in source
    assert '"awaiting_settlement_reconciliation"' in source
    assert "if intent.school_fee_refund_id is not None:" in source
    assert "_mpesa_receipt_already_used(db, receipt, exclude_refund_intent_id=intent.id)" in source
    assert '"provider_confirmed_pending_ledger"' in source
