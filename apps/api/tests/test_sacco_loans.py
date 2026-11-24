from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.database import Base
from app.core.models import AccountingAccount, AccountingFiscalPeriod, AccountingJournal, AccountingJournalLine, AuditEvent, Branch, Membership, MpesaPaymentIntent, MpesaRefundIntent, Organization, User
from app.core.sacco_models import SaccoMember
from app.core.sacco_loan_models import (
    SaccoLoanApplication, SaccoLoanCollateral, SaccoLoanDisbursement,
    SaccoLoanGuarantor, SaccoLoanInstallment, SaccoLoanProduct,
    SaccoLoanRepayment, SaccoLoanRepaymentAllocation, SaccoLoanRepaymentJournalLine,
    SaccoLoanAccountingMapping,
)
from app.core.sacco_loan_schemas import (
    SaccoLoanApplicationCreateIn, SaccoLoanAssessmentIn, SaccoLoanCollateralCreateIn,
    SaccoLoanCollateralVerificationIn, SaccoLoanDecisionIn, SaccoLoanDisbursementCreateIn,
    SaccoLoanDisbursementVerificationIn, SaccoLoanGuarantorConsentIn,
    SaccoLoanGuarantorCreateIn, SaccoLoanProductCreateIn,
    SaccoLoanRepaymentCreateIn, SaccoLoanRepaymentVerificationIn,
)


def _database():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Organization.__table__, Membership.__table__, Branch.__table__,
        AuditEvent.__table__, MpesaPaymentIntent.__table__, MpesaRefundIntent.__table__, AccountingAccount.__table__, AccountingFiscalPeriod.__table__, AccountingJournal.__table__,
        AccountingJournalLine.__table__, SaccoLoanAccountingMapping.__table__,
        SaccoMember.__table__, SaccoLoanProduct.__table__,
        SaccoLoanApplication.__table__, SaccoLoanGuarantor.__table__,
        SaccoLoanCollateral.__table__, SaccoLoanInstallment.__table__,
        SaccoLoanDisbursement.__table__, SaccoLoanRepayment.__table__,
        SaccoLoanRepaymentAllocation.__table__, SaccoLoanRepaymentJournalLine.__table__,
    ])
    return engine, Session(engine)


def _seed(db: Session, *, branch_id=None):
    creator = User(email="loan-creator@example.test", full_name="Loan Creator", password_hash="unused")
    manager = User(email="loan-manager@example.test", full_name="Loan Manager", password_hash="unused")
    approver = User(email="loan-approver@example.test", full_name="Loan Approver", password_hash="unused")
    organization = Organization(name="SACCO Loans", slug="sacco-loan-test", currency="KES")
    db.add_all([creator, manager, approver, organization])
    db.flush()
    if branch_id:
        db.add(Branch(id=branch_id, organization_id=organization.id, code=branch_id.upper(),
                      name="Loan branch", is_active=True))
        db.flush()
    borrower = SaccoMember(
        organization_id=organization.id, branch_id=branch_id,
        member_number="BORROWER-001", full_name="Jane Borrower", email=None,
        phone="+254700000001", identity_fingerprint="a" * 64,
        identity_ciphertext="encrypted-test", status="active", review_note="",
        reviewed_by=None, reviewed_at=None, created_by=creator.id,
        idempotency_key="borrower-member-0001", request_fingerprint="b" * 64,
    )
    guarantor = SaccoMember(
        organization_id=organization.id, branch_id=branch_id,
        member_number="GUARANTOR-001", full_name="John Guarantor", email=None,
        phone="+254700000002", identity_fingerprint="c" * 64,
        identity_ciphertext="encrypted-test", status="active", review_note="",
        reviewed_by=None, reviewed_at=None, created_by=creator.id,
        idempotency_key="guarantor-member-0001", request_fingerprint="d" * 64,
    )
    db.add_all([borrower, guarantor])
    db.commit()
    return creator, manager, approver, organization, borrower, guarantor


def _membership(organization_id, role, branch_scope="*"):
    return SimpleNamespace(organization_id=organization_id, role=role, branch_scope=branch_scope)


def _product_payload(**overrides):
    values = {
        "code": "DEV-LOAN", "name": "Development Loan", "currency": "KES",
        "minimum_principal": "1000.00", "maximum_principal": "50000.00",
        "annual_interest_rate_bps": 1200, "minimum_term_months": 3,
        "maximum_term_months": 36, "minimum_guarantors": 1,
        "maximum_debt_service_ratio_bps": 4000, "requires_collateral": True,
    }
    values.update(overrides)
    return SaccoLoanProductCreateIn(**values)


def _application_payload(member_id, product_id, **overrides):
    values = {
        "member_id": member_id, "product_id": product_id, "principal": "10000.00",
        "term_months": 12, "purpose": "Purchase equipment for member business",
        "monthly_net_income": "30000.00", "monthly_existing_debt": "0.00",
        "first_repayment_date": date.today() + timedelta(days=35),
        "idempotency_key": "loan-application-0001",
    }
    values.update(overrides)
    return SaccoLoanApplicationCreateIn(**values)


def _create_product(db, user, organization):
    from app.api.sacco_loans import create_loan_product
    return create_loan_product(
        _product_payload(), user, _membership(organization.id, "sacco_manager"), db
    )


def _create_application(db, creator, organization, borrower, product_id, **overrides):
    from app.api.sacco_loans import create_loan_application
    return create_loan_application(
        _application_payload(borrower.id, product_id, **overrides),
        creator, _membership(organization.id, "sacco_officer"), db,
    )


def test_loan_product_contract_normalizes_and_rejects_invalid_ranges():
    payload = _product_payload(code=" dev_loan ", name="  Development   Loan ")
    assert payload.code == "DEV_LOAN"
    assert payload.name == "Development Loan"
    with pytest.raises(ValidationError):
        _product_payload(minimum_principal="10000", maximum_principal="9000")
    with pytest.raises(ValidationError):
        _product_payload(minimum_term_months=24, maximum_term_months=12)
    with pytest.raises(ValidationError):
        _product_payload(annual_interest_rate_bps=7000)
    with pytest.raises(ValidationError):
        _product_payload(maximum_debt_service_ratio_bps=9500)


def test_loan_application_contract_requires_future_due_date_and_safe_financial_inputs():
    with pytest.raises(ValidationError):
        _application_payload(1, 1, first_repayment_date=date.today())
    with pytest.raises(ValidationError):
        _application_payload(1, 1, monthly_net_income="0")
    with pytest.raises(ValidationError):
        _application_payload(1, 1, monthly_existing_debt="-1")
    with pytest.raises(ValidationError):
        _application_payload(1, 1, purpose="short")


def test_loan_disbursement_contract_normalizes_and_rejects_invalid_evidence():
    payload = SaccoLoanDisbursementCreateIn(
        amount="1000.00", currency="kes", channel="bank_transfer",
        external_reference="  BANK-REF-001  ", value_date=date.today(),
        request_note="  Approved bank evidence reviewed  ",
        idempotency_key="  loan-disbursement-key-001  ",
    )
    assert payload.currency == "KES"
    assert payload.external_reference == "BANK-REF-001"
    assert payload.request_note == "Approved bank evidence reviewed"
    assert payload.idempotency_key == "loan-disbursement-key-001"

    with pytest.raises(ValidationError):
        SaccoLoanDisbursementCreateIn(
            amount="1000.00", currency="KES", channel="unsupported",
            external_reference="BANK-REF-002", value_date=date.today(),
            request_note="Valid request note", idempotency_key="loan-disbursement-key-002",
        )
    with pytest.raises(ValidationError):
        SaccoLoanDisbursementCreateIn(
            amount="1000.00", currency="KES", channel="cash",
            external_reference="CASH-REF-001", value_date=date.today() + timedelta(days=1),
            request_note="Valid request note", idempotency_key="loan-disbursement-key-003",
        )


