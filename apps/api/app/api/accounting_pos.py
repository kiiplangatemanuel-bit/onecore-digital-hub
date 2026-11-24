"""Automatic POS-to-general-ledger posting.

POS source records remain operationally committed if ledger mappings are absent;
their durable bridge links stay pending and can be posted after mapping setup.
"""
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import (
    AccountingAccount, AccountingJournal, AccountingJournalLine,
    AccountingFiscalPeriod, AuditEvent, Organization, POSAccountingMapping, POSAccountingLink,
    POSSale, POSSaleLine, POSPayment, POSReturn, POSReturnLine, POSRefund,
)
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.core.authorization import require_permission, branch_scope_ids
from app.core.inventory_models import InventoryBatch, InventoryWarehouse, InventoryCostAllocation
from app.core.models import InventoryStockMovement
from app.core.procurement_workflow_models import ProcurementLandedCost, ProcurementLandedCostAllocation

router = APIRouter(prefix="/api/v1/accounting", tags=["POS accounting"])
CENT = Decimal("0.01")
ZERO = Decimal("0.00")


def _money(value):
    return Decimal(str(value or 0)).quantize(CENT, rounding=ROUND_HALF_UP)


class POSAccountingMappingIn(BaseModel):
    cash_account_id: int = Field(gt=0)
    card_clearing_account_id: int = Field(gt=0)
    bank_clearing_account_id: int = Field(gt=0)
    credit_receivable_account_id: int = Field(gt=0)
    sales_revenue_account_id: int = Field(gt=0)
    sales_discount_account_id: int = Field(gt=0)
    output_tax_account_id: int | None = Field(default=None, gt=0)
    sales_returns_account_id: int = Field(gt=0)
    inventory_asset_account_id: int | None = Field(default=None, gt=0)
    cogs_expense_account_id: int | None = Field(default=None, gt=0)
    writeoff_expense_account_id: int | None = Field(default=None, gt=0)
    inventory_adjustment_account_id: int | None = Field(default=None, gt=0)
    inventory_in_transit_account_id: int | None = Field(default=None, gt=0)


def _mapping_dict(mapping):
    if not mapping:
        return None
    return {key: getattr(mapping, key) for key in (
        "cash_account_id", "card_clearing_account_id", "bank_clearing_account_id",
        "credit_receivable_account_id", "sales_revenue_account_id",
        "sales_discount_account_id", "output_tax_account_id", "sales_returns_account_id",
        "inventory_asset_account_id", "cogs_expense_account_id", "writeoff_expense_account_id",
        "inventory_adjustment_account_id", "inventory_in_transit_account_id"
    )}


def _account(db, org_id, account_id):
    if account_id is None:
        return None
    return db.query(AccountingAccount).filter_by(
        id=account_id, organization_id=org_id, is_active=True
    ).first()


def _mapping_error(db, org_id, values):
    expected = {
        "cash_account_id": {"asset"},
        "card_clearing_account_id": {"asset"},
        "bank_clearing_account_id": {"asset"},
        "credit_receivable_account_id": {"asset"},
        "sales_revenue_account_id": {"revenue"},
        "sales_discount_account_id": {"revenue", "expense"},
        "output_tax_account_id": {"liability"},
        "sales_returns_account_id": {"revenue", "expense"},
        "inventory_asset_account_id": {"asset"},
        "cogs_expense_account_id": {"expense"},
        "writeoff_expense_account_id": {"expense"},
        "inventory_adjustment_account_id": {"expense", "revenue"},
        "inventory_in_transit_account_id": {"asset"},
    }
    for field, account_id in values.items():
        if account_id is None:
            continue
        account = _account(db, org_id, account_id)
        if not account:
            return f"Mapped ledger account {account_id} is missing, inactive or belongs to another organization"
        if account.account_type not in expected[field]:
            return f"Mapped account {account_id} for {field} must be one of: {', '.join(sorted(expected[field]))}"
    return ""


def _currency_mismatch(source_currency, base_currency):
    """Return a durable explanation when a POS source is not in ledger base currency."""
    if source_currency and base_currency and source_currency != base_currency:
        return f"POS currency {source_currency} differs from accounting base currency {base_currency}"
    return ""


def _line(lines, account_id, debit=0, credit=0, description=""):
    debit, credit = _money(debit), _money(credit)
    if debit == 0 and credit == 0:
        return
    if debit < 0 or credit < 0 or (debit and credit):
        raise ValueError("Invalid POS journal line")
    lines.append((account_id, debit, credit, description))


