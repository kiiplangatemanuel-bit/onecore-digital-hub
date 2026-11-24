"""Inventory completion APIs: warehouse logistics, reservations, batches, stocktakes, pricing and controls."""
from datetime import datetime, timedelta, timezone, date
import hmac
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation
from uuid import uuid4
from pydantic import BaseModel, Field, field_validator, model_validator
from fastapi import APIRouter, Depends, HTTPException, Query, Header
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.config import settings
from app.core.models import (User, Branch, InventoryProduct, InventoryStockMovement, AuditEvent, ProcurementRequisition, ProcurementRequisitionLine, AccountingAccount, AccountingJournal, AccountingJournalLine, POSAccountingMapping)
from app.core.inventory_models import (InventoryWarehouse, InventoryTransfer, InventoryTransferLine,
    InventoryReservation, InventoryBatch, InventoryStocktake, InventoryStocktakeLine,
    InventoryReorderRule, InventoryPriceList, InventoryPrice, InventoryReplenishmentRun,
    InventoryAdjustmentCostAllocation, InventoryTransferCostAllocation, InventoryCostAllocation)
from app.core.security import current_user
from app.core.tenancy import active_membership
from app.core.authorization import require_permission, branch_scope_ids, can_access_branch
from app.core.procurement_workflow_models import ProcurementLandedCost, ProcurementLandedCostAllocation

router = APIRouter(prefix="/api/v1/inventory", tags=["Inventory completion"])
Q3 = Decimal("0.001")
MONEY = Decimal("0.01")
MAX_COST_VALUE = Decimal("99999999999999.9999")
MAX_STOCK_QUANTITY = Decimal("999999999999999.999")


def dec(value):
    return Decimal(str(value))


def validate_inventory_quantity_precision(value: Decimal):
    if not value.is_finite() or value > MAX_STOCK_QUANTITY:
        raise ValueError("Inventory quantity exceeds the supported finite range")
    try:
        rounded = value.quantize(Q3)
    except InvalidOperation as exc:
        raise ValueError("Inventory quantity exceeds the supported precision") from exc
    if rounded != value:
        raise ValueError("Inventory quantities must use at most three decimal places")
    return value


def validate_inventory_cost_precision(value: Decimal):
    if not value.is_finite() or value > MAX_COST_VALUE:
        raise ValueError("Inventory unit cost exceeds the supported finite range")
    try:
        rounded = value.quantize(Decimal("0.0001"))
    except InvalidOperation as exc:
        raise ValueError("Inventory unit cost exceeds the supported precision") from exc
    if rounded != value:
        raise ValueError("Inventory unit cost must use at most four decimal places")
    return value


def audit(db, user, org, action, kind, ident, detail=""):
    db.add(AuditEvent(actor_user_id=user.id, organization_id=org, action=action,
                      resource_type=kind, resource_id=str(ident), detail=detail))


def get_warehouse(db, org, warehouse_id, membership=None):
    row = db.query(InventoryWarehouse).filter_by(id=warehouse_id, organization_id=org, is_active=True).first()
    if not row or (membership is not None and not can_access_branch(membership, row.branch_id)):
        raise HTTPException(404, "Warehouse not found")
    return row


def require_price_list_branch_scope(membership, branch_id):
    """Branch-scoped staff may manage only price lists assigned to their branch."""
    allowed = branch_scope_ids(membership)
    if branch_id is None:
        if allowed is not None:
            raise HTTPException(403, "Organization-wide price lists require organization-wide branch access")
        return
    if not can_access_branch(membership, branch_id):
        raise HTTPException(404, "Price list not found")


def stock_balance(db, org, product_id, warehouse):
    warehouse_count = db.query(InventoryWarehouse).filter_by(
        organization_id=org, branch_id=warehouse.branch_id, is_active=True).count()
    q = db.query(func.coalesce(func.sum(InventoryStockMovement.quantity_delta), 0)).filter(
        InventoryStockMovement.organization_id == org,
        InventoryStockMovement.product_id == product_id,
        InventoryStockMovement.branch_id == warehouse.branch_id)
    if warehouse_count == 1:
        q = q.filter((InventoryStockMovement.warehouse_id == warehouse.id) | (InventoryStockMovement.warehouse_id.is_(None)))
    else:
        q = q.filter(InventoryStockMovement.warehouse_id == warehouse.id)
    return dec(q.scalar() or 0)


def active_reserved(db, org, warehouse_id, product_id):
    now = datetime.now(timezone.utc)
    rows = db.query(InventoryReservation).filter_by(organization_id=org, warehouse_id=warehouse_id,
        product_id=product_id, status="active").all()
    total = Decimal("0")
    for row in rows:
        exp = row.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if exp > now:
            total += dec(row.quantity)
    return total


def warehouse_qty(db, org, warehouse, product_id):
    return stock_balance(db, org, product_id, warehouse)


class WarehouseIn(BaseModel):
    branch_id: str
    code: str = Field(min_length=2, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=2, max_length=180)


class TransferLineIn(BaseModel):
    product_id: int = Field(gt=0)
    quantity: Decimal = Field(gt=0, le=MAX_STOCK_QUANTITY)

    @field_validator("quantity")
    @classmethod
    def quantity_precision(cls, value):
        return validate_inventory_quantity_precision(value)


class TransferIn(BaseModel):
    source_warehouse_id: int = Field(gt=0)
    destination_warehouse_id: int = Field(gt=0)
    lines: list[TransferLineIn] = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def unique_product_lines(self):
        product_ids = [line.product_id for line in self.lines]
        if len(product_ids) != len(set(product_ids)):
            raise ValueError("Transfer lines must contain each product only once")
        return self


class DispatchIn(BaseModel):
    tracking_reference: str = Field(default="", max_length=120)


class ReservationIn(BaseModel):
    warehouse_id: int = Field(gt=0)
    product_id: int = Field(gt=0)
    source_type: str = Field(pattern=r"^(sales_order|pos_order)$")
    source_reference: str = Field(min_length=1, max_length=100)
    quantity: Decimal = Field(gt=0, le=MAX_STOCK_QUANTITY)
    expires_at: datetime
    idempotency_key: str = Field(min_length=8, max_length=100)

    @field_validator("quantity")
    @classmethod
    def quantity_precision(cls, value):
        return validate_inventory_quantity_precision(value)


class BatchReceiptIn(BaseModel):
    warehouse_id: int = Field(gt=0)
    product_id: int = Field(gt=0)
    lot_number: str = Field(default="", max_length=100)
    serial_number: str = Field(default="", max_length=100)
    expiry_date: date | None = None
    quantity: Decimal = Field(gt=0, le=MAX_STOCK_QUANTITY)
    unit_cost: Decimal = Field(ge=0, le=MAX_COST_VALUE)
    idempotency_key: str = Field(min_length=8, max_length=100)

    @field_validator("quantity")
    @classmethod
    def quantity_precision(cls, value):
        return validate_inventory_quantity_precision(value)

    @field_validator("unit_cost")
    @classmethod
    def unit_cost_precision(cls, value):
        return validate_inventory_cost_precision(value)

    @model_validator(mode="after")
    def validate_serial_quantity(self):
        if self.serial_number and self.quantity != Decimal("1"):
            raise ValueError("serialized inventory must have quantity exactly one")
        return self


class BatchIssueIn(BaseModel):
    warehouse_id: int = Field(gt=0)
    product_id: int = Field(gt=0)
    quantity: Decimal = Field(gt=0, le=MAX_STOCK_QUANTITY)
    method: str = Field(default="FEFO", pattern=r"^(FEFO|FIFO)$")
    idempotency_key: str = Field(min_length=8, max_length=100)

    @field_validator("quantity")
    @classmethod
    def quantity_precision(cls, value):
        return validate_inventory_quantity_precision(value)


class StocktakeLineIn(BaseModel):
    product_id: int = Field(gt=0)
    counted_quantity: Decimal = Field(ge=0, le=MAX_STOCK_QUANTITY)

    @field_validator("counted_quantity")
    @classmethod
    def quantity_precision(cls, value):
        return validate_inventory_quantity_precision(value)


class StocktakeIn(BaseModel):
    warehouse_id: int = Field(gt=0)
    note: str = Field(default="", max_length=500)
    lines: list[StocktakeLineIn] = Field(min_length=1, max_length=1000)


class ReplenishmentDraftIn(BaseModel):
    idempotency_key: str = Field(min_length=8, max_length=100)


class ReorderRuleIn(BaseModel):
    warehouse_id: int = Field(gt=0)
    product_id: int = Field(gt=0)
    minimum_quantity: Decimal = Field(ge=0, le=MAX_STOCK_QUANTITY)
    maximum_quantity: Decimal = Field(gt=0, le=MAX_STOCK_QUANTITY)
    lead_time_days: int = Field(default=7, ge=0, le=365)

    @field_validator("minimum_quantity", "maximum_quantity")
    @classmethod
    def quantity_precision(cls, value):
        return validate_inventory_quantity_precision(value)

    @model_validator(mode="after")
    def validate_range(self):
        if self.maximum_quantity < self.minimum_quantity:
            raise ValueError("maximum_quantity must be at least minimum_quantity")
        return self


class CostPriceIn(BaseModel):
    cost_price: Decimal = Field(ge=0, le=Decimal("99999999999999.9999"))


class BatchStatusIn(BaseModel):
    status: str = Field(pattern=r"^(damaged|expired|quarantined)$")
    reason: str = Field(min_length=3, max_length=300)


class PriceListIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    currency: str = Field(default="KES", pattern=r"^[A-Z]{3}$")
    branch_id: str | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None

    @model_validator(mode="after")
    def validate_window(self):
        if self.starts_at and self.starts_at.tzinfo is None:
            raise ValueError("starts_at must include a timezone")
        if self.ends_at and self.ends_at.tzinfo is None:
            raise ValueError("ends_at must include a timezone")
        if self.starts_at and self.ends_at and self.ends_at <= self.starts_at:
            raise ValueError("ends_at must follow starts_at")
        return self


class PriceIn(BaseModel):
    product_id: int = Field(gt=0)
    unit_price: Decimal = Field(ge=0)
    promotion_percent: Decimal = Field(default=Decimal("0"), ge=0, le=100)


@router.get("/warehouses")
def list_warehouses(membership=Depends(active_membership), db: Session=Depends(get_db)):
    require_permission(membership, "read")
    q=db.query(InventoryWarehouse).filter_by(organization_id=membership.organization_id,is_active=True)
    allowed=branch_scope_ids(membership)
    if allowed is not None: q=q.filter(InventoryWarehouse.branch_id.in_(allowed)) if allowed else q.filter(False)
    return [{"id":w.id,"branch_id":w.branch_id,"code":w.code,"name":w.name} for w in q.order_by(InventoryWarehouse.name).all()]


