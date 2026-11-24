from datetime import date, datetime, time, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import (
    AccountingCreditNote, AccountingInvoice, AccountingInvoicePayment,
    AccountingJournal, AccountingJournalLine, Organization, POSAccountingMapping,
    POSSale, POSSaleLine, POSReturn, POSReturnLine, InventoryStockMovement,
    ProcurementGoodsReceipt, ProcurementGoodsReceiptLine, ProcurementPurchaseOrderLine, ProcurementPurchaseOrder,
    ProcurementSupplierInvoice, ProcurementSupplierInvoiceLine, AccountingProcurementLink,
)
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.core.authorization import require_permission, branch_scope_ids, can_access_branch
from app.core.hr_payroll_models import PayrollRun, PayrollPayslip, PayrollAccountingLink
from app.core.inventory_models import InventoryCostAllocation, InventoryBatch, InventoryWarehouse
from app.core.procurement_workflow_models import ProcurementLandedCost, ProcurementLandedCostAllocation
from app.services.accounting_reconciliation import evaluate_source_journal, evaluate_inventory_cost_journal

router = APIRouter(prefix="/api/v1/accounting", tags=["accounting-source-reconciliation"])


@router.get("/source-reconciliation")
def accounting_source_reconciliation(
    start_date: date | None = None,
    end_date: date | None = None,
    membership=Depends(active_membership),
    db: Session = Depends(get_db),
):
    """Reconcile AR/AP invoices, settlements and credit notes to immutable posted journals."""
    require_permission(membership, "read")
    if start_date and end_date and end_date < start_date:
        raise HTTPException(422, "end_date must not precede start_date")
    organization_id = membership.organization_id
    currency = (db.query(Organization.currency).filter_by(id=organization_id).scalar() or "KES").upper()
    allowed = branch_scope_ids(membership)

    def visible(branch_id):
        return can_access_branch(membership, branch_id) and not (allowed is not None and branch_id is None)

    def in_period(column):
        query = True
        if start_date:
            query = query & (column >= datetime.combine(start_date, time.min, tzinfo=timezone.utc))
        if end_date:
            query = query & (column <= datetime.combine(end_date, time.max, tzinfo=timezone.utc))
        return query

    def reconcile(source_type, source_id, amount, journal_id, branch_id,
                  control_account_id=None, control_delta=None,
                  cash_account_id=None, cash_delta=None, source_currency=currency):
        if not visible(branch_id):
            return None
        if source_currency.upper() != currency:
            return {
                "source_type": source_type, "source_id": source_id, "journal_id": journal_id,
                "source_amount": str(amount), "source_currency": source_currency,
                "ledger_currency": currency, "status": "not_comparable",
                "exceptions": ["foreign_currency_requires_fx_adapter"],
            }
        journal = db.query(AccountingJournal).filter_by(
            id=journal_id, organization_id=organization_id
        ).first() if journal_id else None
        lines = db.query(AccountingJournalLine).filter_by(
            organization_id=organization_id, journal_id=journal.id
        ).all() if journal else []
        result = evaluate_source_journal(
            source_type=source_type, source_id=source_id, expected_amount=amount,
            journal=journal, journal_lines=lines, control_account_id=control_account_id,
            expected_control_movement=control_delta, cash_account_id=cash_account_id,
            expected_cash_movement=cash_delta, expected_branch_id=branch_id,
        )
        result["source_currency"] = source_currency
        result["ledger_currency"] = currency
        return result

    results = []
    invoices_query = db.query(AccountingInvoice).filter(
        AccountingInvoice.organization_id == organization_id,
        AccountingInvoice.status.in_(["posted", "partially_paid", "paid"]),
        in_period(AccountingInvoice.issue_date),
    )
    if allowed is not None:
        invoices_query = invoices_query.filter(AccountingInvoice.branch_id.in_(allowed)) if allowed else invoices_query.filter(False)
    invoices = invoices_query.order_by(AccountingInvoice.id).limit(10001).all()
    invoices_truncated = len(invoices) > 10000
    for invoice in invoices[:10000]:
        delta = Decimal(invoice.total) if invoice.invoice_type == "receivable" else -Decimal(invoice.total)
        row = reconcile(
            f"{invoice.invoice_type}_invoice", invoice.id, invoice.total,
            invoice.journal_id, invoice.branch_id,
            control_account_id=invoice.control_account_id, control_delta=delta,
            source_currency=invoice.currency,
        )
        if row:
            results.append(row)

    payments_query = db.query(AccountingInvoicePayment, AccountingInvoice).join(
        AccountingInvoice, AccountingInvoice.id == AccountingInvoicePayment.invoice_id
    ).filter(
        AccountingInvoicePayment.organization_id == organization_id,
        AccountingInvoice.organization_id == organization_id,
        in_period(AccountingInvoicePayment.payment_date),
    )
    if allowed is not None:
        payments_query = payments_query.filter(AccountingInvoice.branch_id.in_(allowed)) if allowed else payments_query.filter(False)
    payments = payments_query.order_by(AccountingInvoicePayment.id).limit(10001).all()
    payments_truncated = len(payments) > 10000
    for payment, invoice in payments[:10000]:
        incoming = invoice.invoice_type == "receivable"
        row = reconcile(
            "invoice_payment", payment.id, payment.amount, payment.journal_id,
            invoice.branch_id, control_account_id=invoice.control_account_id,
            control_delta=-Decimal(payment.amount) if incoming else Decimal(payment.amount),
            cash_account_id=payment.payment_account_id,
            cash_delta=Decimal(payment.amount) if incoming else -Decimal(payment.amount),
            source_currency=invoice.currency,
        )
        if row:
            results.append(row)

    credits_query = db.query(AccountingCreditNote, AccountingInvoice).join(
        AccountingInvoice, AccountingInvoice.id == AccountingCreditNote.invoice_id
    ).filter(
        AccountingCreditNote.organization_id == organization_id,
        AccountingCreditNote.status == "posted",
        AccountingInvoice.organization_id == organization_id,
        in_period(AccountingCreditNote.issue_date),
    )
    if allowed is not None:
        credits_query = credits_query.filter(AccountingCreditNote.branch_id.in_(allowed)) if allowed else credits_query.filter(False)
    credits = credits_query.order_by(AccountingCreditNote.id).limit(10001).all()
    credits_truncated = len(credits) > 10000
    for credit, invoice in credits[:10000]:
        delta = -Decimal(credit.total) if invoice.invoice_type == "receivable" else Decimal(credit.total)
        row = reconcile(
            "credit_note", credit.id, credit.total, credit.journal_id,
            credit.branch_id, control_account_id=invoice.control_account_id,
            control_delta=delta, source_currency=credit.currency,
        )
        if row:
            results.append(row)

    # Payroll accruals are reconciled from immutable payslip snapshots, not mutable
    # employee profiles or current accounting mappings.
    payroll_query = db.query(PayrollRun).filter(
        PayrollRun.organization_id == organization_id,
        or_(
            PayrollRun.status == "approved",
            PayrollRun.id.in_(db.query(PayrollAccountingLink.payroll_run_id).filter(
                PayrollAccountingLink.organization_id == organization_id,
                PayrollAccountingLink.reversal_journal_id.isnot(None),
            )),
        ),
        in_period(PayrollRun.period_end),
    )
    if allowed is not None:
        payroll_query = payroll_query.filter(PayrollRun.branch_id.in_(allowed)) if allowed else payroll_query.filter(False)
    payroll_runs = payroll_query.order_by(PayrollRun.id).limit(10001).all()
    payroll_truncated = len(payroll_runs) > 10000
    for run in payroll_runs[:10000]:
        if not visible(run.branch_id):
            continue
        link = db.query(PayrollAccountingLink).filter_by(
            organization_id=organization_id, payroll_run_id=run.id,
        ).first()
        if not link:
            results.append({
                "source_type": "payroll_accrual", "source_id": run.id,
                "journal_id": None, "source_amount": str(Decimal(run.gross_total) + Decimal(run.employer_cost_total)),
                "source_currency": run.currency, "ledger_currency": currency,
                "status": "missing_journal", "exceptions": ["payroll_accounting_link_missing"],
            })
            continue
        if link.reversal_journal_id:
            results.append({
                "source_type": "payroll_accrual", "source_id": run.id,
                "journal_id": link.journal_id, "source_amount": str(Decimal(run.gross_total) + Decimal(run.employer_cost_total)),
                "source_currency": run.currency, "ledger_currency": currency,
                "status": "reversed", "exceptions": ["payroll_accrual_has_reversal"],
                "reversal_journal_id": link.reversal_journal_id,
            })
            continue
        if run.currency.upper() != currency:
            results.append({
                "source_type": "payroll_accrual", "source_id": run.id,
                "journal_id": link.journal_id, "source_amount": str(Decimal(run.gross_total) + Decimal(run.employer_cost_total)),
                "source_currency": run.currency, "ledger_currency": currency,
                "status": "not_comparable", "exceptions": ["payroll_foreign_currency_requires_fx_adapter"],
            })
            continue
        slips = db.query(PayrollPayslip).filter_by(
            organization_id=organization_id, payroll_run_id=run.id,
        ).order_by(PayrollPayslip.id).all()
        journal = db.query(AccountingJournal).filter_by(
            id=link.journal_id, organization_id=organization_id,
        ).first()
        lines = db.query(AccountingJournalLine).filter_by(
            organization_id=organization_id, journal_id=link.journal_id,
        ).all() if journal else []
        exceptions = []
        if len(slips) != run.employee_count or not slips:
            exceptions.append("payroll_payslip_snapshot_count_mismatch")
        if not journal or journal.status != "posted":
            exceptions.append("payroll_accrual_journal_missing_or_unposted")
        if journal and journal.branch_id != run.branch_id:
            exceptions.append("payroll_journal_branch_mismatch")
        if journal and journal.entry_date.date() != run.period_end.date():
            exceptions.append("payroll_journal_date_mismatch")
        if any(s.currency.upper() != run.currency.upper() for s in slips):
            exceptions.append("payroll_payslip_currency_mismatch")
        if any(line.branch_id != run.branch_id for line in lines):
            exceptions.append("payroll_journal_line_branch_mismatch")
        mapping = link.mapping_snapshot or {}
        required_mapping = (
            "salary_expense_account_id", "employer_contribution_expense_account_id",
            "net_payable_account_id", "paye_payable_account_id", "nssf_payable_account_id",
            "shif_payable_account_id", "housing_levy_payable_account_id", "pension_payable_account_id",
        )
        if any(not mapping.get(key) for key in required_mapping):
            exceptions.append("payroll_accounting_mapping_snapshot_incomplete")
        slip_gross = sum((Decimal(s.gross_pay) for s in slips), Decimal("0.00"))
        slip_net = sum((Decimal(s.net_pay) for s in slips), Decimal("0.00"))
        slip_deductions = sum((Decimal(s.total_deductions) for s in slips), Decimal("0.00"))
        nssf_employee = sum((Decimal(s.nssf_employee) for s in slips), Decimal("0.00"))
        nssf_employer = sum((Decimal(s.nssf_employer) for s in slips), Decimal("0.00"))
        paye = sum((Decimal(s.paye) for s in slips), Decimal("0.00"))
        shif = sum((Decimal(s.shif_employee) for s in slips), Decimal("0.00"))
        housing_employee = sum((Decimal(s.housing_levy_employee) for s in slips), Decimal("0.00"))
        housing_employer = sum((Decimal(s.housing_levy_employer) for s in slips), Decimal("0.00"))
        pension = sum((Decimal(s.pension_employee) for s in slips), Decimal("0.00"))
        other_deductions = sum((Decimal(str((s.snapshot or {}).get("one_off_deductions", 0))) for s in slips), Decimal("0.00"))
        employer_contributions = nssf_employer + housing_employer
        if slip_gross != Decimal(run.gross_total):
            exceptions.append("payroll_gross_total_differs_from_payslips")
        if slip_net != Decimal(run.net_total):
            exceptions.append("payroll_net_total_differs_from_payslips")
        if slip_deductions != Decimal(run.deductions_total):
            exceptions.append("payroll_deductions_total_differs_from_payslips")
        if employer_contributions != Decimal(run.employer_cost_total):
            exceptions.append("payroll_employer_cost_differs_from_payslips")
        expected = {}
        def expect(account_key, debit=Decimal("0.00"), credit=Decimal("0.00")):
            account_id = mapping.get(account_key)
            if not account_id:
                if debit or credit:
                    exceptions.append("missing_account_mapping:" + account_key)
                return
            bucket = expected.setdefault(int(account_id), [Decimal("0.00"), Decimal("0.00")])
            bucket[0] += debit
            bucket[1] += credit
        expect("salary_expense_account_id", debit=Decimal(run.gross_total))
        expect("employer_contribution_expense_account_id", debit=employer_contributions)
        expect("net_payable_account_id", credit=Decimal(run.net_total))
        expect("paye_payable_account_id", credit=paye)
        expect("nssf_payable_account_id", credit=nssf_employee + nssf_employer)
        expect("shif_payable_account_id", credit=shif)
        expect("housing_levy_payable_account_id", credit=housing_employee + housing_employer)
        expect("pension_payable_account_id", credit=pension)
        if other_deductions:
            expect("other_deductions_payable_account_id", credit=other_deductions)
        actual = {}
        for line in lines:
            bucket = actual.setdefault(line.account_id, [Decimal("0.00"), Decimal("0.00")])
            bucket[0] += Decimal(line.debit)
            bucket[1] += Decimal(line.credit)
        for account_id in set(expected) | set(actual):
            if expected.get(account_id, [Decimal("0.00"), Decimal("0.00")]) != actual.get(account_id, [Decimal("0.00"), Decimal("0.00")]):
                exceptions.append("payroll_gl_account_movement_mismatch:" + str(account_id))
        debits = sum((Decimal(line.debit) for line in lines), Decimal("0.00"))
        credits_total = sum((Decimal(line.credit) for line in lines), Decimal("0.00"))
        if debits != credits_total:
            exceptions.append("payroll_journal_unbalanced")
        results.append({
            "source_type": "payroll_accrual", "source_id": run.id,
            "journal_id": link.journal_id, "source_amount": str(Decimal(run.gross_total) + Decimal(run.employer_cost_total)),
            "source_currency": run.currency, "ledger_currency": currency,
            "debits": str(debits), "credits": str(credits_total),
            "status": "reconciled" if not exceptions else "variance",
            "exceptions": sorted(set(exceptions)),
            "employee_count": len(slips), "period_start": run.period_start.date().isoformat(),
            "period_end": run.period_end.date().isoformat(),
            "branch_id": run.branch_id,
        })

    # POS inventory relief / COGS is a separate journal from the POS tender/revenue journal.
    # Reconcile it from immutable sale-line-to-batch allocations and original-cost returns.
    pos_mapping = db.query(POSAccountingMapping).filter_by(
        organization_id=organization_id,
    ).first()
    sales_query = db.query(POSSale).filter(
        POSSale.organization_id == organization_id,
        POSSale.status == "posted",
        in_period(POSSale.created_at),
    )
    returns_query = db.query(POSReturn).filter(
        POSReturn.organization_id == organization_id,
        in_period(POSReturn.created_at),
    )
    if allowed is not None:
        sales_query = sales_query.filter(POSSale.branch_id.in_(allowed)) if allowed else sales_query.filter(False)
        returns_query = returns_query.filter(POSReturn.branch_id.in_(allowed)) if allowed else returns_query.filter(False)
    pos_sales = sales_query.order_by(POSSale.id).limit(10001).all()
    pos_returns = returns_query.order_by(POSReturn.id).limit(10001).all()
    pos_sales_truncated = len(pos_sales) > 10000
    pos_returns_truncated = len(pos_returns) > 10000

    def inventory_cost_result(source_type, source, expected_quantity, allocation_rows):
        journal_ids = {row.journal_id for row in allocation_rows}
        journal_id = next(iter(journal_ids)) if len(journal_ids) == 1 else None
        journal = db.query(AccountingJournal).filter_by(
            id=journal_id, organization_id=organization_id,
        ).first() if journal_id else None
        lines = db.query(AccountingJournalLine).filter_by(
            organization_id=organization_id, journal_id=journal_id,
        ).all() if journal_id else []
        result = evaluate_inventory_cost_journal(
            source_type=source_type, source_id=source.id,
            expected_quantity=expected_quantity, allocations=allocation_rows,
            journal=journal, journal_lines=lines,
            expected_branch_id=source.branch_id,
            inventory_asset_account_id=getattr(pos_mapping, "inventory_asset_account_id", None),
            cogs_expense_account_id=getattr(pos_mapping, "cogs_expense_account_id", None),
        )
        if len(journal_ids) > 1:
            result["exceptions"].append("inventory_cost_allocations_span_multiple_journals")
        if pos_mapping is None or not pos_mapping.inventory_asset_account_id or not pos_mapping.cogs_expense_account_id:
            result["exceptions"].append("inventory_asset_and_cogs_accounts_not_configured")
        if journal and journal.entry_date.date() != source.created_at.date():
            result["exceptions"].append("inventory_cost_journal_date_mismatch")
        expected_reference = f"POS-COGS:{source_type.upper()}:{source.id}"
        if journal and journal.reference != expected_reference:
            result["exceptions"].append("inventory_cost_journal_reference_mismatch")
        if source_type == "sale":
            source_lines = db.query(POSSaleLine).filter_by(
                organization_id=organization_id, sale_id=source.id,
            ).all()
            line_quantities = {line.id: Decimal(str(line.quantity)) for line in source_lines}
            allocated_by_line = {}
            for allocation in allocation_rows:
                allocated_by_line[allocation.sale_line_id] = allocated_by_line.get(
                    allocation.sale_line_id, Decimal("0.000")
                ) + Decimal(str(allocation.quantity))
                if allocation.allocation_type != "sale" or allocation.return_id is not None:
                    result["exceptions"].append("sale_has_non_sale_cost_allocation")
            if set(allocated_by_line) != set(line_quantities) or any(
                allocated_by_line.get(line_id, Decimal("0.000")) != quantity
                for line_id, quantity in line_quantities.items()
            ):
                result["exceptions"].append("sale_line_batch_allocation_mismatch")
            for allocation in allocation_rows:
                sale_line = next((line for line in source_lines if line.id == allocation.sale_line_id), None)
                batch = db.query(InventoryBatch).filter_by(
                    id=allocation.batch_id, organization_id=organization_id,
                ).first()
                warehouse = db.query(InventoryWarehouse).filter_by(
                    id=batch.warehouse_id, organization_id=organization_id,
                ).first() if batch else None
                if not sale_line or not batch or batch.product_id != sale_line.product_id:
                    result["exceptions"].append("sale_cost_allocation_batch_product_mismatch")
                if not warehouse or warehouse.branch_id != source.branch_id:
                    result["exceptions"].append("sale_cost_allocation_batch_branch_mismatch")
        else:
            original_sale = db.query(POSSale).filter_by(
                id=source.sale_id, organization_id=organization_id,
            ).first()
            if not original_sale or original_sale.branch_id != source.branch_id:
                result["exceptions"].append("return_source_sale_branch_mismatch")
            source_lines = db.query(POSReturnLine).filter_by(
                organization_id=organization_id, return_id=source.id,
            ).all()
            line_quantities = {}
            for line in source_lines:
                line_quantities[line.sale_line_id] = (
                    line_quantities.get(line.sale_line_id, Decimal("0.000"))
                    + Decimal(str(line.quantity))
                )
            allocated_by_line = {}
            for allocation in allocation_rows:
                allocated_by_line[allocation.sale_line_id] = allocated_by_line.get(
                    allocation.sale_line_id, Decimal("0.000")
                ) + Decimal(str(allocation.quantity))
                if (
                    allocation.allocation_type != "return"
                    or allocation.return_id != source.id
                    or allocation.sale_id != source.sale_id
                    or not allocation.original_allocation_id
                ):
                    result["exceptions"].append("return_has_invalid_original_cost_allocation")
            if set(allocated_by_line) != set(line_quantities) or any(
                allocated_by_line.get(line_id, Decimal("0.000")) != quantity
                for line_id, quantity in line_quantities.items()
            ):
                result["exceptions"].append("return_line_original_cost_allocation_mismatch")
            for allocation in allocation_rows:
                original = db.query(InventoryCostAllocation).filter_by(
                    id=allocation.original_allocation_id,
                    organization_id=organization_id,
                    allocation_type="sale",
                    sale_id=source.sale_id,
                    sale_line_id=allocation.sale_line_id,
                ).first() if allocation.original_allocation_id else None
                if (
                    not original
                    or original.batch_id != allocation.batch_id
                    or original.branch_id != source.branch_id
                    or Decimal(str(original.unit_cost)) != Decimal(str(allocation.unit_cost))
                ):
                    result["exceptions"].append("return_cost_allocation_does_not_match_original_sale_cost")
                    continue
                returned_quantity = db.query(
                    func.coalesce(func.sum(InventoryCostAllocation.quantity), 0)
                ).filter_by(
                    organization_id=organization_id,
                    allocation_type="return",
                    original_allocation_id=original.id,
                ).scalar() or Decimal("0.000")
                if Decimal(str(returned_quantity)) > Decimal(str(original.quantity)):
                    result["exceptions"].append("return_cost_allocation_exceeds_original_quantity")
        result["source_amount"] = result["allocation_cost"]
        result["source_currency"] = currency
        result["ledger_currency"] = currency
        result["branch_id"] = source.branch_id
        result["status"] = "reconciled" if not result["exceptions"] else (
            "missing_journal" if journal is None else "variance"
        )
        return result

    for sale in pos_sales[:10000]:
        sale_lines = db.query(POSSaleLine).filter_by(
            organization_id=organization_id, sale_id=sale.id,
        ).all()
        allocations = db.query(InventoryCostAllocation).filter_by(
            organization_id=organization_id, sale_id=sale.id, allocation_type="sale",
        ).order_by(InventoryCostAllocation.id).all()
        expected_quantity = sum((Decimal(str(line.quantity)) for line in sale_lines), Decimal("0.000"))
        results.append(inventory_cost_result("sale", sale, expected_quantity, allocations))

    for returned in pos_returns[:10000]:
        return_lines = db.query(POSReturnLine).filter_by(
            organization_id=organization_id, return_id=returned.id,
        ).all()
        allocations = db.query(InventoryCostAllocation).filter_by(
            organization_id=organization_id, return_id=returned.id, allocation_type="return",
        ).order_by(InventoryCostAllocation.id).all()
        expected_quantity = sum((Decimal(str(line.quantity)) for line in return_lines), Decimal("0.000"))
        results.append(inventory_cost_result("return", returned, expected_quantity, allocations))

    # Goods receipts are inventory subledger events. They do not create a GL
    # journal by themselves; the supplier AP integration is the accounting event.
    receipts_query = db.query(ProcurementGoodsReceipt).filter(
        ProcurementGoodsReceipt.organization_id == organization_id,
        in_period(ProcurementGoodsReceipt.created_at),
    )
    if allowed is not None:
        receipts_query = receipts_query.filter(
            ProcurementGoodsReceipt.branch_id.in_(allowed)
        ) if allowed else receipts_query.filter(False)
    receipts = receipts_query.order_by(ProcurementGoodsReceipt.id).limit(10001).all()
    receipts_truncated = len(receipts) > 10000
    for receipt in receipts[:10000]:
        if not visible(receipt.branch_id):
            continue
        receipt_lines = db.query(ProcurementGoodsReceiptLine).filter_by(
            organization_id=organization_id, goods_receipt_id=receipt.id,
        ).order_by(ProcurementGoodsReceiptLine.id).all()
        exceptions = []
        accepted_total = Decimal("0.000")
        received_total = Decimal("0.000")
        rejected_total = Decimal("0.000")
        for receipt_line in receipt_lines:
            received = Decimal(str(receipt_line.quantity_received))
            accepted = Decimal(str(receipt_line.quantity_accepted))
            rejected = Decimal(str(receipt_line.quantity_rejected))
            received_total += received
            accepted_total += accepted
            rejected_total += rejected
            if received <= 0 or accepted < 0 or rejected < 0 or accepted + rejected != received:
                exceptions.append("grn_received_accepted_rejected_quantity_mismatch")
            po_line = db.query(ProcurementPurchaseOrderLine).filter_by(
                id=receipt_line.purchase_order_line_id,
                organization_id=organization_id,
            ).first()
            if not po_line or po_line.product_id != receipt_line.product_id:
                exceptions.append("grn_purchase_order_line_product_mismatch")
            if accepted > 0:
                batch = db.query(InventoryBatch).filter_by(
                    id=receipt_line.inventory_batch_id,
                    organization_id=organization_id,
                ).first() if receipt_line.inventory_batch_id else None
                if not batch or batch.product_id != receipt_line.product_id:
                    exceptions.append("grn_accepted_line_batch_missing_or_wrong_product")
                else:
                    warehouse = db.query(InventoryWarehouse).filter_by(
                        id=batch.warehouse_id, organization_id=organization_id,
                    ).first()
                    if not warehouse or warehouse.branch_id != receipt.branch_id:
                        exceptions.append("grn_batch_branch_mismatch")
                movements = db.query(InventoryStockMovement).filter_by(
                    organization_id=organization_id,
                    idempotency_key="grn-accepted-" + str(receipt_line.id),
                    movement_type="receipt",
                    reference=receipt.receipt_number,
                ).all()
                if len(movements) != 1:
                    exceptions.append("grn_stock_ledger_receipt_missing_or_duplicated")
                elif (
                    movements[0].product_id != receipt_line.product_id
                    or movements[0].branch_id != receipt.branch_id
                    or Decimal(str(movements[0].quantity_delta)) != accepted
                ):
                    exceptions.append("grn_stock_ledger_receipt_quantity_or_scope_mismatch")
            elif receipt_line.inventory_batch_id is not None:
                exceptions.append("grn_zero_accepted_quantity_has_inventory_batch")
        if receipt.status != "inspected":
            exceptions.append("grn_not_inspected")
        results.append({
            "source_type": "procurement_goods_receipt",
            "source_id": receipt.id,
            "journal_id": None,
            "source_amount": "0.00",
            "source_currency": currency,
            "ledger_currency": currency,
            "received_quantity": str(received_total),
            "accepted_quantity": str(accepted_total),
            "rejected_quantity": str(rejected_total),
            "status": "reconciled" if receipt_lines and not exceptions else "variance",
            "exceptions": sorted(set(exceptions or ([] if receipt_lines else ["grn_has_no_lines"]))),
            "branch_id": receipt.branch_id,
            "accounting_treatment": "inventory_receipt_subledger; supplier_AP_invoice_posts_to_GL",
        })

    # Three-way matched procurement invoices must retain an explicit link to the
    # AP invoice that is independently reconciled above.
    supplier_invoices_query = db.query(ProcurementSupplierInvoice).filter(
        ProcurementSupplierInvoice.organization_id == organization_id,
        in_period(ProcurementSupplierInvoice.created_at),
    )
    supplier_invoices = supplier_invoices_query.order_by(
        ProcurementSupplierInvoice.id
    ).limit(10001).all()
    supplier_invoices_truncated = len(supplier_invoices) > 10000
    for supplier_invoice in supplier_invoices[:10000]:
        # Resolve branch through the purchase order rather than trusting invoice input.
        order = db.query(ProcurementPurchaseOrder).filter_by(
            id=supplier_invoice.purchase_order_id,
            organization_id=organization_id,
        ).first()
        if not order or not visible(order.branch_id):
            continue
        invoice_lines = db.query(ProcurementSupplierInvoiceLine).filter_by(
            organization_id=organization_id, invoice_id=supplier_invoice.id,
        ).all()
        exceptions = []
        line_total = Decimal("0.00")
        for invoice_line in invoice_lines:
            quantity = Decimal(str(invoice_line.quantity))
            unit_cost = Decimal(str(invoice_line.unit_cost))
            if quantity <= 0 or unit_cost < 0:
                exceptions.append("supplier_invoice_line_has_invalid_quantity_or_cost")
            line_total += (quantity * unit_cost).quantize(Decimal("0.01"))
            po_line = db.query(ProcurementPurchaseOrderLine).filter_by(
                id=invoice_line.purchase_order_line_id,
                organization_id=organization_id,
                purchase_order_id=supplier_invoice.purchase_order_id,
            ).first()
            if not po_line:
                exceptions.append("supplier_invoice_line_purchase_order_link_missing")
            else:
                cumulative_billed = db.query(
                    func.coalesce(func.sum(ProcurementSupplierInvoiceLine.quantity), 0)
                ).join(
                    ProcurementSupplierInvoice,
                    ProcurementSupplierInvoice.id == ProcurementSupplierInvoiceLine.invoice_id,
                ).filter(
                    ProcurementSupplierInvoiceLine.organization_id == organization_id,
                    ProcurementSupplierInvoiceLine.purchase_order_line_id == po_line.id,
                    ProcurementSupplierInvoice.organization_id == organization_id,
                    ProcurementSupplierInvoice.id != supplier_invoice.id,
                ).scalar() or Decimal("0.000")
                if quantity + Decimal(str(cumulative_billed)) > Decimal(str(po_line.quantity_received)):
                    exceptions.append("supplier_invoice_cumulative_quantity_exceeds_received_quantity")
                if unit_cost != Decimal(str(po_line.unit_cost)):
                    exceptions.append("supplier_invoice_unit_cost_differs_from_purchase_order")
        source_total = (Decimal(str(supplier_invoice.subtotal)) + Decimal(str(supplier_invoice.tax_total))).quantize(Decimal("0.01"))
        if line_total != Decimal(str(supplier_invoice.subtotal)).quantize(Decimal("0.01")):
            exceptions.append("supplier_invoice_line_total_differs_from_subtotal")
        link = db.query(AccountingProcurementLink).filter_by(
            organization_id=organization_id,
            procurement_invoice_id=supplier_invoice.id,
        ).first()
        ap_invoice = db.query(AccountingInvoice).filter_by(
            id=link.accounting_invoice_id, organization_id=organization_id,
            invoice_type="payable",
        ).first() if link else None
        if supplier_invoice.status == "matched" and not link:
            exceptions.append("matched_supplier_invoice_missing_AP_link")
        if link and not ap_invoice:
            exceptions.append("procurement_AP_link_target_missing_or_not_payable")
        if ap_invoice:
            if ap_invoice.currency.upper() != supplier_invoice.currency.upper():
                exceptions.append("procurement_AP_currency_mismatch")
            if Decimal(str(ap_invoice.total)).quantize(Decimal("0.01")) != source_total:
                exceptions.append("procurement_AP_total_differs_from_supplier_invoice")
            if ap_invoice.branch_id != order.branch_id:
                exceptions.append("procurement_AP_branch_differs_from_purchase_order")
            if ap_invoice.status not in {"posted", "partially_paid", "paid", "draft", "pending_approval"}:
                exceptions.append("procurement_AP_invoice_has_unexpected_status")
            if ap_invoice.status not in {"posted", "partially_paid", "paid"}:
                exceptions.append("procurement_AP_invoice_not_posted")
        if supplier_invoice.status in {"matched", "integrated", "posted"} and not invoice_lines:
            exceptions.append("matched_supplier_invoice_has_no_lines")
        results.append({
            "source_type": "procurement_supplier_invoice",
            "source_id": supplier_invoice.id,
            "journal_id": ap_invoice.journal_id if ap_invoice else None,
            "source_amount": str(source_total),
            "source_currency": supplier_invoice.currency,
            "ledger_currency": currency,
            "status": "reconciled" if link and ap_invoice and ap_invoice.status in {"posted", "partially_paid", "paid"} and not exceptions else ("missing_journal" if link and ap_invoice and not ap_invoice.journal_id else "variance"),
            "exceptions": sorted(set(exceptions or ([] if link and ap_invoice else ["supplier_invoice_not_integrated_to_AP"]))),
            "branch_id": order.branch_id,
            "accounting_link_id": link.id if link else None,
        })

    landed_query = db.query(ProcurementLandedCost).filter(
        ProcurementLandedCost.organization_id == organization_id,
        in_period(ProcurementLandedCost.created_at),
    )
    landed_costs = landed_query.order_by(ProcurementLandedCost.id).limit(10001).all()
    landed_costs_truncated = len(landed_costs) > 10000
    for landed in landed_costs[:10000]:
        receipt = db.query(ProcurementGoodsReceipt).filter_by(
            id=landed.goods_receipt_id, organization_id=organization_id,
        ).first()
        if not receipt or not visible(receipt.branch_id):
            continue
        allocations = db.query(ProcurementLandedCostAllocation).filter_by(
            organization_id=organization_id, landed_cost_id=landed.id,
        ).order_by(ProcurementLandedCostAllocation.id).all()
        exceptions = []
        allocated_amount = sum(
            (Decimal(str(row.allocation_amount)) for row in allocations),
            Decimal("0.00"),
        ).quantize(Decimal("0.01"))
        allocated_quantity = sum(
            (Decimal(str(row.accepted_quantity)) for row in allocations),
            Decimal("0.000"),
        ).quantize(Decimal("0.001"))
        if not allocations:
            exceptions.append("landed_cost_allocations_missing")
        if allocated_amount != Decimal(str(landed.amount)).quantize(Decimal("0.01")):
            exceptions.append("landed_cost_allocation_total_mismatch")
        for allocation in allocations:
            receipt_line = db.query(ProcurementGoodsReceiptLine).filter_by(
                id=allocation.goods_receipt_line_id,
                organization_id=organization_id,
                goods_receipt_id=receipt.id,
            ).first()
            batch = db.query(InventoryBatch).filter_by(
                id=allocation.inventory_batch_id,
                organization_id=organization_id,
            ).first()
            if (
                not receipt_line
                or receipt_line.inventory_batch_id != allocation.inventory_batch_id
                or Decimal(str(receipt_line.quantity_accepted)) != Decimal(str(allocation.accepted_quantity))
            ):
                exceptions.append("landed_cost_allocation_does_not_match_accepted_GRN_line")
            if not batch or not receipt_line or batch.product_id != receipt_line.product_id:
                exceptions.append("landed_cost_allocation_batch_product_mismatch")
        ap_invoice = db.query(AccountingInvoice).filter_by(
            id=landed.accounting_invoice_id,
            organization_id=organization_id,
            invoice_type="payable",
        ).first()
        if not ap_invoice:
            exceptions.append("landed_cost_AP_invoice_missing")
        elif ap_invoice.currency.upper() != landed.currency.upper():
            exceptions.append("landed_cost_AP_currency_mismatch")
        if landed.status != "capitalized":
            exceptions.append("landed_cost_not_capitalized")
        if landed.status == "capitalized" and (
            not ap_invoice or ap_invoice.status not in {"posted", "partially_paid", "paid"}
        ):
            exceptions.append("landed_cost_capitalized_before_AP_posting")
        if landed.status == "capitalized" and not allocations:
            exceptions.append("capitalized_landed_cost_has_no_batch_allocations")
        if landed.status == "capitalized" and ap_invoice and not ap_invoice.journal_id:
            exceptions.append("capitalized_landed_cost_AP_journal_missing")
        if landed.status == "capitalized" and ap_invoice and ap_invoice.branch_id != receipt.branch_id:
            exceptions.append("landed_cost_AP_branch_differs_from_receipt")
        if landed.status != "capitalized" and landed.capitalized_at is not None:
            exceptions.append("landed_cost_capitalization_timestamp_status_mismatch")
        results.append({
            "source_type": "procurement_landed_cost",
            "source_id": landed.id,
            "journal_id": ap_invoice.journal_id if ap_invoice else None,
            "source_amount": str(landed.amount),
            "source_currency": landed.currency,
            "ledger_currency": currency,
            "allocated_amount": str(allocated_amount),
            "allocated_accepted_quantity": str(allocated_quantity),
            "status": "reconciled" if not exceptions else "variance",
            "exceptions": sorted(set(exceptions)),
            "branch_id": receipt.branch_id,
            "capitalization_status": landed.status,
            "accounting_invoice_id": landed.accounting_invoice_id,
        })

    status_counts = {}
    totals = {}
    for row in results:
        status_counts[row["status"]] = status_counts.get(row["status"], 0) + 1
        if row["status"] in {"reconciled", "variance"}:
            bucket = totals.setdefault(row["source_currency"], {
                "source_total": Decimal("0.00"), "journal_debits": Decimal("0.00"),
                "journal_credits": Decimal("0.00"),
            })
            bucket["source_total"] += Decimal(row["source_amount"])
            bucket["journal_debits"] += Decimal(row.get("debits", "0.00"))
            bucket["journal_credits"] += Decimal(row.get("credits", "0.00"))

    truncated = {
        "invoices": invoices_truncated,
        "payments": payments_truncated,
        "credit_notes": credits_truncated,
        "payroll_runs": payroll_truncated,
        "pos_sales": pos_sales_truncated,
        "pos_returns": pos_returns_truncated,
        "procurement_goods_receipts": receipts_truncated,
        "procurement_supplier_invoices": supplier_invoices_truncated,
        "procurement_landed_costs": landed_costs_truncated,
    }
    return {
        "organization_id": organization_id,
        "period": {
            "start_date": start_date.isoformat() if start_date else None,
            "end_date": end_date.isoformat() if end_date else None,
        },
        "base_currency": currency,
        "summary": {
            "sources_checked": len(results), "status_counts": status_counts,
            "truncated_scans": [key for key, value in truncated.items() if value],
            "ready": bool(results) and not any(row["status"] != "reconciled" for row in results) and not any(truncated.values()),
            "no_sources": not bool(results),
            "totals_by_currency": {
                key: {name: str(value) for name, value in bucket.items()}
                for key, bucket in sorted(totals.items())
            },
        },
        "results": results,
        "limitations": [
            "Foreign-currency source rows are not comparable until an evidenced FX conversion adapter is available.",
            "POS COGS, procurement GRN inventory receipts and procurement supplier-invoice/AP links are reconciled from source evidence; inventory adjustments, transfer custody, supplier statement settlement and industry subledgers still require their own source-specific adapters.",
            "A clean report is not a substitute for PostgreSQL RLS, concurrency, bank/provider settlement and operational acceptance tests.",
        ],
    }
