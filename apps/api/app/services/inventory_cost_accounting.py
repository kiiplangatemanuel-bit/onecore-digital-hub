"""Deterministic FIFO inventory cost allocation and journal rules."""
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Iterable

QTY=Decimal("0.001")
COST=Decimal("0.0001")
MONEY=Decimal("0.01")

def _d(value, quantum):
    result=Decimal(str(value))
    if not result.is_finite(): raise ValueError("Inventory values must be finite")
    return result.quantize(quantum, rounding=ROUND_HALF_UP)

@dataclass(frozen=True)
class CostBatch:
    batch_id:int
    available_quantity:Decimal
    unit_cost:Decimal

@dataclass(frozen=True)
class CostAllocation:
    sale_line_id:int
    batch_id:int
    quantity:Decimal
    unit_cost:Decimal
    cost_amount:Decimal

@dataclass(frozen=True)
class JournalLine:
    account:str
    debit:Decimal
    credit:Decimal
    description:str

def allocate_sale_line_cost(sale_line_id:int, quantity, batches:Iterable[CostBatch]):
    remaining=_d(quantity,QTY)
    if sale_line_id<=0 or remaining<=0: raise ValueError("Sale line and quantity must be positive")
    rows=[]
    for batch in batches:
        available=_d(batch.available_quantity,QTY); cost=_d(batch.unit_cost,COST)
        if batch.batch_id<=0 or available<0 or cost<0: raise ValueError("Invalid batch cost evidence")
        take=min(remaining,available)
        if take<=0: continue
        value=(take*cost).quantize(MONEY,rounding=ROUND_HALF_UP)
        rows.append(CostAllocation(sale_line_id,batch.batch_id,take,cost,value))
        remaining-=take
        if remaining==0: break
    if remaining>0: raise ValueError(f"Insufficient costed batch quantity; unallocated {remaining}")
    return tuple(rows)

def cogs_journal(allocations):
    total=sum((x.cost_amount for x in allocations),Decimal("0.00"))
    if total<=0: raise ValueError("COGS journal requires positive allocated cost")
    return (JournalLine("cogs_expense",total,Decimal("0.00"),"Cost of goods sold"),
            JournalLine("inventory_asset",Decimal("0.00"),total,"Inventory relief"))

def return_cost_reversal(original_allocations, returned_quantity):
    remaining=_d(returned_quantity,QTY)
    if remaining<=0: raise ValueError("Returned quantity must be positive")
    rows=[]
    for original in original_allocations:
        take=min(remaining,_d(original.quantity,QTY))
        if take<=0: continue
        cost=_d(original.unit_cost,COST)
        value=(take*cost).quantize(MONEY,rounding=ROUND_HALF_UP)
        rows.append(CostAllocation(original.sale_line_id,original.batch_id,take,cost,value))
        remaining-=take
        if remaining==0: break
    if remaining>0: raise ValueError("Return quantity exceeds original unreturned cost allocation")
    total=sum((x.cost_amount for x in rows),Decimal("0.00"))
    return tuple(rows),(JournalLine("inventory_asset",total,Decimal("0.00"),"Returned goods inventory restoration"),
                        JournalLine("cogs_expense",Decimal("0.00"),total,"Reverse original COGS"))

def stock_adjustment_journal(quantity_delta, unit_cost, *, reason):
    delta=_d(quantity_delta,QTY); cost=_d(unit_cost,COST)
    if delta==0 or cost<0 or reason not in {"stocktake","write_off"}: raise ValueError("Invalid stock adjustment")
    value=(abs(delta)*cost).quantize(MONEY,rounding=ROUND_HALF_UP)
    if value<=0: raise ValueError("Stock adjustment value must be positive")
    if delta>0:
        return (JournalLine("inventory_asset",value,Decimal("0.00"),"Stock surplus"),
                JournalLine("inventory_adjustment_gain",Decimal("0.00"),value,"Stocktake surplus"))
    account="inventory_shrinkage_expense" if reason=="stocktake" else "inventory_writeoff_expense"
    return (JournalLine(account,value,Decimal("0.00"),"Inventory shortage/write-off"),
            JournalLine("inventory_asset",Decimal("0.00"),value,"Inventory reduction"))

def transfer_accounting(*,source_branch,destination_branch,value):
    amount=_d(value,MONEY)
    if amount<=0 or not source_branch or not destination_branch or source_branch==destination_branch:
        raise ValueError("Transfer requires distinct branches and positive value")
    return (JournalLine(f"inventory_in_transit:{destination_branch}",amount,Decimal("0.00"),"Transfer in transit"),
            JournalLine(f"inventory_asset:{source_branch}",Decimal("0.00"),amount,"Inventory dispatched"))