def _source_lines(db, org_id, source_type, source_id, mapping):
    lines = []
    if source_type == "sale":
        sale = db.query(POSSale).filter_by(id=source_id, organization_id=org_id, status="posted").first()
        if not sale:
            return None, None, "POS sale is missing or not posted"
        payments = db.query(POSPayment).filter_by(
            organization_id=org_id, sale_id=sale.id
        ).all()
        tender_fields = {
            "cash": "cash_account_id", "card": "card_clearing_account_id",
            "bank": "bank_clearing_account_id", "mpesa": "bank_clearing_account_id", "credit": "credit_receivable_account_id",
        }
        debit_by_account = {}
        for payment in payments:
            if payment.status == "unsettled" and payment.method != "credit":
                continue
            key = tender_fields.get(payment.method)
            if not key:
                return None, None, f"Unsupported POS tender method: {payment.method}"
            account_id = mapping[key]
            debit_by_account[account_id] = debit_by_account.get(account_id, Decimal("0")) + _money(payment.amount)
        for account_id, amount in debit_by_account.items():
            _line(lines, account_id, debit=amount, description="POS sale tender")
        _line(lines, mapping["sales_discount_account_id"],
              debit=sale.discount_amount, description="POS sales discounts")
        _line(lines, mapping["sales_revenue_account_id"], credit=sale.subtotal_amount,
              description="POS gross sales revenue")
        if _money(sale.tax_amount):
            if not mapping["output_tax_account_id"]:
                return None, None, "Output tax account is required for taxable POS sales"
            _line(lines, mapping["output_tax_account_id"], credit=sale.tax_amount,
                  description="POS output tax liability")
        return sale, lines, ""
    if source_type == "return":
        result = db.query(POSReturn).filter_by(id=source_id, organization_id=org_id).first()
        if not result:
            return None, None, "POS return is missing"
        sale = db.query(POSSale).filter_by(id=result.sale_id, organization_id=org_id).first()
        if not sale:
            return None, None, "Original POS sale is missing"
        if result.branch_id != sale.branch_id:
            return None, None, "POS return branch does not match the original sale branch"
        base_currency = db.query(Organization.currency).filter_by(id=org_id).scalar()
        currency_error = _currency_mismatch(sale.currency, base_currency)
        if currency_error:
            return None, None, currency_error
        original_link = db.query(POSAccountingLink).filter_by(
            organization_id=org_id, source_type="sale", source_id=sale.id
        ).first()
        if not original_link or original_link.status != "posted" or not original_link.journal_id:
            return None, None, "Original POS sale has not been posted to the general ledger"
        original_journal = db.query(AccountingJournal).filter_by(
            id=original_link.journal_id, organization_id=org_id, status="posted"
        ).first()
        if not original_journal:
            return None, None, "Original POS sale journal is missing or not posted"
        returned_lines = db.query(POSReturnLine).filter_by(
            organization_id=org_id, return_id=result.id
        ).all()
        returned_tax = _money(sum((Decimal(str(row.tax_amount)) for row in returned_lines), Decimal("0")))
        returned_discount = _money(sum((Decimal(str(row.discount_amount)) for row in returned_lines), Decimal("0")))
        return_base = _money(Decimal(str(result.refund_total)) - returned_tax)
        gross_return = _money(return_base + returned_discount)
        _line(lines, mapping["sales_returns_account_id"], debit=gross_return,
              description="POS gross sales returns")
        _line(lines, mapping["sales_discount_account_id"], credit=returned_discount,
              description="Reversal of original POS discount")
        if returned_tax:
            if not mapping["output_tax_account_id"]:
                return None, None, "Output tax account is required for taxable POS returns"
            _line(lines, mapping["output_tax_account_id"], debit=returned_tax,
                  description="Reversal of POS output tax")
        refunds = db.query(POSRefund).filter_by(
            organization_id=org_id, return_id=result.id
        ).all()
        tender_fields = {
            "cash": "cash_account_id", "card": "card_clearing_account_id",
            "bank": "bank_clearing_account_id", "mpesa": "bank_clearing_account_id",
        }
        credit_by_account = {}
        for refund in refunds:
            if refund.status != "recorded":
                continue
            key = tender_fields.get(refund.method)
            if not key:
                return None, None, f"Unsupported POS refund method: {refund.method}"
            account_id = mapping[key]
            credit_by_account[account_id] = credit_by_account.get(account_id, Decimal("0")) + _money(refund.amount)
        for account_id, amount in credit_by_account.items():
            _line(lines, account_id, credit=amount, description="POS refund payable/clearing")
        return result, lines, ""
    return None, None, "Unsupported POS source type"


