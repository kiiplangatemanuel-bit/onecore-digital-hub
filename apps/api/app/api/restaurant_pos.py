"""Restaurant order settlement against fully paid, GL-posted POS sales."""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import AccountingAccount, AccountingJournal, AccountingJournalLine, AuditEvent, InventoryProduct, InventoryStockMovement, Organization, POSAccountingLink, POSPayment, POSSale, POSSaleLine, Record, User
from app.core.schemas import POSReturnIn
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.core.authorization import require_permission, can_access_branch
from app.api.industry_workflows import _assert_industry_branch\nfrom app.api.routes import _accounting_get_accounts, _accounting_make_journal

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
    ingredient_journal_id = data.get("ingredient_consumption_journal_id")
    ingredient_journal = db.query(AccountingJournal).filter_by(
        id=ingredient_journal_id, organization_id=membership.organization_id,
        status="posted", branch_id=order.branch_id,
        reference=f"RESTAURANT-INGREDIENT-CONSUMPTION:{order.id}",
    ).first() if ingredient_journal_id else None
    ingredient_movements = db.query(InventoryStockMovement).filter_by(
        organization_id=membership.organization_id, branch_id=order.branch_id,
        reference=f"restaurant-order:{order.id}", movement_type="issue",
    ).all()
    ingredient_cost = _money(data.get("ingredient_consumption_cost", "0"))
    ingredient_lines = db.query(AccountingJournalLine).filter_by(
        organization_id=membership.organization_id, journal_id=ingredient_journal.id,
    ).all() if ingredient_journal else []
    ingredient_debit = _money(sum((Decimal(str(line.debit)) for line in ingredient_lines), Decimal("0")))
    ingredient_credit = _money(sum((Decimal(str(line.credit)) for line in ingredient_lines), Decimal("0")))
    ingredients_reconciled = (
        bool(ingredient_movements) and ingredient_journal is not None
        and ingredient_debit == ingredient_cost and ingredient_credit == ingredient_cost
        and {line.account_id for line in ingredient_lines} == set(data.get("ingredient_consumption_account_ids") or [])
        and all(line.branch_id == order.branch_id for line in ingredient_lines)
    )
    return {
        "order_id": order.id, "pos_sale_id": sale.id,
        "pos_accounting_journal_id": journal.id,
        "ingredient_consumption": {
            "status": "reconciled" if ingredients_reconciled else "exception",
            "movement_count": len(ingredient_movements),
            "journal_id": ingredient_journal.id if ingredient_journal else None,
            "cost": str(ingredient_cost),
        },
        "status": "reconciled" if ingredients_reconciled else "exception",
        "reconciled": ingredients_reconciled,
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


@router.post("/orders/{order_id}/ingredient-consumption/posting")
def post_restaurant_ingredient_consumption(order_id: int, payload: dict = Body(...),
        membership=Depends(active_membership), user: User=Depends(current_user),
        db: Session=Depends(get_db)):
    """Post the cost of recipe-driven stock issues to COGS and inventory exactly once."""
    require_permission(membership, "manage")
    order = db.query(Record).filter_by(
        id=order_id, organization_id=membership.organization_id,
        module_key="industry_operations", record_type="restaurant.orders",
    ).with_for_update().first()
    if not order:
        raise HTTPException(404, "Restaurant order not found")
    _assert_industry_branch(membership, order.branch_id)
    data = dict(order.data or {})
    if data.get("status") not in {"submitted", "in_kitchen", "ready", "served", "settled"}:
        raise HTTPException(409, "Recipe stock must be issued before ingredient cost is posted")
    reference = f"restaurant-order:{order.id}"
    existing = db.query(AccountingJournal).filter_by(
        organization_id=membership.organization_id,
        reference=f"RESTAURANT-INGREDIENT-CONSUMPTION:{order.id}",
    ).first()
    if existing:
        if existing.status != "posted" or existing.branch_id != order.branch_id:
            raise HTTPException(409, "Existing ingredient-consumption journal conflicts with this order")
        data["ingredient_consumption_journal_id"] = existing.id
        order.data = data
        db.commit()
        return {"status": "already_posted", "order_id": order.id, "journal_id": existing.id}
    movements = db.query(InventoryStockMovement).filter_by(
        organization_id=membership.organization_id, branch_id=order.branch_id,
        reference=reference, movement_type="issue",
    ).all()
    if not movements:
        raise HTTPException(409, "No recipe ingredient stock issues were found for this order")
    totals = {}
    for movement in movements:
        if movement.quantity_delta >= 0:
            raise HTTPException(409, "Ingredient issue ledger contains a non-issue movement")
        totals[movement.product_id] = totals.get(movement.product_id, Decimal("0")) + abs(Decimal(str(movement.quantity_delta)))
    cost = Decimal("0.00")
    for product_id, quantity in totals.items():
        product = db.query(InventoryProduct).filter_by(
            id=product_id, organization_id=membership.organization_id, is_active=True,
        ).first()
        if not product:
            raise HTTPException(409, f"Ingredient product {product_id} is missing or inactive")
        cost += quantity * Decimal(str(product.cost_price))
    cost = _money(cost)
    if cost <= 0:
        raise HTTPException(409, "Ingredient cost must be positive before ledger posting")
    try:
        cogs_id, inventory_id = int(payload.get("cogs_account_id")), int(payload.get("inventory_account_id"))
    except (TypeError, ValueError):
        raise HTTPException(422, "Provide COGS and inventory asset account IDs")
    if cogs_id == inventory_id:
        raise HTTPException(422, "COGS and inventory accounts must be different")
    accounts = _accounting_get_accounts(db, membership.organization_id, {cogs_id, inventory_id})
    if accounts[cogs_id].account_type != "expense" or accounts[inventory_id].account_type != "asset":
        raise HTTPException(422, "Ingredient posting requires an expense COGS account and asset inventory account")
    sale_date = (order.created_at.date() if order.created_at else __import__("datetime").date.today())
    journal = _accounting_make_journal(
        db, membership, user, sale_date, f"RESTAURANT-INGREDIENT-CONSUMPTION:{order.id}",
        f"Restaurant recipe ingredient consumption for order {order.id}",
        [
            {"account_id": cogs_id, "description": "Restaurant ingredient consumption COGS", "debit": cost, "credit": Decimal("0")},
            {"account_id": inventory_id, "description": "Reduce restaurant ingredient inventory", "debit": Decimal("0"), "credit": cost},
        ], order.branch_id,
    )
    data["ingredient_consumption_journal_id"] = journal.id
    data["ingredient_consumption_cost"] = str(cost)
    data["ingredient_consumption_account_ids"] = [cogs_id, inventory_id]
    order.data = data
    db.add(AuditEvent(
        organization_id=membership.organization_id, actor_user_id=user.id,
        action="restaurant.ingredients.accounting_posted", resource_type="restaurant.order",
        resource_id=str(order.id), detail=f"journal_id={journal.id};cost={cost};movement_count={len(movements)}",
    ))
    db.commit()
    return {"status": "posted", "order_id": order.id, "journal_id": journal.id,
            "ingredient_cost": str(cost), "movement_count": len(movements)}


@router.post("/waste/{waste_id}/accounting-posting")
def post_restaurant_waste_accounting(waste_id: int, payload: dict = Body(...),
        membership=Depends(active_membership), user: User=Depends(current_user),
        db: Session=Depends(get_db)):
    """Post recorded ingredient waste as a stock issue and balanced expense journal."""
    require_permission(membership, "manage")
    waste = db.query(Record).filter_by(
        id=waste_id, organization_id=membership.organization_id,
        module_key="industry_operations", record_type="restaurant.waste",
    ).with_for_update().first()
    if not waste:
        raise HTTPException(404, "Restaurant waste record not found")
    _assert_industry_branch(membership, waste.branch_id)
    data = dict(waste.data or {})
    if data.get("status") != "recorded":
        raise HTTPException(409, "Waste must be reviewed and recorded before accounting")
    if data.get("accounting_journal_id"):
        journal = db.query(AccountingJournal).filter_by(
            id=data["accounting_journal_id"], organization_id=membership.organization_id,
            status="posted", branch_id=waste.branch_id,
        ).first()
        if not journal:
            raise HTTPException(409, "Existing waste journal link is invalid")
        return {"status": "already_posted", "waste_id": waste.id, "journal_id": journal.id}
    try:
        product_id = int(data.get("product_id"))
        quantity = Decimal(str(data.get("quantity")))
        warehouse_id = int(payload.get("warehouse_id")) if payload.get("warehouse_id") else None
        expense_id, inventory_id = int(payload.get("waste_expense_account_id")), int(payload.get("inventory_account_id"))
    except (TypeError, ValueError, InvalidOperation):
        raise HTTPException(422, "Waste requires product_id, quantity and valid accounting account IDs")
    if quantity <= 0 or expense_id == inventory_id:
        raise HTTPException(422, "Waste quantity must be positive and expense/inventory accounts distinct")
    product = db.query(InventoryProduct).filter_by(
        id=product_id, organization_id=membership.organization_id, is_active=True,
    ).with_for_update().first()
    if not product:
        raise HTTPException(409, "Waste ingredient product is missing or inactive")
    stock_query = db.query(InventoryStockMovement).filter_by(
        organization_id=membership.organization_id, product_id=product_id,
        branch_id=waste.branch_id, warehouse_id=warehouse_id,
    )
    on_hand = Decimal(str(sum((Decimal(str(m.quantity_delta)) for m in stock_query.all()), Decimal("0"))))
    if quantity > on_hand:
        raise HTTPException(409, f"Waste quantity exceeds available stock ({on_hand})")
    accounts = _accounting_get_accounts(db, membership.organization_id, {expense_id, inventory_id})
    if accounts[expense_id].account_type != "expense" or accounts[inventory_id].account_type != "asset":
        raise HTTPException(422, "Waste posting requires an expense account and an inventory asset account")
    key = f"restaurant-waste:{waste.id}"
    if db.query(InventoryStockMovement.id).filter_by(
        organization_id=membership.organization_id, idempotency_key=key,
    ).first():
        raise HTTPException(409, "Waste stock issue already exists without a valid journal link")
    cost = _money(quantity * Decimal(str(product.cost_price)))
    if cost <= 0:
        raise HTTPException(409, "Waste cost must be positive")
    db.add(InventoryStockMovement(
        organization_id=membership.organization_id, product_id=product_id,
        branch_id=waste.branch_id, warehouse_id=warehouse_id, quantity_delta=-quantity,
        movement_type="waste", reference=f"restaurant-waste:{waste.id}",
        idempotency_key=key, created_by=user.id,
    ))
    journal = _accounting_make_journal(
        db, membership, user, (waste.created_at.date() if waste.created_at else __import__("datetime").date.today()),
        f"RESTAURANT-WASTE:{waste.id}", f"Restaurant ingredient waste record {waste.id}",
        [
            {"account_id": expense_id, "description": "Restaurant ingredient waste expense", "debit": cost, "credit": Decimal("0")},
            {"account_id": inventory_id, "description": "Write off wasted restaurant ingredients", "debit": Decimal("0"), "credit": cost},
        ], waste.branch_id,
    )
    data.update(product_id=product_id, quantity=str(quantity), accounting_journal_id=journal.id,
                accounting_cost=str(cost), inventory_movement_id=key,
                accounting_account_ids=[expense_id, inventory_id])
    waste.data = data
    db.add(AuditEvent(
        organization_id=membership.organization_id, actor_user_id=user.id,
        action="restaurant.waste.accounting_posted", resource_type="restaurant.waste",
        resource_id=str(waste.id), detail=f"journal_id={journal.id};product_id={product_id};quantity={quantity};cost={cost}",
    ))
    db.commit()
    return {"status": "posted", "waste_id": waste.id, "journal_id": journal.id,
            "inventory_movement": key, "quantity": str(quantity), "cost": str(cost)}


@router.get("/waste/{waste_id}/accounting-reconciliation")
def reconcile_restaurant_waste_accounting(waste_id: int, membership=Depends(active_membership),
                                          db: Session=Depends(get_db)):
    require_permission(membership, "read")
    waste = db.query(Record).filter_by(
        id=waste_id, organization_id=membership.organization_id,
        module_key="industry_operations", record_type="restaurant.waste",
    ).first()
    if not waste:
        raise HTTPException(404, "Restaurant waste record not found")
    _assert_industry_branch(membership, waste.branch_id)
    data = waste.data or {}
    key = data.get("inventory_movement_id")
    movement = db.query(InventoryStockMovement).filter_by(
        organization_id=membership.organization_id, idempotency_key=key,
        reference=f"restaurant-waste:{waste.id}", movement_type="waste",
        branch_id=waste.branch_id,
    ).first() if key else None
    journal = db.query(AccountingJournal).filter_by(
        id=data.get("accounting_journal_id"), organization_id=membership.organization_id,
        reference=f"RESTAURANT-WASTE:{waste.id}", status="posted",
        branch_id=waste.branch_id,
    ).first() if data.get("accounting_journal_id") else None
    lines = db.query(AccountingJournalLine).filter_by(
        organization_id=membership.organization_id, journal_id=journal.id,
    ).all() if journal else []
    try:
        quantity = Decimal(str(data.get("quantity", "0")))
        product_id = int(data.get("product_id", 0))
    except (TypeError, ValueError, InvalidOperation):
        quantity, product_id = Decimal("0"), 0
    cost = _money(data.get("accounting_cost", "0"))
    debit = _money(sum((Decimal(str(line.debit)) for line in lines), Decimal("0")))
    credit = _money(sum((Decimal(str(line.credit)) for line in lines), Decimal("0")))
    valid = bool(
        movement and journal and movement.product_id == product_id
        and abs(Decimal(str(movement.quantity_delta))) == quantity
        and len(lines) == 2 and debit == cost and credit == cost and cost > 0
        and {line.account_id for line in lines} == set(data.get("accounting_account_ids") or [])
        and all(line.branch_id == waste.branch_id for line in lines)
    )
    return {
        "waste_id": waste.id, "status": "reconciled" if valid else "exception",
        "reconciled": valid, "inventory_movement_id": movement.id if movement else None,
        "journal_id": journal.id if journal else None, "quantity": str(quantity),
        "cost": str(cost), "issues": [] if valid else ["waste_stock_to_ledger_link_mismatch"],
    }
