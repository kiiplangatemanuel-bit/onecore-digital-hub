from decimal import Decimal
import pytest
from app.services.inventory_cost_accounting import (
 CostBatch, CostAllocation, allocate_sale_line_cost, cogs_journal,
 return_cost_reversal, stock_adjustment_journal, transfer_accounting,
)

def test_fifo_allocations_are_deterministic():
 rows=allocate_sale_line_cost(9,"5.000",[CostBatch(2,Decimal("2"),Decimal("10")),CostBatch(3,Decimal("4"),Decimal("12"))])
 assert [(x.batch_id,x.quantity,x.cost_amount) for x in rows]==[(2,Decimal("2.000"),Decimal("20.00")),(3,Decimal("3.000"),Decimal("36.00"))]

def test_cogs_posts_expense_and_inventory_relief():
 lines=cogs_journal(allocate_sale_line_cost(9,"5",[CostBatch(2,Decimal("5"),Decimal("10"))]))
 assert lines[0].account=="cogs_expense" and lines[1].account=="inventory_asset"
 assert sum(x.debit for x in lines)==sum(x.credit for x in lines)==Decimal("50.00")

def test_cost_allocation_fails_when_stock_is_not_costed():
 with pytest.raises(ValueError,match="Insufficient costed"):
  allocate_sale_line_cost(1,"2",[CostBatch(1,Decimal("1"),Decimal("5"))])

def test_partial_return_uses_original_batch_cost_and_journal():
 original=(CostAllocation(9,2,Decimal("2"),Decimal("10"),Decimal("20")),CostAllocation(9,3,Decimal("3"),Decimal("12"),Decimal("36")))
 rows,lines=return_cost_reversal(original,"3")
 assert [(x.batch_id,x.quantity,x.cost_amount) for x in rows]==[(2,Decimal("2.000"),Decimal("20.00")),(3,Decimal("1.000"),Decimal("12.00"))]
 assert sum(x.debit for x in lines)==sum(x.credit for x in lines)==Decimal("32.00")

def test_return_cannot_exceed_original_cost_quantity():
 with pytest.raises(ValueError,match="exceeds"):
  return_cost_reversal([CostAllocation(1,1,Decimal("1"),Decimal("2"),Decimal("2"))],"2")

@pytest.mark.parametrize(("delta","reason","debit","credit"),[
 ("2","stocktake","inventory_asset","inventory_adjustment_gain"),
 ("-2","stocktake","inventory_shrinkage_expense","inventory_asset"),
 ("-2","write_off","inventory_writeoff_expense","inventory_asset")])
def test_stocktake_and_writeoff_journals(delta,reason,debit,credit):
 lines=stock_adjustment_journal(delta,"4.25",reason=reason)
 assert (lines[0].account,lines[1].account)==(debit,credit)
 assert sum(x.debit for x in lines)==sum(x.credit for x in lines)

def test_transfer_uses_in_transit_and_balances():
 lines=transfer_accounting(source_branch="north",destination_branch="south",value="120")
 assert lines[0].account=="inventory_in_transit:south"
 assert sum(x.debit for x in lines)==sum(x.credit for x in lines)

def test_invalid_zero_or_nonfinite_values_fail_closed():
 with pytest.raises(ValueError): allocate_sale_line_cost(1,"NaN",[])
 with pytest.raises(ValueError): stock_adjustment_journal("0","5",reason="stocktake")
