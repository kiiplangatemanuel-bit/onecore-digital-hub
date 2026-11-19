"""Restaurant order settlement against fully paid, GL-posted POS sales."""
from decimal import Decimal, ROUND_HALF_UP

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import AccountingJournal, Organization, POSAccountingLink, POSPayment, POSSale, POSSaleLine, Record, User
from app.core.schemas import POSReturnIn
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.core.authorization import require_permission, can_access_branch
from app.api.industry_workflows import _assert_industry_branch

router = APIRouter(prefix="/api/v1/restaurant", tags=["restaurant POS integration"])


def _money(value):
    return Decimal(str(value or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _validate_menu_sale_items(db, membership, order, sale):
    """Revalidate the linked sale's amount, menu mapping, tenders and GL posting."""
    linked_sale_id = (order.data or {}).get("pos_sale_id")
    if linked_sale_id in (None, "") or str(linked_sale_id) != str(sale.id):
        raise HTTPException(409, "Restaurant order is not linked to this POS sale")
    _validated_paid_pos_sale(db, membership, order, sale.id)


def _validated_paid_pos_sale(db, membership, order, sale_id):
    sale = db.query(POSSale).filter_by(
        id=sale_id, organization_id=membership.organization_id,
    ).with_for_update().first()
    if not sale or sale.status != "posted" or sale.branch_id != order.branch_id:
        raise HTTPException(409, "POS sale must be posted in the same organization and branch")
    organization = db.query(Organization).filter_by(
        id=membership.organization_id, is_active=True,
    ).first()
    if not organization or sale.currency != organization.currency:
        raise HTTPException(409, "POS sale currency must match the organization accounting currency")
    data = order.data or {}
    try:
        order_total = _money(data.get("total_amount"))
    except Exception:
        raise HTTPException(422, "Restaurant order requires a valid total_amount before POS checkout")
    if order_total <= 0 or order_total != _money(sale.total_amount):
        raise HTTPException(409, "POS sale total does not match the restaurant order total")
    expected_items = {}
    for order_line in data.get("lines") or []:
        try:
            menu_id = int(order_line.get("menu_item_id"))
            quantity = Decimal(str(order_line.get("quantity")))
        except (AttributeError, TypeError, ValueError):
            raise HTTPException(422, "Restaurant order lines require menu_item_id and quantity for POS mapping")
        if quantity <= 0:
            raise HTTPException(422, "Restaurant order item quantities must be positive")
        menu = db.query(Record).filter_by(
            id=menu_id, organization_id=membership.organization_id,
            module_key="industry_operations", record_type="restaurant.menu",
            branch_id=order.branch_id,
        ).first()
        product_id = (menu.data or {}).get("pos_product_id") if menu else None
        try:
            product_id = int(product_id)
        except (TypeError, ValueError):
            raise HTTPException(409, f"Restaurant menu item {menu_id} has no valid POS product mapping")
        expected_items[product_id] = expected_items.get(product_id, Decimal("0")) + quantity
    sale_items = {}
    for sale_line in db.query(POSSaleLine).filter_by(
        organization_id=membership.organization_id, sale_id=sale.id,
    ).all():
        sale_items[sale_line.product_id] = sale_items.get(sale_line.product_id, Decimal("0")) + Decimal(str(sale_line.quantity))
    if expected_items != sale_items:
        raise HTTPException(409, "POS sale items or quantities do not match the restaurant menu order")
    payments = db.query(POSPayment).filter_by(
        organization_id=membership.organization_id, sale_id=sale.id,
    ).all()
    if not payments or any(payment.status == "unsettled" for payment in payments):
        raise HTTPException(409, "POS sale has missing or unsettled payment tenders")
    paid_total = _money(sum((Decimal(str(payment.amount)) for payment in payments), Decimal("0")))
    if paid_total != _money(sale.total_amount):
        raise HTTPException(409, "POS payment tenders do not reconcile to the sale total")
    link = db.query(POSAccountingLink).filter_by(
        organization_id=membership.organization_id, branch_id=order.branch_id,
        source_type="sale", source_id=sale.id,
    ).with_for_update().first()
    if not link or link.status != "posted" or not link.journal_id:
        raise HTTPException(409, "POS sale has not been reconciled to the general ledger")
    journal = db.query(AccountingJournal).filter_by(
        id=link.journal_id, organization_id=membership.organization_id, status="posted",
    ).first()
    if (not journal or journal.reference != f"POS-SALE:{sale.id}"
            or journal.branch_id != order.branch_id):
        raise HTTPException(409, "POS accounting journal is missing or its source reference or branch does not match")
    from app.core.models import AccountingJournalLine
    journal_lines = db.query(AccountingJournalLine).filter_by(
        organization_id=membership.organization_id, journal_id=journal.id,
    ).all()
    debit = _money(sum((Decimal(str(line.debit)) for line in journal_lines), Decimal("0")))
    credit = _money(sum((Decimal(str(line.credit)) for line in journal_lines), Decimal("0")))
    if (not journal_lines or debit <= 0 or debit != credit
            or any(line.branch_id != order.branch_id for line in journal_lines)
            or any((Decimal(str(line.debit)) > 0) == (Decimal(str(line.credit)) > 0)
                   for line in journal_lines)):
        raise HTTPException(409, "POS accounting journal lines do not reconcile to the restaurant branch or balanced ledger")
    expected_date = sale.created_at.date()
    if journal.entry_date.date() != expected_date:
        raise HTTPException(409, "POS accounting journal date does not match the source sale date")
    return sale, link


@router.get("/orders/{order_id}/accounting-reconciliation")
def reconcile_restaurant_order_accounting(
    order_id: int, membership=Depends(active_membership), db: Session=Depends(get_db),
):
    """Verify restaurant order, recipe consumption, POS tender and GL journal linkage."""
    require_permission(membership, "read")
    order = db.query(Record).filter_by(
        id=order_id, organization_id=membership.organization_id,
        module_key="industry_operations", record_type="restaurant.orders",
    ).first()
    if not order or (order.branch_id and not can_access_branch(membership, order.branch_id)):
        raise HTTPException(404, "Restaurant order not found")
    _assert_industry_branch(membership, order.branch_id)
    data = order.data or {}
    sale_id = data.get("pos_sale_id")
    if not sale_id:
        return {"order_id": order.id, "status": "unreconciled",
                "reconciled": False, "reason": "No POS sale is linked"}
    try:
        sale, link = _validated_paid_pos_sale(db, membership, order, int(sale_id))
        _validate_menu_sale_items(db, membership, order, sale)
    except HTTPException as exc:
        return {"order_id": order.id, "pos_sale_id": sale_id,
                "status": "exception", "reconciled": False, "reason": exc.detail}
    journal = db.query(AccountingJournal).filter_by(
        id=link.journal_id, organization_id=membership.organization_id,
    ).first()
    return {
        "order_id": order.id, "pos_sale_id": sale.id,
        "pos_accounting_journal_id": journal.id,
        "status": "reconciled", "reconciled": True,
        "currency": sale.currency, "total_amount": str(_money(sale.total_amount)),
        "payment_count": db.query(POSPayment).filter_by(
            organization_id=membership.organization_id, sale_id=sale.id,
        ).count(),
        "journal_reference": journal.reference,
    }


@router.post("/orders/{order_id}/pos-checkout")
def link_restaurant_order_pos_checkout(order_id: int, payload: dict = Body(...),
        membership=Depends(active_membership), user: User=Depends(current_user),
        db: Session=Depends(get_db)):
    require_permission(membership, "update")
    try:
        sale_id = int(payload.get("sale_id"))
    except (TypeError, ValueError):
        raise HTTPException(422, "A valid POS sale_id is required")
    order = db.query(Record).filter_by(
        id=order_id, organization_id=membership.organization_id,
        module_key="industry_operations", record_type="restaurant.orders",
    ).with_for_update().first()
    if not order or (order.branch_id and not can_access_branch(membership, order.branch_id)):
        raise HTTPException(404, "Restaurant order not found")
    _assert_industry_branch(membership, order.branch_id)
    if (order.data or {}).get("status") != "served":
        raise HTTPException(409, "Only a served restaurant order can be checked out")
    existing = (order.data or {}).get("pos_sale_id")
    if existing not in (None, "") and str(existing) != str(sale_id):
        raise HTTPException(409, "A POS sale is already linked to this restaurant order")
    sale, link = _validated_paid_pos_sale(db, membership, order, sale_id)
    other_orders = db.query(Record).filter_by(
        organization_id=membership.organization_id, module_key="industry_operations",
        record_type="restaurant.orders", branch_id=order.branch_id,
    ).with_for_update().all()
    if any(other.id != order.id and str((other.data or {}).get("pos_sale_id")) == str(sale.id)
           for other in other_orders):
        raise HTTPException(409, "POS sale is already allocated to another restaurant order")
    order.data = {**(order.data or {}), "pos_sale_id": sale.id,
                  "pos_accounting_journal_id": link.journal_id}
    from datetime import datetime, timezone
    order.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"order_id": order.id, "pos_sale_id": sale.id,
            "pos_accounting_journal_id": link.journal_id, "status": "reconciled"}



@router.post("/orders/{order_id}/returns", status_code=201)
def create_restaurant_order_return(
    order_id: int, payload: POSReturnIn,
    membership=Depends(active_membership), user: User=Depends(current_user),
    db: Session=Depends(get_db),
):
    """Route restaurant returns through the shared POS stock, refund and GL controls."""
    require_permission(membership, "manage")
    order = db.query(Record).filter_by(
        id=order_id, organization_id=membership.organization_id,
        module_key="industry_operations", record_type="restaurant.orders",
    ).with_for_update().first()
    if not order or (order.branch_id and not can_access_branch(membership, order.branch_id)):
        raise HTTPException(404, "Restaurant order not found")
    _assert_industry_branch(membership, order.branch_id)
    data = order.data or {}
    if data.get("status") != "settled" or not data.get("pos_sale_id"):
        raise HTTPException(409, "Only a settled restaurant order with reconciled POS checkout can be returned")
    sale, _ = _validated_paid_pos_sale(db, membership, order, int(data["pos_sale_id"]))
    _validate_menu_sale_items(db, membership, order, sale)
    from app.api.routes import create_pos_return
    result = create_pos_return(
        sale.id, payload, membership=membership, user=user, db=db,
    )
    return {**result, "restaurant_order_id": order.id,
            "refund_execution": "provider_required_for_mpesa"}