def post_pos_bank_settlement_journal(db: Session, organization_id: int, branch_id: str,
                                    bank_account_id: int, amount: Decimal, entry_date,
                                    source_type: str, source_id: int, actor_user_id: int):
    """Post and return the bank-side journal line for an imported POS settlement.

    Payment receipts debit the statement bank account and credit POS bank clearing.
    Refund payouts debit POS bank clearing and credit the statement bank account.
    The caller matches the imported statement line to the returned bank-side line.
    """
    if source_type not in {"payment", "refund"}:
        raise HTTPException(422, "Unsupported POS bank settlement source")
    amount = _money(amount)
    if amount <= 0:
        raise HTTPException(422, "Bank settlement amount must be positive")
    mapping = db.query(POSAccountingMapping).filter_by(organization_id=organization_id).first()
    if not mapping:
        raise HTTPException(409, "POS accounting mapping must be configured before bank settlement")
    clearing_account_id = mapping.bank_clearing_account_id
    if clearing_account_id == bank_account_id:
        raise HTTPException(409, "Bank statement account and POS clearing account must be different")
    bank_account = db.query(AccountingAccount).filter_by(
        id=bank_account_id, organization_id=organization_id, is_active=True,
    ).first()
    clearing_account = db.query(AccountingAccount).filter_by(
        id=clearing_account_id, organization_id=organization_id, is_active=True,
    ).first()
    if not bank_account or bank_account.account_type != "asset":
        raise HTTPException(422, "Bank statement account must be an active asset account")
    if not clearing_account or clearing_account.account_type != "asset":
        raise HTTPException(422, "POS bank clearing account must be an active asset account")
    prefix = "POS-BANK-PAY" if source_type == "payment" else "POS-BANK-REF"
    reference = f"POS-BANK-SETTLEMENT:{source_type.upper()}:{source_id}"
    journal_number = f"{prefix}-{source_id}"
    existing = db.query(AccountingJournal).filter_by(
        organization_id=organization_id, journal_number=journal_number,
    ).first()
    if existing:
        if existing.status != "posted" or existing.reference != reference or existing.branch_id != branch_id:
            raise HTTPException(409, "Existing POS bank settlement journal conflicts with this source")
        lines = db.query(AccountingJournalLine).filter_by(
            organization_id=organization_id, journal_id=existing.id,
        ).all()
        bank_line = next((line for line in lines if line.account_id == bank_account_id), None)
        clearing_line = next((line for line in lines if line.account_id == clearing_account_id), None)
        if not bank_line or not clearing_line:
            raise HTTPException(409, "Existing POS bank settlement journal has incomplete account lines")
        expected_bank = (amount, ZERO) if source_type == "payment" else (ZERO, amount)
        expected_clearing = (ZERO, amount) if source_type == "payment" else (amount, ZERO)
        if (_money(bank_line.debit), _money(bank_line.credit)) != expected_bank or (
            _money(clearing_line.debit), _money(clearing_line.credit)
        ) != expected_clearing:
            raise HTTPException(409, "Existing POS bank settlement journal amount does not match")
        return existing, bank_line
    entry_datetime = datetime.combine(entry_date, datetime.min.time(), tzinfo=timezone.utc)
    closed_period = db.query(AccountingFiscalPeriod).filter(
        AccountingFiscalPeriod.organization_id == organization_id,
        AccountingFiscalPeriod.status == "closed",
        AccountingFiscalPeriod.start_date <= entry_datetime,
        AccountingFiscalPeriod.end_date >= entry_datetime,
    ).first()
    if closed_period:
        raise HTTPException(409, f"Bank settlement date falls in closed fiscal period {closed_period.code}")
    if source_type == "payment":
        bank_debit, bank_credit = amount, ZERO
        clearing_debit, clearing_credit = ZERO, amount
    else:
        bank_debit, bank_credit = ZERO, amount
        clearing_debit, clearing_credit = amount, ZERO
    journal = AccountingJournal(
        organization_id=organization_id, branch_id=branch_id,
        journal_number=journal_number, reference=reference,
        memo=f"POS bank {source_type} settlement for source #{source_id}",
        status="posted", entry_date=entry_datetime, created_by=actor_user_id,
        posted_by=actor_user_id, posted_at=datetime.now(timezone.utc),
    )
    db.add(journal)
    db.flush()
    bank_line = AccountingJournalLine(
        organization_id=organization_id, journal_id=journal.id,
        account_id=bank_account_id, branch_id=branch_id,
        description=f"POS bank {source_type} settlement",
        debit=bank_debit, credit=bank_credit,
    )
    clearing_line = AccountingJournalLine(
        organization_id=organization_id, journal_id=journal.id,
        account_id=clearing_account_id, branch_id=branch_id,
        description=f"POS bank clearing {source_type} settlement",
        debit=clearing_debit, credit=clearing_credit,
    )
    db.add_all([bank_line, clearing_line])
    db.add(AuditEvent(
        organization_id=organization_id, actor_user_id=actor_user_id,
        action=f"pos.bank_{source_type}.settlement_posted",
        resource_type="accounting_journal", resource_id=str(journal.id),
        detail=f"source_id={source_id};amount={amount};bank_account={bank_account_id};clearing_account={clearing_account_id}",
    ))
    db.flush()
    return journal, bank_line



