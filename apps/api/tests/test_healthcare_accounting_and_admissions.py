import json
from pathlib import Path
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.models import (
    Organization, User, Branch, HealthcarePatient, HealthcareResource,
    AccountingAccount, AccountingJournal, AccountingJournalLine,
    HealthcareAccountingMapping, HealthcareAccountingPosting,
)
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.main import app
from app.services.healthcare_accounting import post_healthcare_general_ledger


def _accounting_fixture():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    db = Session()
    org = Organization(name="Healthcare Test", slug="healthcare-test", currency="KES")
    user = User(email="healthcare-test@example.test", full_name="Healthcare Operator", password_hash="x")
    db.add_all([org, user])
    db.flush()
    specs = [
        ("1000", "Receivables", "asset"), ("1010", "Cash clearing", "asset"),
        ("4000", "Clinical revenue", "income"), ("4010", "Pharmacy revenue", "income"),
        ("4020", "Laboratory revenue", "income"), ("1300", "Pharmacy inventory", "asset"),
        ("5000", "Pharmacy cost of goods", "expense"),
    ]
    accounts = []
    for code, name, kind in specs:
        row = AccountingAccount(organization_id=org.id, code=code, name=name,
            account_type=kind, is_active=True, created_by=user.id)
        db.add(row)
        accounts.append(row)
    db.flush()
    mapping = HealthcareAccountingMapping(
        organization_id=org.id, currency="KES",
        receivables_account_id=accounts[0].id, cash_clearing_account_id=accounts[1].id,
        clinical_revenue_account_id=accounts[2].id, pharmacy_revenue_account_id=accounts[3].id,
        laboratory_revenue_account_id=accounts[4].id, pharmacy_inventory_account_id=accounts[5].id,
        pharmacy_cogs_account_id=accounts[6].id, updated_by=user.id,
    )
    db.add(mapping)
    db.flush()
    return engine, Session, db, org, user, accounts