def test_loan_origination_requires_independent_assessment_guarantor_consent_and_collateral():
    from app.api.sacco_loans import (
        add_loan_collateral, add_loan_guarantor, assess_loan_application,
        decide_loan_application, get_loan_schedule, record_loan_guarantor_consent,
        verify_loan_collateral,
    )

    engine, db = _database()
    try:
        creator, manager, approver, org, borrower, guarantor = _seed(db)
        product = _create_product(db, manager, org)
        application = _create_application(db, creator, org, borrower, product["id"])
        assert application["status"] == "pending_assessment"

        guarantee = add_loan_guarantor(
            application["id"], SaccoLoanGuarantorCreateIn(
                member_id=guarantor.id, guaranteed_amount="10000.00"
            ), creator, _membership(org.id, "sacco_officer"), db,
        )
        assert guarantee["consent_status"] == "pending"

        collateral = add_loan_collateral(
            application["id"], SaccoLoanCollateralCreateIn(
                collateral_type="equipment", description="Workshop production equipment",
                declared_value="15000.00", document_reference="COLLATERAL-DOC-001",
            ), creator, _membership(org.id, "sacco_officer"), db,
        )
        assert collateral["status"] == "pending_verification"

        with pytest.raises(HTTPException) as self_consent:
            record_loan_guarantor_consent(
                guarantee["id"], SaccoLoanGuarantorConsentIn(
                    decision="accept", consent_reference="SIGNED-FORM-001", note="Signed in person"
                ), creator, _membership(org.id, "sacco_manager"), db,
            )
        assert self_consent.value.status_code == 403

        verifier_membership = _membership(org.id, "sacco_guarantor_verifier")
        accepted = record_loan_guarantor_consent(
            guarantee["id"], SaccoLoanGuarantorConsentIn(
                decision="accept", consent_reference="SIGNED-FORM-001",
                note="Original signed guarantee form checked",
            ), manager, verifier_membership, db,
        )
        assert accepted["consent_status"] == "accepted"
        verified = verify_loan_collateral(
            collateral["id"], SaccoLoanCollateralVerificationIn(
                decision="verify", note="Ownership and valuation document checked"
            ), manager, verifier_membership, db,
        )
        assert verified["status"] == "verified"

        assessed = assess_loan_application(
            application["id"], SaccoLoanAssessmentIn(note="Income and existing debt evidence reviewed"),
            manager, _membership(org.id, "sacco_credit_officer"), db,
        )
        assert assessed["assessment_status"] == "eligible"
        assert assessed["status"] == "pending_approval"
        assert assessed["estimated_monthly_installment"] is not None

        with pytest.raises(HTTPException) as assessor_cannot_approve:
            decide_loan_application(
                application["id"], SaccoLoanDecisionIn(
                    decision="approve", note="Approve after independent review"
                ), manager, _membership(org.id, "sacco_credit_approver"), db,
            )
        assert assessor_cannot_approve.value.status_code == 403

        approved = decide_loan_application(
            application["id"], SaccoLoanDecisionIn(
                decision="approve", note="Independent credit approval recorded"
            ), approver, _membership(org.id, "sacco_credit_approver"), db,
        )
        assert approved["status"] == "approved_pending_disbursement"
        schedule = get_loan_schedule(
            application["id"], _membership(org.id, "sacco_auditor"), db
        )
        assert schedule["schedule_type"] == "projected_until_verified_disbursement"
        assert len(schedule["items"]) == 12
        assert sum((Decimal(row["principal_due"]) for row in schedule["items"]), Decimal("0")) == Decimal("10000.00")
        assert all(row["status"] == "projected" for row in schedule["items"])
        assert all(Decimal(row["interest_due"]) >= 0 for row in schedule["items"])
        assert len({row["due_date"] for row in schedule["items"]}) == 12
        events = db.query(AuditEvent).filter(
            AuditEvent.organization_id == org.id,
            AuditEvent.resource_type == "sacco_loan_application",
        ).all()
        assert {event.action for event in events} >= {
            "sacco.loan_application.created", "sacco.loan_application.assessed",
            "sacco.loan_application.decided",
        }
    finally:
        db.close()
        engine.dispose()


def test_sacco_application_reconciliation_checks_disbursement_and_installment_subledger():
    from app.api.sacco_loans import (
        _post_sacco_disbursement_to_general_ledger,
        reconcile_loan_portfolio_accounting,
        reconcile_loan_disbursement_general_ledger,
    )

    engine, db = _database()
    try:
        org, application, requester, reviewer = _active_loan_for_repayment(db)
        disbursement = db.query(SaccoLoanDisbursement).filter_by(
            organization_id=org.id, application_id=application.id, status="verified",
        ).one()
        membership = _membership(org.id, "sacco_auditor")
        _post_sacco_disbursement_to_general_ledger(
            db, membership, requester, application, disbursement,
        )
        db.commit()
        result = reconcile_loan_disbursement_general_ledger(
            disbursement.id, membership=membership, db=db,
        )
        assert result["reconciled"] is True
        portfolio_result = reconcile_loan_portfolio_accounting(membership, db)
        assert portfolio_result["status"] == "reconciled"
        assert portfolio_result["reconciled"] is True
        assert len(portfolio_result["loans"]) == 1
        loan_result = portfolio_result["loans"][0]
        assert loan_result["application_id"] == application.id
        assert loan_result["principal_disbursed"] == "10000.00"
        assert loan_result["principal_repaid"] == "0.00"
        assert loan_result["principal_outstanding"] == "10000.00"
        assert loan_result["issues"] == []
    finally:
        db.close()
        engine.dispose()


def test_loan_assessment_blocks_excessive_debt_service_ratio_from_approval():
    from app.api.sacco_loans import assess_loan_application, decide_loan_application

    engine, db = _database()
    try:
        creator, manager, approver, org, borrower, guarantor = _seed(db)
        product = _create_product(db, manager, org)
        application = _create_application(
            db, creator, org, borrower, product["id"],
            monthly_net_income="1000.00", monthly_existing_debt="500.00",
        )
        assessed = assess_loan_application(
            application["id"], SaccoLoanAssessmentIn(note="Income and debt documents reviewed"),
            manager, _membership(org.id, "sacco_credit_officer"), db,
        )
        assert assessed["assessment_status"] == "ineligible"
        assert assessed["status"] == "pending_assessment"
        with pytest.raises(HTTPException) as denied:
            decide_loan_application(
                application["id"], SaccoLoanDecisionIn(
                    decision="approve", note="Attempted approval"
                ), approver, _membership(org.id, "sacco_credit_approver"), db,
            )
        assert denied.value.status_code == 409
    finally:
        db.close()
        engine.dispose()


def test_loan_application_idempotency_and_tenant_branch_scope():
    from app.api.sacco_loans import create_loan_application, get_loan_application

    engine, db = _database()
    try:
        creator, manager, approver, org, borrower, guarantor = _seed(db, branch_id="branch-a")
        product = _create_product(db, manager, org)
        payload = _application_payload(borrower.id, product["id"])
        first = create_loan_application(
            payload, creator, _membership(org.id, "sacco_officer", "branch-a"), db
        )
        replay = create_loan_application(
            payload, creator, _membership(org.id, "sacco_officer", "branch-a"), db
        )
        assert first["id"] == replay["id"]
        with pytest.raises(HTTPException) as conflict:
            create_loan_application(
                _application_payload(borrower.id, product["id"], principal="11000.00"),
                creator, _membership(org.id, "sacco_officer", "branch-a"), db,
            )
        assert conflict.value.status_code == 409
        with pytest.raises(HTTPException) as branch_denied:
            get_loan_application(first["id"], _membership(org.id, "sacco_auditor", "branch-b"), db)
        assert branch_denied.value.status_code == 404
        other_org = Organization(name="Other SACCO", slug="other-sacco-loans")
        db.add(other_org)
        db.commit()
        with pytest.raises(HTTPException) as tenant_denied:
            get_loan_application(first["id"], _membership(other_org.id, "sacco_auditor"), db)
        assert tenant_denied.value.status_code == 404
    finally:
        db.close()
        engine.dispose()


def test_loan_product_currency_and_role_boundaries_are_enforced():
    from app.api.sacco_loans import create_loan_product

    engine, db = _database()
    try:
        creator, manager, approver, org, borrower, guarantor = _seed(db)
        with pytest.raises(HTTPException) as currency_denied:
            create_loan_product(
                _product_payload(currency="USD"), manager,
                _membership(org.id, "sacco_manager"), db,
            )
        assert currency_denied.value.status_code == 409
        with pytest.raises(HTTPException) as role_denied:
            create_loan_product(
                _product_payload(), creator, _membership(org.id, "sacco_officer"), db,
            )
        assert role_denied.value.status_code == 403
    finally:
        db.close()
        engine.dispose()


def test_loan_schedule_calculation_handles_zero_interest_and_month_end():
    from app.services.sacco_loans import monthly_installment, projected_schedule

    assert monthly_installment(Decimal("1200.00"), 0, 3) == Decimal("400.00")
    rows = projected_schedule(
        Decimal("1000.00"), 0, 3, date(2027, 1, 31)
    )
    assert [row["due_date"] for row in rows] == [
        date(2027, 1, 31), date(2027, 2, 28), date(2027, 3, 31)
    ]
    assert sum((row["principal_due"] for row in rows), Decimal("0")) == Decimal("1000.00")
    assert rows[-1]["principal_due"] == Decimal("333.34")