def _post_inventory_cost_journal(db, organization_id, branch_id, source_type,
                                 source_id, actor_user_id, mapping):
    """Persist batch allocations and post COGS/return reversal in caller transaction.

    Batch quantities, allocation rows and journal rows commit atomically with POS.
    """
    asset_id = mapping.inventory_asset_account_id
    cogs_id = mapping.cogs_expense_account_id
    if not asset_id or not cogs_id:
        return None
    if asset_id == cogs_id:
        raise HTTPException(409, "Inventory asset and COGS accounts must be different")
    accounts = db.query(AccountingAccount).filter(
        AccountingAccount.organization_id == organization_id,
        AccountingAccount.id.in_([asset_id, cogs_id]),
        AccountingAccount.is_active.is_(True),
        AccountingAccount.allow_posting.is_(True),
    ).all()
    if len(accounts) != 2 or {x.id: x.account_type for x in accounts} != {
        asset_id: "asset", cogs_id: "expense"
    }:
        raise HTTPException(409, "Inventory cost accounts must be active posting asset and expense accounts")
    prefix = "POS-COGS" if source_type == "sale" else "POS-COGS-RETURN"
    reference = f"POS-COGS:{source_type.upper()}:{source_id}"
    number = f"{prefix}-{source_id}"
    existing = db.query(AccountingJournal).filter_by(
        organization_id=organization_id, journal_number=number
    ).with_for_update().first()
    if existing:
        if existing.status != "posted" or existing.reference != reference or existing.branch_id != branch_id:
            raise HTTPException(409, "Existing inventory cost journal conflicts with source")
        return existing

    source = db.query(POSSale if source_type == "sale" else POSReturn).filter_by(
        id=source_id, organization_id=organization_id
    ).with_for_update().first()
    if not source:
        raise HTTPException(404, "Inventory cost source not found")
    if source_type == "sale":
        sale_lines = db.query(POSSaleLine).filter_by(
            organization_id=organization_id, sale_id=source_id
        ).order_by(POSSaleLine.id).all()
        # Use the exact warehouse issue movements committed by checkout. Never
        # cost a sale from a different warehouse merely because it has stock.
        issue_rows = db.query(InventoryStockMovement).filter(
            InventoryStockMovement.organization_id == organization_id,
            InventoryStockMovement.reference == source.client_transaction_id,
            InventoryStockMovement.movement_type == "issue",
        ).order_by(InventoryStockMovement.id).with_for_update().all()
        issued_by_product = {}
        for movement in issue_rows:
            key = (movement.product_id, movement.warehouse_id)
            issued_by_product[key] = issued_by_product.get(key, Decimal("0")) + abs(Decimal(str(movement.quantity_delta)))
        allocations = []
        for sale_line in sale_lines:
            remaining = Decimal(str(sale_line.quantity))
            matching = [key for key, qty in issued_by_product.items()
                        if key[0] == sale_line.product_id and qty > 0]
            for product_id, warehouse_id in matching:
                if warehouse_id is None:
                    continue
                issued = issued_by_product[(product_id, warehouse_id)]
                target = min(remaining, issued)
                batches = db.query(InventoryBatch).filter(
                    InventoryBatch.organization_id == organization_id,
                    InventoryBatch.product_id == sale_line.product_id,
                    InventoryBatch.warehouse_id == warehouse_id,
                    InventoryBatch.status == "available",
                    InventoryBatch.quantity_on_hand > 0,
                ).order_by(InventoryBatch.created_at, InventoryBatch.id).with_for_update().all()
                warehouse_remaining = target
                for batch in batches:
                    available = Decimal(str(batch.quantity_on_hand))
                    take = min(warehouse_remaining, available)
                    if take <= 0:
                        continue
                    # COGS must carry the same approved/capitalized landed cost
                    # basis as the inventory valuation report. Allocation amount is
                    # prorated over accepted receipt quantity; remaining batch quantity
                    # determines the unconsumed landed-cost balance.
                    landed_unit_cost = db.query(func.coalesce(func.sum(
                        ProcurementLandedCostAllocation.allocation_amount
                        / ProcurementLandedCostAllocation.accepted_quantity
                    ), 0)).join(
                        ProcurementLandedCost,
                        ProcurementLandedCost.id == ProcurementLandedCostAllocation.landed_cost_id,
                    ).filter(
                        ProcurementLandedCost.organization_id == organization_id,
                        ProcurementLandedCost.status == "capitalized",
                        ProcurementLandedCostAllocation.organization_id == organization_id,
                        ProcurementLandedCostAllocation.inventory_batch_id == batch.id,
                        ProcurementLandedCostAllocation.accepted_quantity > 0,
                    ).scalar() or ZERO
                    unit_cost = (
                        Decimal(str(batch.unit_cost)) + Decimal(str(landed_unit_cost))
                    ).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
                    cost = (take * unit_cost).quantize(CENT, rounding=ROUND_HALF_UP)
                    batch.quantity_on_hand = available - take
                    allocations.append((sale_line, batch, take, unit_cost, cost))
                    warehouse_remaining -= take
                    if warehouse_remaining == 0:
                        break
                if warehouse_remaining > 0:
                    raise HTTPException(409, f"Insufficient costed batch quantity in warehouse {warehouse_id} for sale line {sale_line.id}")
                issued_by_product[(product_id, warehouse_id)] -= target
                remaining -= target
                if remaining == 0:
                    break
            if remaining > 0:
                raise HTTPException(409, f"Sale line {sale_line.id} has no matching costed warehouse issue movements")
        total = _money(sum((row[4] for row in allocations), Decimal("0")))
        if total <= 0:
            raise HTTPException(409, "Inventory cost allocations must have positive total value")
        journal_lines = [(cogs_id, total, ZERO, "Cost of goods sold"),
                         (asset_id, ZERO, total, "Inventory relief")]
    else:
        return_lines = db.query(POSReturnLine).filter_by(
            organization_id=organization_id, return_id=source_id
        ).order_by(POSReturnLine.id).all()
        allocations = []
        for return_line in return_lines:
            originals = db.query(InventoryCostAllocation).filter_by(
                organization_id=organization_id, sale_line_id=return_line.sale_line_id,
                allocation_type="sale"
            ).order_by(InventoryCostAllocation.id).with_for_update().all()
            already = {}
            prior_rows = db.query(InventoryCostAllocation).filter_by(
                organization_id=organization_id, allocation_type="return"
            ).filter(InventoryCostAllocation.original_allocation_id.in_([x.id for x in originals] or [-1])).all()
            for row in prior_rows:
                already[row.original_allocation_id] = already.get(row.original_allocation_id, Decimal("0")) + Decimal(str(row.quantity))
            remaining = Decimal(str(return_line.quantity))
            for original in originals:
                capacity = Decimal(str(original.quantity)) - already.get(original.id, Decimal("0"))
                take = min(remaining, capacity)
                if take <= 0:
                    continue
                batch = db.query(InventoryBatch).filter_by(
                    id=original.batch_id, organization_id=organization_id
                ).with_for_update().first()
                if not batch:
                    raise HTTPException(409, "Original inventory batch no longer exists")
                unit_cost = Decimal(str(original.unit_cost))
                cost = (take * unit_cost).quantize(CENT, rounding=ROUND_HALF_UP)
                batch.quantity_on_hand = Decimal(str(batch.quantity_on_hand)) + take
                allocations.append((return_line, original, batch, take, unit_cost, cost))
                remaining -= take
                if remaining == 0:
                    break
            if remaining > 0:
                raise HTTPException(409, f"Return line {return_line.id} exceeds its original unreturned cost allocation")
        total = _money(sum((row[5] for row in allocations), Decimal("0")))
        if total <= 0:
            raise HTTPException(409, "Return cost reversal must have positive value")
        journal_lines = [(asset_id, total, ZERO, "Restore returned inventory at original cost"),
                         (cogs_id, ZERO, total, "Reverse original cost of goods sold")]

    entry_date = source.created_at.date()
    entry_datetime = datetime.combine(entry_date, datetime.min.time(), tzinfo=timezone.utc)
    closed = db.query(AccountingFiscalPeriod).filter(
        AccountingFiscalPeriod.organization_id == organization_id,
        AccountingFiscalPeriod.status == "closed",
        AccountingFiscalPeriod.start_date <= entry_datetime,
        AccountingFiscalPeriod.end_date >= entry_datetime,
    ).first()
    if closed:
        raise HTTPException(409, f"Inventory cost date falls in closed fiscal period {closed.code}")
    journal = AccountingJournal(
        organization_id=organization_id, branch_id=branch_id,
        journal_number=number, reference=reference,
        memo=f"Automatic inventory cost {source_type} #{source_id}",
        status="posted", entry_date=entry_datetime,
        created_by=actor_user_id, posted_by=actor_user_id,
        posted_at=datetime.now(timezone.utc),
    )
    db.add(journal)
    db.flush()
    for account_id, debit_amount, credit_amount, description in journal_lines:
        db.add(AccountingJournalLine(
            organization_id=organization_id, journal_id=journal.id,
            account_id=account_id, branch_id=branch_id,
            description=description, debit=debit_amount, credit=credit_amount,
        ))
    if source_type == "sale":
        for index, (sale_line, batch, quantity, unit_cost, cost) in enumerate(allocations):
            db.add(InventoryCostAllocation(
                organization_id=organization_id, branch_id=branch_id,
                sale_id=source_id, sale_line_id=sale_line.id, batch_id=batch.id,
                allocation_type="sale", quantity=quantity, unit_cost=unit_cost,
                cost_amount=cost, journal_id=journal.id,
                idempotency_key=f"pos-sale:{source_id}:line:{sale_line.id}:batch:{batch.id}:{index}",
            ))
    else:
        for index, (return_line, original, batch, quantity, unit_cost, cost) in enumerate(allocations):
            db.add(InventoryCostAllocation(
                organization_id=organization_id, branch_id=branch_id,
                sale_id=source.sale_id, sale_line_id=return_line.sale_line_id,
                batch_id=batch.id, allocation_type="return", return_id=source_id,
                original_allocation_id=original.id, quantity=quantity,
                unit_cost=unit_cost, cost_amount=cost, journal_id=journal.id,
                idempotency_key=f"pos-return:{source_id}:line:{return_line.id}:original:{original.id}:{index}",
            ))
    db.add(AuditEvent(
        organization_id=organization_id, actor_user_id=actor_user_id,
        action=f"pos.inventory_cost.{source_type}.posted",
        resource_type="accounting_journal", resource_id=str(journal.id),
        detail=f"source_id={source_id};allocations={len(allocations)};cost={total}",
    ))
    db.flush()
    return journal