def test_healthcare_invoice_and_payment_post_once_to_balanced_shared_gl():
    engine, Session, db, org, user, accounts = _accounting_fixture()
    try:
        invoice = HealthcareResource(
            organization_id=org.id, branch_id=None, patient_id=None, parent_id=None,
            resource_type="invoice", external_key="INV-001", idempotency_key="invoice-001",
            status="issued", amount=Decimal("250.00"), currency="KES",
            encrypted_payload="{}", created_by=user.id, updated_by=user.id,
        )
        db.add(invoice)
        db.flush()
        membership = SimpleNamespace(organization_id=org.id)
        journal = post_healthcare_general_ledger(db, membership, user, invoice, "invoice", revenue_kind="clinical")
        replay = post_healthcare_general_ledger(db, membership, user, invoice, "invoice", revenue_kind="clinical")
        assert replay.id == journal.id
        with pytest.raises(HTTPException, match="source-to-ledger link"):
            post_healthcare_general_ledger(db, membership, user, invoice, "payment")
        assert db.query(HealthcareAccountingPosting).filter_by(source_resource_id=invoice.id).count() == 1
        lines = db.query(AccountingJournalLine).filter_by(journal_id=journal.id).all()
        assert sum((Decimal(x.debit) for x in lines), Decimal("0.00")) == Decimal("250.00")
        assert sum((Decimal(x.credit) for x in lines), Decimal("0.00")) == Decimal("250.00")
        assert {x.account_id for x in lines} == {accounts[0].id, accounts[2].id}

        payment = HealthcareResource(
            organization_id=org.id, branch_id=None, patient_id=None, parent_id=invoice.id,
            resource_type="invoice_payment", external_key="PAY-001", idempotency_key="payment-001",
            status="posted", amount=Decimal("100.00"), currency="KES",
            encrypted_payload="{}", created_by=user.id, updated_by=user.id,
        )
        db.add(payment)
        db.flush()
        payment_journal = post_healthcare_general_ledger(db, membership, user, payment, "payment")
        payment_lines = db.query(AccountingJournalLine).filter_by(journal_id=payment_journal.id).all()
        assert sum((Decimal(x.debit) for x in payment_lines), Decimal("0.00")) == Decimal("100.00")
        assert sum((Decimal(x.credit) for x in payment_lines), Decimal("0.00")) == Decimal("100.00")
        assert {x.account_id for x in payment_lines} == {accounts[0].id, accounts[1].id}

        batch = HealthcareResource(
            organization_id=org.id, branch_id=None, patient_id=None, parent_id=None,
            resource_type="pharmacy_batch", external_key="BATCH-001", idempotency_key=None,
            status="active", amount=None, currency="KES",
            encrypted_payload=json.dumps({"unit_cost": "25.00"}),
            created_by=user.id, updated_by=user.id,
        )
        db.add(batch)
        db.flush()
        dispense = HealthcareResource(
            organization_id=org.id, branch_id=None, patient_id=None, parent_id=None,
            resource_type="pharmacy_dispense", external_key="DISP-001", idempotency_key="dispense-001",
            status="dispensed", amount=Decimal("250.00"), currency="KES",
            encrypted_payload=json.dumps({"allocations": [{"batch_id": batch.id, "quantity": "2"}]}),
            created_by=user.id, updated_by=user.id,
        )
        pharmacy_invoice = HealthcareResource(
            organization_id=org.id, branch_id=None, patient_id=None, parent_id=None,
            resource_type="pharmacy_invoice", external_key="PHARM-INV-001", idempotency_key="pharmacy-invoice-001",
            status="unpaid", amount=Decimal("250.00"), currency="KES",
            encrypted_payload="{}", created_by=user.id, updated_by=user.id,
        )
        db.add_all([dispense, pharmacy_invoice])
        db.flush()
        pharmacy_journal = post_healthcare_general_ledger(
            db, membership, user, pharmacy_invoice, "invoice", revenue_kind="pharmacy",
            dispense=dispense, payload_reader=lambda row: json.loads(row.encrypted_payload),
        )
        pharmacy_lines = db.query(AccountingJournalLine).filter_by(journal_id=pharmacy_journal.id).all()
        assert sum((Decimal(x.debit) for x in pharmacy_lines), Decimal("0.00")) == Decimal("300.00")
        assert sum((Decimal(x.credit) for x in pharmacy_lines), Decimal("0.00")) == Decimal("300.00")
        assert {x.account_id for x in pharmacy_lines} == {accounts[0].id, accounts[3].id, accounts[5].id, accounts[6].id}

        from app.api.pharmacy_lab import _journal_reconciliation
        membership = SimpleNamespace(organization_id=org.id)
        posting = db.query(HealthcareAccountingPosting).filter_by(
            source_resource_id=pharmacy_invoice.id).one()
        matched = _journal_reconciliation(db, membership, posting, None, Decimal("300.00"))
        assert matched["matched"] is True
        assert matched["debit"] == matched["credit"] == Decimal("300.00")
        wrong_amount = _journal_reconciliation(db, membership, posting, None, Decimal("250.00"))
        assert wrong_amount["matched"] is False
        expected_accounts = {accounts[0].id, accounts[3].id, accounts[5].id, accounts[6].id}
        exact_accounts = _journal_reconciliation(
            db, membership, posting, None, Decimal("300.00"), expected_accounts,
        )
        assert exact_accounts["matched"] is True
        wrong_accounts = _journal_reconciliation(
            db, membership, posting, None, Decimal("300.00"),
            {accounts[0].id, accounts[2].id},
        )
        assert wrong_accounts["matched"] is False
        wrong_branch = _journal_reconciliation(db, membership, posting, "different-branch", Decimal("300.00"))
        assert wrong_branch["matched"] is False
        wrong_posting_type = SimpleNamespace(
            journal_id=posting.journal_id, posting_type="payment",
        )
        assert _journal_reconciliation(
            db, membership, wrong_posting_type, None, Decimal("300.00")
        )["matched"] is False


    finally:
        db.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_healthcare_accounting_mapping_and_reconciliation_routes_registered():
    paths = set(app.openapi()["paths"])
    assert "/api/v1/healthcare/accounting/mapping" in paths
    assert "/api/v1/healthcare/accounting/reconciliation/{resource_id}" in paths
    assert HealthcareAccountingMapping.__tablename__ == "healthcare_accounting_mappings"
    assert HealthcareAccountingPosting.__tablename__ == "healthcare_accounting_postings"