def test_loan_disbursement_requires_independent_review_and_activates_schedule():
    from app.api.sacco_loans import (
        list_loan_disbursements, request_loan_disbursement,
        verify_loan_disbursement, get_loan_schedule,
    )

    engine, db = _database()
    try:
        creator, manager, approver, org, borrower, _ = _seed(db)
        product = _create_product(db, manager, org)
        application_out = _create_application(db, creator, org, borrower, product["id"])
        application = db.query(SaccoLoanApplication).filter_by(
            organization_id=org.id, id=application_out["id"]
        ).one()
        application.assessment_status = "eligible"
        application.assessed_by = manager.id
        application.assessed_at = datetime.now(timezone.utc)
        application.status = "approved_pending_disbursement"
        application.decided_by = approver.id
        application.decided_at = datetime.now(timezone.utc)
        application.decision_note = "Independent credit approval"
        db.add(SaccoLoanInstallment(
            organization_id=org.id, application_id=application.id,
            installment_number=1, due_date=application.first_repayment_date,
            principal_due=Decimal("10000.00"), interest_due=Decimal("0.00"),
            total_due=Decimal("10000.00"), currency="KES", status="projected",
        ))
        requester = User(
            email="loan-disbursement-requester@example.test",
            full_name="Disbursement Requester", password_hash="unused",
        )
        reviewer = User(
            email="loan-disbursement-reviewer@example.test",
            full_name="Disbursement Reviewer", password_hash="unused",
        )
        db.add_all([requester, reviewer])
        db.flush()
        cash_account = AccountingAccount(
            organization_id=org.id, code="SACCO-DISB-CASH", name="SACCO Disbursement Cash",
            account_type="asset", is_active=True, created_by=requester.id,
        )
        principal_account = AccountingAccount(
            organization_id=org.id, code="SACCO-DISB-AR", name="SACCO Loan Principal Receivable",
            account_type="asset", is_active=True, created_by=requester.id,
        )
        interest_account = AccountingAccount(
            organization_id=org.id, code="SACCO-DISB-INT", name="SACCO Loan Interest Income",
            account_type="income", is_active=True, created_by=requester.id,
        )
        db.add_all([cash_account, principal_account, interest_account])
        db.flush()
        db.add(SaccoLoanAccountingMapping(
            organization_id=org.id, currency=org.currency,
            cash_clearing_account_id=cash_account.id,
            loan_principal_receivable_account_id=principal_account.id,
            loan_interest_income_account_id=interest_account.id,
            updated_by=requester.id,
        ))
        db.commit()

        payload = SaccoLoanDisbursementCreateIn(
            amount="10000.00", currency="KES", channel="bank_transfer",
            external_reference="BANK-STATEMENT-REF-001", value_date=date.today(),
            request_note="Bank statement settlement evidence attached to finance file",
            idempotency_key="loan-disbursement-001",
        )
        requester_membership = _membership(org.id, "sacco_manager")
        reviewer_membership = _membership(org.id, "sacco_treasurer")

        with pytest.raises(HTTPException) as creator_cannot_request:
            request_loan_disbursement(
                application.id, payload, creator, requester_membership, db
            )
        assert creator_cannot_request.value.status_code == 403

        with pytest.raises(HTTPException) as unauthorized:
            request_loan_disbursement(
                application.id, payload, requester, _membership(org.id, "sacco_officer"), db
            )
        assert unauthorized.value.status_code == 403

        with pytest.raises(HTTPException) as wrong_amount:
            request_loan_disbursement(
                application.id,
                payload.model_copy(update={"amount": Decimal("9000.00"), "idempotency_key": "loan-disbursement-002"}),
                requester, requester_membership, db,
            )
        assert wrong_amount.value.status_code == 422

        pending = request_loan_disbursement(
            application.id, payload, requester, requester_membership, db
        )
        assert pending["status"] == "pending_verification"
        replay = request_loan_disbursement(
            application.id, payload, requester, requester_membership, db
        )
        assert replay["id"] == pending["id"]

        with pytest.raises(HTTPException) as changed_replay:
            request_loan_disbursement(
                application.id,
                payload.model_copy(update={"external_reference": "DIFFERENT-REF"}),
                requester, requester_membership, db,
            )
        assert changed_replay.value.status_code == 409

        with pytest.raises(HTTPException) as duplicate_pending:
            request_loan_disbursement(
                application.id,
                payload.model_copy(update={"idempotency_key": "loan-disbursement-003"}),
                requester, requester_membership, db,
            )
        assert duplicate_pending.value.status_code == 409

        decision = SaccoLoanDisbursementVerificationIn(
            decision="verify", note="Bank statement and approved voucher independently checked"
        )
        with pytest.raises(HTTPException) as requester_cannot_review:
            verify_loan_disbursement(
                pending["id"], decision, requester, _membership(org.id, "org_admin"), db
            )
        assert requester_cannot_review.value.status_code == 403

        verified = verify_loan_disbursement(
            pending["id"], decision, reviewer, reviewer_membership, db
        )
        assert verified["status"] == "verified"
        assert verified["general_ledger_journal_id"] is not None
        disbursement_journal = db.query(AccountingJournal).filter_by(
            id=verified["general_ledger_journal_id"], organization_id=org.id,
        ).one()
        disbursement_lines = db.query(AccountingJournalLine).filter_by(
            journal_id=disbursement_journal.id, organization_id=org.id,
        ).all()
        assert disbursement_journal.status == "posted"
        assert disbursement_journal.branch_id == application.branch_id
        assert disbursement_journal.reference == f"SACCO-LOAN-DISBURSEMENT-{pending['id']}"
        assert sum((line.debit for line in disbursement_lines), Decimal("0.00")) == Decimal("10000.00")
        assert sum((line.credit for line in disbursement_lines), Decimal("0.00")) == Decimal("10000.00")
        assert len(disbursement_lines) == 2
        assert {line.account_id for line in disbursement_lines} == {
            cash_account.id, principal_account.id,
        }

        from app.api.sacco_loans import reconcile_loan_disbursement_general_ledger
        with pytest.raises(HTTPException) as branch_denied:
            reconcile_loan_disbursement_general_ledger(
                pending["id"], _membership(org.id, "sacco_auditor", "unauthorized-branch"), db,
            )
        assert branch_denied.value.status_code == 404
        other_org = Organization(name="Other SACCO", slug="other-sacco-disbursement-reconcile")
        db.add(other_org)
        db.commit()
        with pytest.raises(HTTPException) as tenant_denied:
            reconcile_loan_disbursement_general_ledger(
                pending["id"], _membership(other_org.id, "sacco_auditor"), db,
            )
        assert tenant_denied.value.status_code == 404

        reconciliation = reconcile_loan_disbursement_general_ledger(
            pending["id"], _membership(org.id, "sacco_auditor"), db,
        )
        assert reconciliation["reconciled"] is True
        assert reconciliation["status"] == "matched"
        assert reconciliation["general_ledger_journal_id"] == disbursement_journal.id

        # Reconciliation must detect a posted journal whose totals no longer
        # match the verified disbursement source evidence.
        cash_credit = next(
            line for line in disbursement_lines if line.account_id == cash_account.id
        )
        cash_credit.credit = Decimal("9999.99")
        db.flush()
        mismatch = reconcile_loan_disbursement_general_ledger(
            pending["id"], _membership(org.id, "sacco_auditor"), db,
        )
        assert mismatch["reconciled"] is False
        assert mismatch["status"] == "mismatch"
        cash_credit.credit = Decimal("10000.00")
        db.flush()

        db.refresh(application)
        assert application.status == "active"

        schedule = get_loan_schedule(
            application.id, _membership(org.id, "sacco_auditor"), db
        )
        assert schedule["schedule_type"] == "activated_after_staff_verified_disbursement"
        assert schedule["items"][0]["status"] == "projected"

        history = list_loan_disbursements(
            application.id, _membership(org.id, "sacco_auditor"), db
        )
        assert len(history["items"]) == 1
        assert history["items"][0]["external_reference"] == "BANK-STATEMENT-REF-001"

        events = db.query(AuditEvent).filter(
            AuditEvent.organization_id == org.id,
            AuditEvent.resource_type == "sacco_loan_disbursement",
        ).all()
        assert {event.action for event in events} >= {
            "sacco.loan_disbursement.requested", "sacco.loan_disbursement.verified"
        }
        with pytest.raises(HTTPException) as duplicate_verify:
            verify_loan_disbursement(
                pending["id"], decision, reviewer, reviewer_membership, db
            )
        assert duplicate_verify.value.status_code == 409
    finally:
        db.close()
        engine.dispose()