def post_pos_source(db: Session, organization_id: int, branch_id: str,
                    source_type: str, source_id: int, actor_user_id: int):
    """Create exactly one posted journal for a POS sale or return; caller owns transaction."""
    link = db.query(POSAccountingLink).filter_by(
        organization_id=organization_id, source_type=source_type, source_id=source_id
    ).with_for_update().first()
    if link and link.status == "posted":
        existing_mapping = db.query(POSAccountingMapping).filter_by(
            organization_id=organization_id
        ).first()
        if existing_mapping and bool(existing_mapping.inventory_asset_account_id) != bool(existing_mapping.cogs_expense_account_id):
            raise HTTPException(409, "Configure both inventory asset and COGS expense accounts together")
        if existing_mapping and existing_mapping.inventory_asset_account_id and existing_mapping.cogs_expense_account_id:
            _post_inventory_cost_journal(
                db, organization_id, branch_id, source_type, source_id,
                actor_user_id, existing_mapping,
            )
        return link
    if not link:
        link = POSAccountingLink(
            organization_id=organization_id, branch_id=branch_id,
            source_type=source_type, source_id=source_id, status="pending"
        )
        db.add(link)
        db.flush()
    mapping = db.query(POSAccountingMapping).filter_by(organization_id=organization_id).first()
    if not mapping:
        link.status = "pending"
        link.failure_reason = "POS accounting mapping has not been configured"
        return link
    if source_type == "sale":
        sale_currency = db.query(POSSale.currency).filter_by(
            id=source_id, organization_id=organization_id
        ).scalar()
        organization_currency = db.query(Organization.currency).filter_by(id=organization_id).scalar()
        currency_error = _currency_mismatch(sale_currency, organization_currency)
        if currency_error:
            link.status = "pending"
            link.failure_reason = currency_error
            return link
    accounts = _mapping_dict(mapping)
    mapping_error = _mapping_error(db, organization_id, accounts)
    if mapping_error:
        link.status = "pending"
        link.failure_reason = mapping_error
        return link
    source, lines, error = _source_lines(db, organization_id, source_type, source_id, accounts)
    if error:
        link.status = "pending"
        link.failure_reason = error
        return link
    if not lines:
        link.status = "pending"
        link.failure_reason = "POS source produced no journal lines"
        return link
    debit = _money(sum((row[1] for row in lines), Decimal("0")))
    credit = _money(sum((row[2] for row in lines), Decimal("0")))
    if debit <= 0 or debit != credit:
        link.status = "pending"
        link.failure_reason = f"POS journal is not balanced (debits {debit}, credits {credit})"
        return link
    created_at = source.created_at or datetime.now(timezone.utc)
    entry_date = created_at.date()
    entry_datetime = datetime.combine(entry_date, datetime.min.time(), tzinfo=timezone.utc)
    closed_period = db.query(AccountingFiscalPeriod).filter(
        AccountingFiscalPeriod.organization_id == organization_id,
        AccountingFiscalPeriod.status == "closed",
        AccountingFiscalPeriod.start_date <= entry_datetime,
        AccountingFiscalPeriod.end_date >= entry_datetime,
    ).first()
    if closed_period:
        link.status = "pending"
        link.failure_reason = f"Source date {entry_date} falls in closed fiscal period {closed_period.code}"
        return link
    prefix = "S" if source_type == "sale" else "R"
    journal = AccountingJournal(
        organization_id=organization_id, branch_id=branch_id,
        journal_number=f"POS-{prefix}-{source_id}", reference=f"POS-{source_type.upper()}:{source_id}",
        memo=f"Automatic POS {source_type} posting #{source_id}",
        status="posted", entry_date=entry_datetime,
        created_by=actor_user_id, posted_by=actor_user_id, posted_at=datetime.now(timezone.utc),
    )
    db.add(journal)
    db.flush()
    for account_id, debit_amount, credit_amount, description in lines:
        db.add(AccountingJournalLine(
            organization_id=organization_id, journal_id=journal.id,
            account_id=account_id, branch_id=branch_id,
            description=description, debit=debit_amount, credit=credit_amount,
        ))
    if bool(mapping.inventory_asset_account_id) != bool(mapping.cogs_expense_account_id):
        raise HTTPException(409, "Configure both inventory asset and COGS expense accounts together")
    if mapping.inventory_asset_account_id and mapping.cogs_expense_account_id:
        _post_inventory_cost_journal(db, organization_id, branch_id, source_type,
                                     source_id, actor_user_id, mapping)
    link.journal_id = journal.id
    link.status = "posted"
    link.failure_reason = ""
    link.posted_at = datetime.now(timezone.utc)
    db.add(AuditEvent(
        organization_id=organization_id, actor_user_id=actor_user_id,
        action=f"pos.accounting.{source_type}.posted", resource_type="accounting_journal",
        resource_id=str(journal.id),
        detail=f"source_type={source_type};source_id={source_id};debits={debit};credits={credit}",
    ))
    db.flush()
    return link