def test_hospital_admission_transfer_and_discharge_end_to_end(monkeypatch):
    import app.api.healthcare_hospital as hospital

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    db = Session()
    org = Organization(name="Admission E2E", slug="admission-e2e", currency="KES")
    user = User(email="admission-e2e@example.test", full_name="Ward Clinician", password_hash="x")
    db.add_all([org, user])
    db.flush()
    branch = Branch(id="ward-branch", organization_id=org.id, code="WARD", name="Main Ward", is_active=True)
    other_branch = Branch(id="other-ward", organization_id=org.id, code="OTHER", name="Other Ward", is_active=True)
    db.add_all([branch, other_branch])
    db.flush()
    patient = HealthcarePatient(organization_id=org.id, branch_id=branch.id,
        medical_record_number="MRN-E2E-001", encrypted_profile="opaque", status="active", created_by=user.id)
    db.add(patient)
    db.flush()
    beds = []
    for label in ("A-01", "A-02"):
        bed = HealthcareResource(organization_id=org.id, branch_id=branch.id, patient_id=None,
            parent_id=None, resource_type="bed", external_key=label, idempotency_key=None,
            status="available", amount=None, currency="KES", encrypted_payload=json.dumps({"label": label}),
            created_by=user.id, updated_by=user.id)
        db.add(bed)
        beds.append(bed)
    cross_branch_bed = HealthcareResource(organization_id=org.id, branch_id=other_branch.id,
        patient_id=None, parent_id=None, resource_type="bed", external_key="OTHER-01",
        idempotency_key=None, status="available", amount=None, currency="KES",
        encrypted_payload=json.dumps({"label": "OTHER-01"}), created_by=user.id, updated_by=user.id)
    db.add(cross_branch_bed)
    db.commit()
    patient_id, bed_one, bed_two, cross_bed = patient.id, beds[0].id, beds[1].id, cross_branch_bed.id
    org_id, user_id = org.id, user.id
    db.close()

    monkeypatch.setattr(hospital, "encrypt", lambda value: json.dumps(value))
    monkeypatch.setattr(hospital, "decrypt", lambda value: json.loads(value))
    monkeypatch.setattr(hospital, "_patient_access", lambda session, membership, actor, pid, *args, **kwargs:
        (session.query(HealthcarePatient).filter_by(id=pid, organization_id=membership.organization_id).one(), False, {"healthcare_admin"}))
    monkeypatch.setattr(hospital, "_need", lambda *args, **kwargs: {"healthcare_admin"})
    monkeypatch.setattr(hospital, "_audit", lambda *args, **kwargs: None)
    monkeypatch.setattr(hospital, "_event", lambda *args, **kwargs: None)

    actor = {"user": SimpleNamespace(id=user_id, is_active=True, full_name="Ward Clinician")}
    def override_db():
        session = Session()
        try:
            yield session
        finally:
            session.close()
    def override_user():
        return actor["user"]
    def override_membership():
        return SimpleNamespace(organization_id=org_id, role="org_admin", branch_scope="*")

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[current_user] = override_user
    app.dependency_overrides[active_membership] = override_membership
    try:
        with TestClient(app) as client:
            admitted = client.post("/api/v1/healthcare/admissions", json={
                "patient_id": patient_id, "bed_id": bed_one,
                "admission_reason": "Observation and inpatient care",
                "idempotency_key": "admission-e2e-001",
            })
            assert admitted.status_code == 201, admitted.text
            admission_id = admitted.json()["id"]
            occupied_bed_change = client.post(f"/api/v1/healthcare/beds/{bed_one}/status", json={
                "status": "available", "reason": "Must not release an occupied bed",
            })
            assert occupied_bed_change.status_code == 409, occupied_bed_change.text
            cross_branch_transfer = client.post(f"/api/v1/healthcare/admissions/{admission_id}/transfer", json={
                "target_bed_id": cross_bed, "reason": "Invalid cross-branch transfer",
            })
            assert cross_branch_transfer.status_code == 409, cross_branch_transfer.text
            conflict = client.post("/api/v1/healthcare/admissions", json={
                "patient_id": patient_id, "bed_id": bed_two,
                "admission_reason": "Duplicate active admission",
            })
            assert conflict.status_code == 409, conflict.text

            transferred = client.post(f"/api/v1/healthcare/admissions/{admission_id}/transfer", json={
                "target_bed_id": bed_two, "reason": "Move closer to nursing station",
            })
            assert transferred.status_code == 200, transferred.text
            check = Session()
            try:
                assert check.query(HealthcareResource).filter_by(id=bed_one).one().status == "available"
                assert check.query(HealthcareResource).filter_by(id=bed_two).one().status == "occupied"
            finally:
                check.close()

            discharged = client.post(f"/api/v1/healthcare/admissions/{admission_id}/discharge", json={
                "discharge_summary": "Stable for discharge", "destination": "home",
            })
            assert discharged.status_code == 200, discharged.text
            assert discharged.json()["status"] == "discharged"
            check = Session()
            try:
                assert check.query(HealthcareResource).filter_by(id=bed_two).one().status == "available"
            finally:
                check.close()
            duplicate_discharge = client.post(f"/api/v1/healthcare/admissions/{admission_id}/discharge", json={
                "discharge_summary": "Duplicate discharge",
            })
            assert duplicate_discharge.status_code == 409
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(current_user, None)
        app.dependency_overrides.pop(active_membership, None)
        Base.metadata.drop_all(engine)
        engine.dispose()