def test_rejected_loan_disbursement_can_be_resubmitted_without_duplicate_activation():
    from app.api.sacco_loans import request_loan_disbursement, verify_loan_disbursement

    engine, db = _database()
    try:
        creator, manager, approver, org, borrower, _ = _seed(db)
        product = _create_product(db, manager, org)
        application_out = _create_application(db, creator, org, borrower, product["id"])
        application = db.query(SaccoLoanApplication).filter_by(id=application_out["id"]).one()
        application.assessment_status = "eligible"
        application.assessed_by = manager.id
        application.assessed_at = datetime.now(timezone.utc)
        application.status = "approved_pending_disbursement"
        application.decided_by = approver.id
        application.decided_at = datetime.now(timezone.utc)
        requester = User(email="loan-retry-requester@example.test", full_name="Requester", password_hash="unused")
        reviewer = User(email="loan-retry-reviewer@example.test", full_name="Reviewer", password_hash="unused")
        db.add_all([requester, reviewer])
        db.commit()

        payload = SaccoLoanDisbursementCreateIn(
            amount="10000.00", currency="KES", channel="cash",
            external_reference="CASH-VOUCHER-001", value_date=date.today(),
            request_note="Cash voucher evidence recorded for independent review",
            idempotency_key="loan-retry-disbursement-001",
        )
        pending = request_loan_disbursement(
            application.id, payload, requester, _membership(org.id, "sacco_manager"), db
        )
        rejected = verify_loan_disbursement(
            pending["id"],
            SaccoLoanDisbursementVerificationIn(
                decision="reject", note="Voucher evidence does not reconcile to the approved amount"
            ),
            reviewer, _membership(org.id, "sacco_treasurer"), db,
        )
        assert rejected["status"] == "rejected"
        db.refresh(application)
        assert application.status == "approved_pending_disbursement"

        with pytest.raises(HTTPException) as reused_reference:
            request_loan_disbursement(
                application.id,
                SaccoLoanDisbursementCreateIn(
                    amount="10000.00", currency="KES", channel="cash",
                    external_reference="cash-voucher-001", value_date=date.today(),
                    request_note="Retry with the same external voucher reference",
                    idempotency_key="loan-retry-disbursement-reused",
                ),
                requester, _membership(org.id, "sacco_manager"), db,
            )
        assert reused_reference.value.status_code == 409

        replacement = request_loan_disbursement(
            application.id,
            payload.model_copy(update={
                "external_reference": "CASH-VOUCHER-002",
                "idempotency_key": "loan-retry-disbursement-002",
            }),
            requester, _membership(org.id, "sacco_manager"), db,
        )
        assert replacement["status"] == "pending_verification"
        assert replacement["id"] != pending["id"]
    finally:
        db.close()
        engine.dispose()



def _active_loan_for_repayment(db: Session):
    creator, manager, approver, org, borrower, _ = _seed(db)
    product = _create_product(db, manager, org)
    application_out = _create_application(db, creator, org, borrower, product["id"])
    application = db.query(SaccoLoanApplication).filter_by(
        organization_id=org.id, id=application_out["id"]
    ).one()
    today = datetime.now(ZoneInfo("Africa/Nairobi")).date()
    now = datetime.now(timezone.utc)
    application.assessment_status = "eligible"
    application.assessed_by = manager.id
    application.assessed_at = now
    application.status = "active"
    application.decided_by = approver.id
    application.decided_at = now
    application.first_repayment_date = today
    requester = User(
        email="loan-repayment-requester@example.test",
        full_name="Repayment Requester", password_hash="unused",
    )
    reviewer = User(
        email="loan-repayment-reviewer@example.test",
        full_name="Repayment Reviewer", password_hash="unused",
    )
    db.add_all([requester, reviewer])
    db.flush()
    cash_account = AccountingAccount(
        organization_id=org.id, code="SACCO-CASH", name="SACCO Cash Clearing",
        account_type="asset", is_active=True, created_by=requester.id,
    )
    principal_account = AccountingAccount(
        organization_id=org.id, code="SACCO-LOAN-AR", name="SACCO Loan Principal Receivable",
        account_type="asset", is_active=True, created_by=requester.id,
    )
    interest_account = AccountingAccount(
        organization_id=org.id, code="SACCO-INTEREST", name="SACCO Loan Interest Income",
        account_type="income", is_active=True, created_by=requester.id,
    )
    db.add_all([cash_account, principal_account, interest_account])
    db.flush()
    db.add(SaccoLoanAccountingMapping(
        organization_id=org.id, currency=org.currency,
        cash_clearing_account_id=cash_account.id,
        loan_principal_receivable_account_id=principal_account.id,
        loan_interest_income_account_id=interest_account.id,
        updated_by=requester.id,
    ))
    db.add(SaccoLoanDisbursement(
        organization_id=org.id, application_id=application.id,
        amount=Decimal("10000.00"), currency="KES", channel="bank_transfer",
        external_reference="BANK-LOAN-SETTLEMENT-001",
        value_date=today - timedelta(days=1), status="verified",
        request_note="Approved bank settlement evidence",
        requested_by=requester.id, reviewed_by=reviewer.id,
        reviewed_at=now, review_note="Statement checked independently",
        idempotency_key="repayment-fixture-disbursement",
        request_fingerprint="1" * 64,
    ))
    db.add(SaccoLoanInstallment(
        organization_id=org.id, application_id=application.id,
        installment_number=1, due_date=today,
        principal_due=Decimal("10000.00"), interest_due=Decimal("1200.00"),
        total_due=Decimal("11200.00"), currency="KES", status="projected",
    ))
    db.commit()
    return org, application, requester, reviewer


def _repayment_payload(amount, key, reference):
    return SaccoLoanRepaymentCreateIn(
        amount=amount, currency="kes", channel="mpesa",
        external_reference=reference, value_date=date.today(),
        request_note="External receipt evidence recorded for independent review",
        idempotency_key=key,
    )


def test_repayment_schema_normalizes_evidence_and_rejects_future_value_dates():
    from app.core.sacco_loan_schemas import SaccoLoanRepaymentCreateIn

    payload = _repayment_payload("100.00", "repayment-schema-001", "  mpesa-rcpt-001 ")
    assert payload.currency == "KES"
    assert payload.external_reference == "MPESA-RCPT-001"
    with pytest.raises(ValidationError):
        SaccoLoanRepaymentCreateIn(
            amount="100.00", currency="KES", channel="mpesa",
            external_reference="MPESA-RCPT-002", value_date=date.today() + timedelta(days=1),
            request_note="Future value date must be rejected by the repayment contract",
            idempotency_key="repayment-schema-002",
        )


def test_repayment_allocation_is_oldest_due_and_interest_first():
    from types import SimpleNamespace
    from app.services.sacco_loans import allocate_due_repayment

    installments = [
        SimpleNamespace(
            id=1, principal_due=Decimal("500.00"), interest_due=Decimal("100.00"),
            principal_paid=Decimal("0.00"), interest_paid=Decimal("0.00"),
        ),
        SimpleNamespace(
            id=2, principal_due=Decimal("500.00"), interest_due=Decimal("100.00"),
            principal_paid=Decimal("0.00"), interest_paid=Decimal("0.00"),
        ),
    ]
    result = allocate_due_repayment(Decimal("250.00"), installments)
    assert result == [{
        "installment_id": 1,
        "principal_amount": Decimal("150.00"),
        "interest_amount": Decimal("100.00"),
    }]
    with pytest.raises(ValueError):
        allocate_due_repayment(Decimal("1200.01"), installments)