@router.get("/pos-mapping")
def get_pos_accounting_mapping(membership=Depends(active_membership),
                               db: Session = Depends(get_db)):
    require_permission(membership, "read")
    mapping = db.query(POSAccountingMapping).filter_by(
        organization_id=membership.organization_id
    ).first()
    return _mapping_dict(mapping)


@router.put("/pos-mapping")
def put_pos_accounting_mapping(payload: POSAccountingMappingIn,
                               membership=Depends(active_membership),
                               user=Depends(current_user), db: Session = Depends(get_db)):
    require_permission(membership, "manage")
    mapping_error = _mapping_error(db, membership.organization_id, payload.model_dump())
    if mapping_error:
        raise HTTPException(422, mapping_error)
    values = payload.model_dump()
    if bool(values.get("inventory_asset_account_id")) != bool(values.get("cogs_expense_account_id")):
        raise HTTPException(422, "Inventory asset and COGS accounts must be configured together")
    asset_id=values.get("inventory_asset_account_id")
    for field in ("cogs_expense_account_id","writeoff_expense_account_id",
                  "inventory_adjustment_account_id","inventory_in_transit_account_id"):
        if asset_id and values.get(field)==asset_id:
            raise HTTPException(422, f"Inventory asset account must differ from {field}")
    mapping = db.query(POSAccountingMapping).filter_by(
        organization_id=membership.organization_id
    ).with_for_update().first()
    if mapping is None:
        mapping = POSAccountingMapping(organization_id=membership.organization_id,
                                       updated_by=user.id, **payload.model_dump())
        db.add(mapping)
    else:
        for key, value in payload.model_dump().items():
            setattr(mapping, key, value)
        mapping.updated_by = user.id
    db.add(AuditEvent(
        organization_id=membership.organization_id, actor_user_id=user.id,
        action="pos.accounting.mapping.updated", resource_type="pos_accounting_mapping",
        resource_id=str(membership.organization_id), detail="POS ledger account mappings updated",
    ))
    db.commit()
    return _mapping_dict(mapping)