def test_healthcare_migration_chain_follows_sacco_general_ledger_link():
    root = Path(__file__).resolve().parents[1]
    mapping = (root / "migrations" / "versions" / "0079_healthcare_accounting_bridge.py").read_text(encoding="utf-8")
    assert 'revision = "0079_healthcare_accounting_bridge"' in mapping
    assert 'down_revision = "0078_sacco_repayment_general_ledger_link"' in mapping
    assert "healthcare_accounting_mappings" in mapping
    assert "healthcare_accounting_postings" in mapping
    assert "FORCE ROW LEVEL SECURITY" in mapping




def test_healthcare_gl_rejects_duplicate_account_roles():
    engine, Session, db, org, user, accounts = _accounting_fixture()
    try:
        mapping = db.query(HealthcareAccountingMapping).filter_by(organization_id=org.id).one()
        mapping.clinical_revenue_account_id = mapping.receivables_account_id
        invoice = HealthcareResource(
            organization_id=org.id, branch_id=None, patient_id=None, parent_id=None,
            resource_type="invoice", external_key="INV-DUP-MAP", idempotency_key="invoice-dup-map",
            status="issued", amount=Decimal("25.00"), currency="KES",
            encrypted_payload="{}", created_by=user.id, updated_by=user.id,
        )
        db.add(invoice)
        db.flush()
        with pytest.raises(HTTPException) as failure:
            post_healthcare_general_ledger(
                db, SimpleNamespace(organization_id=org.id), user, invoice,
                "invoice", revenue_kind="clinical",
            )
        assert getattr(failure.value, "status_code", None) == 409
    finally:
        db.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_hospital_invoice_rejects_unverified_mpesa_reference_without_posting(monkeypatch):
    import app.api.healthcare_hospital as hospital

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    db = Session()
    org = Organization(name="Hospital M-Pesa Guard", slug="hospital-mpesa-guard", currency="KES")
    user = User(email="hospital-mpesa-guard@example.test", full_name="Billing Officer", password_hash="x")
    db.add_all([org, user])
    db.flush()
    branch = Branch(id="mpesa-guard-branch", organization_id=org.id, code="MAIN", name="Main", is_active=True)
    db.add(branch)
    db.flush()
    patient = HealthcarePatient(organization_id=org.id, branch_id=branch.id,
        medical_record_number="MRN-MPESA-001", encrypted_profile="opaque", status="active", created_by=user.id)
    db.add(patient)
    db.flush()
    invoice = HealthcareResource(organization_id=org.id, branch_id=branch.id, patient_id=patient.id,
        parent_id=None, resource_type="invoice", external_key="INV-MPESA-001", idempotency_key="invoice-mpesa-001",
        status="issued", amount=Decimal("1250.00"), currency="KES",
        encrypted_payload=json.dumps({"invoice_number":"INV-MPESA-001","paid_amount":"0.00","balance":"1250.00"}),
        created_by=user.id, updated_by=user.id)
    db.add(invoice)
    db.commit()
    org_id, user_id, patient_id, invoice_id = org.id, user.id, patient.id, invoice.id
    db.close()

    monkeypatch.setattr(hospital, "decrypt", lambda value: json.loads(value))
    monkeypatch.setattr(hospital, "encrypt", lambda value: json.dumps(value))
    monkeypatch.setattr(hospital, "_patient_access", lambda session, membership, actor, pid, *args, **kwargs:
        (session.query(HealthcarePatient).filter_by(id=pid, organization_id=membership.organization_id).one(), False, {"healthcare_admin"}))
    monkeypatch.setattr(hospital, "_need", lambda *args, **kwargs: {"healthcare_admin"})

    actor = SimpleNamespace(id=user_id, is_active=True, full_name="Billing Officer")
    def override_db():
        session = Session()
        try:
            yield session
        finally:
            session.close()
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[current_user] = lambda: actor
    app.dependency_overrides[active_membership] = lambda: SimpleNamespace(
        organization_id=org_id, role="org_admin", branch_scope="*")
    try:
        with TestClient(app) as client:
            response = client.post(f"/api/v1/healthcare/invoices/{invoice_id}/payments", json={
                "amount":"1250.00", "method":"mpesa", "reference":"STAFF-ENTERED-RECEIPT-001",
                "idempotency_key":"manual-mpesa-invoice-001",
            })
            assert response.status_code == 409, response.text
            assert "provider-confirmed" in response.json()["detail"]

            # A legacy staff-entered M-Pesa payment may already exist with the
            # same idempotency key. The method guard must still reject replay.
            legacy = Session()
            try:
                legacy.add(HealthcareResource(
                    organization_id=org_id, branch_id="mpesa-guard-branch",
                    patient_id=patient_id, parent_id=invoice_id,
                    resource_type="invoice_payment", external_key="LEGACY-MPESA-001",
                    idempotency_key="legacy-manual-mpesa-001", status="posted",
                    amount=Decimal("1250.00"), currency="KES",
                    encrypted_payload=json.dumps({
                        "invoice_id": invoice_id, "reference": "LEGACY-MPESA-001",
                        "method": "mpesa", "recorded_by": user_id,
                    }), created_by=user_id, updated_by=user_id,
                ))
                legacy.commit()
            finally:
                legacy.close()
            replay = client.post(f"/api/v1/healthcare/invoices/{invoice_id}/payments", json={
                "amount":"1250.00", "method":"mpesa", "reference":"LEGACY-MPESA-001",
                "idempotency_key":"legacy-manual-mpesa-001",
            })
            assert replay.status_code == 409, replay.text
        check = Session()
        try:
            current_invoice = check.query(HealthcareResource).filter_by(id=invoice_id).one()
            assert current_invoice.status == "issued"
            assert json.loads(current_invoice.encrypted_payload)["balance"] == "1250.00"
            assert check.query(HealthcareResource).filter_by(
                organization_id=org_id, resource_type="invoice_payment").count() == 1
            assert check.query(AccountingJournal).filter_by(organization_id=org_id).count() == 0
            assert check.query(HealthcareAccountingPosting).filter_by(organization_id=org_id).count() == 0
        finally:
            check.close()
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(current_user, None)
        app.dependency_overrides.pop(active_membership, None)
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_healthcare_appointment_lifecycle_and_provider_serialization_are_registered():
    paths=set(app.openapi()["paths"])
    assert "/api/v1/healthcare/appointments" in paths
    assert "/api/v1/healthcare/appointments/{appointment_id}/status" in paths
    assert "/api/v1/healthcare/patients/{patient_id}/appointments" in paths
    source=(Path(__file__).resolve().parents[1]/"app"/"api"/"healthcare_privacy.py").read_text(encoding="utf-8")
    assert 'with_for_update().first()' in source
    assert 'HealthcareAppointment.status.in_(("scheduled","checked_in","in_progress"))' in source
    assert '"scheduled":{"checked_in","cancelled","no_show"}' in source
    assert '"in_progress":{"completed"}' in source