@router.post("/warehouses",status_code=201)
def create_warehouse(payload:WarehouseIn,membership=Depends(active_membership),user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(membership,"manage")
    branch=db.query(Branch).filter_by(id=payload.branch_id,organization_id=membership.organization_id,is_active=True).first()
    if not branch or not can_access_branch(membership,branch.id): raise HTTPException(404,"Branch not found")
    if db.query(InventoryWarehouse).filter_by(organization_id=membership.organization_id,code=payload.code).first():
        raise HTTPException(409,"Warehouse code already exists")
    row=InventoryWarehouse(organization_id=membership.organization_id,branch_id=branch.id,code=payload.code,name=payload.name)
    db.add(row);db.flush();audit(db,user,membership.organization_id,"inventory.warehouse.created","inventory_warehouse",row.id);db.commit()
    return {"id":row.id,"branch_id":row.branch_id,"code":row.code,"name":row.name}


def post_inventory_transfer_journal(db, organization_id, journal_number, reference, memo,
                                     entry_date, actor_user_id, lines):
    """Post a balanced transfer journal with explicit branch attribution per leg."""
    existing=db.query(AccountingJournal).filter_by(
        organization_id=organization_id,journal_number=journal_number).with_for_update().first()
    if existing:
        if existing.status!="posted" or existing.reference!=reference:
            raise HTTPException(409,"Existing inventory transfer journal conflicts with transfer")
        return existing
    account_ids={item[0] for item in lines}
    if len(account_ids)<2:
        raise HTTPException(409,"Inventory asset and in-transit accounts must be different")
    accounts=db.query(AccountingAccount).filter(
        AccountingAccount.organization_id==organization_id,
        AccountingAccount.id.in_(account_ids),
        AccountingAccount.is_active.is_(True),
        AccountingAccount.allow_posting.is_(True),
        AccountingAccount.account_type=="asset").all()
    if len(accounts)!=len(account_ids):
        raise HTTPException(409,"Transfer accounts must be active posting asset accounts in this organization")
    moment=datetime.combine(entry_date,datetime.min.time(),tzinfo=timezone.utc)
    closed=db.query(AccountingFiscalPeriod).filter(
        AccountingFiscalPeriod.organization_id==organization_id,
        AccountingFiscalPeriod.status=="closed",
        AccountingFiscalPeriod.start_date<=moment,
        AccountingFiscalPeriod.end_date>=moment).first()
    if closed:raise HTTPException(409,f"Transfer date falls in closed fiscal period {closed.code}")
    debit=sum((dec(item[2]) for item in lines),Decimal("0.00"))
    credit=sum((dec(item[3]) for item in lines),Decimal("0.00"))
    if debit<=0 or debit!=credit:raise HTTPException(409,"Inventory transfer journal must balance")
    journal=AccountingJournal(
        organization_id=organization_id,branch_id=lines[0][1],
        journal_number=journal_number,reference=reference,memo=memo,status="posted",
        entry_date=moment,created_by=actor_user_id,posted_by=actor_user_id,
        posted_at=datetime.now(timezone.utc))
    db.add(journal);db.flush()
    for account_id,branch_id,debit_amount,credit_amount,description in lines:
        db.add(AccountingJournalLine(
            organization_id=organization_id,journal_id=journal.id,account_id=account_id,
            branch_id=branch_id,debit=debit_amount,credit=credit_amount,description=description))
    db.flush()
    return journal


@router.post("/transfers",status_code=201)
def create_transfer(payload:TransferIn,membership=Depends(active_membership),user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(membership,"create")
    src=get_warehouse(db,membership.organization_id,payload.source_warehouse_id,membership)
    dst=get_warehouse(db,membership.organization_id,payload.destination_warehouse_id,membership)
    if src.id==dst.id: raise HTTPException(422,"Source and destination warehouses must differ")
    if len({x.product_id for x in payload.lines}) != len(payload.lines): raise HTTPException(422,"Duplicate products are not allowed")
    row=InventoryTransfer(organization_id=membership.organization_id,transfer_number=f"TR-{uuid4().hex[:12].upper()}",
        source_warehouse_id=src.id,destination_warehouse_id=dst.id,created_by=user.id)
    db.add(row);db.flush()
    for line in payload.lines:
        product=db.query(InventoryProduct).filter_by(id=line.product_id,organization_id=membership.organization_id,is_active=True).first()
        if not product: raise HTTPException(404,"Product not found")
        db.add(InventoryTransferLine(organization_id=membership.organization_id,transfer_id=row.id,product_id=line.product_id,quantity=line.quantity.quantize(Q3)))
    db.flush();audit(db,user,membership.organization_id,"inventory.transfer.created","inventory_transfer",row.id);db.commit()
    return {"id":row.id,"transfer_number":row.transfer_number,"status":row.status}


@router.post("/transfers/{transfer_id}/dispatch")
def dispatch_transfer(transfer_id:int,payload:DispatchIn,membership=Depends(active_membership),user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(membership,"manage")
    row=db.query(InventoryTransfer).filter_by(id=transfer_id,organization_id=membership.organization_id).with_for_update().first()
    if not row: raise HTTPException(404,"Transfer not found")
    if row.status!="draft": raise HTTPException(409,"Only draft transfers can be dispatched")
    src=get_warehouse(db,membership.organization_id,row.source_warehouse_id,membership)
    dst=get_warehouse(db,membership.organization_id,row.destination_warehouse_id,membership)
    lines=db.query(InventoryTransferLine).filter_by(transfer_id=row.id,organization_id=membership.organization_id).order_by(InventoryTransferLine.product_id.asc()).all()
    mapping=db.query(POSAccountingMapping).filter_by(organization_id=membership.organization_id).first()
    if not mapping or not mapping.inventory_asset_account_id or not mapping.inventory_in_transit_account_id:
        raise HTTPException(409,"Configure inventory asset and inventory in-transit accounts before dispatch")
    planned=[]
    for line in lines:
        product=db.query(InventoryProduct).filter_by(id=line.product_id,organization_id=membership.organization_id).with_for_update().first()
        if not product: raise HTTPException(404,"Product not found")
        available=warehouse_qty(db,membership.organization_id,src,line.product_id)-active_reserved(db,membership.organization_id,src.id,line.product_id)
        if available < dec(line.quantity): raise HTTPException(409,f"Insufficient available stock for product {line.product_id}")
        batches=db.query(InventoryBatch).filter(
            InventoryBatch.organization_id==membership.organization_id,
            InventoryBatch.warehouse_id==src.id,InventoryBatch.product_id==line.product_id,
            InventoryBatch.status=="available",InventoryBatch.quantity_on_hand>0
        ).order_by(InventoryBatch.created_at,InventoryBatch.id).with_for_update().all()
        remaining=dec(line.quantity)
        for batch in batches:
            take=min(remaining,dec(batch.quantity_on_hand))
            if take<=0:continue
            unit_cost=dec(batch.unit_cost)
            if batch.serial_number and (take!=Decimal("1") or dec(batch.quantity_on_hand)!=Decimal("1")):
                raise HTTPException(409,f"Serialized batch {batch.id} must be transferred as one complete unit")
            amount=(take*unit_cost).quantize(MONEY,rounding=ROUND_HALF_UP)
            if amount<=0:raise HTTPException(409,f"Transfer batch {batch.id} has no positive evidenced carrying value")
            planned.append((line,batch,take,unit_cost,amount))
            remaining-=take
            if remaining==0:break
        if remaining>0:raise HTTPException(409,f"Insufficient costed batch quantity for product {line.product_id}")
    total=sum((x[4] for x in planned),Decimal("0.00"))
    journal=post_inventory_transfer_journal(db,membership.organization_id,
        f"INV-TRANSFER-OUT-{row.id}",f"INV-TRANSFER:DISPATCH:{row.id}",
        f"Move inventory transfer {row.transfer_number} into transit",
        datetime.now(timezone.utc).date(),user.id,[
            (mapping.inventory_in_transit_account_id,src.branch_id,total,Decimal("0.00"),"Inventory in transit"),
            (mapping.inventory_asset_account_id,src.branch_id,Decimal("0.00"),total,"Inventory dispatched")])
    for index,(line,batch,quantity,unit_cost,amount) in enumerate(planned):
        batch.quantity_on_hand=dec(batch.quantity_on_hand)-quantity
        db.add(InventoryTransferCostAllocation(
            organization_id=membership.organization_id,transfer_id=row.id,transfer_line_id=line.id,
            source_batch_id=batch.id,quantity=quantity,unit_cost=unit_cost,cost_amount=amount,
            dispatch_journal_id=journal.id,status="in_transit",
            idempotency_key=f"transfer:{row.id}:line:{line.id}:batch:{batch.id}:{index}"))
    for line in lines:
        db.add(InventoryStockMovement(organization_id=membership.organization_id,product_id=line.product_id,branch_id=src.branch_id,warehouse_id=src.id,
            quantity_delta=-dec(line.quantity),movement_type="transfer_out",reference=row.transfer_number,
            idempotency_key=f"transfer-{row.id}-{line.product_id}-out",created_by=user.id))
    row.status="in_transit";row.tracking_reference=payload.tracking_reference;row.dispatched_at=datetime.now(timezone.utc)
    audit(db,user,membership.organization_id,"inventory.transfer.dispatched","inventory_transfer",row.id,
        f"cost={total};journal_id={journal.id}")
    db.commit()
    return {"id":row.id,"status":row.status,"tracking_reference":row.tracking_reference,
            "carrying_value":str(total),"journal_id":journal.id}


@router.post("/transfers/{transfer_id}/receive")
def receive_transfer(transfer_id:int,membership=Depends(active_membership),user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(membership,"manage")
    row=db.query(InventoryTransfer).filter_by(id=transfer_id,organization_id=membership.organization_id).with_for_update().first()
    if not row: raise HTTPException(404,"Transfer not found")
    if row.status!="in_transit": raise HTTPException(409,"Only dispatched transfers can be received")
    src=get_warehouse(db,membership.organization_id,row.source_warehouse_id,membership)
    dst=get_warehouse(db,membership.organization_id,row.destination_warehouse_id,membership)
    lines=db.query(InventoryTransferLine).filter_by(transfer_id=row.id,organization_id=membership.organization_id).order_by(InventoryTransferLine.product_id.asc()).all()
    for line in lines:
        product=db.query(InventoryProduct).filter_by(
            id=line.product_id,organization_id=membership.organization_id,is_active=True
        ).with_for_update().first()
        if not product: raise HTTPException(404,"Product not found")
    allocations=db.query(InventoryTransferCostAllocation).filter_by(
        organization_id=membership.organization_id,transfer_id=row.id,status="in_transit"
    ).order_by(InventoryTransferCostAllocation.id).with_for_update().all()
    if not allocations:raise HTTPException(409,"Transfer has no persisted in-transit batch cost allocations")
    mapping=db.query(POSAccountingMapping).filter_by(organization_id=membership.organization_id).first()
    if not mapping or not mapping.inventory_asset_account_id or not mapping.inventory_in_transit_account_id:
        raise HTTPException(409,"Inventory asset and in-transit accounts must remain configured through receipt")
    total=sum((dec(x.cost_amount) for x in allocations),Decimal("0.00"))
    journal=post_inventory_transfer_journal(db,membership.organization_id,
        f"INV-TRANSFER-IN-{row.id}",f"INV-TRANSFER:RECEIPT:{row.id}",
        f"Receive inventory transfer {row.transfer_number}",
        datetime.now(timezone.utc).date(),user.id,[
            (mapping.inventory_asset_account_id,dst.branch_id,total,Decimal("0.00"),"Inventory received at destination"),
            (mapping.inventory_in_transit_account_id,src.branch_id,Decimal("0.00"),total,"Clear inventory in transit")])
    for allocation in allocations:
        source_batch=db.query(InventoryBatch).filter_by(
            id=allocation.source_batch_id,organization_id=membership.organization_id
        ).with_for_update().first()
        if not source_batch:raise HTTPException(409,"Original transfer batch is missing")
        remaining_source=dec(source_batch.quantity_on_hand)
        if remaining_source==0:
            source_batch.warehouse_id=dst.id
            source_batch.quantity_on_hand=dec(allocation.quantity)
            source_batch.status="available"
            destination_batch=source_batch
        else:
            destination_batch=InventoryBatch(
                organization_id=membership.organization_id,warehouse_id=dst.id,
                product_id=source_batch.product_id,lot_number=source_batch.lot_number,
                expiry_date=source_batch.expiry_date,quantity_on_hand=dec(allocation.quantity),
                unit_cost=dec(allocation.unit_cost),status="available")
            db.add(destination_batch);db.flush()
        allocation.destination_batch_id=destination_batch.id
        allocation.receipt_journal_id=journal.id
        allocation.status="received"
    for line in lines:
        db.add(InventoryStockMovement(organization_id=membership.organization_id,product_id=line.product_id,branch_id=dst.branch_id,warehouse_id=dst.id,
            quantity_delta=dec(line.quantity),movement_type="transfer_in",reference=row.transfer_number,
            idempotency_key=f"transfer-{row.id}-{line.product_id}-in",created_by=user.id))
    row.status="received";row.received_at=datetime.now(timezone.utc)
    audit(db,user,membership.organization_id,"inventory.transfer.received","inventory_transfer",row.id,
        f"cost={total};journal_id={journal.id}")
    db.commit()
    return {"id":row.id,"status":row.status,"received_at":row.received_at.isoformat(),
            "carrying_value":str(total),"journal_id":journal.id}


@router.get("/transfers")
def list_transfers(membership=Depends(active_membership),db:Session=Depends(get_db)):
    require_permission(membership,"read")
    rows=db.query(InventoryTransfer).filter_by(organization_id=membership.organization_id).order_by(InventoryTransfer.id.desc()).limit(500).all()
    visible=[]
    for x in rows:
        source=db.query(InventoryWarehouse).filter_by(id=x.source_warehouse_id,organization_id=membership.organization_id).first()
        destination=db.query(InventoryWarehouse).filter_by(id=x.destination_warehouse_id,organization_id=membership.organization_id).first()
        if source and destination and can_access_branch(membership,source.branch_id) and can_access_branch(membership,destination.branch_id):
            visible.append({"id":x.id,"transfer_number":x.transfer_number,"status":x.status,"tracking_reference":x.tracking_reference,
                "source_warehouse_id":x.source_warehouse_id,"destination_warehouse_id":x.destination_warehouse_id})
    return visible


@router.post("/reservations",status_code=201)
def reserve_stock(payload:ReservationIn,membership=Depends(active_membership),user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(membership,"create")
    wh=get_warehouse(db,membership.organization_id,payload.warehouse_id,membership)
    if payload.expires_at.tzinfo is None: raise HTTPException(422,"expires_at must include a timezone")
    if payload.expires_at<=datetime.now(timezone.utc): raise HTTPException(422,"Reservation expiry must be in the future")
    # Lock the tenant-owned product before checking idempotency or available stock.
    # PostgreSQL serializes every reservation for this SKU on this row; rechecking
    # after acquiring the lock prevents a concurrent replay from surfacing as a
    # unique-constraint 500.
    product=db.query(InventoryProduct).filter_by(id=payload.product_id,organization_id=membership.organization_id,is_active=True).with_for_update().first()
    if not product: raise HTTPException(404,"Product not found")
    duplicate=db.query(InventoryReservation).filter_by(organization_id=membership.organization_id,idempotency_key=payload.idempotency_key).first()
    if duplicate:
        old_expiry=duplicate.expires_at if duplicate.expires_at.tzinfo else duplicate.expires_at.replace(tzinfo=timezone.utc)
        new_expiry=payload.expires_at.astimezone(timezone.utc)
        if (duplicate.product_id,duplicate.warehouse_id,duplicate.quantity,duplicate.source_type,duplicate.source_reference)!=(payload.product_id,wh.id,payload.quantity,payload.source_type,payload.source_reference) or old_expiry!=new_expiry:
            raise HTTPException(409,"Idempotency key reused with different reservation")
        return {"id":duplicate.id,"status":duplicate.status}
    available=warehouse_qty(db,membership.organization_id,wh,payload.product_id)-active_reserved(db,membership.organization_id,wh.id,payload.product_id)
    if available < payload.quantity: raise HTTPException(409,"Insufficient available stock")
    row=InventoryReservation(organization_id=membership.organization_id,warehouse_id=wh.id,product_id=payload.product_id,
        source_type=payload.source_type,source_reference=payload.source_reference,quantity=payload.quantity.quantize(Q3),
        status="active",idempotency_key=payload.idempotency_key,expires_at=payload.expires_at,created_by=user.id)
    db.add(row);db.flush();audit(db,user,membership.organization_id,"inventory.stock.reserved","inventory_reservation",row.id)
    try:
        db.commit()
    except IntegrityError:
        # A duplicate idempotency key can still race across different product
        # locks. Resolve the winner deterministically instead of leaking a 500.
        db.rollback()
        duplicate=db.query(InventoryReservation).filter_by(
            organization_id=membership.organization_id,
            idempotency_key=payload.idempotency_key,
        ).first()
        if duplicate:
            old_expiry=duplicate.expires_at if duplicate.expires_at.tzinfo else duplicate.expires_at.replace(tzinfo=timezone.utc)
            new_expiry=payload.expires_at.astimezone(timezone.utc)
            if (duplicate.product_id,duplicate.warehouse_id,duplicate.quantity,duplicate.source_type,duplicate.source_reference)!=(payload.product_id,wh.id,payload.quantity,payload.source_type,payload.source_reference) or old_expiry!=new_expiry:
                raise HTTPException(409,"Idempotency key reused with different reservation")
            return {"id":duplicate.id,"status":duplicate.status}
        raise HTTPException(409,"Reservation conflicted with another inventory transaction; retry safely")
    return {"id":row.id,"status":row.status,"quantity":str(row.quantity),"expires_at":row.expires_at.isoformat()}


@router.post("/reservations/{reservation_id}/consume")
def consume_reservation(reservation_id:int,membership=Depends(active_membership),user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(membership,"create")
    row=db.query(InventoryReservation).filter_by(id=reservation_id,organization_id=membership.organization_id).with_for_update().first()
    if not row: raise HTTPException(404,"Reservation not found")
    if row.status=="consumed": return {"id":row.id,"status":"consumed"}
    if row.status!="active": raise HTTPException(409,"Reservation is not active")
    expiry=row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=timezone.utc)
    if expiry<=datetime.now(timezone.utc):
        row.status="expired";db.commit();raise HTTPException(409,"Reservation has expired")
    wh=get_warehouse(db,membership.organization_id,row.warehouse_id,membership)
    product=db.query(InventoryProduct).filter_by(id=row.product_id,organization_id=membership.organization_id).with_for_update().first()
    if not product: raise HTTPException(404,"Product not found")
    remaining=dec(row.quantity)
    batches=db.query(InventoryBatch).filter(InventoryBatch.organization_id==membership.organization_id,
        InventoryBatch.warehouse_id==wh.id,InventoryBatch.product_id==row.product_id,
        InventoryBatch.status=="available",InventoryBatch.quantity_on_hand>0).order_by(
        InventoryBatch.expiry_date.asc().nullslast(),InventoryBatch.created_at.asc()).with_for_update().all()
    for batch in batches:
        exp=batch.expiry_date
        if exp and (exp if exp.tzinfo else exp.replace(tzinfo=timezone.utc))<datetime.now(timezone.utc): continue
        take=min(dec(batch.quantity_on_hand),remaining)
        batch.quantity_on_hand=dec(batch.quantity_on_hand)-take
        remaining-=take
        if remaining<=0: break
    if remaining>0 and batches: raise HTTPException(409,"Insufficient eligible batch quantity to fulfil reservation")
    db.add(InventoryStockMovement(organization_id=membership.organization_id,product_id=row.product_id,
        branch_id=wh.branch_id,warehouse_id=wh.id,quantity_delta=-dec(row.quantity),
        movement_type="reservation_consume",reference=f"reservation:{row.id}",
        idempotency_key=f"reservation-{row.id}-consume",created_by=user.id))
    row.status="consumed"
    audit(db,user,membership.organization_id,"inventory.stock.reservation_consumed","inventory_reservation",row.id)
    db.commit()
    return {"id":row.id,"status":row.status,"quantity":str(row.quantity)}


@router.post("/reservations/{reservation_id}/release")
def release_reservation(reservation_id:int,membership=Depends(active_membership),user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(membership,"manage")
    row=db.query(InventoryReservation).filter_by(id=reservation_id,organization_id=membership.organization_id).with_for_update().first()
    if not row: raise HTTPException(404,"Reservation not found")
    if row.status!="active": return {"id":row.id,"status":row.status}
    row.status="released";audit(db,user,membership.organization_id,"inventory.stock.reservation_released","inventory_reservation",row.id);db.commit()
    return {"id":row.id,"status":row.status}


@router.post("/reservations/expire")
def expire_reservations(membership=Depends(active_membership),user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(membership,"manage")
    q=db.query(InventoryReservation).join(InventoryWarehouse,InventoryWarehouse.id==InventoryReservation.warehouse_id).filter(InventoryReservation.organization_id==membership.organization_id,InventoryReservation.status=="active")
    allowed=branch_scope_ids(membership)
    if allowed is not None: q=q.filter(InventoryWarehouse.branch_id.in_(allowed)) if allowed else q.filter(False)
    rows=q.all()
    now=datetime.now(timezone.utc);count=0
    for row in rows:
        exp=row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=timezone.utc)
        if exp<=now: row.status="expired";count+=1
    audit(db,user,membership.organization_id,"inventory.reservations.expired","inventory_reservation","batch",str(count));db.commit()
    return {"expired_count":count}


@router.get("/reservations")
def list_reservations(membership=Depends(active_membership),db:Session=Depends(get_db)):
    require_permission(membership,"read")
    q=db.query(InventoryReservation).join(InventoryWarehouse,InventoryWarehouse.id==InventoryReservation.warehouse_id).filter(InventoryReservation.organization_id==membership.organization_id)
    allowed=branch_scope_ids(membership)
    if allowed is not None: q=q.filter(InventoryWarehouse.branch_id.in_(allowed)) if allowed else q.filter(False)
    rows=q.order_by(InventoryReservation.id.desc()).limit(1000).all()
    return [{"id":x.id,"warehouse_id":x.warehouse_id,"product_id":x.product_id,"source_type":x.source_type,
        "source_reference":x.source_reference,"quantity":str(x.quantity),"status":x.status,"expires_at":x.expires_at.isoformat()} for x in rows]


@router.post("/batches/receive",status_code=201)
def receive_batch(payload:BatchReceiptIn,membership=Depends(active_membership),user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(membership,"create")
    wh=get_warehouse(db,membership.organization_id,payload.warehouse_id,membership)
    product=db.query(InventoryProduct).filter_by(id=payload.product_id,organization_id=membership.organization_id,is_active=True).first()
    if not product: raise HTTPException(404,"Product not found")
    if payload.expiry_date and payload.expiry_date<date.today(): raise HTTPException(422,"Cannot receive an already expired batch")
    if payload.serial_number and payload.quantity!=Decimal("1"): raise HTTPException(422,"A serialized unit must have quantity one")
    if payload.serial_number and db.query(InventoryBatch).filter_by(organization_id=membership.organization_id,serial_number=payload.serial_number).first():
        raise HTTPException(409,"Serial number already exists")
    existing=db.query(InventoryStockMovement).filter_by(organization_id=membership.organization_id,idempotency_key=payload.idempotency_key).first()
    if existing:
        if existing.product_id!=payload.product_id or existing.warehouse_id!=wh.id or existing.quantity_delta!=payload.quantity.quantize(Q3) or existing.movement_type!="batch_receipt":
            raise HTTPException(409,"Receipt idempotency key reused with different content")
        batch_id=existing.reference.split(":",1)[1] if existing.reference.startswith("batch:") else None
        return {"id":int(batch_id) if batch_id and batch_id.isdigit() else None,"status":"already_applied","movement_id":existing.id}
    row=InventoryBatch(organization_id=membership.organization_id,warehouse_id=wh.id,product_id=product.id,lot_number=payload.lot_number,
        serial_number=payload.serial_number or None,expiry_date=datetime.combine(payload.expiry_date,datetime.max.time(),tzinfo=timezone.utc) if payload.expiry_date else None,
        quantity_on_hand=payload.quantity.quantize(Q3),unit_cost=payload.unit_cost,status="available")
    db.add(row);db.flush()
    db.add(InventoryStockMovement(organization_id=membership.organization_id,product_id=product.id,branch_id=wh.branch_id,warehouse_id=wh.id,
        quantity_delta=payload.quantity.quantize(Q3),movement_type="batch_receipt",reference=f"batch:{row.id}",
        idempotency_key=payload.idempotency_key,created_by=user.id))
    audit(db,user,membership.organization_id,"inventory.batch.received","inventory_batch",row.id);db.commit()
    return {"id":row.id,"product_id":row.product_id,"quantity":str(row.quantity_on_hand),"status":row.status}


@router.post("/batches/issue")
def issue_batches(payload:BatchIssueIn,membership=Depends(active_membership),user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(membership,"create")
    wh=get_warehouse(db,membership.organization_id,payload.warehouse_id,membership)
    product=db.query(InventoryProduct).filter_by(id=payload.product_id,organization_id=membership.organization_id,is_active=True).with_for_update().first()
    if not product: raise HTTPException(404,"Product not found")
    dup=db.query(InventoryStockMovement).filter_by(organization_id=membership.organization_id,idempotency_key=payload.idempotency_key).first()
    if dup:
        if dup.product_id!=payload.product_id or dup.warehouse_id!=wh.id or dup.quantity_delta!=-payload.quantity.quantize(Q3) or dup.movement_type!="batch_issue" or dup.reference!=f"{payload.method} issue":
            raise HTTPException(409,"Issue idempotency key reused with different content")
        return {"status":"already_applied","movement_id":dup.id}
    available=warehouse_qty(db,membership.organization_id,wh,payload.product_id)-active_reserved(db,membership.organization_id,wh.id,payload.product_id)
    if available<payload.quantity: raise HTTPException(409,"Insufficient unreserved stock")
    today=datetime.now(timezone.utc)
    q=db.query(InventoryBatch).filter(InventoryBatch.organization_id==membership.organization_id,
        InventoryBatch.warehouse_id==wh.id,InventoryBatch.product_id==payload.product_id,
        InventoryBatch.status=="available",InventoryBatch.quantity_on_hand>0)
    q=q.filter((InventoryBatch.expiry_date.is_(None)) | (InventoryBatch.expiry_date>=datetime.combine(today.date(),datetime.min.time(),tzinfo=timezone.utc)))
    q=q.order_by(InventoryBatch.expiry_date.asc().nullslast(),InventoryBatch.created_at.asc()) if payload.method=="FEFO" else q.order_by(InventoryBatch.created_at.asc())
    batches=q.with_for_update().all();remaining=payload.quantity
    for batch in batches:
        take=min(dec(batch.quantity_on_hand),remaining)
        if take>0: batch.quantity_on_hand=(dec(batch.quantity_on_hand)-take).quantize(Q3);remaining-=take
        if remaining<=0: break
    if remaining>0: raise HTTPException(409,"Insufficient eligible batch stock")
    db.add(InventoryStockMovement(organization_id=membership.organization_id,product_id=payload.product_id,branch_id=wh.branch_id,warehouse_id=wh.id,
        quantity_delta=-payload.quantity.quantize(Q3),movement_type="batch_issue",reference=f"{payload.method} issue",
        idempotency_key=payload.idempotency_key,created_by=user.id))
    audit(db,user,membership.organization_id,"inventory.batch.issued","inventory_product",payload.product_id,f"method:{payload.method};quantity:{payload.quantity}")
    db.commit()
    return {"status":"issued","quantity":str(payload.quantity.quantize(Q3)),"method":payload.method}


@router.post("/batches/{batch_id}/quarantine")
def quarantine_batch(batch_id:int,reason:str=Query(min_length=3,max_length=300),membership=Depends(active_membership),user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(membership,"manage")
    candidate=db.query(InventoryBatch).filter_by(id=batch_id,organization_id=membership.organization_id).first()
    if not candidate: raise HTTPException(404,"Batch not found")
    product=db.query(InventoryProduct).filter_by(
        id=candidate.product_id,organization_id=membership.organization_id
    ).with_for_update().first()
    if not product: raise HTTPException(404,"Batch not found")
    # Keep the global inventory lock order product -> batch, matching stock issue
    # and reservation operations and avoiding a batch/product lock inversion.
    row=db.query(InventoryBatch).filter_by(id=batch_id,organization_id=membership.organization_id).with_for_update().first()
    if not row: raise HTTPException(404,"Batch not found")
    if row.status!="available": raise HTTPException(409,"Only available batches can be quarantined")
    wh=get_warehouse(db,membership.organization_id,row.warehouse_id,membership)
    if dec(row.quantity_on_hand)>0:
        db.add(InventoryStockMovement(organization_id=membership.organization_id,product_id=row.product_id,
            branch_id=wh.branch_id,warehouse_id=wh.id,quantity_delta=-dec(row.quantity_on_hand),
            movement_type="batch_disposition",reference=f"batch:{row.id}:quarantined",
            idempotency_key=f"batch-{row.id}-disposition",created_by=user.id))
    row.status="quarantined";audit(db,user,membership.organization_id,"inventory.batch.quarantined","inventory_batch",row.id,reason);db.commit()
    return {"id":row.id,"status":row.status}


def post_inventory_adjustment_journal(db, organization_id, branch_id, reference, entry_date,
                                     debit_account_id, credit_account_id, amount, actor_user_id, memo):
    """Post a balanced, idempotent inventory valuation adjustment in the caller transaction."""
    amount = dec(amount).quantize(MONEY, rounding=ROUND_HALF_UP)
    if debit_account_id == credit_account_id:
        raise HTTPException(409, "Inventory adjustment accounts must be different")
    if amount <= 0:
        raise HTTPException(409, "Inventory adjustment value must be positive")
    if debit_account_id == credit_account_id:
        raise HTTPException(409, "Inventory adjustment accounts must be different")
    existing = db.query(AccountingJournal).filter_by(
        organization_id=organization_id, reference=reference
    ).with_for_update().first()
    if existing:
        if existing.status != "posted" or existing.branch_id != branch_id:
            raise HTTPException(409, "Existing inventory adjustment journal conflicts with source")
        return existing
    accounts = db.query(AccountingAccount).filter(
        AccountingAccount.organization_id == organization_id,
        AccountingAccount.id.in_([debit_account_id, credit_account_id]),
        AccountingAccount.is_active.is_(True), AccountingAccount.allow_posting.is_(True),
    ).all()
    if len(accounts) != 2:
        raise HTTPException(409, "Inventory adjustment accounts must be active posting accounts in this organization")
    moment = datetime.combine(entry_date, datetime.min.time(), tzinfo=timezone.utc)
    closed = db.query(AccountingFiscalPeriod).filter(
        AccountingFiscalPeriod.organization_id == organization_id,
        AccountingFiscalPeriod.status == "closed",
        AccountingFiscalPeriod.start_date <= moment,
        AccountingFiscalPeriod.end_date >= moment,
    ).first()
    if closed:
        raise HTTPException(409, f"Inventory adjustment date falls in closed fiscal period {closed.code}")
    journal = AccountingJournal(
        organization_id=organization_id, branch_id=branch_id,
        journal_number=f"INV-{reference[-24:].replace(':', '-')}",
        reference=reference, memo=memo, status="posted", entry_date=moment,
        created_by=actor_user_id, posted_by=actor_user_id, posted_at=datetime.now(timezone.utc),
    )
    db.add(journal)
    db.flush()
    db.add_all([
        AccountingJournalLine(organization_id=organization_id, journal_id=journal.id,
            account_id=debit_account_id, branch_id=branch_id, description=memo,
            debit=amount, credit=Decimal("0.00")),
        AccountingJournalLine(organization_id=organization_id, journal_id=journal.id,
            account_id=credit_account_id, branch_id=branch_id, description=memo,
            debit=Decimal("0.00"), credit=amount),
    ])
    db.flush()
    return journal


@router.patch("/batches/{batch_id}/status")
def update_batch_status(batch_id:int,payload:BatchStatusIn,membership=Depends(active_membership),user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(membership,"manage")
    candidate=db.query(InventoryBatch).filter_by(id=batch_id,organization_id=membership.organization_id).first()
    if not candidate: raise HTTPException(404,"Batch not found")
    product=db.query(InventoryProduct).filter_by(
        id=candidate.product_id,organization_id=membership.organization_id
    ).with_for_update().first()
    if not product: raise HTTPException(404,"Batch not found")
    row=db.query(InventoryBatch).filter_by(id=batch_id,organization_id=membership.organization_id).with_for_update().first()
    if not row: raise HTTPException(404,"Batch not found")
    if row.status not in ("available","quarantined"): raise HTTPException(409,"Only available or quarantined batches can be dispositioned")
    if payload.status=="expired":
        if not row.expiry_date: raise HTTPException(422,"An expiry date is required before marking a batch expired")
        exp=row.expiry_date if row.expiry_date.tzinfo else row.expiry_date.replace(tzinfo=timezone.utc)
        if exp>=datetime.combine(datetime.now(timezone.utc).date(),datetime.min.time(),tzinfo=timezone.utc): raise HTTPException(422,"Batch has not reached the day after its expiry date")
    if row.status in ("available","quarantined") and payload.status in ("damaged","expired","quarantined") and dec(row.quantity_on_hand)>0:
        wh=get_warehouse(db,membership.organization_id,row.warehouse_id,membership)
        quantity=dec(row.quantity_on_hand)
        if payload.status in ("damaged","expired"):
            mapping=db.query(POSAccountingMapping).filter_by(organization_id=membership.organization_id).first()
            if not mapping or not mapping.inventory_asset_account_id or not mapping.writeoff_expense_account_id:
                raise HTTPException(409,"Configure inventory asset and write-off expense accounts before writing off stock")
            amount=(quantity*dec(row.unit_cost)).quantize(MONEY,rounding=ROUND_HALF_UP)
            if amount>0:
                journal=post_inventory_adjustment_journal(
                    db,membership.organization_id,wh.branch_id,f"INV-WRITEOFF:{row.id}",
                    datetime.now(timezone.utc).date(),mapping.writeoff_expense_account_id,
                    mapping.inventory_asset_account_id,amount,user.id,
                    f"Inventory write-off batch {row.id}: {payload.reason}")
                db.add(InventoryAdjustmentCostAllocation(
                    organization_id=membership.organization_id,branch_id=wh.branch_id,
                    batch_id=row.id,product_id=row.product_id,adjustment_type="writeoff",
                    quantity=quantity,unit_cost=dec(row.unit_cost),cost_amount=amount,
                    journal_id=journal.id,idempotency_key=f"batch-writeoff:{row.id}"))
            row.quantity_on_hand=Decimal("0")
        # Quarantined stock remains in the physical inventory ledger while it is
        # excluded from sale/issue. A later write-off must therefore remove it
        # from the ledger too; limiting this movement to previously-available
        # batches leaves quarantined write-offs as phantom on-hand stock.
        if payload.status in ("damaged", "expired"):
            db.add(InventoryStockMovement(organization_id=membership.organization_id,product_id=row.product_id,
                branch_id=wh.branch_id,warehouse_id=wh.id,quantity_delta=-quantity,
                movement_type="batch_disposition",reference=f"batch:{row.id}:{payload.status}",
                idempotency_key=f"batch-{row.id}-disposition",created_by=user.id))
    row.status=payload.status
    audit(db,user,membership.organization_id,"inventory.batch.dispositioned","inventory_batch",row.id,payload.reason)
    db.commit()
    return {"id":row.id,"status":row.status}


@router.get("/batches")
def list_batches(product_id:int|None=None,warehouse_id:int|None=None,membership=Depends(active_membership),db:Session=Depends(get_db)):
    require_permission(membership,"read")
    q=db.query(InventoryBatch).join(InventoryWarehouse,InventoryWarehouse.id==InventoryBatch.warehouse_id).filter(InventoryBatch.organization_id==membership.organization_id)
    allowed=branch_scope_ids(membership)
    if allowed is not None: q=q.filter(InventoryWarehouse.branch_id.in_(allowed)) if allowed else q.filter(False)
    if product_id:q=q.filter(InventoryBatch.product_id==product_id)
    if warehouse_id:
        wh=get_warehouse(db,membership.organization_id,warehouse_id,membership);q=q.filter(InventoryBatch.warehouse_id==wh.id)
    rows=q.order_by(InventoryBatch.expiry_date.asc().nullslast(),InventoryBatch.id).limit(2000).all()
    return [{"id":x.id,"warehouse_id":x.warehouse_id,"product_id":x.product_id,"lot_number":x.lot_number,"serial_number":x.serial_number,
        "expiry_date":x.expiry_date.date().isoformat() if x.expiry_date else None,"quantity_on_hand":str(x.quantity_on_hand),
        "unit_cost":str(x.unit_cost),"status":x.status} for x in rows]


@router.post("/stocktakes",status_code=201)
def create_stocktake(payload:StocktakeIn,membership=Depends(active_membership),user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(membership,"manage")
    wh=get_warehouse(db,membership.organization_id,payload.warehouse_id,membership)
    if len({x.product_id for x in payload.lines})!=len(payload.lines):raise HTTPException(422,"Duplicate stocktake products")
    row=InventoryStocktake(organization_id=membership.organization_id,warehouse_id=wh.id,status="pending_approval",note=payload.note,created_by=user.id)
    db.add(row);db.flush()
    for item in payload.lines:
        if not db.query(InventoryProduct).filter_by(id=item.product_id,organization_id=membership.organization_id).first():raise HTTPException(404,"Product not found")
        expected=warehouse_qty(db,membership.organization_id,wh,item.product_id)
        db.add(InventoryStocktakeLine(organization_id=membership.organization_id,stocktake_id=row.id,product_id=item.product_id,
            expected_quantity=expected,counted_quantity=item.counted_quantity.quantize(Q3)))
    audit(db,user,membership.organization_id,"inventory.stocktake.created","inventory_stocktake",row.id);db.commit()
    return {"id":row.id,"status":row.status}


@router.post("/stocktakes/{stocktake_id}/approve")
def approve_stocktake(stocktake_id:int,membership=Depends(active_membership),user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(membership,"manage")
    row=db.query(InventoryStocktake).filter_by(id=stocktake_id,organization_id=membership.organization_id).with_for_update().first()
    if not row:raise HTTPException(404,"Stocktake not found")
    if row.status!="pending_approval":raise HTTPException(409,"Stocktake is not awaiting approval")
    if row.created_by==user.id:raise HTTPException(403,"Maker cannot approve own stocktake")
    wh=get_warehouse(db,membership.organization_id,row.warehouse_id,membership)
    lines=db.query(InventoryStocktakeLine).filter_by(
        organization_id=membership.organization_id,stocktake_id=row.id
    ).order_by(InventoryStocktakeLine.product_id).all()
    mapping=db.query(POSAccountingMapping).filter_by(organization_id=membership.organization_id).first()
    pending_adjustments=[]
    for line in lines:
        product=db.query(InventoryProduct).filter_by(
            id=line.product_id,organization_id=membership.organization_id
        ).with_for_update().first()
        if not product: raise HTTPException(404,"Stocktake product not found")
        current_quantity=warehouse_qty(db,membership.organization_id,wh,line.product_id)
        if current_quantity != dec(line.expected_quantity):
            raise HTTPException(409,f"Stock changed after count for product {line.product_id}; recount before approval")
        reserved_quantity=active_reserved(db,membership.organization_id,wh.id,line.product_id)
        if dec(line.counted_quantity)<reserved_quantity:
            raise HTTPException(409,f"Counted stock for product {line.product_id} is below active reservations")
        delta=dec(line.counted_quantity)-dec(line.expected_quantity)
        if not delta:
            continue
        if not mapping or not mapping.inventory_asset_account_id or not mapping.inventory_adjustment_account_id:
            raise HTTPException(409,"Configure inventory asset and inventory adjustment accounts before approving stocktake variances")
        batches=db.query(InventoryBatch).filter(
            InventoryBatch.organization_id==membership.organization_id,
            InventoryBatch.warehouse_id==wh.id,InventoryBatch.product_id==line.product_id,
            InventoryBatch.status=="available",InventoryBatch.quantity_on_hand>0,
        ).order_by(InventoryBatch.created_at,InventoryBatch.id).with_for_update().all()
        if delta>0:
            quantity=sum((dec(batch.quantity_on_hand) for batch in batches),Decimal("0"))
            if quantity<=0:
                raise HTTPException(409,f"Cannot value stocktake gain for product {line.product_id}: no costed batch evidence exists")
            total_value=sum((dec(batch.quantity_on_hand)*dec(batch.unit_cost) for batch in batches),Decimal("0"))
            unit_cost=(total_value/quantity).quantize(Decimal("0.0001"),rounding=ROUND_HALF_UP)
            amount=(delta*unit_cost).quantize(MONEY,rounding=ROUND_HALF_UP)
            if amount<=0:
                raise HTTPException(409,f"Stocktake gain for product {line.product_id} has no positive evidenced carrying value")
            gain_batch=InventoryBatch(
                organization_id=membership.organization_id,warehouse_id=wh.id,product_id=line.product_id,
                lot_number=f"ST-{row.id}-{line.product_id}",quantity_on_hand=delta,
                unit_cost=unit_cost,status="available")
            db.add(gain_batch);db.flush()
            pending_adjustments.append((line,"stocktake_gain",gain_batch,delta,unit_cost,amount,
                mapping.inventory_asset_account_id,mapping.inventory_adjustment_account_id))
        else:
            remaining=abs(delta)
            allocations=[]
            for batch in batches:
                take=min(remaining,dec(batch.quantity_on_hand))
                if take<=0:continue
                unit_cost=dec(batch.unit_cost)
                amount=(take*unit_cost).quantize(MONEY,rounding=ROUND_HALF_UP)
                batch.quantity_on_hand=dec(batch.quantity_on_hand)-take
                allocations.append((batch,take,unit_cost,amount))
                remaining-=take
                if remaining==0:break
            if remaining>0:
                raise HTTPException(409,f"Insufficient costed batch quantity for stocktake loss on product {line.product_id}")
            total_amount=sum((item[3] for item in allocations),Decimal("0.00"))
            if total_amount<=0:
                raise HTTPException(409,f"Stocktake loss for product {line.product_id} has no positive evidenced carrying value")
            for batch,take,unit_cost,amount in allocations:
                pending_adjustments.append((line,"stocktake_loss",batch,take,unit_cost,amount,
                    mapping.inventory_adjustment_account_id,mapping.inventory_asset_account_id))
        db.add(InventoryStockMovement(organization_id=membership.organization_id,product_id=line.product_id,
            branch_id=wh.branch_id,warehouse_id=wh.id,quantity_delta=delta,movement_type="stocktake_adjustment",
            reference=f"stocktake:{row.id}",idempotency_key=f"stocktake-{row.id}-{line.product_id}",created_by=user.id))
    # Each line is journalled independently so gains and losses retain their proper direction.
    by_line={}
    for item in pending_adjustments:
        by_line.setdefault(item[0].id,[]).append(item)
    for stocktake_line_id,items in by_line.items():
        first=items[0]
        amount=sum((x[5] for x in items),Decimal("0.00"))
        journal=post_inventory_adjustment_journal(
            db,membership.organization_id,wh.branch_id,
            f"INV-STOCKTAKE:{row.id}:LINE:{stocktake_line_id}",
            datetime.now(timezone.utc).date(),first[6],first[7],amount,user.id,
            f"Stocktake {row.id} valuation adjustment for product {first[0].product_id}")
        for line,kind,batch,quantity,unit_cost,cost,_,_ in items:
            db.add(InventoryAdjustmentCostAllocation(
                organization_id=membership.organization_id,branch_id=wh.branch_id,
                stocktake_id=row.id,batch_id=batch.id,product_id=line.product_id,
                adjustment_type=kind,quantity=quantity,unit_cost=unit_cost,cost_amount=cost,
                journal_id=journal.id,idempotency_key=f"stocktake:{row.id}:line:{line.id}:batch:{batch.id}:{kind}"))
    row.status="approved";row.approved_by=user.id;row.approved_at=datetime.now(timezone.utc)
    audit(db,user,membership.organization_id,"inventory.stocktake.approved","inventory_stocktake",row.id)
    db.commit()
    return {"id":row.id,"status":row.status,"adjustment_journals":len(by_line)}


@router.get("/stocktakes")
def list_stocktakes(membership=Depends(active_membership),db:Session=Depends(get_db)):
    require_permission(membership,"read")
    q=db.query(InventoryStocktake).join(InventoryWarehouse,InventoryWarehouse.id==InventoryStocktake.warehouse_id).filter(InventoryStocktake.organization_id==membership.organization_id)
    allowed=branch_scope_ids(membership)
    if allowed is not None: q=q.filter(InventoryWarehouse.branch_id.in_(allowed)) if allowed else q.filter(False)
    rows=q.order_by(InventoryStocktake.id.desc()).limit(500).all()
    return [{"id":x.id,"warehouse_id":x.warehouse_id,"status":x.status,"note":x.note,"created_at":x.created_at.isoformat()} for x in rows]


@router.put("/reorder-rules",status_code=201)
def upsert_reorder_rule(payload:ReorderRuleIn,membership=Depends(active_membership),user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(membership,"manage")
    if payload.maximum_quantity<payload.minimum_quantity:raise HTTPException(422,"Maximum quantity must be at least minimum quantity")
    wh=get_warehouse(db,membership.organization_id,payload.warehouse_id,membership)
    if not db.query(InventoryProduct).filter_by(id=payload.product_id,organization_id=membership.organization_id).first():raise HTTPException(404,"Product not found")
    row=db.query(InventoryReorderRule).filter_by(organization_id=membership.organization_id,warehouse_id=wh.id,product_id=payload.product_id).first()
    if not row:row=InventoryReorderRule(organization_id=membership.organization_id,warehouse_id=wh.id,product_id=payload.product_id);db.add(row)
    row.minimum_quantity=payload.minimum_quantity;row.maximum_quantity=payload.maximum_quantity;row.lead_time_days=payload.lead_time_days;row.is_active=True
    audit(db,user,membership.organization_id,"inventory.reorder_rule.updated","inventory_reorder_rule",row.id or "new");db.commit()
    return {"id":row.id,"minimum_quantity":str(row.minimum_quantity),"maximum_quantity":str(row.maximum_quantity)}


@router.get("/replenishment")
def replenishment(membership=Depends(active_membership),db:Session=Depends(get_db)):
    require_permission(membership,"read")
    rules=db.query(InventoryReorderRule).join(InventoryWarehouse,InventoryWarehouse.id==InventoryReorderRule.warehouse_id).filter(InventoryReorderRule.organization_id==membership.organization_id,InventoryReorderRule.is_active==True).all()
    allowed=branch_scope_ids(membership)
    if allowed is not None: rules=[r for r in rules if db.query(InventoryWarehouse).filter_by(id=r.warehouse_id).first() and db.query(InventoryWarehouse).filter_by(id=r.warehouse_id).first().branch_id in allowed]
    result=[]
    for rule in rules:
        wh=get_warehouse(db,membership.organization_id,rule.warehouse_id,membership)
        if allowed is not None and wh.branch_id not in allowed: continue
        on_hand=warehouse_qty(db,membership.organization_id,wh,rule.product_id)
        reserved=active_reserved(db,membership.organization_id,wh.id,rule.product_id)
        available=on_hand-reserved
        if available<=dec(rule.minimum_quantity):
            suggested=max(Decimal("0"),dec(rule.maximum_quantity)-available).quantize(Q3)
            product=db.query(InventoryProduct).filter_by(id=rule.product_id,organization_id=membership.organization_id).first()
            result.append({"warehouse_id":wh.id,"product_id":rule.product_id,"sku":product.sku if product else "",
                "name":product.name if product else "","on_hand":str(on_hand),"reserved":str(reserved),
                "available":str(available),"suggested_order_quantity":str(suggested),"lead_time_days":rule.lead_time_days})
    return result


@router.post("/replenishment/draft-requisitions",status_code=201)
def create_replenishment_requisitions(payload:ReplenishmentDraftIn,membership=Depends(active_membership),user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(membership,"create")
    existing=db.query(InventoryReplenishmentRun).filter_by(
        organization_id=membership.organization_id,idempotency_key=payload.idempotency_key).all()
    if existing:
        return {"status":"already_created","requisitions":[{"branch_id":x.branch_id,"requisition_id":x.requisition_id} for x in existing]}
    suggestions=replenishment(membership,db)
    grouped={}
    for item in suggestions:
        wh=get_warehouse(db,membership.organization_id,item["warehouse_id"],membership)
        branch_lines=grouped.setdefault(wh.branch_id,{})
        branch_lines[item["product_id"]]=branch_lines.get(item["product_id"],Decimal("0"))+dec(item["suggested_order_quantity"])
    if not grouped:
        return {"status":"no_replenishment_required","requisitions":[]}
    created=[]
    for branch_id,lines in grouped.items():
        requisition=ProcurementRequisition(organization_id=membership.organization_id,branch_id=branch_id,
            requisition_number=f"IR-{uuid4().hex[:12].upper()}",status="draft",
            justification="Automatically generated from inventory reorder rules; review quantities before submission.",
            requested_by=user.id)
        db.add(requisition);db.flush()
        for product_id,quantity in lines.items():
            if quantity>0:
                db.add(ProcurementRequisitionLine(organization_id=membership.organization_id,requisition_id=requisition.id,
                    product_id=product_id,quantity_requested=quantity.quantize(Q3)))
        db.add(InventoryReplenishmentRun(organization_id=membership.organization_id,branch_id=branch_id,
            idempotency_key=payload.idempotency_key,requisition_id=requisition.id))
        created.append({"branch_id":branch_id,"requisition_id":requisition.id,"status":"draft"})
        audit(db,user,membership.organization_id,"inventory.replenishment.requisition_created","procurement_requisition",requisition.id)
    db.commit()
    return {"status":"draft_requisitions_created","requisitions":created}


@router.get("/forecast")
def demand_forecast(days:int=Query(default=30,ge=7,le=365),membership=Depends(active_membership),db:Session=Depends(get_db)):
    require_permission(membership,"read")
    cutoff=datetime.now(timezone.utc)-timedelta(days=days)
    products=db.query(InventoryProduct).filter_by(organization_id=membership.organization_id,is_active=True).all()
    result=[]
    allowed=branch_scope_ids(membership)
    for product in products:
        issue_query=db.query(func.coalesce(func.sum(-InventoryStockMovement.quantity_delta),0)).filter(
            InventoryStockMovement.organization_id==membership.organization_id,InventoryStockMovement.product_id==product.id,
            InventoryStockMovement.quantity_delta<0,InventoryStockMovement.movement_type.in_(["issue","batch_issue","pos_sale","sale"]),InventoryStockMovement.created_at>=cutoff)
        if allowed is not None: issue_query=issue_query.filter(InventoryStockMovement.branch_id.in_(allowed)) if allowed else issue_query.filter(False)
        issues=issue_query.scalar()
        daily=dec(issues or 0)/Decimal(days)
        result.append({"product_id":product.id,"sku":product.sku,"name":product.name,"historical_daily_demand":str(daily.quantize(Q3)),
            "forecast_next_30_days":str((daily*Decimal(30)).quantize(Q3)),"method":"simple_moving_average"})
    return result


@router.post("/price-lists",status_code=201)
def create_price_list(payload:PriceListIn,membership=Depends(active_membership),user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(membership,"manage")
    if payload.starts_at and payload.ends_at and payload.ends_at<=payload.starts_at:raise HTTPException(422,"Price list end must follow start")
    require_price_list_branch_scope(membership, payload.branch_id)
    if payload.branch_id:
        branch=db.query(Branch).filter_by(id=payload.branch_id,organization_id=membership.organization_id,is_active=True).first()
        if not branch:raise HTTPException(404,"Branch not found")
    row=InventoryPriceList(organization_id=membership.organization_id,**payload.model_dump())
    db.add(row);db.flush();audit(db,user,membership.organization_id,"inventory.price_list.created","inventory_price_list",row.id);db.commit()
    return {"id":row.id,"name":row.name,"currency":row.currency,"branch_id":row.branch_id}


@router.put("/price-lists/{price_list_id}/prices",status_code=201)
def set_price(price_list_id:int,payload:PriceIn,membership=Depends(active_membership),user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(membership,"manage")
    pl=db.query(InventoryPriceList).filter_by(id=price_list_id,organization_id=membership.organization_id,is_active=True).first()
    if not pl:raise HTTPException(404,"Price list not found")
    require_price_list_branch_scope(membership, pl.branch_id)
    if pl.branch_id is not None and not db.query(Branch).filter_by(
        id=pl.branch_id, organization_id=membership.organization_id, is_active=True
    ).first():raise HTTPException(404,"Price list not found")
    if not db.query(InventoryProduct).filter_by(id=payload.product_id,organization_id=membership.organization_id).first():raise HTTPException(404,"Product not found")
    row=db.query(InventoryPrice).filter_by(organization_id=membership.organization_id,price_list_id=pl.id,product_id=payload.product_id).first()
    if not row:row=InventoryPrice(organization_id=membership.organization_id,price_list_id=pl.id,product_id=payload.product_id);db.add(row)
    row.unit_price=payload.unit_price.quantize(MONEY,rounding=ROUND_HALF_UP);row.promotion_percent=payload.promotion_percent
    audit(db,user,membership.organization_id,"inventory.price.updated","inventory_price",row.id or "new");db.commit()
    return {"id":row.id,"unit_price":str(row.unit_price),"promotion_percent":str(row.promotion_percent)}


@router.get("/price-lists")
def list_price_lists(branch_id:str|None=None,membership=Depends(active_membership),db:Session=Depends(get_db)):
    require_permission(membership,"read")
    now=datetime.now(timezone.utc)
    q=db.query(InventoryPriceList).filter_by(organization_id=membership.organization_id,is_active=True).filter(
        (InventoryPriceList.starts_at==None)|(InventoryPriceList.starts_at<=now),
        (InventoryPriceList.ends_at==None)|(InventoryPriceList.ends_at>now))
    allowed=branch_scope_ids(membership)
    if branch_id:
        if not can_access_branch(membership,branch_id):raise HTTPException(404,"Price list not found")
        q=q.filter((InventoryPriceList.branch_id==None)|(InventoryPriceList.branch_id==branch_id))
    elif allowed is not None:
        q=q.filter((InventoryPriceList.branch_id==None)|(InventoryPriceList.branch_id.in_(allowed))) if allowed else q.filter(InventoryPriceList.branch_id==None)
    return [{"id":p.id,"name":p.name,"currency":p.currency,"branch_id":p.branch_id,"starts_at":p.starts_at.isoformat() if p.starts_at else None,
        "ends_at":p.ends_at.isoformat() if p.ends_at else None} for p in q.all()]


@router.patch("/products/{product_id}/cost-price")
def update_product_cost_price(product_id:int,payload:CostPriceIn,membership=Depends(active_membership),user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(membership,"manage")
    product=db.query(InventoryProduct).filter_by(id=product_id,organization_id=membership.organization_id,is_active=True).with_for_update().first()
    if not product: raise HTTPException(404,"Product not found")
    previous=dec(product.cost_price)
    product.cost_price=payload.cost_price.quantize(Decimal("0.0001"),rounding=ROUND_HALF_UP)
    audit(db,user,membership.organization_id,"inventory.product.cost_price.updated","inventory_product",product.id,
        f"previous:{previous};new:{product.cost_price}")
    db.commit()
    return {"id":product.id,"sku":product.sku,"cost_price":str(product.cost_price)}


@router.get("/valuation/reconciliation")
def inventory_valuation_reconciliation(
    membership=Depends(active_membership), db: Session=Depends(get_db)
):
    """Read-only quantity -> batch valuation -> posted GL control reconciliation."""
    require_permission(membership, "read")
    organization_id = membership.organization_id
    allowed = branch_scope_ids(membership)

    warehouse_query = db.query(InventoryWarehouse).filter_by(
        organization_id=organization_id, is_active=True
    )
    if allowed is not None:
        warehouse_query = warehouse_query.filter(
            InventoryWarehouse.branch_id.in_(allowed)
        ) if allowed else warehouse_query.filter(False)
    warehouses = warehouse_query.all()
    warehouse_ids = [row.id for row in warehouses]
    branch_ids = sorted({row.branch_id for row in warehouses})
    if not warehouse_ids:
        return {
            "organization_id": organization_id, "currency": "KES",
            "quantity_reconciled": True, "valuation_reconciled": None,
            "movement_quantity": "0.000", "batch_quantity": "0.000",
            "batch_value": "0.00", "gl_inventory_balance": None,
            "difference": None, "status": "no_visible_warehouses",
            "products": [],
        }

    movement_rows = db.query(
        InventoryStockMovement.product_id,
        func.coalesce(func.sum(InventoryStockMovement.quantity_delta), 0),
    ).filter(
        InventoryStockMovement.organization_id == organization_id,
        InventoryStockMovement.warehouse_id.in_(warehouse_ids),
    ).group_by(InventoryStockMovement.product_id).all()
    movement_qty = {int(pid): dec(qty or 0) for pid, qty in movement_rows}

    batch_rows = db.query(
        InventoryBatch.product_id,
        func.coalesce(func.sum(InventoryBatch.quantity_on_hand), 0),
    ).filter(
        InventoryBatch.organization_id == organization_id,
        InventoryBatch.warehouse_id.in_(warehouse_ids),
        # Quarantine is a quality hold, not a disposal. It remains physically
        # on hand and must reconcile to the append-only stock movement ledger.
        InventoryBatch.status.in_(["available", "quarantined"]),
    ).group_by(InventoryBatch.product_id).all()
    batch_qty = {int(pid): dec(qty or 0) for pid, qty in batch_rows}
    value_rows = db.query(
        InventoryBatch.product_id,
        func.coalesce(func.sum(InventoryBatch.quantity_on_hand * InventoryBatch.unit_cost), 0),
    ).filter(
        InventoryBatch.organization_id == organization_id,
        InventoryBatch.warehouse_id.in_(warehouse_ids),
        InventoryBatch.status.in_(["available", "quarantined"]),
    ).group_by(InventoryBatch.product_id).all()
    # Capitalized landed cost remains part of the inventory asset until the
    # associated receipt quantity is consumed. Use the same remaining-quantity
    # proration as the valuation and POS COGS paths so the GL control does not
    # report a false variance after freight/duty/other landed costs are posted.
    landed_value_rows = db.query(
        InventoryBatch.product_id,
        func.coalesce(func.sum(
            ProcurementLandedCostAllocation.allocation_amount
            * InventoryBatch.quantity_on_hand
            / ProcurementLandedCostAllocation.accepted_quantity
        ), 0),
    ).join(
        ProcurementLandedCostAllocation,
        ProcurementLandedCostAllocation.inventory_batch_id == InventoryBatch.id,
    ).join(
        ProcurementLandedCost,
        ProcurementLandedCost.id == ProcurementLandedCostAllocation.landed_cost_id,
    ).filter(
        InventoryBatch.organization_id == organization_id,
        InventoryBatch.warehouse_id.in_(warehouse_ids),
        InventoryBatch.status.in_(["available", "quarantined"]),
        ProcurementLandedCost.organization_id == organization_id,
        ProcurementLandedCost.status == "capitalized",
        ProcurementLandedCostAllocation.organization_id == organization_id,
        ProcurementLandedCostAllocation.accepted_quantity > 0,
    ).group_by(InventoryBatch.product_id).all()
    landed_value = {int(pid): dec(value or 0) for pid, value in landed_value_rows}
    batch_value = {
        int(pid): dec(value or 0) + landed_value.get(int(pid), Decimal("0"))
        for pid, value in value_rows
    }

    products = db.query(InventoryProduct).filter_by(
        organization_id=organization_id, is_active=True
    ).order_by(InventoryProduct.sku).all()
    product_report = []
    for product in products:
        movement = movement_qty.get(product.id, Decimal("0"))
        quantity = batch_qty.get(product.id, Decimal("0"))
        product_report.append({
            "product_id": product.id, "sku": product.sku, "name": product.name,
            "movement_quantity": str(movement.quantize(Q3)),
            "batch_quantity": str(quantity.quantize(Q3)),
            "quantity_difference": str((movement - quantity).quantize(Q3)),
            "batch_value": str(batch_value.get(product.id, Decimal("0")).quantize(MONEY, rounding=ROUND_HALF_UP)),
            "quantity_status": "reconciled" if movement == quantity else "mismatch",
        })

    mapping = db.query(POSAccountingMapping).filter_by(
        organization_id=organization_id
    ).first()
    if not mapping or not mapping.inventory_asset_account_id:
        return {
            "organization_id": organization_id, "currency": "KES",
            "quantity_reconciled": all(x["quantity_status"] == "reconciled" for x in product_report),
            "valuation_reconciled": None,
            "movement_quantity": str(sum(movement_qty.values(), Decimal("0")).quantize(Q3)),
            "batch_quantity": str(sum(batch_qty.values(), Decimal("0")).quantize(Q3)),
            "batch_value": str(sum(batch_value.values(), Decimal("0")).quantize(MONEY, rounding=ROUND_HALF_UP)),
            "gl_inventory_balance": None, "difference": None,
            "status": "inventory_asset_account_not_configured",
            "products": product_report,
        }

    asset = db.query(AccountingAccount).filter_by(
        id=mapping.inventory_asset_account_id, organization_id=organization_id,
        is_active=True, allow_posting=True, account_type="asset",
    ).first()
    if not asset:
        raise HTTPException(409, "Configured inventory asset account is not an active posting asset account")
    gl_query = db.query(
        func.coalesce(func.sum(AccountingJournalLine.debit - AccountingJournalLine.credit), 0)
    ).join(
        AccountingJournal, AccountingJournal.id == AccountingJournalLine.journal_id
    ).filter(
        AccountingJournalLine.organization_id == organization_id,
        AccountingJournalLine.account_id == asset.id,
        AccountingJournal.status == "posted",
    )
    if branch_ids:
        gl_query = gl_query.filter(AccountingJournalLine.branch_id.in_(branch_ids))
    gl_balance = dec(gl_query.scalar() or 0).quantize(MONEY, rounding=ROUND_HALF_UP)
    transit_gl_balance=Decimal("0.00")
    transit_value=Decimal("0.00")
    transit_qty=Decimal("0.000")
    transit_qty_by_product={}
    transit_value_by_product={}
    if mapping.inventory_in_transit_account_id:
        transit_gl_balance=dec(db.query(
            func.coalesce(func.sum(AccountingJournalLine.debit-AccountingJournalLine.credit),0)
        ).join(AccountingJournal,AccountingJournal.id==AccountingJournalLine.journal_id).filter(
            AccountingJournalLine.organization_id==organization_id,
            AccountingJournalLine.account_id==mapping.inventory_in_transit_account_id,
            AccountingJournal.status=="posted",
            AccountingJournalLine.branch_id.in_(branch_ids or ["__none__"]),
        ).scalar() or 0).quantize(MONEY,rounding=ROUND_HALF_UP)
        transit_rows=db.query(
            InventoryTransferLine.product_id,
            func.coalesce(func.sum(InventoryTransferCostAllocation.quantity),0),
            func.coalesce(func.sum(InventoryTransferCostAllocation.cost_amount),0),
        ).join(InventoryTransferCostAllocation,
            InventoryTransferCostAllocation.transfer_line_id==InventoryTransferLine.id
        ).join(InventoryTransfer,
            InventoryTransfer.id==InventoryTransferCostAllocation.transfer_id
        ).join(InventoryWarehouse,
            InventoryWarehouse.id==InventoryTransfer.source_warehouse_id
        ).filter(
            InventoryTransferCostAllocation.organization_id==organization_id,
            InventoryTransferCostAllocation.status=="in_transit",
            InventoryWarehouse.branch_id.in_(branch_ids or ["__none__"]),
            db.query(InventoryWarehouse.id).filter(
                InventoryWarehouse.id==InventoryTransfer.destination_warehouse_id,
                InventoryWarehouse.branch_id.in_(branch_ids or ["__none__"]),
            ).exists(),
        ).group_by(InventoryTransferLine.product_id).all()
        transit_qty_by_product={int(pid):dec(qty or 0) for pid,qty,_ in transit_rows}
        transit_value_by_product={int(pid):dec(value or 0) for pid,_,value in transit_rows}
        transit_qty=sum(transit_qty_by_product.values(),Decimal("0")).quantize(Q3)
        transit_value=sum(transit_value_by_product.values(),Decimal("0")).quantize(MONEY,rounding=ROUND_HALF_UP)
        for item in product_report:
            product_id=item["product_id"]
            item["in_transit_quantity"]=str(transit_qty_by_product.get(product_id,Decimal("0")).quantize(Q3))
            item["in_transit_value"]=str(transit_value_by_product.get(product_id,Decimal("0")).quantize(MONEY,rounding=ROUND_HALF_UP))
            item["total_quantity_including_transit"]=str(
                (movement_qty.get(product_id,Decimal("0"))+transit_qty_by_product.get(product_id,Decimal("0"))).quantize(Q3)
            )
    subledger_value = sum(batch_value.values(), Decimal("0")).quantize(MONEY, rounding=ROUND_HALF_UP)
    total_subledger_value=(subledger_value+transit_value).quantize(MONEY,rounding=ROUND_HALF_UP)
    total_gl_balance=(gl_balance+transit_gl_balance).quantize(MONEY,rounding=ROUND_HALF_UP)
    difference = (total_gl_balance - total_subledger_value).quantize(MONEY, rounding=ROUND_HALF_UP)
    quantity_ok = all(x["quantity_status"] == "reconciled" for x in product_report)
    return {
        "organization_id": organization_id, "currency": "KES",
        "inventory_asset_account_id": asset.id, "inventory_asset_account_code": asset.code,
        "quantity_reconciled": quantity_ok,
        "valuation_reconciled": difference == 0,
        "movement_quantity": str(sum(movement_qty.values(), Decimal("0")).quantize(Q3)),
        "batch_quantity": str(sum(batch_qty.values(), Decimal("0")).quantize(Q3)),
        "batch_value": str(subledger_value), "in_transit_quantity": str(transit_qty), "in_transit_value": str(transit_value),
        "total_quantity_including_transit": str((sum(movement_qty.values(),Decimal("0"))+transit_qty).quantize(Q3)),
        "gl_inventory_balance": str(gl_balance), "gl_in_transit_balance": str(transit_gl_balance),
        "gl_total_inventory_value": str(total_gl_balance), "subledger_total_value": str(total_subledger_value),
        "difference": str(difference),
        "status": "reconciled" if quantity_ok and difference == 0 else "discrepancy_detected",
        "products": product_report,
    }



def _inventory_source_journal_check(db, organization_id, journal_id, expected_reference,
                                    expected_amount, allowed_branch_ids):
    journal = db.query(AccountingJournal).filter_by(
        id=journal_id, organization_id=organization_id
    ).first()
    if not journal:
        return ["journal_missing"]
    issues = []
    if journal.status != "posted":
        issues.append("journal_not_posted")
    if journal.reference != expected_reference:
        issues.append("journal_reference_mismatch")
    lines = db.query(AccountingJournalLine).filter_by(
        organization_id=organization_id, journal_id=journal.id
    ).all()
    debit = sum((dec(line.debit) for line in lines), Decimal("0.00")).quantize(MONEY)
    credit = sum((dec(line.credit) for line in lines), Decimal("0.00")).quantize(MONEY)
    expected = dec(expected_amount).quantize(MONEY, rounding=ROUND_HALF_UP)
    if len(lines) < 2 or debit != credit or debit != expected:
        issues.append("journal_amount_or_balance_mismatch")
    if any(line.branch_id not in allowed_branch_ids for line in lines):
        issues.append("journal_branch_mismatch")
    return issues


@router.get("/source-reconciliation")
def inventory_source_reconciliation(
    membership=Depends(active_membership), db: Session=Depends(get_db)
):
    """Read-only source-to-ledger checks for stocktakes, write-offs and transfer custody."""
    require_permission(membership, "read")
    organization_id = membership.organization_id
    allowed = branch_scope_ids(membership)
    warehouse_query = db.query(InventoryWarehouse).filter_by(
        organization_id=organization_id, is_active=True
    )
    if allowed is not None:
        warehouse_query = warehouse_query.filter(
            InventoryWarehouse.branch_id.in_(allowed)
        ) if allowed else warehouse_query.filter(False)
    warehouses = warehouse_query.all()
    visible_warehouse_ids = {row.id for row in warehouses}
    visible_branch_ids = {row.branch_id for row in warehouses}
    exceptions = []
    checked_adjustments = 0
    checked_pos_cost_allocations = 0
    checked_transfers = 0
    truncated = False

    # POS sale/return batch-cost evidence must resolve to its own posted,
    # balanced COGS/return journal. Keep this query tenant- and branch-scoped.
    pos_rows = db.query(InventoryCostAllocation).filter(
        InventoryCostAllocation.organization_id == organization_id,
        InventoryCostAllocation.branch_id.in_(visible_branch_ids or ["__none__"]),
    ).order_by(InventoryCostAllocation.id).limit(10001).all()
    if len(pos_rows) > 10000:
        truncated = True
        pos_rows = pos_rows[:10000]
    pos_groups = {}
    for allocation in pos_rows:
        checked_pos_cost_allocations += 1
        expected_reference = (
            f"POS-COGS:SALE:{allocation.sale_id}"
            if allocation.allocation_type == "sale"
            else f"POS-COGS:RETURN:{allocation.return_id}"
        )
        if allocation.allocation_type not in ("sale", "return") or dec(allocation.quantity) <= 0:
            exceptions.append({"source": "pos_inventory_cost", "id": allocation.id,
                               "issue": "allocation_type_or_quantity_invalid"})
            continue
        expected_cost = (dec(allocation.quantity) * dec(allocation.unit_cost)).quantize(
            MONEY, rounding=ROUND_HALF_UP
        )
        if expected_cost != dec(allocation.cost_amount):
            exceptions.append({"source": "pos_inventory_cost", "id": allocation.id,
                               "issue": "allocation_cost_mismatch"})
        group = pos_groups.setdefault(allocation.journal_id, {
            "reference": expected_reference, "amount": Decimal("0.00"),
            "branch_ids": set(),
        })
        if group["reference"] != expected_reference:
            exceptions.append({"source": "pos_inventory_cost", "id": allocation.id,
                               "issue": "multiple_sources_share_journal"})
        group["amount"] += dec(allocation.cost_amount)
        group["branch_ids"].add(allocation.branch_id)
        batch = db.query(InventoryBatch).filter_by(
            id=allocation.batch_id, organization_id=organization_id
        ).first()
        if not batch:
            exceptions.append({"source": "pos_inventory_cost", "id": allocation.id,
                               "issue": "costed_batch_missing"})
        else:
            warehouse = db.query(InventoryWarehouse).filter_by(
                id=batch.warehouse_id, organization_id=organization_id
            ).first()
            if not warehouse or warehouse.branch_id != allocation.branch_id:
                exceptions.append({"source": "pos_inventory_cost", "id": allocation.id,
                                   "issue": "costed_batch_branch_mismatch"})
    for journal_id, group in pos_groups.items():
        for issue in _inventory_source_journal_check(
            db, organization_id, journal_id, group["reference"], group["amount"],
            group["branch_ids"],
        ):
            exceptions.append({"source": "pos_inventory_cost", "journal_id": journal_id,
                               "issue": issue})

    adjustment_rows = db.query(InventoryAdjustmentCostAllocation).filter(
        InventoryAdjustmentCostAllocation.organization_id == organization_id,
        InventoryAdjustmentCostAllocation.branch_id.in_(visible_branch_ids or ["__none__"]),
    ).order_by(InventoryAdjustmentCostAllocation.id).limit(10001).all()
    if len(adjustment_rows) > 10000:
        truncated = True
        adjustment_rows = adjustment_rows[:10000]
    adjustment_groups = {}
    for allocation in adjustment_rows:
        checked_adjustments += 1
        expected_cost = (dec(allocation.quantity) * dec(allocation.unit_cost)).quantize(
            MONEY, rounding=ROUND_HALF_UP
        )
        if dec(allocation.quantity) <= 0 or expected_cost != dec(allocation.cost_amount):
            exceptions.append({"source": "inventory_adjustment", "id": allocation.id,
                               "issue": "allocation_quantity_or_cost_mismatch"})
        if allocation.adjustment_type == "writeoff":
            expected_reference = f"INV-WRITEOFF:{allocation.batch_id}"
            movement_key = f"batch-{allocation.batch_id}-disposition"
            movement_delta = -dec(allocation.quantity)
        elif allocation.adjustment_type in ("stocktake_gain", "stocktake_loss"):
            stocktake_line = db.query(InventoryStocktakeLine).filter_by(
                organization_id=organization_id, stocktake_id=allocation.stocktake_id,
                product_id=allocation.product_id,
            ).first()
            stocktake = db.query(InventoryStocktake).filter_by(
                id=allocation.stocktake_id, organization_id=organization_id
            ).first()
            if not stocktake_line or not stocktake or stocktake.status != "approved":
                exceptions.append({"source": "stocktake", "id": allocation.id,
                                   "issue": "approved_stocktake_source_missing"})
                continue
            expected_reference = (
                f"INV-STOCKTAKE:{stocktake.id}:LINE:{stocktake_line.id}"
            )
            movement_key = f"stocktake-{stocktake.id}-{allocation.product_id}"
            movement_delta = dec(stocktake_line.counted_quantity) - dec(stocktake_line.expected_quantity)
        else:
            exceptions.append({"source": "inventory_adjustment", "id": allocation.id,
                               "issue": "unknown_adjustment_type"})
            continue
        group = adjustment_groups.setdefault(allocation.journal_id, {
            "reference": expected_reference, "amount": Decimal("0.00"),
            "branch_ids": set(), "allocation_ids": [],
        })
        if group["reference"] != expected_reference:
            exceptions.append({"source": "inventory_adjustment", "id": allocation.id,
                               "issue": "multiple_sources_share_journal"})
        group["amount"] += dec(allocation.cost_amount)
        group["branch_ids"].add(allocation.branch_id)
        group["allocation_ids"].append(allocation.id)
        movements = db.query(InventoryStockMovement).filter_by(
            organization_id=organization_id, idempotency_key=movement_key
        ).all()
        if len(movements) != 1 or dec(movements[0].quantity_delta) != movement_delta:
            exceptions.append({"source": "inventory_adjustment", "id": allocation.id,
                               "issue": "stock_movement_missing_or_mismatched"})
    for journal_id, group in adjustment_groups.items():
        issues = _inventory_source_journal_check(
            db, organization_id, journal_id, group["reference"], group["amount"],
            group["branch_ids"],
        )
        for issue in issues:
            exceptions.append({"source": "inventory_adjustment", "journal_id": journal_id,
                               "issue": issue})

    transfer_rows = db.query(InventoryTransfer).filter_by(
        organization_id=organization_id
    ).order_by(InventoryTransfer.id).limit(10001).all()
    if len(transfer_rows) > 10000:
        truncated = True
        transfer_rows = transfer_rows[:10000]
    for transfer in transfer_rows:
        source = db.query(InventoryWarehouse).filter_by(
            id=transfer.source_warehouse_id, organization_id=organization_id
        ).first()
        destination = db.query(InventoryWarehouse).filter_by(
            id=transfer.destination_warehouse_id, organization_id=organization_id
        ).first()
        # A branch-scoped member sees a transfer only when both custody endpoints
        # are in scope; do not leak the other branch's transfer metadata.
        if not source or not destination or source.id not in visible_warehouse_ids or destination.id not in visible_warehouse_ids:
            continue
        checked_transfers += 1
        allocations = db.query(InventoryTransferCostAllocation).filter_by(
            organization_id=organization_id, transfer_id=transfer.id
        ).order_by(InventoryTransferCostAllocation.id).all()
        lines = db.query(InventoryTransferLine).filter_by(
            organization_id=organization_id, transfer_id=transfer.id
        ).order_by(InventoryTransferLine.product_id).all()
        if transfer.status in ("in_transit", "received") and not allocations:
            exceptions.append({"source": "inventory_transfer", "id": transfer.id,
                               "issue": "transfer_cost_allocations_missing"})
            continue
        if transfer.status not in ("in_transit", "received"):
            continue
        dispatch_ids = {row.dispatch_journal_id for row in allocations}
        if len(dispatch_ids) != 1 or None in dispatch_ids:
            exceptions.append({"source": "inventory_transfer", "id": transfer.id,
                               "issue": "dispatch_journal_missing_or_ambiguous"})
        else:
            dispatch_amount = sum((dec(row.cost_amount) for row in allocations), Decimal("0.00"))
            for issue in _inventory_source_journal_check(
                db, organization_id, next(iter(dispatch_ids)),
                f"INV-TRANSFER:DISPATCH:{transfer.id}", dispatch_amount,
                {source.branch_id},
            ):
                exceptions.append({"source": "inventory_transfer", "id": transfer.id,
                                   "issue": issue})
        for line in lines:
            line_allocations = [row for row in allocations if row.transfer_line_id == line.id]
            allocated_quantity = sum((dec(row.quantity) for row in line_allocations), Decimal("0"))
            if allocated_quantity != dec(line.quantity):
                exceptions.append({"source": "inventory_transfer", "id": transfer.id,
                                   "product_id": line.product_id,
                                   "issue": "transfer_batch_quantity_mismatch"})
            out_movement = db.query(InventoryStockMovement).filter_by(
                organization_id=organization_id,
                idempotency_key=f"transfer-{transfer.id}-{line.product_id}-out",
            ).first()
            if not out_movement or dec(out_movement.quantity_delta) != -dec(line.quantity):
                exceptions.append({"source": "inventory_transfer", "id": transfer.id,
                                   "product_id": line.product_id,
                                   "issue": "transfer_out_movement_missing_or_mismatched"})
            if transfer.status == "received":
                in_movement = db.query(InventoryStockMovement).filter_by(
                    organization_id=organization_id,
                    idempotency_key=f"transfer-{transfer.id}-{line.product_id}-in",
                ).first()
                if not in_movement or dec(in_movement.quantity_delta) != dec(line.quantity):
                    exceptions.append({"source": "inventory_transfer", "id": transfer.id,
                                       "product_id": line.product_id,
                                       "issue": "transfer_in_movement_missing_or_mismatched"})
        if transfer.status == "received":
            receipt_ids = {row.receipt_journal_id for row in allocations}
            if len(receipt_ids) != 1 or None in receipt_ids:
                exceptions.append({"source": "inventory_transfer", "id": transfer.id,
                                   "issue": "receipt_journal_missing_or_ambiguous"})
            else:
                receipt_amount = sum((dec(row.cost_amount) for row in allocations), Decimal("0.00"))
                for issue in _inventory_source_journal_check(
                    db, organization_id, next(iter(receipt_ids)),
                    f"INV-TRANSFER:RECEIPT:{transfer.id}", receipt_amount,
                    {source.branch_id, destination.branch_id},
                ):
                    exceptions.append({"source": "inventory_transfer", "id": transfer.id,
                                       "issue": issue})
            if any(row.status != "received" or row.destination_batch_id is None for row in allocations):
                exceptions.append({"source": "inventory_transfer", "id": transfer.id,
                                   "issue": "destination_batch_custody_incomplete"})
        elif any(row.status != "in_transit" or row.receipt_journal_id is not None for row in allocations):
            exceptions.append({"source": "inventory_transfer", "id": transfer.id,
                               "issue": "in_transit_custody_state_mismatch"})

    return {
        "organization_id": organization_id,
        "checked": {"adjustment_allocations": checked_adjustments,
                    "pos_cost_allocations": checked_pos_cost_allocations,
                    "transfers": checked_transfers},
        "exception_count": len(exceptions), "exceptions": exceptions,
        "truncated": truncated,
        "ready": not exceptions and not truncated,
        "status": "reconciled" if not exceptions and not truncated else "attention_required",
    }


@router.get("/warehouses/{warehouse_id}/stock")
def warehouse_stock(warehouse_id:int,membership=Depends(active_membership),db:Session=Depends(get_db)):
    require_permission(membership,"read")
    wh=get_warehouse(db,membership.organization_id,warehouse_id,membership)
    rows=db.query(InventoryProduct).filter_by(organization_id=membership.organization_id,is_active=True).order_by(InventoryProduct.name).all()
    result=[]
    for product in rows:
        on_hand=warehouse_qty(db,membership.organization_id,wh,product.id)
        reserved=active_reserved(db,membership.organization_id,wh.id,product.id)
        if on_hand or reserved:
            result.append({"warehouse_id":wh.id,"branch_id":wh.branch_id,"product_id":product.id,"sku":product.sku,
                "name":product.name,"on_hand":str(on_hand),"reserved":str(reserved),"available":str(on_hand-reserved)})
    return result


@router.get("/price-lists/{price_list_id}/prices")
def get_price_list_prices(price_list_id:int,membership=Depends(active_membership),db:Session=Depends(get_db)):
    require_permission(membership,"read")
    pl=db.query(InventoryPriceList).filter_by(id=price_list_id,organization_id=membership.organization_id,is_active=True).first()
    now=datetime.now(timezone.utc)
    if not pl or (pl.branch_id and not can_access_branch(membership,pl.branch_id)): raise HTTPException(404,"Price list not found")
    if (pl.starts_at and (pl.starts_at if pl.starts_at.tzinfo else pl.starts_at.replace(tzinfo=timezone.utc))>now) or (pl.ends_at and (pl.ends_at if pl.ends_at.tzinfo else pl.ends_at.replace(tzinfo=timezone.utc))<=now):
        raise HTTPException(404,"Price list is not currently effective")
    rows=db.query(InventoryPrice,InventoryProduct).join(InventoryProduct,InventoryProduct.id==InventoryPrice.product_id).filter(
        InventoryPrice.organization_id==membership.organization_id,InventoryPrice.price_list_id==pl.id).all()
    return [{"product_id":p.id,"sku":p.sku,"name":p.name,"unit_price":str(price.unit_price),
        "promotion_percent":str(price.promotion_percent),
        "effective_price":str((dec(price.unit_price)*(Decimal("1")-dec(price.promotion_percent)/Decimal("100"))).quantize(MONEY,rounding=ROUND_HALF_UP))}
        for price,p in rows]


def _value_inventory_batch_layers(
    layers,
    valued_batch_qty: Decimal,
    method: str,
    landed_cost_by_batch: dict[int, Decimal] | None = None,
) -> Decimal:
    """Value remaining receipt layers using FIFO or weighted average, including landed cost."""
    if valued_batch_qty <= 0 or not layers:
        return Decimal("0")
    landed_cost_by_batch = landed_cost_by_batch or {}

    if method == "fifo":
        remaining = valued_batch_qty
        value = Decimal("0")
        for batch in reversed(layers):
            if remaining <= 0:
                break
            batch_quantity = dec(batch.quantity_on_hand)
            quantity = min(batch_quantity, remaining)
            landed_cost_total = dec(landed_cost_by_batch.get(batch.id, Decimal("0")))
            per_unit_landed = landed_cost_total / batch_quantity if batch_quantity > 0 else Decimal("0")
            value += quantity * (dec(batch.unit_cost) + per_unit_landed)
            remaining -= quantity
        if remaining > 0:
            raise ValueError("Batch valuation quantity exceeds available receipt layers")
        return value

    total_quantity = sum((dec(batch.quantity_on_hand) for batch in layers), Decimal("0"))
    if total_quantity <= 0:
        return Decimal("0")
    total_cost = sum(
        (
            dec(batch.quantity_on_hand) * dec(batch.unit_cost)
            + dec(landed_cost_by_batch.get(batch.id, Decimal("0")))
            for batch in layers
        ),
        Decimal("0"),
    )
    weighted_unit_cost = total_cost / total_quantity
    return weighted_unit_cost * valued_batch_qty


@router.get("/valuation")
def inventory_valuation(method:str=Query(default="weighted_average",pattern=r"^(weighted_average|fifo)$"),membership=Depends(active_membership),db:Session=Depends(get_db)):
    require_permission(membership,"read")
    allowed=branch_scope_ids(membership)
    products=db.query(InventoryProduct).filter_by(organization_id=membership.organization_id,is_active=True).all()
    out=[]
    total_value=Decimal("0")
    for product in products:
        movement_query=db.query(func.coalesce(func.sum(InventoryStockMovement.quantity_delta),0)).filter(
            InventoryStockMovement.organization_id==membership.organization_id,
            InventoryStockMovement.product_id==product.id)
        if allowed is not None:
            movement_query=movement_query.filter(InventoryStockMovement.branch_id.in_(allowed)) if allowed else movement_query.filter(False)
        on_hand=max(Decimal("0"),dec(movement_query.scalar() or 0))
        if on_hand<=0: continue
        batch_query=db.query(InventoryBatch).join(InventoryWarehouse,InventoryWarehouse.id==InventoryBatch.warehouse_id).filter(
            InventoryBatch.organization_id==membership.organization_id,InventoryBatch.product_id==product.id,
            InventoryBatch.status=="available",InventoryBatch.quantity_on_hand>0)
        if allowed is not None:
            batch_query=batch_query.filter(InventoryWarehouse.branch_id.in_(allowed)) if allowed else batch_query.filter(False)
        layers=batch_query.order_by(InventoryBatch.created_at.asc(),InventoryBatch.id.asc()).all()
        batch_qty=sum((dec(b.quantity_on_hand) for b in layers),Decimal("0"))
        # Capitalized landed costs follow their receipt batch and are prorated as units are issued.
        landed_cost_by_batch = {}
        if layers:
            batch_ids = [batch.id for batch in layers]
            landed_rows = db.query(ProcurementLandedCostAllocation.inventory_batch_id,
                func.coalesce(func.sum(
                    ProcurementLandedCostAllocation.allocation_amount *
                    InventoryBatch.quantity_on_hand / ProcurementLandedCostAllocation.accepted_quantity
                ), 0)).join(ProcurementLandedCost,
                    ProcurementLandedCost.id == ProcurementLandedCostAllocation.landed_cost_id
                ).join(InventoryBatch, InventoryBatch.id == ProcurementLandedCostAllocation.inventory_batch_id).filter(
                    ProcurementLandedCost.organization_id == membership.organization_id,
                    ProcurementLandedCost.status == "capitalized",
                    ProcurementLandedCostAllocation.organization_id == membership.organization_id,
                    ProcurementLandedCostAllocation.inventory_batch_id.in_(batch_ids),
                    ProcurementLandedCostAllocation.accepted_quantity > 0,
                ).group_by(ProcurementLandedCostAllocation.inventory_batch_id).all()
            landed_cost_by_batch = {int(batch_id): dec(value or 0) for batch_id, value in landed_rows}
        # Legacy/non-batch stock remains valued at the configured product cost.
        valued_batch_qty=min(batch_qty,on_hand)
        # Batch-aware FEFO/FIFO issues update their source layers directly.
        # For legacy untracked issues, FIFO assumes oldest layers were consumed
        # first; weighted average uses weighted receipt cost, including capitalized landed costs.
        batch_value=_value_inventory_batch_layers(
            layers, valued_batch_qty, method, landed_cost_by_batch
        )
        unbatched_qty=max(Decimal("0"),on_hand-valued_batch_qty)
        unbatched_value=unbatched_qty*dec(product.cost_price)
        value=(batch_value+unbatched_value).quantize(MONEY,rounding=ROUND_HALF_UP)
        average=(value/on_hand).quantize(MONEY,rounding=ROUND_HALF_UP)
        total_value+=value
        out.append({"product_id":product.id,"sku":product.sku,"quantity":str(on_hand.quantize(Q3)),
            "unit_cost":str(average),"inventory_value":str(value),"batched_quantity":str(valued_batch_qty.quantize(Q3)),
            "unbatched_quantity":str(unbatched_qty.quantize(Q3)),"method":method})
    return {"method":method,"currency":"organization_currency","items":out,
        "total_value":str(total_value.quantize(MONEY,rounding=ROUND_HALF_UP))}


@router.post("/jobs/expire")
def run_inventory_expiry_job(
    x_onecore_job_token: str = Header(default="", alias="X-OneCore-Job-Token"),
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Trusted scheduled task: expire reservations and remove expired lots from sellable stock."""
    configured = settings.inventory_expiry_job_token.strip()
    if not configured:
        raise HTTPException(503, "Inventory expiry automation is not configured")
    if not hmac.compare_digest(x_onecore_job_token, configured):
        raise HTTPException(401, "Invalid inventory job credential")
    require_permission(membership, "manage")
    allowed = branch_scope_ids(membership)
    if allowed is not None:
        raise HTTPException(403, "Inventory expiry scheduler requires organization-wide branch scope")
    now = datetime.now(timezone.utc)
    expiry_cutoff = datetime.combine(now.date(), datetime.min.time(), tzinfo=timezone.utc)
    reservation_query = db.query(InventoryReservation).join(
        InventoryWarehouse, InventoryWarehouse.id == InventoryReservation.warehouse_id
    ).filter(
        InventoryReservation.organization_id == membership.organization_id,
        InventoryReservation.status == "active",
        InventoryReservation.expires_at <= now,
    )
    expired_reservations = reservation_query.with_for_update(skip_locked=True).all()
    for reservation in expired_reservations:
        reservation.status = "expired"

    # Preserve the global stock lock order (product, then batch) used by issues and dispositions.
    batch_query = db.query(InventoryBatch).join(
        InventoryWarehouse, InventoryWarehouse.id == InventoryBatch.warehouse_id
    ).filter(
        InventoryBatch.organization_id == membership.organization_id,
        InventoryBatch.status == "available",
        InventoryBatch.quantity_on_hand > 0,
        InventoryBatch.expiry_date.is_not(None),
        InventoryBatch.expiry_date < expiry_cutoff,
    )
    expired_candidates = batch_query.order_by(InventoryBatch.product_id, InventoryBatch.id).all()
    expired_batches = 0
    expired_quantity = Decimal("0")
    for candidate in expired_candidates:
        product = db.query(InventoryProduct).filter_by(
            id=candidate.product_id, organization_id=membership.organization_id, is_active=True
        ).with_for_update().first()
        if not product:
            continue
        batch = db.query(InventoryBatch).filter_by(
            id=candidate.id, organization_id=membership.organization_id, status="available"
        ).with_for_update(skip_locked=True).first()
        if not batch or dec(batch.quantity_on_hand) <= 0:
            continue
        expiry = batch.expiry_date if batch.expiry_date.tzinfo else batch.expiry_date.replace(tzinfo=timezone.utc)
        if expiry >= expiry_cutoff:
            continue
        warehouse = db.query(InventoryWarehouse).filter_by(
            id=batch.warehouse_id, organization_id=membership.organization_id
        ).first()
        if not warehouse:
            continue
        quantity = dec(batch.quantity_on_hand)
        db.add(InventoryStockMovement(
            organization_id=membership.organization_id, product_id=batch.product_id,
            branch_id=warehouse.branch_id, warehouse_id=warehouse.id, quantity_delta=-quantity,
            movement_type="batch_disposition", reference=f"batch:{batch.id}:expired",
            idempotency_key=f"batch-{batch.id}-disposition", created_by=user.id,
        ))
        batch.status = "expired"
        expired_batches += 1
        expired_quantity += quantity
        audit(db, user, membership.organization_id, "inventory.batch.expired_automatically",
              "inventory_batch", batch.id, f"quantity:{quantity};expiry:{expiry.date().isoformat()}")
    audit(db, user, membership.organization_id, "inventory.expiry_job.completed",
          "inventory_expiry_job", membership.organization_id,
          f"reservations:{len(expired_reservations)};batches:{expired_batches};quantity:{expired_quantity}")
    db.commit()
    return {
        "reservations_expired": len(expired_reservations),
        "batches_expired": expired_batches,
        "expired_quantity_removed_from_sellable_stock": str(expired_quantity.quantize(Q3)),
        "completed_at": now.isoformat(),
    }


@router.get("/reconciliation")
def inventory_stock_reconciliation(membership=Depends(active_membership), db: Session = Depends(get_db)):
    """Compare append-only warehouse stock ledger balances with available batch quantities."""
    require_permission(membership, "read")
    warehouses = db.query(InventoryWarehouse).filter_by(
        organization_id=membership.organization_id, is_active=True
    ).order_by(InventoryWarehouse.id).all()
    products = db.query(InventoryProduct).filter_by(
        organization_id=membership.organization_id, is_active=True
    ).order_by(InventoryProduct.id).all()
    rows = []
    for warehouse in warehouses:
        if not can_access_branch(membership, warehouse.branch_id):
            continue
        for product in products:
            ledger_quantity = stock_balance(db, membership.organization_id, product.id, warehouse)
            batch_quantity = db.query(func.coalesce(func.sum(InventoryBatch.quantity_on_hand), 0)).filter(
                InventoryBatch.organization_id == membership.organization_id,
                InventoryBatch.warehouse_id == warehouse.id,
                InventoryBatch.product_id == product.id,
                InventoryBatch.status.in_(("available", "quarantined")),
            ).scalar() or Decimal("0")
            batch_quantity = dec(batch_quantity)
            unbatched_quantity = ledger_quantity - batch_quantity
            rows.append({
                "warehouse_id": warehouse.id, "branch_id": warehouse.branch_id,
                "product_id": product.id, "sku": product.sku,
                "ledger_quantity": str(ledger_quantity.quantize(Q3)),
                "available_batch_quantity": str(batch_quantity.quantize(Q3)),
                "unbatched_quantity": str(unbatched_quantity.quantize(Q3)),
                "status": "reconcile" if unbatched_quantity < 0 else ("unbatched_stock" if unbatched_quantity > 0 else "balanced"),
            })
    exceptions = sum(1 for item in rows if item["status"] == "reconcile")
    return {"items": rows, "item_count": len(rows), "batch_ledger_exceptions": exceptions,
            "status": "attention_required" if exceptions else "balanced_with_legacy_unbatched_stock"}

@router.get("/dashboard")
def inventory_dashboard(membership=Depends(active_membership),db:Session=Depends(get_db)):
    require_permission(membership,"read")
    warehouses=db.query(InventoryWarehouse).filter_by(organization_id=membership.organization_id,is_active=True).all()
    allowed=branch_scope_ids(membership)
    warehouses=[w for w in warehouses if can_access_branch(membership,w.branch_id)]
    products=db.query(InventoryProduct).filter_by(organization_id=membership.organization_id,is_active=True).count()
    low=0
    rules=db.query(InventoryReorderRule).join(InventoryWarehouse,InventoryWarehouse.id==InventoryReorderRule.warehouse_id).filter(InventoryReorderRule.organization_id==membership.organization_id,InventoryReorderRule.is_active==True).all()
    allowed=branch_scope_ids(membership)
    for rule in rules:
        wh=get_warehouse(db,membership.organization_id,rule.warehouse_id,membership)
        if allowed is not None and wh.branch_id not in allowed: continue
        if warehouse_qty(db,membership.organization_id,wh,rule.product_id)-active_reserved(db,membership.organization_id,wh.id,rule.product_id) <= dec(rule.minimum_quantity):
            low += 1
    batch_query=db.query(InventoryBatch).join(InventoryWarehouse,InventoryWarehouse.id==InventoryBatch.warehouse_id).filter(InventoryBatch.organization_id==membership.organization_id)
    transfer_query=db.query(InventoryTransfer).filter_by(organization_id=membership.organization_id,status="in_transit")
    if allowed is not None:
        batch_query=batch_query.filter(InventoryWarehouse.branch_id.in_(allowed)) if allowed else batch_query.filter(False)
        transfer_query=transfer_query.join(InventoryWarehouse,InventoryWarehouse.id==InventoryTransfer.source_warehouse_id).filter(InventoryWarehouse.branch_id.in_(allowed)) if allowed else transfer_query.filter(False)
    expired=batch_query.filter(InventoryBatch.status=="available",InventoryBatch.expiry_date<datetime.now(timezone.utc)).count()
    quarantined=batch_query.filter(InventoryBatch.status=="quarantined").count()
    in_transit=transfer_query.count()
    return {"active_products":products,"warehouses":len(warehouses),"low_stock_rule_count":low,
        "expired_batches":expired,"quarantined_batches":quarantined,"transfers_in_transit":in_transit}


@router.get("/alerts")
def inventory_alerts(membership=Depends(active_membership),db:Session=Depends(get_db)):
    require_permission(membership,"read")
    now=datetime.now(timezone.utc)
    batch_query=db.query(InventoryBatch).join(InventoryWarehouse,InventoryWarehouse.id==InventoryBatch.warehouse_id).filter(InventoryBatch.organization_id==membership.organization_id,InventoryBatch.status=="available")
    allowed=branch_scope_ids(membership)
    if allowed is not None: batch_query=batch_query.filter(InventoryWarehouse.branch_id.in_(allowed)) if allowed else batch_query.filter(False)
    batches=batch_query.all()
    alerts=[]
    for b in batches:
        if b.expiry_date:
            exp=b.expiry_date if b.expiry_date.tzinfo else b.expiry_date.replace(tzinfo=timezone.utc)
            if exp.date()<now.date():alerts.append({"type":"expired_stock","batch_id":b.id,"product_id":b.product_id,"quantity":str(b.quantity_on_hand)})
            elif exp.date()<=(now.date()+timedelta(days=30)):alerts.append({"type":"expiring_soon","batch_id":b.id,"product_id":b.product_id,"expiry_date":exp.date().isoformat()})
    for item in replenishment(membership,db):
        alerts.append({"type":"low_stock","product_id":item["product_id"],"warehouse_id":item["warehouse_id"],"available":item["available"]})
    return alerts