@router.get("/pos-integrations")
def list_pos_accounting_integrations(status: str | None = None,
                                     membership=Depends(active_membership),
                                     db: Session = Depends(get_db)):
    require_permission(membership, "read")
    query = db.query(POSAccountingLink).filter_by(organization_id=membership.organization_id)
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        query = query.filter(POSAccountingLink.branch_id.in_(allowed))
    if status:
        if status not in {"pending", "posted"}:
            raise HTTPException(422, "Status must be pending or posted")
        query = query.filter_by(status=status)
    rows = query.order_by(POSAccountingLink.id.desc()).limit(500).all()
    return [{"id": row.id, "source_type": row.source_type, "source_id": row.source_id,
             "branch_id": row.branch_id, "status": row.status, "journal_id": row.journal_id,
             "failure_reason": row.failure_reason, "posted_at": row.posted_at.isoformat() if row.posted_at else None}
            for row in rows]


@router.get("/pos-integrations/reconciliation")
def pos_accounting_reconciliation(branch_id: str | None = None,
                                 membership=Depends(active_membership), db: Session = Depends(get_db)):
    """Compare POS source records, bridge links and posted journal balances for this tenant."""
    from app.core.models import POSShift
    from app.core.pos_completion_models import POSDevice
    from app.core.models import AccountingJournal
    require_permission(membership, "read")
    allowed = branch_scope_ids(membership)
    if branch_id and allowed is not None and branch_id not in allowed:
        raise HTTPException(404, "POS reconciliation not found")
    sales_query = db.query(POSSale).filter_by(organization_id=membership.organization_id, status="posted")
    returns_query = db.query(POSReturn).filter_by(organization_id=membership.organization_id)
    links_query = db.query(POSAccountingLink).filter_by(organization_id=membership.organization_id)
    payments_query = db.query(POSPayment).join(POSSale, POSPayment.sale_id == POSSale.id).filter(
        POSPayment.organization_id == membership.organization_id, POSSale.organization_id == membership.organization_id
    )
    refunds_query = db.query(POSRefund).join(POSReturn, POSRefund.return_id == POSReturn.id).filter(
        POSRefund.organization_id == membership.organization_id, POSReturn.organization_id == membership.organization_id
    )
    if branch_id:
        sales_query = sales_query.filter(POSSale.branch_id == branch_id)
        returns_query = returns_query.filter(POSReturn.branch_id == branch_id)
        links_query = links_query.filter(POSAccountingLink.branch_id == branch_id)
        payments_query = payments_query.filter(POSSale.branch_id == branch_id)
        refunds_query = refunds_query.filter(POSReturn.branch_id == branch_id)
    elif allowed is not None:
        sales_query = sales_query.filter(POSSale.branch_id.in_(allowed or ["__none__"]))
        returns_query = returns_query.filter(POSReturn.branch_id.in_(allowed or ["__none__"]))
        links_query = links_query.filter(POSAccountingLink.branch_id.in_(allowed or ["__none__"]))
        payments_query = payments_query.filter(POSSale.branch_id.in_(allowed or ["__none__"]))
        refunds_query = refunds_query.filter(POSReturn.branch_id.in_(allowed or ["__none__"]))
    sales = sales_query.all()
    returns = returns_query.all()
    links = links_query.order_by(POSAccountingLink.id.desc()).all()
    sale_ids = {row.id for row in sales}
    return_ids = {row.id for row in returns}
    sale_links = {row.source_id: row for row in links if row.source_type == "sale" and row.source_id in sale_ids}
    return_links = {row.source_id: row for row in links if row.source_type == "return" and row.source_id in return_ids}
    missing_sales = sorted(sale_ids - set(sale_links))
    missing_returns = sorted(return_ids - set(return_links))
    pending_links = [row for row in links if row.status == "pending"]
    posted_links = [row for row in links if row.status == "posted"]
    journal_ids = {row.journal_id for row in posted_links if row.journal_id is not None}
    journals = db.query(AccountingJournal).filter(
        AccountingJournal.organization_id == membership.organization_id, AccountingJournal.id.in_(journal_ids or [-1])
    ).all()
    journal_map = {row.id: row for row in journals}
    line_totals = db.query(
        AccountingJournalLine.journal_id,
        func.coalesce(func.sum(AccountingJournalLine.debit), 0),
        func.coalesce(func.sum(AccountingJournalLine.credit), 0),
    ).filter(
        AccountingJournalLine.organization_id == membership.organization_id,
        AccountingJournalLine.journal_id.in_(journal_ids or [-1]),
    ).group_by(AccountingJournalLine.journal_id).all()
    totals_by_journal = {int(jid): (_money(debit), _money(credit)) for jid, debit, credit in line_totals}
    missing_journals = [row.id for row in posted_links if not row.journal_id or row.journal_id not in journal_map]
    unbalanced_journals = [
        {"journal_id": jid, "debits": str(totals_by_journal.get(jid, (ZERO, ZERO))[0]),
         "credits": str(totals_by_journal.get(jid, (ZERO, ZERO))[1])}
        for jid in journal_map if jid not in totals_by_journal or totals_by_journal[jid][0] != totals_by_journal[jid][1]
    ]
    unsettled = payments_query.filter(POSPayment.status == "unsettled").all()
    pending_refunds = refunds_query.filter(POSRefund.status == "pending").all()
    exceptions = []
    exceptions.extend({"type": "sale_missing_accounting_link", "source_id": ident} for ident in missing_sales[:100])
    exceptions.extend({"type": "return_missing_accounting_link", "source_id": ident} for ident in missing_returns[:100])
    exceptions.extend({"type": "accounting_link_pending", "source_type": row.source_type, "source_id": row.source_id, "reason": row.failure_reason} for row in pending_links[:100])
    exceptions.extend({"type": "posted_link_journal_missing", "link_id": ident} for ident in missing_journals[:100])
    exceptions.extend({"type": "journal_unbalanced", **row} for row in unbalanced_journals[:100])
    sales_total = _money(sum((Decimal(str(row.total_amount)) for row in sales), Decimal("0")))
    returns_total = _money(sum((Decimal(str(row.refund_total)) for row in returns), Decimal("0")))
    unsettled_total = _money(sum((Decimal(str(row.amount)) for row in unsettled), Decimal("0")))
    pending_refund_total = _money(sum((Decimal(str(row.amount)) for row in pending_refunds), Decimal("0")))
    return {
        "status": "reconciled" if not exceptions else "exceptions",
        "scope": {"organization_id": membership.organization_id, "branch_id": branch_id},
        "sales": {"count": len(sales), "total": str(sales_total), "missing_links": len(missing_sales),
                  "posted_links": sum(1 for row in sale_links.values() if row.status == "posted"),
                  "pending_links": sum(1 for row in sale_links.values() if row.status == "pending")},
        "returns": {"count": len(returns), "total": str(returns_total), "missing_links": len(missing_returns),
                    "posted_links": sum(1 for row in return_links.values() if row.status == "posted"),
                    "pending_links": sum(1 for row in return_links.values() if row.status == "pending")},
        "journals": {"posted_links": len(posted_links), "missing": len(missing_journals),
                     "unbalanced": len(unbalanced_journals), "balanced": len(posted_links) - len(missing_journals) - len(unbalanced_journals)},
        "tenders": {"unsettled_count": len(unsettled), "unsettled_total": str(unsettled_total)},
        "refunds": {"pending_count": len(pending_refunds), "pending_total": str(pending_refund_total)},
        "exceptions": exceptions[:500],
        "next_action": "Resolve pending accounting mappings and settlement evidence, then run backfill/post-pending and review this report again." if exceptions else "POS source links and posted journals are balanced for this scope.",
    }