def test_healthcare_manual_invoice_payments_and_insurer_settlements_fail_closed():
    source=(Path(__file__).resolve().parents[1]/"app"/"api"/"healthcare_hospital.py").read_text(encoding="utf-8")
    assert 'status="pending_verification"' in source
    assert 'The payment maker cannot independently verify the same payment' in source
    assert 'Bank/card payment must match an unmatched imported bank statement credit' in source
    assert 'line.matched_journal_line_id=cash_line.id' in source
    assert 'The claim submitter cannot independently verify the insurer settlement' in source
    assert 'Insurance settlement requires an unmatched imported bank credit' in source
    assert 'Insurance receipts must be settled through an approved insurer claim' in source


def test_healthcare_mpesa_stk_is_provider_callback_confirmed_not_manual_reference():
    mpesa=(Path(__file__).resolve().parents[1]/"app"/"api"/"mpesa.py").read_text(encoding="utf-8")
    hospital=(Path(__file__).resolve().parents[1]/"app"/"api"/"healthcare_hospital.py").read_text(encoding="utf-8")
    assert 'def initiate_healthcare_invoice_stk_push' in mpesa
    assert 'healthcare_invoice_id=invoice.id' in mpesa
    assert 'intent.status = "success"' in mpesa
    assert 'mpesa.healthcare.stk.succeeded' in mpesa
    assert 'a manually entered receipt reference cannot confirm funds received' in hospital


