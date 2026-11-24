"""OSCU v2.0 sales payload builder. No network or secrets are handled here."""
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from zoneinfo import ZoneInfo

CENT = Decimal("0.01")
NAIROBI = ZoneInfo("Africa/Nairobi")


def _money(value):
    return Decimal(str(value or 0)).quantize(CENT, rounding=ROUND_HALF_UP)


def _dt(value):
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(NAIROBI)


def build_oscu_sales_request(*, taxpayer, branch, invoice, cmc_key, register_id="ONECORE"):
    if invoice.tax_direction != "output":
        raise ValueError("Only sales/output invoices can be sent through OSCU sales submission")
    if invoice.currency != "KES":
        raise ValueError("OSCU sales submission currently requires KES; convert/settle FX invoices before submission")
    if not invoice.lines:
        raise ValueError("OSCU sales invoice must contain at least one item")
    if not invoice.invoice_reference or len(invoice.invoice_reference) > 50:
        raise ValueError("Trader invoice reference must contain 1–50 characters")
    if not branch.kra_branch_code or len(branch.kra_branch_code) != 2:
        raise ValueError("A two-character KRA branch code is required")
    if not branch.kra_scu_id or not cmc_key:
        raise ValueError("An initialized OSCU device and communication key are required")

    taxable = {letter: Decimal("0.00") for letter in "ABCDE"}
    tax_amounts = {letter: Decimal("0.00") for letter in "ABCDE"}
    rates = {letter: None for letter in "ABCDE"}
    items = []
    for index, line in enumerate(invoice.lines, start=1):
        tax_type = str(line.get("kra_tax_type") or "")
        if tax_type not in taxable:
            raise ValueError("Each invoice line must have a valid KRA tax type A–E")
        rate = Decimal(str(line.get("tax_rate") or 0))
        if rates[tax_type] is not None and rates[tax_type] != rate:
            raise ValueError("One OSCU tax type cannot contain multiple rates in a single invoice")
        rates[tax_type] = rate
        qty = Decimal(str(line.get("quantity") or 0))
        price = Decimal(str(line.get("unit_price") or 0))
        base = _money(line.get("subtotal"))
        tax = _money(line.get("tax_amount"))
        total = _money(line.get("total"))
        gross = _money(qty * price)
        discount = _money(gross - base)
        if qty <= 0 or discount < 0 or _money(base + tax) != total:
            raise ValueError("Invoice line amounts do not reconcile for OSCU submission")
        discount_rate = (discount / gross * Decimal("100")) if gross else Decimal("0")
        package_quantity = Decimal(str(line.get("package_quantity") or 1))
        taxable[tax_type] += base
        tax_amounts[tax_type] += tax
        items.append({
            "itemSeq": index,
            "itemCd": line.get("kra_item_code"),
            "itemClsCd": line.get("item_classification_code") or None,
            "itemNm": line.get("item_name"),
            "bcd": None,
            "pkgUnitCd": line.get("packaging_unit_code"),
            "pkg": float(package_quantity * qty),
            "qtyUnitCd": line.get("quantity_unit_code"),
            "qty": float(qty),
            "prc": float(price),
            "splyAmt": float(gross),
            "dcRt": float(discount_rate.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
            "dcAmt": float(discount),
            "isrccCd": None,
            "isrccNm": None,
            "isrcRt": None,
            "isrcAmt": None,
            "taxTyCd": tax_type,
            "taxblAmt": float(base),
            "taxAmt": float(tax),
            "totAmt": float(total),
        })
    if _money(sum(taxable.values())) != _money(invoice.subtotal):
        raise ValueError("KRA tax-type taxable bases do not reconcile to the immutable invoice subtotal")
    if _money(sum(tax_amounts.values())) != _money(invoice.tax_total):
        raise ValueError("KRA tax-type tax amounts do not reconcile to the immutable invoice tax total")
    if _money(sum(taxable.values()) + sum(tax_amounts.values())) != _money(invoice.total):
        raise ValueError("KRA item totals do not reconcile to the immutable invoice total")
    dt = _dt(invoice.issue_date)
    validated_at = datetime.now(NAIROBI)
    for item in items:
        if not item["itemCd"] or not item["itemNm"] or not item["pkgUnitCd"] or not item["qtyUnitCd"]:
            raise ValueError("Every OSCU item requires a mapped KRA item code, name, packaging unit and quantity unit")
    payload = {
        "tin": taxpayer.kra_pin,
        "bhfId": branch.kra_branch_code,
        "cmcKey": cmc_key,
        "trdInvcNo": invoice.invoice_reference,
        "invcNo": invoice.id,
        "orgInvcNo": 0,
        "custTin": invoice.customer_pin or None,
        "custNm": invoice.customer_name or None,
        "salesTyCd": "N",
        "rcptTyCd": "S",
        "pmtTyCd": invoice.payment_type_code or None,
        "salesSttsCd": "02",
        "cfmDt": validated_at.strftime("%Y%m%d%H%M%S"),
        "salesDt": dt.strftime("%Y%m%d"),
        "stockRlsDt": None,
        "cnclReqDt": None,
        "cnclDt": None,
        "rfdDt": None,
        "rfdRsnCd": None,
        "totItemCnt": len(items),
        "taxblAmtA": float(_money(taxable["A"])),
        "taxblAmtB": float(_money(taxable["B"])),
        "taxblAmtC": float(_money(taxable["C"])),
        "taxblAmtD": float(_money(taxable["D"])),
        "taxblAmtE": float(_money(taxable["E"])),
        "taxRtA": float((rates["A"] or Decimal("0")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
        "taxRtB": float((rates["B"] or Decimal("0")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
        "taxRtC": float((rates["C"] or Decimal("0")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
        "taxRtD": float((rates["D"] or Decimal("0")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
        "taxRtE": float((rates["E"] or Decimal("0")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
        "taxAmtA": float(_money(tax_amounts["A"])),
        "taxAmtB": float(_money(tax_amounts["B"])),
        "taxAmtC": float(_money(tax_amounts["C"])),
        "taxAmtD": float(_money(tax_amounts["D"])),
        "taxAmtE": float(_money(tax_amounts["E"])),
        "totTaxblAmt": float(_money(sum(taxable.values()))),
        "totTaxAmt": float(_money(invoice.tax_total)),
        "totAmt": float(_money(invoice.total)),
        "prchrAcptcYn": "N",
        "remark": None,
        "regrId": register_id[:20],
        "regrNm": "OneCore Digital Hub",
        "modrId": register_id[:20],
        "modrNm": "OneCore Digital Hub",
        "receipt": {
            "custTin": invoice.customer_pin or None,
            "custMblNo": None,
            "rcptPbctDt": validated_at.strftime("%Y%m%d%H%M%S"),
            "trdeNm": taxpayer.trade_name,
            "adrs": None,
            "topMsg": None,
            "btmMsg": None,
            "prchrAcptcYn": "N",
        },
        "itemList": items,
    }
    return payload
