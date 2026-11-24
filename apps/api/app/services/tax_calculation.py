"""Exact decimal tax calculation helpers for Stage 19."""
from decimal import Decimal, ROUND_HALF_UP

CENT = Decimal("0.01")
ZERO = Decimal("0.00")


def money(value):
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def calculate_tax_line(*, quantity, unit_price, discount=ZERO, rate, calculation_mode="exclusive"):
    quantity = Decimal(str(quantity))
    unit_price = Decimal(str(unit_price))
    discount = Decimal(str(discount))
    rate = Decimal(str(rate))
    if quantity <= 0 or unit_price < 0 or discount < 0 or rate < 0 or rate > 100:
        raise ValueError("Invalid tax calculation inputs")
    gross = money(quantity * unit_price)
    if discount > gross:
        raise ValueError("Discount cannot exceed line gross amount")
    taxable_amount = money(gross - discount)
    if calculation_mode == "inclusive":
        total = taxable_amount
        base = money(total / (Decimal("1") + rate / Decimal("100")))
        tax = money(total - base)
    elif calculation_mode == "exclusive":
        base = taxable_amount
        tax = money(base * rate / Decimal("100"))
        total = money(base + tax)
    else:
        raise ValueError("Unsupported tax calculation mode")
    return {"gross": str(gross), "discount": str(money(discount)),
            "taxable_amount": str(base), "tax": str(tax), "total": str(total)}