def test_repayment_requires_independent_verification_and_posts_balanced_partial_allocations():
    from app.api.sacco_loans import (
        get_loan_balance, get_loan_schedule, list_loan_repayments,
        reconcile_loan_repayment_general_ledger, request_loan_repayment, verify_loan_repayment,
    )

    engine, db = _database()
    try:
        org, application, requester, reviewer = _active_loan_for_repayment(db)
        requester_membership = _membership(org.id, "sacco_officer")
        reviewer_membership = _membership(org.id, "sacco_treasurer")
        payload = _repayment_payload("500.00", "loan-repayment-001", "MPESA-LOAN-001")
        with pytest.raises(HTTPException) as branch_denied:
            request_loan_repayment(
                application.id, payload, requester,
                _membership(org.id, "sacco_officer", "unauthorized-branch"), db,
            )
        assert branch_denied.value.status_code == 404

        with pytest.raises(HTTPException) as overpayment:
            request_loan_repayment(
                application.id,
                _repayment_payload("11200.01", "loan-repayment-overpay", "MPESA-OVERPAY-001"),
                requester, requester_membership, db,
            )
        assert overpayment.value.status_code == 422

        with pytest.raises(HTTPException) as no_permission:
            request_loan_repayment(
                application.id, payload, reviewer, reviewer_membership, db
            )
        assert no_permission.value.status_code == 403

        pending = request_loan_repayment(
            application.id, payload, requester, requester_membership, db
        )
        assert pending["status"] == "pending_verification"
        replay = request_loan_repayment(
            application.id, payload, requester, requester_membership, db
        )
        assert replay["id"] == pending["id"]

        with pytest.raises(HTTPException) as changed_replay:
            request_loan_repayment(
                application.id,
                payload.model_copy(update={"amount": Decimal("600.00")}),
                requester, requester_membership, db,
            )
        assert changed_replay.value.status_code == 409

        with pytest.raises(HTTPException) as duplicate_pending:
            request_loan_repayment(
                application.id,
                _repayment_payload("100.00", "loan-repayment-pending-2", "MPESA-LOAN-002"),
                requester, requester_membership, db,
            )
        assert duplicate_pending.value.status_code == 409

        decision = SaccoLoanRepaymentVerificationIn(
            decision="verify", note="Provider statement and receipt independently checked"
        )
        with pytest.raises(HTTPException) as self_review:
            verify_loan_repayment(
                pending["id"], decision, requester, _membership(org.id, "org_admin"), db
            )
        assert self_review.value.status_code == 403

        verified = verify_loan_repayment(
            pending["id"], decision, reviewer, reviewer_membership, db
        )
        assert verified["status"] == "verified"
        installment = db.query(SaccoLoanInstallment).filter_by(
            organization_id=org.id, application_id=application.id
        ).one()
        assert installment.interest_paid == Decimal("500.00")
        assert installment.principal_paid == Decimal("0.00")
        assert installment.status == "partially_paid"

        balance = get_loan_balance(application.id, _membership(org.id, "sacco_auditor"), db)
        assert balance["principal_outstanding"] == "10000.00"
        assert balance["interest_outstanding"] == "700.00"
        assert balance["amount_due"] == "10700.00"
        schedule = get_loan_schedule(
            application.id, _membership(org.id, "sacco_auditor"), db
        )
        assert schedule["items"][0]["interest_paid"] == "500.00"
        assert schedule["items"][0]["total_outstanding"] == "10700.00"

        first_lines = db.query(SaccoLoanRepaymentJournalLine).filter_by(
            organization_id=org.id, repayment_id=pending["id"]
        ).all()
        assert sum((line.debit for line in first_lines), Decimal("0.00")) == Decimal("500.00")
        assert sum((line.credit for line in first_lines), Decimal("0.00")) == Decimal("500.00")
        assert {line.account_code for line in first_lines} == {
            "cash_clearing", "loan_interest_income"
        }
        db.refresh(pending_row := db.query(SaccoLoanRepayment).filter_by(id=pending["id"]).one())
        assert pending_row.general_ledger_journal_id is not None
        gl_journal = db.query(AccountingJournal).filter_by(
            id=pending_row.general_ledger_journal_id, organization_id=org.id
        ).one()
        gl_lines = db.query(AccountingJournalLine).filter_by(
            journal_id=gl_journal.id, organization_id=org.id
        ).all()
        assert gl_journal.status == "posted"
        assert gl_journal.branch_id == application.branch_id
        assert sum((line.debit for line in gl_lines), Decimal("0.00")) == Decimal("500.00")
        assert sum((line.credit for line in gl_lines), Decimal("0.00")) == Decimal("500.00")
        assert len(gl_lines) == 2
        reconciliation = reconcile_loan_repayment_general_ledger(
            pending["id"], reviewer_membership, db,
        )
        assert reconciliation["reconciled"] is True
        assert reconciliation["status"] == "matched"

        second = request_loan_repayment(
            application.id,
            _repayment_payload("800.00", "loan-repayment-002", "MPESA-LOAN-003"),
            requester, requester_membership, db,
        )
        verify_loan_repayment(second["id"], decision, reviewer, reviewer_membership, db)
        db.refresh(installment)
        assert installment.interest_paid == Decimal("1200.00")
        assert installment.principal_paid == Decimal("100.00")
        assert installment.status == "partially_paid"

        third = request_loan_repayment(
            application.id,
            _repayment_payload("9900.00", "loan-repayment-003", "MPESA-LOAN-004"),
            requester, requester_membership, db,
        )
        verify_loan_repayment(third["id"], decision, reviewer, reviewer_membership, db)
        db.refresh(installment)
        db.refresh(application)
        assert installment.status == "paid"
        assert application.status == "settled"
        final_balance = get_loan_balance(
            application.id, _membership(org.id, "sacco_auditor"), db
        )
        assert final_balance["scheduled_total_outstanding"] == "0.00"
        history = list_loan_repayments(
            application.id, _membership(org.id, "sacco_auditor"), db
        )
        assert len(history["items"]) == 3
        assert all(item["status"] == "verified" for item in history["items"])
        assert all(item["journal_lines"] for item in history["items"])
        for item in history["items"]:
            lines = item["journal_lines"]
            debit = sum((Decimal(line["debit"]) for line in lines), Decimal("0.00"))
            credit = sum((Decimal(line["credit"]) for line in lines), Decimal("0.00"))
            assert debit == credit == Decimal(item["amount"])

        events = db.query(AuditEvent).filter(
            AuditEvent.organization_id == org.id,
            AuditEvent.resource_type == "sacco_loan_repayment",
        ).all()
        assert {event.action for event in events} >= {
            "sacco.loan_repayment.requested", "sacco.loan_repayment.verified"
        }
    finally:
        db.close()
        engine.dispose()




def test_sacco_daraja_stk_initiation_persists_one_active_intent(monkeypatch):
    from app.api import mpesa
    from app.api.mpesa import SaccoLoanSTKPushIn, initiate_sacco_loan_stk_push

    engine, db = _database()
    try:
        org, application, requester, _ = _active_loan_for_repayment(db)
        branch = Branch(
            id="sacco-stk-init-branch", organization_id=org.id,
            code="SACCO-STK", name="SACCO STK Branch", is_active=True,
        )
        db.add(branch)
        db.flush()
        application.branch_id = branch.id
        db.commit()
        sent = []
        monkeypatch.setattr(mpesa, "_enabled", lambda: None)
        monkeypatch.setattr(mpesa, "_timestamp", lambda: "20261115120000")
        monkeypatch.setattr(mpesa, "_callback_url", lambda path, token: f"https://callbacks.example/{path}/{token}")
        monkeypatch.setattr(mpesa, "_post", lambda path, payload: (
            sent.append((path, payload)) or {
                "ResponseCode": "0", "CheckoutRequestID": "ws_CO_INIT_1",
                "MerchantRequestID": "merchant-init-1",
                "CustomerMessage": "Sent",
            }
        ))
        payload = SaccoLoanSTKPushIn(phone_number="0712345678", amount="500.00")
        result = initiate_sacco_loan_stk_push(
            application.id, payload, _membership(org.id, "sacco_officer"),
            requester, db,
        )
        assert result["status"] == "pending"
        assert result["checkout_request_id"] == "ws_CO_INIT_1"
        assert len(sent) == 1
        assert sent[0][1]["Amount"] == 500
        assert sent[0][1]["PhoneNumber"] == "254712345678"
        intent = db.query(MpesaPaymentIntent).filter_by(
            organization_id=org.id, sacco_loan_application_id=application.id,
        ).one()
        assert intent.status == "pending"
        assert intent.requested_by == requester.id
        assert intent.callback_token_hash
        # An uncertain or pending request is returned, never sent to Daraja twice.
        second = initiate_sacco_loan_stk_push(
            application.id, payload, _membership(org.id, "sacco_officer"),
            requester, db,
        )
        assert second["intent_id"] == intent.id
        assert len(sent) == 1
    finally:
        db.close()
        engine.dispose()


