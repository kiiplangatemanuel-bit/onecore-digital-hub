"""Source-backed, tenant and branch scoped OneCore BI reporting APIs.

This first BI increment deliberately uses an allow-listed set of source tables.
It does not accept SQL, ORM model names, arbitrary columns or expressions from
clients. Every report is derived from operational records and posted ledger rows.
"""
from __future__ import annotations

import csv
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from io import StringIO, BytesIO
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.authorization import branch_scope_ids, can_access_branch, require_permission, has_effective_permission
from app.core.database import get_db
from app.core.hr_payroll_models import HREmployee
from app.core.models import (
    AccountingAccount, AccountingInvoice, AccountingJournal, AuditEvent,
    AccountingJournalLine, InventoryStockMovement, POSSale,
    ProcurementPurchaseOrder, ProcurementPurchaseOrderLine, Record, User, Organization,
)
from app.core.security import current_user
from app.core.tenancy import active_membership, _has_active_module_entitlement

router = APIRouter(prefix="/api/v1/bi", tags=["business intelligence"])

REPORTS = {
    "finance": {"label": "Financial ledger activity", "module": "finance"},
    "sales": {"label": "Sales performance", "module": "pos"},
    "inventory": {"label": "Inventory movements", "module": "inventory"},
    "hr": {"label": "Workforce summary", "module": "hr"},
    "procurement": {"label": "Procurement commitments", "module": "procurement"},
    "industry": {"label": "Industry operations", "module": "reports"},
}


def _period(start_date: date, end_date: date, timezone_name: str = "UTC"):
    if start_date > end_date:
        raise HTTPException(422, "start_date must not be after end_date")
    if (end_date - start_date).days > 3660:
        raise HTTPException(422, "Report date range cannot exceed ten years")
    try:
        local_zone = ZoneInfo(timezone_name or "UTC")
    except Exception as exc:
        raise HTTPException(422, "Organization timezone is invalid") from exc
    start_local = datetime.combine(start_date, time.min, local_zone)
    end_local = datetime.combine(end_date + timedelta(days=1), time.min, local_zone)
    return start_local.astimezone(timezone.utc), end_local.astimezone(timezone.utc)


def _organization_timezone(db, organization_id: int) -> str:
    organization = db.get(Organization, organization_id)
    return organization.timezone if organization and organization.timezone else "UTC"


def _scope(query, model, membership, branch_id):
    allowed = branch_scope_ids(membership)
    if branch_id is not None:
        if not can_access_branch(membership, branch_id):
            raise HTTPException(404, "Branch not found")
        query = query.filter(model.branch_id == branch_id)
    elif allowed is not None:
        query = query.filter(model.branch_id.in_(allowed)) if allowed else query.filter(False)
    return query


def _authorize(membership, db, module):
    require_permission(membership, "read")
    if not _has_active_module_entitlement(db, membership.organization_id, module):
        raise HTTPException(403, f"The {module} solution is not entitled for this organization")
    if not has_effective_permission(db, membership, module, "read"):
        raise HTTPException(403, f"Read access to {module} reporting is not granted")


def _decimal(value):
    return str(Decimal(str(value or 0)).quantize(Decimal("0.01")))