@router.post("/pos-integrations/post-pending")
def post_pending_pos_accounting(membership=Depends(active_membership),
                                user=Depends(current_user), db: Session = Depends(get_db)):
    require_permission(membership, "manage")
    query = db.query(POSAccountingLink).filter_by(
        organization_id=membership.organization_id, status="pending"
    )
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        query = query.filter(POSAccountingLink.branch_id.in_(allowed))
    links = query.order_by(POSAccountingLink.id).limit(500).with_for_update().all()
    results = []
    for row in links:
        link = post_pos_source(db, membership.organization_id, row.branch_id,
                               row.source_type, row.source_id, user.id)
        results.append({"source_type": link.source_type, "source_id": link.source_id,
                        "status": link.status, "journal_id": link.journal_id,
                        "failure_reason": link.failure_reason})
    db.commit()
    return {"processed": len(results), "posted": sum(1 for item in results if item["status"] == "posted"),
            "pending": sum(1 for item in results if item["status"] == "pending"), "results": results}


@router.post("/pos-integrations/backfill")
def backfill_pos_accounting(membership=Depends(active_membership),
                            user=Depends(current_user), db: Session = Depends(get_db)):
    """Create missing bridge links and post legacy POS sources in bounded batches."""
    require_permission(membership, "manage")
    allowed = branch_scope_ids(membership)
    sale_query = db.query(POSSale).filter_by(
        organization_id=membership.organization_id, status="posted"
    ).filter(~POSSale.id.in_(
        db.query(POSAccountingLink.source_id).filter_by(
            organization_id=membership.organization_id, source_type="sale"
        )
    ))
    return_query = db.query(POSReturn).filter_by(
        organization_id=membership.organization_id
    ).filter(~POSReturn.id.in_(
        db.query(POSAccountingLink.source_id).filter_by(
            organization_id=membership.organization_id, source_type="return"
        )
    ))
    if allowed is not None:
        sale_query = sale_query.filter(POSSale.branch_id.in_(allowed))
        return_query = return_query.filter(POSReturn.branch_id.in_(allowed))
    sales = sale_query.order_by(POSSale.id).limit(500).all()
    remaining = max(0, 500 - len(sales))
    returns = return_query.order_by(POSReturn.id).limit(remaining).all()
    results = []
    for source in sales:
        link = post_pos_source(db, membership.organization_id, source.branch_id,
                               "sale", source.id, user.id)
        results.append({"source_type": "sale", "source_id": source.id,
                        "status": link.status, "journal_id": link.journal_id,
                        "failure_reason": link.failure_reason})
    for source in returns:
        link = post_pos_source(db, membership.organization_id, source.branch_id,
                               "return", source.id, user.id)
        results.append({"source_type": "return", "source_id": source.id,
                        "status": link.status, "journal_id": link.journal_id,
                        "failure_reason": link.failure_reason})
    db.commit()
    return {"processed": len(results), "posted": sum(1 for item in results if item["status"] == "posted"),
            "pending": sum(1 for item in results if item["status"] == "pending"), "results": results}