def test_daraja_callback_to_sacco_repayment_review_and_general_ledger(monkeypatch):
    """A valid provider callback creates pending evidence; only independent review posts the GL."""
    import hashlib
    from app.api.mpesa import _stk_callback
    from app.api.sacco_loans import verify_loan_repayment, reconcile_loan_repayment_general_ledger

    engine, db = _database()
    try:
        org, application, requester, reviewer = _active_loan_for_repayment(db)
        branch = Branch(
            id="sacco-mpesa-branch", organization_id=org.id,
            code="SACCO-MPESA", name="SACCO M-Pesa Branch", is_active=True,
        )
        db.add(branch)
        db.flush()
        application.branch_id = branch.id
        token = "sacco-provider-callback-token"
        intent = MpesaPaymentIntent(
            organization_id=org.id, branch_id=branch.id,
            payment_id=None, healthcare_invoice_id=None,
            sacco_loan_application_id=application.id, requested_by=requester.id,
            phone_number="254712345678", amount=Decimal("500.00"),
            checkout_request_id="ws_CO_SACCO_001",
            merchant_request_id="merchant-sacco-001",
            callback_token_hash=hashlib.sha256(token.encode()).hexdigest(),
            status="pending",
        )
        db.add(intent)
        db.commit()
        body = {"Body": {"stkCallback": {
            "CheckoutRequestID": "ws_CO_SACCO_001",
            "MerchantRequestID": "merchant-sacco-001",
            "ResultCode": 0, "ResultDesc": "Success",
            "CallbackMetadata": {"Item": [
                {"Name": "Amount", "Value": 500},
                {"Name": "MpesaReceiptNumber", "Value": "SACCO500ABC"},
                {"Name": "PhoneNumber", "Value": 254712345678},
            ]},
        }}}
        assert _stk_callback(db, token, body) is True
        db.refresh(intent)
        assert intent.status == "success"
        assert intent.mpesa_receipt_number == "SACCO500ABC"
        repayment = db.query(SaccoLoanRepayment).filter_by(
            organization_id=org.id, channel="mpesa",
            external_reference="SACCO500ABC",
        ).one()
        assert repayment.status == "pending_verification"
        assert repayment.amount == Decimal("500.00")
        assert repayment.requested_by == requester.id

        # Replaying the same successful provider callback cannot create another receipt.
        assert _stk_callback(db, token, body) is True
        assert db.query(SaccoLoanRepayment).filter_by(
            organization_id=org.id, external_reference="SACCO500ABC",
        ).count() == 1

        # Provider confirmation alone must not allocate installments or post accounting.
        assert db.query(SaccoLoanRepaymentAllocation).filter_by(
            organization_id=org.id, repayment_id=repayment.id,
        ).count() == 0
        assert db.query(SaccoLoanRepaymentJournalLine).filter_by(
            organization_id=org.id, repayment_id=repayment.id,
        ).count() == 0

        verified = verify_loan_repayment(
            repayment.id,
            SaccoLoanRepaymentVerificationIn(
                decision="verify",
                note="Daraja receipt independently checked against provider evidence",
            ),
            reviewer, _membership(org.id, "sacco_treasurer"), db,
        )
        assert verified["status"] == "verified"
        db.refresh(repayment)
        assert repayment.general_ledger_journal_id is not None
        journal_lines = db.query(AccountingJournalLine).filter_by(
            organization_id=org.id,
            journal_id=repayment.general_ledger_journal_id,
        ).all()
        assert sum((line.debit for line in journal_lines), Decimal("0.00")) == Decimal("500.00")
        assert sum((line.credit for line in journal_lines), Decimal("0.00")) == Decimal("500.00")
        reconciliation = reconcile_loan_repayment_general_ledger(
            repayment.id, _membership(org.id, "sacco_treasurer"), db,
        )
        assert reconciliation["reconciled"] is True
        assert reconciliation["status"] == "matched"
    finally:
        db.close()
        engine.dispose()


def test_repayment_rejection_does_not_post_and_allows_a_new_evidence_request():
    from app.api.sacco_loans import (
        list_loan_repayments, request_loan_repayment, verify_loan_repayment,
    )

    engine, db = _database()
    try:
        org, application, requester, reviewer = _active_loan_for_repayment(db)
        membership = _membership(org.id, "sacco_officer")
        treasury = _membership(org.id, "sacco_treasurer")
        pending = request_loan_repayment(
            application.id,
            _repayment_payload("100.00", "loan-repayment-reject-1", "MPESA-REJECT-001"),
            requester, membership, db,
        )
        rejected = verify_loan_repayment(
            pending["id"],
            SaccoLoanRepaymentVerificationIn(
                decision="reject", note="Receipt reference does not match the statement"
            ),
            reviewer, treasury, db,
        )
        assert rejected["status"] == "rejected"
        assert db.query(SaccoLoanRepaymentAllocation).filter_by(
            organization_id=org.id, repayment_id=pending["id"]
        ).count() == 0
        assert db.query(SaccoLoanRepaymentJournalLine).filter_by(
            organization_id=org.id, repayment_id=pending["id"]
        ).count() == 0
        replacement = request_loan_repayment(
            application.id,
            _repayment_payload("100.00", "loan-repayment-retry-2", "MPESA-RETRY-002"),
            requester, membership, db,
        )
        assert replacement["status"] == "pending_verification"
        history = list_loan_repayments(
            application.id, _membership(org.id, "sacco_auditor"), db
        )
        assert len(history["items"]) == 2
    finally:
        db.close()
        engine.dispose()


def test_sacco_loan_routes_migration_and_workspace_are_registered():
    from app.main import app

    paths = set(app.openapi()["paths"])
    assert "/api/v1/sacco/loan-products" in paths
    assert "/api/v1/sacco/loan-applications" in paths
    assert "/api/v1/sacco/loan-applications/{application_id}/assessment" in paths
    assert "/api/v1/sacco/loan-applications/{application_id}/decision" in paths
    assert "/api/v1/sacco/loan-applications/{application_id}/disbursements" in paths
    assert "/api/v1/sacco/loan-disbursements/{disbursement_id}/verification" in paths
    assert "/api/v1/sacco/loan-disbursements/{disbursement_id}/general-ledger-reconciliation" in paths
    assert "/api/v1/sacco/loan-applications/{application_id}/repayments" in paths
    assert "/api/v1/sacco/loan-applications/{application_id}/balance" in paths
    assert "/api/v1/sacco/loan-repayments/{repayment_id}/verification" in paths
    assert "/api/v1/sacco/loan-repayments/{repayment_id}/reconciliation" in paths
    assert "/api/v1/sacco/loan-accounting-mapping" in paths
    root = Path(__file__).resolve().parents[1]
    migration = (root / "migrations" / "versions" / "0068_sacco_loan_origination.py").read_text(encoding="utf-8")
    assert 'revision = "0068_sacco_loan_origination"' in migration
    assert 'down_revision = "0067_sacco_member_ledger"' in migration
    assert "FORCE ROW LEVEL SECURITY" in migration
    assert "REVOKE UPDATE, DELETE" in migration
    disbursement_migration = (root / "migrations" / "versions" / "0069_sacco_loan_disbursement.py").read_text(encoding="utf-8")
    assert 'revision = "0069_sacco_loan_disbursement"' in disbursement_migration
    assert 'down_revision = "0068_sacco_loan_origination"' in disbursement_migration
    assert "FORCE ROW LEVEL SECURITY" in disbursement_migration
    assert "uq_sacco_loan_disbursement_verified" in disbursement_migration
    repayment_migration = (root / "migrations" / "versions" / "0070_sacco_loan_repayments.py").read_text(encoding="utf-8")
    assert 'revision = "0070_sacco_loan_repayments"' in repayment_migration
    assert 'down_revision = "0069_sacco_loan_disbursement"' in repayment_migration
    assert "FORCE ROW LEVEL SECURITY" in repayment_migration
    assert "onecore_assert_sacco_loan_repayment_journal_balanced" in repayment_migration
    mapping_migration = (root / "migrations" / "versions" / "0077_sacco_loan_accounting_mapping.py").read_text(encoding="utf-8")
    assert 'revision = "0077_sacco_loan_accounting_mapping"' in mapping_migration
    assert "FORCE ROW LEVEL SECURITY" in mapping_migration
    gl_link_migration = (root / "migrations" / "versions" / "0078_sacco_repayment_general_ledger_link.py").read_text(encoding="utf-8")
    assert 'revision = "0078_sacco_repayment_general_ledger_link"' in gl_link_migration
    mpesa_posting_migration = (root / "migrations" / "versions" / "0080_mpesa_accounting_posting.py").read_text(encoding="utf-8")
    assert 'revision = "0080_mpesa_accounting_posting"' in mpesa_posting_migration
    healthcare_mpesa_migration = (root / "migrations" / "versions" / "0081_healthcare_mpesa_invoice_intents.py").read_text(encoding="utf-8")
    assert 'revision = "0081_healthcare_mpesa_invoice_intents"' in healthcare_mpesa_migration
    assert 'down_revision = "0080_mpesa_accounting_posting"' in healthcare_mpesa_migration
    sacco_mpesa_migration = (root / "migrations" / "versions" / "0082_sacco_mpesa_loan_intents.py").read_text(encoding="utf-8")
    assert 'revision = "0082_sacco_mpesa_loan_intents"' in sacco_mpesa_migration
    assert 'down_revision = "0081_healthcare_mpesa_invoice_intents"' in sacco_mpesa_migration
    assert "uq_mpesa_sacco_active_intent" in sacco_mpesa_migration
    workflow_migration = (root / "migrations" / "versions" / "0081_workflow_multichannel_delivery.py").read_text(encoding="utf-8")
    assert 'revision = "0081_workflow_multichannel_delivery"' in workflow_migration
    assert 'down_revision = "0080_sacco_disbursement_general_ledger_link"' in workflow_migration
    merge_migration = (root / "migrations" / "versions" / "0083_merge_workflow_sacco.py").read_text(encoding="utf-8")
    assert 'revision = "0083_merge_workflow_sacco"' in merge_migration
    assert '"0081_workflow_multichannel_delivery"' in merge_migration
    assert '"0082_sacco_mpesa_loan_intents"' in merge_migration
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    migration_config = Config(str(root / "alembic.ini"))
    migration_config.set_main_option("script_location", str(root / "migrations"))
    migration_script = ScriptDirectory.from_config(migration_config)
    assert migration_script.get_heads() == ["0141_merge_inventory_landed_costs_head"]
    assert set(migration_script.get_revision("0140_merge_platform_api_and_knowledge_heads").down_revision) == {
        "0138_platform_developer_api_admin_rls",
        "0139_platform_knowledge_attachment_objects",
    }
    page = (root / "app" / "web" / "sacco.html").read_text(encoding="utf-8")
    assert 'id="loanProduct"' in page and 'id="loanApplication"' in page
    assert 'id="loanDisbursement"' in page and 'id="loanDisbursementVerify"' in page
    assert 'id="loanRepayment"' in page and 'id="loanRepaymentVerify"' in page
    assert "Powered by OneCore Technologies Ltd" in page