@router.get("/reports")
def report_catalog(
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Return only report definitions the active membership can read."""
    require_permission(membership, "read")
    return [
        {"key": key, **definition}
        for key, definition in REPORTS.items()
        if _has_active_module_entitlement(db, membership.organization_id, definition["module"]) and has_effective_permission(db, membership, definition["module"], "read")
    ]


@router.get("/dashboard")
def executive_dashboard(
    start_date: date = Query(...),
    end_date: date = Query(...),
    branch_id: str | None = None,
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Permission-aware executive snapshot; values retain their source currency."""
    start, end = _period(start_date, end_date, _organization_timezone(db, membership.organization_id))
    cards = []
    if _has_active_module_entitlement(db, membership.organization_id, "finance") and has_effective_permission(db, membership, "finance", "read"):
        q = db.query(
            AccountingJournalLine,
            AccountingJournal,
        ).join(AccountingJournal, AccountingJournal.id == AccountingJournalLine.journal_id).filter(
            AccountingJournal.organization_id == membership.organization_id,
            AccountingJournalLine.organization_id == membership.organization_id,
            AccountingJournal.status == "posted",
            AccountingJournal.entry_date >= start,
            AccountingJournal.entry_date < end,
        )
        if branch_id is not None and not can_access_branch(membership, branch_id):
            raise HTTPException(404, "Branch not found")
        allowed = branch_scope_ids(membership)
        if branch_id is not None:
            q = q.filter(AccountingJournalLine.branch_id == branch_id)
        elif allowed is not None:
            q = q.filter(AccountingJournalLine.branch_id.in_(allowed)) if allowed else q.filter(False)
        totals = q.with_entities(
            func.coalesce(func.sum(AccountingJournalLine.debit), 0),
            func.coalesce(func.sum(AccountingJournalLine.credit), 0),
        ).first()
        cards.append({"key": "posted_ledger", "module": "finance",
                      "debits": _decimal(totals[0]), "credits": _decimal(totals[1])})
    if _has_active_module_entitlement(db, membership.organization_id, "pos") and has_effective_permission(db, membership, "pos", "read"):
        q = db.query(POSSale).filter(
            POSSale.organization_id == membership.organization_id,
            POSSale.status == "posted", POSSale.created_at >= start, POSSale.created_at < end,
        )
        q = _scope(q, POSSale, membership, branch_id)
        rows = q.with_entities(POSSale.currency, func.count(POSSale.id),
                               func.coalesce(func.sum(POSSale.total_amount), 0)).group_by(POSSale.currency).all()
        cards.append({"key": "sales", "module": "pos", "currencies": [
            {"currency": c, "transactions": int(n), "total": _decimal(v)} for c, n, v in rows]})
    if _has_active_module_entitlement(db, membership.organization_id, "inventory") and has_effective_permission(db, membership, "inventory", "read"):
        q = db.query(InventoryStockMovement).filter(
            InventoryStockMovement.organization_id == membership.organization_id,
            InventoryStockMovement.created_at >= start, InventoryStockMovement.created_at < end,
        )
        q = _scope(q, InventoryStockMovement, membership, branch_id)
        cards.append({"key": "inventory_movements", "module": "inventory",
                      "count": int(q.count())})
    if _has_active_module_entitlement(db, membership.organization_id, "hr") and has_effective_permission(db, membership, "hr", "read"):
        q = db.query(HREmployee).filter(HREmployee.organization_id == membership.organization_id)
        q = _scope(q, HREmployee, membership, branch_id)
        cards.append({"key": "employees", "module": "hr",
                      "active": int(q.filter(HREmployee.employment_status == "active").count()),
                      "total": int(q.count())})
    if _has_active_module_entitlement(db, membership.organization_id, "procurement") and has_effective_permission(db, membership, "procurement", "read"):
        q = db.query(ProcurementPurchaseOrder).filter(
            ProcurementPurchaseOrder.organization_id == membership.organization_id,
            ProcurementPurchaseOrder.created_at >= start, ProcurementPurchaseOrder.created_at < end,
        )
        q = _scope(q, ProcurementPurchaseOrder, membership, branch_id)
        cards.append({"key": "purchase_orders", "module": "procurement", "count": int(q.count())})
    return {"period": {"start_date": start_date.isoformat(), "end_date": end_date.isoformat()},
            "branch_id": branch_id, "cards": cards,
            "currency_note": "Financial values are grouped by currency; unlike currencies are never combined."}


def _report_rows(key, membership, db, start, end, branch_id):
    org = membership.organization_id
    if key == "finance":
        _authorize(membership, db, "finance")
        q = db.query(AccountingAccount.code, AccountingAccount.name,
                     func.coalesce(func.sum(AccountingJournalLine.debit), 0).label("debits"),
                     func.coalesce(func.sum(AccountingJournalLine.credit), 0).label("credits")).join(
            AccountingJournalLine, AccountingJournalLine.account_id == AccountingAccount.id
        ).join(AccountingJournal, AccountingJournal.id == AccountingJournalLine.journal_id).filter(
            AccountingAccount.organization_id == org,
            AccountingJournalLine.organization_id == org,
            AccountingJournal.status == "posted",
            AccountingJournal.entry_date >= start, AccountingJournal.entry_date < end,
        )
        allowed = branch_scope_ids(membership)
        if branch_id is not None:
            if not can_access_branch(membership, branch_id): raise HTTPException(404, "Branch not found")
            q = q.filter(AccountingJournalLine.branch_id == branch_id)
        elif allowed is not None:
            q = q.filter(AccountingJournalLine.branch_id.in_(allowed)) if allowed else q.filter(False)
        rows = q.group_by(AccountingAccount.code, AccountingAccount.name).order_by(AccountingAccount.code).all()
        return [{"account_code": code, "account_name": name, "debits": _decimal(debit),
                 "credits": _decimal(credit), "net_debit": _decimal(Decimal(str(debit or 0))-Decimal(str(credit or 0)))}
                for code, name, debit, credit in rows]
    if key == "sales":
        _authorize(membership, db, "pos")
        q = db.query(POSSale).filter(POSSale.organization_id == org, POSSale.status == "posted",
                                     POSSale.created_at >= start, POSSale.created_at < end)
        q = _scope(q, POSSale, membership, branch_id)
        rows = q.with_entities(func.date(POSSale.created_at), POSSale.currency,
                               func.count(POSSale.id), func.sum(POSSale.total_amount)).group_by(
            func.date(POSSale.created_at), POSSale.currency).order_by(func.date(POSSale.created_at)).all()
        return [{"date": str(day), "currency": currency, "transactions": int(count),
                 "sales_total": _decimal(total)} for day, currency, count, total in rows]
    if key == "inventory":
        _authorize(membership, db, "inventory")
        q = db.query(InventoryStockMovement).filter(InventoryStockMovement.organization_id == org,
            InventoryStockMovement.created_at >= start, InventoryStockMovement.created_at < end)
        q = _scope(q, InventoryStockMovement, membership, branch_id)
        rows = q.with_entities(InventoryStockMovement.movement_type,
            func.count(InventoryStockMovement.id), func.sum(InventoryStockMovement.quantity_delta)).group_by(
            InventoryStockMovement.movement_type).order_by(InventoryStockMovement.movement_type).all()
        return [{"movement_type": kind, "movement_count": int(count),
                 "net_quantity_delta": str(Decimal(str(quantity or 0)).quantize(Decimal("0.001")))}
                for kind, count, quantity in rows]
    if key == "hr":
        _authorize(membership, db, "hr")
        q = db.query(HREmployee).filter(HREmployee.organization_id == org,
                                        HREmployee.hire_date < end).filter(
            HREmployee.termination_date.is_(None) | (HREmployee.termination_date >= start))
        q = _scope(q, HREmployee, membership, branch_id)
        rows = q.with_entities(HREmployee.employment_status, HREmployee.department,
                               func.count(HREmployee.id)).group_by(
            HREmployee.employment_status, HREmployee.department).order_by(
            HREmployee.employment_status, HREmployee.department).all()
        return [{"employment_status": status, "department": department or "Unassigned",
                 "employee_count": int(count)} for status, department, count in rows]
    if key == "procurement":
        _authorize(membership, db, "procurement")
        q = db.query(ProcurementPurchaseOrder).filter(ProcurementPurchaseOrder.organization_id == org,
            ProcurementPurchaseOrder.created_at >= start, ProcurementPurchaseOrder.created_at < end)
        q = _scope(q, ProcurementPurchaseOrder, membership, branch_id)
        rows = q.outerjoin(ProcurementPurchaseOrderLine,
            (ProcurementPurchaseOrderLine.purchase_order_id == ProcurementPurchaseOrder.id) &
            (ProcurementPurchaseOrderLine.organization_id == org)).with_entities(
            ProcurementPurchaseOrder.status, ProcurementPurchaseOrder.currency,
            func.count(func.distinct(ProcurementPurchaseOrder.id)),
            func.coalesce(func.sum(ProcurementPurchaseOrderLine.quantity_ordered * ProcurementPurchaseOrderLine.unit_cost), 0),
        ).group_by(ProcurementPurchaseOrder.status, ProcurementPurchaseOrder.currency).all()
        return [{"status": status, "currency": currency, "purchase_order_count": int(count),
                 "ordered_value": _decimal(value)}
                for status, currency, count, value in rows]
    if key == "industry":
        _authorize(membership, db, "reports")
        q = db.query(Record).filter(Record.organization_id == org,
                                    Record.created_at >= start, Record.created_at < end)
        q = _scope(q, Record, membership, branch_id)
        rows = q.with_entities(Record.module_key, Record.record_type, func.count(Record.id)).group_by(
            Record.module_key, Record.record_type).order_by(Record.module_key, Record.record_type).all()
        return [{"module": module, "record_type": record_type, "record_count": int(count)}
                for module, record_type, count in rows]
    raise HTTPException(404, "Unknown report")


@router.get("/reports/{report_key}")
def run_report(
    report_key: str,
    start_date: date = Query(...),
    end_date: date = Query(...),
    branch_id: str | None = None,
    export: str = Query("json", pattern="^(json|csv|pdf)$"),
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    if report_key not in REPORTS:
        raise HTTPException(404, "Unknown report")
    start, end = _period(start_date, end_date, _organization_timezone(db, membership.organization_id))
    rows = _report_rows(report_key, membership, db, start, end, branch_id)
    if export == "json":
        return {"report": report_key, "period": {"start_date": start_date.isoformat(),
                "end_date": end_date.isoformat()}, "branch_id": branch_id, "row_count": len(rows), "rows": rows}
    fields = list(rows[0].keys()) if rows else ["no_data"]
    if export == "csv":
        stream = StringIO()
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows: writer.writerow(row)
        db.add(AuditEvent(actor_user_id=user.id, organization_id=membership.organization_id, action="bi.report.exported", resource_type="bi_report", resource_id=report_key, detail=f"format={export}; start={start_date.isoformat()}; end={end_date.isoformat()}; branch={branch_id}; rows={len(rows)}"))
        db.commit()
        stream.seek(0)
        return StreamingResponse(iter([stream.getvalue()]), media_type="text/csv", headers={"Content-Disposition": f"attachment; filename=onecore-{report_key}-{start_date}-{end_date}.csv"})
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import landscape, A4
        from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
        from reportlab.lib.styles import getSampleStyleSheet
        buffer = BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=landscape(A4))
        styles = getSampleStyleSheet()
        data = [fields] + [[str(row.get(field, "")) for field in fields] for row in rows]
        table = Table(data, repeatRows=1)
        table.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#1f2937")), ("TEXTCOLOR",(0,0),(-1,0),colors.white), ("GRID",(0,0),(-1,-1),0.25,colors.grey), ("FONTSIZE",(0,0),(-1,-1),7), ("VALIGN",(0,0),(-1,-1),"TOP")]))
        from app.core.pdf_branding import organization_pdf_page
        page_brand = organization_pdf_page(db, membership.organization_id)
        doc.build([Paragraph(f"{report_key.title()} Report", styles["Title"]), Paragraph(f"{start_date.isoformat()} to {end_date.isoformat()}", styles["Normal"]), Spacer(1, 12), table], onFirstPage=page_brand, onLaterPages=page_brand)
        buffer.seek(0)
        db.add(AuditEvent(actor_user_id=user.id, organization_id=membership.organization_id, action="bi.report.exported", resource_type="bi_report", resource_id=report_key, detail=f"format={export}; start={start_date.isoformat()}; end={end_date.isoformat()}; branch={branch_id}; rows={len(rows)}"))
        db.commit()
        return StreamingResponse(buffer, media_type="application/pdf", headers={"Content-Disposition": f"attachment; filename=onecore-{report_key}-{start_date}-{end_date}.pdf"})
    except ImportError:
        raise HTTPException(503, "PDF export dependency is unavailable")


@router.get("/reconciliation/invoices")
def invoice_general_ledger_reconciliation(
    start_date: date = Query(...),
    end_date: date = Query(...),
    branch_id: str | None = None,
    membership=Depends(active_membership),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Compare posted invoice source totals to their linked journal and GL balance.

    The GL control is journal-level debit/credit equality; invoice total is shown
    separately because the journal also contains revenue, tax and control lines.
    """
    _authorize(membership, db, "finance")
    start, end = _period(start_date, end_date, _organization_timezone(db, membership.organization_id))
    q = db.query(AccountingInvoice).filter(
        AccountingInvoice.organization_id == membership.organization_id,
        AccountingInvoice.status.in_(("posted", "partially_paid", "paid")),
        AccountingInvoice.issue_date >= start, AccountingInvoice.issue_date < end,
    )
    q = _scope(q, AccountingInvoice, membership, branch_id)
    invoices = q.order_by(AccountingInvoice.issue_date, AccountingInvoice.id).all()
    journal_ids = sorted({row.journal_id for row in invoices if row.journal_id is not None})
    totals = {}
    if journal_ids:
        lines = db.query(AccountingJournalLine.journal_id,
            func.coalesce(func.sum(AccountingJournalLine.debit), 0),
            func.coalesce(func.sum(AccountingJournalLine.credit), 0)).filter(
            AccountingJournalLine.organization_id == membership.organization_id,
            AccountingJournalLine.journal_id.in_(journal_ids),
        ).group_by(AccountingJournalLine.journal_id).all()
        totals = {jid: (Decimal(str(debit or 0)), Decimal(str(credit or 0)))
                  for jid, debit, credit in lines}
    control_totals = {}
    if journal_ids:
        control_lines = db.query(AccountingJournalLine.journal_id, AccountingJournalLine.account_id,
            func.coalesce(func.sum(AccountingJournalLine.debit), 0),
            func.coalesce(func.sum(AccountingJournalLine.credit), 0)).filter(
            AccountingJournalLine.organization_id == membership.organization_id,
            AccountingJournalLine.journal_id.in_(journal_ids),
        ).group_by(AccountingJournalLine.journal_id, AccountingJournalLine.account_id).all()
        control_totals = {(jid, account_id): (Decimal(str(debit or 0)), Decimal(str(credit or 0)))
                          for jid, account_id, debit, credit in control_lines}
    rows = []
    for invoice in invoices:
        debit, credit = totals.get(invoice.journal_id, (Decimal("0"), Decimal("0")))
        control_debit, control_credit = control_totals.get((invoice.journal_id, invoice.control_account_id), (Decimal("0"), Decimal("0")))
        source_total = Decimal(str(invoice.total or 0))
        gl_control_amount = control_debit if invoice.invoice_type == "receivable" else control_credit
        rows.append({"invoice_id": invoice.id, "invoice_number": invoice.invoice_number,
            "invoice_type": invoice.invoice_type, "currency": invoice.currency,
            "source_total": _decimal(invoice.total), "journal_id": invoice.journal_id,
            "gl_debits": _decimal(debit), "gl_credits": _decimal(credit),
            "gl_control_debit": _decimal(control_debit), "gl_control_credit": _decimal(control_credit),
            "gl_control_amount": _decimal(gl_control_amount),
            "source_matches_gl_control": bool(invoice.journal_id is not None and source_total == gl_control_amount),
            "journal_balanced": bool(invoice.journal_id is not None and debit == credit),
            "source_journal_linked": invoice.journal_id is not None})
    return {"period": {"start_date": start_date.isoformat(), "end_date": end_date.isoformat()},
        "invoice_count": len(rows), "unlinked_count": sum(not x["source_journal_linked"] for x in rows),
        "unbalanced_journal_count": sum(not x["journal_balanced"] for x in rows),
        "source_gl_mismatch_count": sum(not x["source_matches_gl_control"] for x in rows),
        "rows": rows}
