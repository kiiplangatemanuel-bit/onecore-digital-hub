from datetime import datetime, timezone
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.models import (
    Organization, User, Membership, Branch, CRMContact, ProcurementSupplier, AccountingAccount,
    AccountingInvoice, AccountingCreditNote,
)
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.main import app


def test_customer_statement_deducts_posted_credit_notes_exactly_once_and_scopes_branch():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    testing_session = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    db = testing_session()
    user = User(email="accountant@example.test", full_name="Accountant", password_hash="x")
    org = Organization(name="Statement Test", slug="statement-test", industry="general")
    db.add_all([user, org])
    db.flush()
    org.owner_user_id = user.id
    branch = Branch(id="statement-branch-a", organization_id=org.id, code="A", name="Branch A")
    customer = CRMContact(
        organization_id=org.id, branch_id=branch.id, full_name="Acme Customer",
        email="accounts@acme.example.test", created_by=user.id,
    )
    db.add(branch)
    db.flush()
    supplier = ProcurementSupplier(
        organization_id=org.id, name="Supplier One",
        email="ap@supplier.example.test", created_by=user.id,
    )
    db.add_all([customer, supplier])
    db.flush()
    account = AccountingAccount(
        organization_id=org.id, code="1100", name="Accounts receivable",
        account_type="asset", created_by=user.id,
    )
    db.add(account)
    db.flush()
    invoice = AccountingInvoice(
        organization_id=org.id, branch_id=branch.id, invoice_type="receivable",
        contact_id=customer.id, invoice_number="INV-STATEMENT-001",
        issue_date=datetime(2026, 11, 3, tzinfo=timezone.utc),
        due_date=datetime(2026, 12, 3, tzinfo=timezone.utc), currency="KES",
        control_account_id=account.id, subtotal=Decimal("100.00"),
        tax_total=Decimal("0.00"), total=Decimal("100.00"),
        amount_paid=Decimal("0.00"), status="posted", created_by=user.id,
        posted_by=user.id, posted_at=datetime(2026, 11, 3, tzinfo=timezone.utc),
    )
    supplier_invoice = AccountingInvoice(
        organization_id=org.id, branch_id=branch.id, invoice_type="payable",
        supplier_id=supplier.id, invoice_number="BILL-STATEMENT-001",
        issue_date=datetime(2026, 11, 4, tzinfo=timezone.utc),
        due_date=datetime(2026, 12, 4, tzinfo=timezone.utc), currency="KES",
        control_account_id=account.id, subtotal=Decimal("200.00"),
        tax_total=Decimal("0.00"), total=Decimal("200.00"),
        amount_paid=Decimal("0.00"), status="posted", created_by=user.id,
        posted_by=user.id, posted_at=datetime(2026, 11, 4, tzinfo=timezone.utc),
    )
    db.add_all([invoice, supplier_invoice])
    db.flush()
    supplier_credit = AccountingCreditNote(
        organization_id=org.id, invoice_id=supplier_invoice.id, branch_id=branch.id,
        credit_note_number="CN-AP-STATEMENT-001",
        issue_date=datetime(2026, 11, 9, tzinfo=timezone.utc),
        reason="Supplier returned defective goods", currency="KES",
        subtotal=Decimal("30.00"), tax_total=Decimal("0.00"), total=Decimal("30.00"),
        status="posted", idempotency_key="credit-note-ap-statement-001",
        created_by=user.id, posted_by=user.id, posted_at=datetime(2026, 11, 9, tzinfo=timezone.utc),
    )
    db.add(supplier_credit)
    db.flush()
    credit = AccountingCreditNote(
        organization_id=org.id, invoice_id=invoice.id, branch_id=branch.id,
        credit_note_number="CN-STATEMENT-001",
        issue_date=datetime(2026, 11, 8, tzinfo=timezone.utc),
        reason="Goods returned", currency="KES", subtotal=Decimal("20.00"),
        tax_total=Decimal("0.00"), total=Decimal("20.00"), status="posted",
        idempotency_key="credit-note-statement-001", created_by=user.id,
        posted_by=user.id, posted_at=datetime(2026, 11, 8, tzinfo=timezone.utc),
    )
    membership = Membership(
        user_id=user.id, organization_id=org.id, role="accountant",
        branch_scope="*", is_active=True,
    )
    db.add_all([credit, membership])
    db.commit()
    customer_id, supplier_id, org_id = customer.id, supplier.id, org.id
    state = {"user": user, "membership": membership}

    def override_db():
        session = testing_session()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[current_user] = lambda: state["user"]
    app.dependency_overrides[active_membership] = lambda: state["membership"]

    try:
        with TestClient(app) as client:
            response = client.get(
                f"/api/v1/accounting/statements/customer/{customer_id}",
                params={"start_date": "2026-11-01", "end_date": "2026-11-30"},
            )
            assert response.status_code == 200, response.text
            statement = response.json()
            assert Decimal(statement["opening_balance"]) == Decimal("0.00")
            assert Decimal(statement["closing_balance"]) == Decimal("80.00")
            invoice_rows = [row for row in statement["transactions"] if row["type"] == "invoice"]
            credit_rows = [row for row in statement["transactions"] if row["type"] == "credit_note"]
            assert len(invoice_rows) == 1 and Decimal(invoice_rows[0]["amount"]) == Decimal("100.00")
            assert len(credit_rows) == 1 and Decimal(credit_rows[0]["amount"]) == Decimal("20.00")
            assert statement["credit_note_count"] == 1

            supplier_response = client.get(
                f"/api/v1/accounting/statements/supplier/{supplier_id}",
                params={"start_date": "2026-11-01", "end_date": "2026-11-30"},
            )
            assert supplier_response.status_code == 200, supplier_response.text
            supplier_statement = supplier_response.json()
            assert Decimal(supplier_statement["closing_balance"]) == Decimal("170.00")
            assert len([row for row in supplier_statement["transactions"] if row["type"] == "invoice"]) == 1
            assert len([row for row in supplier_statement["transactions"] if row["type"] == "credit_note"]) == 1

            # A branch-restricted accountant cannot see another branch's invoice or credit.
            state["membership"].branch_scope = "statement-branch-b"
            scoped = client.get(
                f"/api/v1/accounting/statements/customer/{customer_id}",
                params={"start_date": "2026-11-01", "end_date": "2026-11-30"},
            )
            assert scoped.status_code == 200, scoped.text
            assert scoped.json()["transactions"] == []
            assert Decimal(scoped.json()["closing_balance"]) == Decimal("0.00")
    finally:
        app.dependency_overrides.clear()
        db.close()
        Base.metadata.drop_all(engine)
        engine.dispose()