def test_repayment_general_ledger_reconciliation_checks_reference_date_and_line_branch():
    from app.api.sacco_loans import (
        reconcile_loan_repayment_general_ledger, request_loan_repayment,
        verify_loan_repayment,
    )

    engine, db = _database()
    try:
        org, application, requester, reviewer = _active_loan_for_repayment(db)
        requester_membership = _membership(org.id, "sacco_officer")
        reviewer_membership = _membership(org.id, "sacco_treasurer")
        pending = request_loan_repayment(
            application.id,
            _repayment_payload("500.00", "repayment-reconcile-hardening-001", "MPESA-RECON-001"),
            requester, requester_membership, db,
        )
        verify_loan_repayment(
            pending["id"],
            SaccoLoanRepaymentVerificationIn(
                decision="verify", note="Provider evidence independently checked"
            ),
            reviewer, reviewer_membership, db,
        )
        repayment = db.query(SaccoLoanRepayment).filter_by(
            organization_id=org.id, id=pending["id"]
        ).one()
        journal = db.query(AccountingJournal).filter_by(
            organization_id=org.id, id=repayment.general_ledger_journal_id
        ).one()
        lines = db.query(AccountingJournalLine).filter_by(
            organization_id=org.id, journal_id=journal.id
        ).all()
        assert reconcile_loan_repayment_general_ledger(
            repayment.id, reviewer_membership, db
        )["reconciled"] is True

        expected_reference = journal.reference
        journal.reference = "UNRELATED-JOURNAL"
        db.commit()
        assert reconcile_loan_repayment_general_ledger(
            repayment.id, reviewer_membership, db
        )["reconciled"] is False

        journal.reference = expected_reference
        expected_entry_date = journal.entry_date
        journal.entry_date = expected_entry_date + timedelta(days=1)
        db.commit()
        assert reconcile_loan_repayment_general_ledger(
            repayment.id, reviewer_membership, db
        )["reconciled"] is False

        journal.entry_date = expected_entry_date
        expected_branch = lines[0].branch_id
        lines[0].branch_id = "different-branch"
        db.commit()
        assert reconcile_loan_repayment_general_ledger(
            repayment.id, reviewer_membership, db
        )["reconciled"] is False

        lines[0].branch_id = expected_branch
        db.commit()
        assert reconcile_loan_repayment_general_ledger(
            repayment.id, reviewer_membership, db
        )["reconciled"] is True

        other_org = Organization(name="Other SACCO", slug="other-sacco-recon")
        db.add(other_org)
        db.commit()
        with pytest.raises(HTTPException) as tenant_denied:
            reconcile_loan_repayment_general_ledger(
                repayment.id, _membership(other_org.id, "sacco_auditor"), db
            )
        assert tenant_denied.value.status_code == 404
    finally:
        db.close()
        engine.dispose()


def test_sacco_loan_portfolio_reconciliation_matches_principal_control_account():
    from app.api.sacco_loans import (
        _post_sacco_disbursement_to_general_ledger,
        reconcile_sacco_loan_portfolio_general_ledger,
    )
    from app.core.models import AccountingJournal, AccountingJournalLine

    engine, db = _database()
    try:
        org, application, requester, reviewer = _active_loan_for_repayment(db)
        disbursement = db.query(SaccoLoanDisbursement).filter_by(
            organization_id=org.id, application_id=application.id, status="verified",
        ).one()
        journal = _post_sacco_disbursement_to_general_ledger(
            db, _membership(org.id, "sacco_manager"), requester, application, disbursement,
        )
        db.commit()
        assert journal.status == "posted"
        result = reconcile_sacco_loan_portfolio_general_ledger(
            _membership(org.id, "sacco_auditor"), db,
        )
        assert result["status"] == "reconciled"
        assert result["reconciled"] is True
        assert result["principal_subledger_outstanding"] == "10000.00"
        assert result["principal_gl_control_balance"] == "10000.00"
        assert result["verified_disbursement_count"] == 1
        mapping = db.query(SaccoLoanAccountingMapping).filter_by(
            organization_id=org.id,
        ).one()
        assert result["control_accounts"]["cash_clearing"]["expected_debit_minus_credit"] == "-10000.00"
        assert result["control_accounts"]["cash_clearing"]["actual_debit_minus_credit"] == "-10000.00"
        assert result["control_accounts"]["loan_principal_receivable"]["matches"] is True
        assert result["control_accounts"]["loan_interest_income"]["expected_debit_minus_credit"] == "0.00"

        # A cash-clearing difference must be detected independently of the principal control.
        cash_line = db.query(AccountingJournalLine).filter_by(
            organization_id=org.id, journal_id=journal.id,
            account_id=mapping.cash_clearing_account_id,
        ).one()
        cash_line.credit = Decimal("9999.99")
        db.flush()
        cash_mismatch = reconcile_sacco_loan_portfolio_general_ledger(
            _membership(org.id, "sacco_auditor"), db,
        )
        assert cash_mismatch["reconciled"] is False
        assert "cash_clearing_gl_balance_differs_from_subledger" in cash_mismatch["issues"]
        cash_line.credit = Decimal("10000.00")
        db.flush()

        # An unexpected interest-income balance must also fail the control check.
        unexpected_interest = AccountingJournalLine(
            organization_id=org.id, journal_id=journal.id,
            account_id=mapping.loan_interest_income_account_id, branch_id=application.branch_id,
            description="Deliberate control mismatch fixture",
            debit=Decimal("0.00"), credit=Decimal("1.00"),
        )
        db.add(unexpected_interest)
        db.flush()
        interest_mismatch = reconcile_sacco_loan_portfolio_general_ledger(
            _membership(org.id, "sacco_auditor"), db,
        )
        assert interest_mismatch["reconciled"] is False
        assert "loan_interest_income_gl_balance_differs_from_subledger" in interest_mismatch["issues"]
        db.delete(unexpected_interest)
        db.flush()

        # Tamper the principal control posting and require the portfolio gate to fail closed.
        principal_line = db.query(AccountingJournalLine).filter_by(
            organization_id=org.id, journal_id=journal.id,
        ).filter(AccountingJournalLine.debit > 0).one()
        principal_line.debit = Decimal("9999.99")
        db.flush()
        mismatch = reconcile_sacco_loan_portfolio_general_ledger(
            _membership(org.id, "sacco_auditor"), db,
        )
        assert mismatch["status"] == "exception"
        assert mismatch["reconciled"] is False
        assert "loan_principal_receivable_gl_balance_differs_from_subledger" in mismatch["issues"]
        principal_line.debit = Decimal("10000.00")
        db.commit()
    finally:
        db.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_sacco_loan_portfolio_reconciliation_route_is_registered():
    from app.main import app
    assert "/api/v1/sacco/loan-portfolio/general-ledger-reconciliation" in app.openapi()["paths"]