def test_stage22_workspace_directory_routes_are_registered():
    paths=set(app.openapi()["paths"])
    expected={
        "/api/v1/healthcare/appointments",
        "/api/v1/healthcare/appointments/{appointment_id}/status",
        "/api/v1/healthcare/encounters",
        "/api/v1/healthcare/orders",
        "/api/v1/healthcare/billing/invoices",
        "/api/v1/healthcare/billing/invoices/{invoice_id}/payments",
        "/api/v1/healthcare/billing/invoices/{invoice_id}/payments/verify",
        "/api/v1/healthcare/insurance/claims",
        "/api/v1/healthcare/insurance/claims/{claim_id}/decision",
        "/api/v1/healthcare/insurance/claims/{claim_id}/settle",
        "/api/v1/healthcare/accounting/reconciliation",
        "/api/v1/integrations/mpesa/healthcare/invoices/{invoice_id}/stk-push",
    }
    assert expected.issubset(paths)


def test_stage22_payment_verification_posts_only_after_independent_evidence():
    source=(Path(__file__).resolve().parents[1]/"app"/"api"/"healthcare_hospital.py").read_text(encoding="utf-8")
    create=source[source.index('def record_invoice_payment'):source.index('def verify_invoice_payment_from_directory')]
    verify=source[source.index('def verify_invoice_payment('):source.index('def list_patient_invoices')]
    assert 'status="pending_verification"' in create
    assert 'post_healthcare_general_ledger' not in create
    assert 'invoice.encrypted_payload' not in create
    assert 'if int(pdata.get("recorded_by",0))==u.id' in verify
    assert 'line.matched_journal_line_id=cash_line.id' in verify
    assert 'post_healthcare_general_ledger(db,m,u,payment,"payment",amount=amount)' in verify