def test_sacco_workspace_exposes_ledger_mapping_and_portfolio_reconciliation():
    from pathlib import Path
    root = Path(__file__).resolve().parents[3]
    web = (root / "apps/web/src/routes/app.$module.tsx").read_text(encoding="utf-8")
    assert "/sacco/loan-accounting-mapping" in web
    assert "/sacco/loan-portfolio/general-ledger-reconciliation" in web



def test_sacco_portfolio_reconciliation_enforces_tenant_and_branch_scope():
    from app.api.sacco_loans import (
        reconcile_loan_portfolio_accounting, router,
    )

    assert any(
        route.path == "/api/v1/sacco/loan-portfolio/accounting-reconciliation"
        and "GET" in route.methods
        for route in router.routes
    )
    engine, db = _database()
    try:
        creator, manager, _, org, borrower, _ = _seed(db, branch_id="branch-a")
        product = _create_product(db, manager, org)
        application = _create_application(
            db, creator, org, borrower, product["id"]
        )

        visible = reconcile_loan_portfolio_accounting(
            _membership(org.id, "sacco_auditor", "branch-a"), db
        )
        assert visible["totals"]["applications"] == 1
        assert [row["application_id"] for row in visible["loans"]] == [
            application["id"]
        ]
        assert visible["loans"][0]["branch_id"] == "branch-a"
        assert visible["loans"][0]["currency"] == "KES"
        assert visible["totals"]["by_currency"]["KES"]["principal_disbursed"] == "0.00"

        other_branch = reconcile_loan_portfolio_accounting(
            _membership(org.id, "sacco_auditor", "branch-b"), db
        )
        assert other_branch["totals"]["applications"] == 0
        assert other_branch["loans"] == []

        from app.api.sacco_loans import create_loan_product
        with pytest.raises(HTTPException) as currency_denied:
            create_loan_product(
                _product_payload(code="USD-LOAN", currency="USD"),
                manager, _membership(org.id, "sacco_manager"), db,
            )
        assert currency_denied.value.status_code == 409
        currency_report = reconcile_loan_portfolio_accounting(
            _membership(org.id, "sacco_auditor"), db
        )
        assert set(currency_report["totals"]["by_currency"]) == {"KES"}
        assert currency_report["totals"]["by_currency"]["KES"]["principal_disbursed"] == "0.00"

        other_org = Organization(
            name="Other SACCO", slug="other-sacco-portfolio-scope", currency="KES"
        )
        db.add(other_org)
        db.commit()
        other_tenant = reconcile_loan_portfolio_accounting(
            _membership(other_org.id, "sacco_auditor"), db
        )
        assert other_tenant["totals"]["applications"] == 0
        assert other_tenant["loans"] == []
    finally:
        db.close()
        engine.dispose()


def test_sacco_portfolio_accounting_reconciliation_reports_empty_tenant_scope():
    from app.api.sacco_loans import reconcile_loan_portfolio_accounting

    engine, db = _database()
    try:
        _, _, _, organization, _, _ = _seed(db)
        result = reconcile_loan_portfolio_accounting(
            _membership(organization.id, "sacco_auditor"), db,
        )
        assert result["status"] == "reconciled"
        assert result["reconciled"] is True
        assert result["totals"]["applications"] == 0
        assert result["totals"]["by_currency"] == {}
        assert result["loans"] == []
        assert result["scope"] == "current_membership_tenant_and_branch_scope"
    finally:
        db.close()
        engine.dispose()

def test_loan_arrears_report_ages_contractual_outstanding_and_is_tenant_scoped():
    from app.api.sacco_loans import get_loan_arrears

    engine, db = _database()
    try:
        org, application, requester, reviewer = _active_loan_for_repayment(db)
        today = datetime.now(ZoneInfo("Africa/Nairobi")).date()
        installment = db.query(SaccoLoanInstallment).filter_by(
            organization_id=org.id, application_id=application.id,
            installment_number=1,
        ).one()
        installment.due_date = today - timedelta(days=45)
        installment.status = "overdue"
        db.commit()

        report = get_loan_arrears(
            as_of=today, membership=_membership(org.id, "sacco_auditor"), db=db,
        )
        assert report["loan_count"] == 1
        assert report["totals"]["31_60_days"] == "11200.00"
        assert report["total_overdue"] == "11200.00"
        assert report["items"][0]["application_id"] == application.id
        assert report["items"][0]["member_number"]
        assert report["source"] == "contractual_installments_after_verified_disbursement"

        other_org = Organization(name="Other Arrears SACCO", slug="other-arrears-sacco")
        db.add(other_org)
        db.commit()
        isolated = get_loan_arrears(
            as_of=today, membership=_membership(other_org.id, "sacco_auditor"), db=db,
        )
        assert isolated["loan_count"] == 0
        assert isolated["total_overdue"] == "0.00"
    finally:
        db.close()
        engine.dispose()


def test_loan_arrears_report_excludes_future_and_waived_installments():
    from app.api.sacco_loans import get_loan_arrears

    engine, db = _database()
    try:
        org, application, requester, reviewer = _active_loan_for_repayment(db)
        today = datetime.now(ZoneInfo("Africa/Nairobi")).date()
        first = db.query(SaccoLoanInstallment).filter_by(
            organization_id=org.id, application_id=application.id,
        ).one()
        first.status = "waived"
        first.due_date = today - timedelta(days=10)
        db.add(SaccoLoanInstallment(
            organization_id=org.id, application_id=application.id,
            installment_number=2, due_date=today + timedelta(days=15),
            principal_due=Decimal("500.00"), interest_due=Decimal("50.00"),
            total_due=Decimal("550.00"), currency="KES", status="projected",
        ))
        db.commit()
        report = get_loan_arrears(
            as_of=today, membership=_membership(org.id, "sacco_auditor"), db=db,
        )
        assert report["loan_count"] == 0
        assert report["total_due_including_today"] == "0.00"
    finally:
        db.close()
        engine.dispose()

def test_consolidated_member_statement_includes_savings_share_and_loan_schedule_scope():
    from app.api.sacco_loans import get_member_consolidated_statement

    engine, db = _database()
    try:
        org, application, requester, reviewer = _active_loan_for_repayment(db)
        result = get_member_consolidated_statement(
            application.member_id, membership=_membership(org.id, "sacco_auditor"), db=db,
        )
        assert result["member"]["id"] == application.member_id
        assert result["savings_and_shares"]["closing_balances"] == {
            "savings": "0.00", "shares": "0.00",
        }
        assert result["loan_count"] == 1
        assert result["loans"][0]["application"]["id"] == application.id
        assert result["loans"][0]["schedule"][0]["total_due"] == "11200.00"
        assert result["loan_totals"]["principal_outstanding"] == "10000.00"
        assert result["loan_totals"]["interest_outstanding"] == "1200.00"
        assert result["loan_balance_basis"] == "current_verified_loan_subledger_not_historical_period_balance"

        other_org = Organization(name="Other Statement SACCO", slug="other-statement-sacco")
        db.add(other_org)
        db.commit()
        with pytest.raises(HTTPException) as denied:
            get_member_consolidated_statement(
                application.member_id, membership=_membership(other_org.id, "sacco_auditor"), db=db,
            )
        assert denied.value.status_code == 404
    finally:
        db.close()
        engine.dispose()


def test_consolidated_member_statement_rejects_inverted_period():
    from app.api.sacco_loans import get_member_consolidated_statement

    engine, db = _database()
    try:
        org, application, requester, reviewer = _active_loan_for_repayment(db)
        with pytest.raises(HTTPException) as invalid:
            get_member_consolidated_statement(
                application.member_id,
                from_date=date.today() + timedelta(days=2),
                to_date=date.today(),
                membership=_membership(org.id, "sacco_auditor"), db=db,
            )
        assert invalid.value.status_code == 422
    finally:
        db.close()
        engine.dispose()