def test_stage22_insurance_settlement_requires_approval_and_imported_bank_credit():
    source=(Path(__file__).resolve().parents[1]/"app"/"api"/"healthcare_hospital.py").read_text(encoding="utf-8")
    start=source.index('def settle_claim(')
    end=source.index('# ---- Pharmacy and laboratory integration queue ----')
    settlement=source[start:end]
    assert 'claim.status not in {"approved","partially_settled"}' in settlement
    assert 'claim.created_by==u.id' in settlement
    assert 'bank_line.matched_journal_line_id is not None' in settlement
    assert 'bank_line.reference.strip().upper()!=settlement_reference.upper()' in settlement
    assert 'bank_line.matched_journal_line_id=cash_line.id' in settlement
    assert 'The claim submitter cannot approve their own insurance claim' in source


def test_stage22_healthcare_workspace_uses_real_api_request_contracts():
    root=Path(__file__).resolve().parents[3]
    source=(root/"apps"/"web"/"src"/"routes"/"app.$module.tsx").read_text(encoding="utf-8")
    for route in (
        '"/healthcare/appointments"',
        'path:"/healthcare/appointments/{id}/status"',
        '"/healthcare/encounters"',
        '"/healthcare/orders"',
        '"/healthcare/billing/invoices"',
        '"/healthcare/insurance/claims"',
        'path:"/healthcare/insurance/claims/{id}/decision"',
        "/healthcare/accounting/reconciliation?branch_id=",
        "/pharmacy/reports/stock-reconciliation?branch_id=",
        "/lab/reports/billing-reconciliation?branch_id=",
        'path:"/healthcare/invoices/{id}/stk-push"',
        '"/pharmacy/prescriptions/{id}/dispense"',
        '"/lab/orders/{id}/results"',
    ):
        assert route in source
    assert 'line_index:0,result_value:' in source
    assert 'decision:"accepted"' in source
    assert 'verification_reference:' in source
    assert 'medical_record_number:"MRN-2026-001"' in source
    assert 'appointment_id:null' in source


def test_stage22_appointment_requires_a_linked_closed_consultation_before_completion():
    root=Path(__file__).resolve().parents[1]
    migration=(root/"migrations"/"versions"/"0157_healthcare_appointment_encounter.py").read_text(encoding="utf-8")
    model=(root/"app"/"core"/"models.py").read_text(encoding="utf-8")
    privacy=(root/"app"/"api"/"healthcare_privacy.py").read_text(encoding="utf-8")
    assert 'down_revision = "0151_school_fee_mpesa_intents"' in migration
    assert 'encounter_id' in migration and 'uq_healthcare_appointment_encounter_id' in migration
    assert 'encounter_id: Mapped[int | None]' in model
    assert 'A linked closed clinical encounter is required before completing this appointment' in privacy
    assert 'appointment.encounter_id=row.id' in privacy
    assert 'encounter.clinician_user_id!=row.provider_user_id' in privacy


def test_stage22_laboratory_invoice_reconciles_to_laboratory_revenue_account():
    hospital=(Path(__file__).resolve().parents[1]/"app"/"api"/"healthcare_hospital.py").read_text(encoding="utf-8")
    pharmacy_lab=(Path(__file__).resolve().parents[1]/"app"/"api"/"pharmacy_lab.py").read_text(encoding="utf-8")
    assert '"revenue_kind":"clinical"' in hospital
    assert '"revenue_kind":"laboratory" if source_type=="laboratory_order"' in pharmacy_lab
    assert 'mapping.laboratory_revenue_account_id' in hospital
    assert 'revenue_kind=_payload(source).get("revenue_kind","clinical")' in hospital
