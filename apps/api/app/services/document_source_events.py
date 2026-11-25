"""Transactional adapters that mirror approved SQL workflow events into tenant Records.

The mirror contains only explicitly allow-listed fields; encrypted clinical notes,
government identifiers and credentials are never copied into the document pipeline.
"""
from __future__ import annotations

import hashlib
import json
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import event
from sqlalchemy.orm import Session

from app.core.models import (
    AccountingInvoice, HealthcareEncounter, POSSale, ProcurementPurchaseOrder,
    CRMSalesOrder, SchoolAttendance, SchoolAssessment, SchoolClass,
)
from app.core.hr_payroll_models import PayrollRun, PayrollPayslip, HREmployee, HRLeaveRequest
from app.core.inventory_models import InventoryWarehouse, InventoryTransfer, InventoryStocktake, InventoryReservation
from app.core.sacco_models import SaccoMember, SaccoFinancialTransaction
from app.core.sacco_loan_models import SaccoLoanApplication
from app.core.models import Record


def _scalar(value):
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    return None


def _snapshot(obj, fields):
    return {field: _scalar(getattr(obj, field, None)) for field in fields
            if _scalar(getattr(obj, field, None)) is not None}


def _actor(obj, fallback=None):
    for name in ("created_by", "requested_by", "recorded_by", "cashier_user_id", "clinician_user_id",
                 "created_by_user_id", "reviewed_by", "paid_by", "approved_by"):
        value = getattr(obj, name, None)
        if value:
            return int(value)
    return fallback


def _adapter(obj, session):
    """Return a minimal tenant event projection for a supported SQL workflow model."""
    if isinstance(obj, AccountingInvoice):
        if obj.status not in {"posted", "paid", "partially_paid", "overdue"}:
            return None
        return ("finance", "invoice", ["invoice_number", "invoice_type", "issue_date", "due_date",
            "currency", "subtotal", "tax_total", "total", "amount_paid", "status", "branch_id"],
            _actor(obj), obj.branch_id)
    if isinstance(obj, PayrollRun):
        if obj.status not in {"approved", "paid", "completed"}:
            return None
        return ("hr", "payroll_run", ["period_start", "period_end", "status", "currency",
            "employee_count", "gross_total", "deductions_total", "net_total",
            "employer_cost_total", "payment_reference", "branch_id"],
            _actor(obj), obj.branch_id)
    if isinstance(obj, PayrollPayslip):
        run = session.get(PayrollRun, obj.payroll_run_id)
        if not run or run.status not in {"paid", "completed"}:
            return None
        return ("hr", "payslip", ["employee_number", "employee_name", "currency",
            "gross_pay", "taxable_pay", "paye", "nssf_employee", "shif_employee",
            "housing_levy_employee", "total_deductions", "net_pay", "created_at"],
            _actor(run), run.branch_id)
    if isinstance(obj, HRLeaveRequest):
        if obj.status not in {"approved", "rejected"}:
            return None
        return ("hr", "leave", ["leave_type", "start_date", "end_date", "days",
            "reason", "status", "decision_note", "decided_at", "branch_id"],
            _actor(obj), obj.branch_id)
    if isinstance(obj, HREmployee):
        if obj.employment_status not in {"active", "terminated"}:
            return None
        return ("hr", "employee", ["employee_number", "first_name", "last_name",
            "department", "job_title", "employment_type", "employment_status",
            "hire_date", "termination_date", "currency", "branch_id"],
            _actor(obj), obj.branch_id)
    if isinstance(obj, InventoryTransfer):
        if obj.status not in {"received", "completed"}:
            return None
        warehouse = session.get(InventoryWarehouse, obj.source_warehouse_id)
        return ("inventory", "transfer", ["transfer_number", "status", "tracking_reference",
            "dispatched_at", "received_at"], _actor(obj), warehouse.branch_id if warehouse else None)
    if isinstance(obj, InventoryStocktake):
        if obj.status != "approved":
            return None
        warehouse = session.get(InventoryWarehouse, obj.warehouse_id)
        return ("inventory", "stocktake", ["status", "note", "approved_at", "created_at"],
            _actor(obj), warehouse.branch_id if warehouse else None)
    if isinstance(obj, InventoryReservation):
        if obj.status not in {"consumed", "released", "expired"}:
            return None
        warehouse = session.get(InventoryWarehouse, obj.warehouse_id)
        return ("inventory", "reservation", ["source_type", "source_reference",
            "quantity", "status", "expires_at", "created_at"], _actor(obj),
            warehouse.branch_id if warehouse else None)
    if isinstance(obj, POSSale):
        if obj.status != "posted":
            return None
        return ("pos", "sale", ["client_transaction_id", "total_amount", "subtotal_amount",
            "discount_amount", "tax_amount", "currency", "status", "created_at"],
            _actor(obj), obj.branch_id)
    if isinstance(obj, CRMSalesOrder):
        if obj.status not in {"confirmed", "fulfilled", "completed"}:
            return None
        return ("sales", "sales_order", ["order_number", "currency", "subtotal",
            "tax_total", "total", "status", "confirmed_at", "created_at"],
            _actor(obj), obj.branch_id)
    if isinstance(obj, ProcurementPurchaseOrder):
        if obj.status not in {"approved", "sent", "received", "completed"}:
            return None
        return ("procurement", "purchase_order", ["order_number", "status", "currency",
            "notes", "approved_at", "created_at"], _actor(obj), obj.branch_id)
    if isinstance(obj, SaccoMember):
        if obj.status != "active":
            return None
        return ("sacco", "member", ["member_number", "full_name", "status",
            "reviewed_at", "created_at"], _actor(obj), obj.branch_id)
    if isinstance(obj, SaccoFinancialTransaction):
        if obj.status != "posted":
            return None
        return ("sacco", "member_transaction", ["member_id", "account_type",
            "transaction_type", "amount", "currency", "reference", "status", "created_at"],
            _actor(obj), obj.branch_id)
    if isinstance(obj, SaccoLoanApplication):
        if obj.status not in {"approved_pending_disbursement", "active", "settled"}:
            return None
        return ("sacco_loans", "loan_application", ["member_id", "principal", "term_months",
            "purpose", "assessment_status", "status", "created_at"], _actor(obj), obj.branch_id)
    if isinstance(obj, SchoolAttendance):
        return ("school_advanced", "attendance", ["attendance_date", "status", "note"],
            _actor(obj), obj.branch_id)
    if isinstance(obj, SchoolAssessment):
        if obj.status not in {"published", "moderated"}:
            return None
        school_class = session.get(SchoolClass, obj.class_id)
        return ("school_advanced", "assessment", ["title", "academic_year", "term",
            "maximum_score", "weight", "status", "published_at"], _actor(obj),
            school_class.branch_id if school_class else None)
    if isinstance(obj, HealthcareEncounter):
        if obj.status not in {"closed", "discharged", "completed"}:
            return None
        # Never copy encrypted_clinical_note into generic document records.
        return ("healthcare_hospital", "clinical_encounter", ["patient_id", "encounter_type",
            "status", "created_at", "closed_at"], _actor(obj), obj.branch_id)
    return None


def _event_record_exists(session, organization_id, module_key, record_type, source_model, source_id, digest):
    rows = session.query(Record).filter_by(
        organization_id=organization_id, module_key="document_source_events", record_type="source_event",
    ).order_by(Record.id.desc()).limit(1000).all()
    return any(
        (row.data or {}).get("source_module_key") == module_key
        and (row.data or {}).get("source_record_type") == record_type
        and (row.data or {}).get("source_model") == source_model
        and str((row.data or {}).get("source_model_id")) == str(source_id)
        and (row.data or {}).get("source_hash") == digest
        for row in rows
    )


@event.listens_for(Session, "before_flush")
def _capture_document_sources(session, flush_context, instances):
    if session.info.get("onecore_document_source_capture"):
        return
    pending = []
    for obj in list(session.new) + [item for item in session.dirty if session.is_modified(item, include_collections=False)]:
        if isinstance(obj, (
            AccountingInvoice, PayrollRun, PayrollPayslip, HRLeaveRequest, HREmployee,
            InventoryTransfer, InventoryStocktake, InventoryReservation, POSSale,
            CRMSalesOrder, ProcurementPurchaseOrder, SaccoMember,
            SaccoFinancialTransaction, SaccoLoanApplication, HealthcareEncounter,
            SchoolAttendance, SchoolAssessment,
        )):
            pending.append(obj)
    if pending:
        session.info["onecore_document_source_pending"] = pending


@event.listens_for(Session, "after_flush_postexec")
def _emit_document_source_events(session, flush_context):
    pending = session.info.pop("onecore_document_source_pending", [])
    if not pending or session.info.get("onecore_document_source_emitting"):
        return
    session.info["onecore_document_source_emitting"] = True
    try:
        for obj in pending:
            organization_id = getattr(obj, "organization_id", None)
            source_id = getattr(obj, "id", None)
            if not organization_id or not source_id:
                continue
            adapted = _adapter(obj, session)
            if not adapted:
                continue
            module_key, record_type, fields, actor_id, branch_id = adapted
            if not actor_id:
                continue
            values = _snapshot(obj, fields)
            if isinstance(obj, HealthcareEncounter):
                values["patient_id"] = int(obj.patient_id)
            source_model = type(obj).__name__
            digest = hashlib.sha256(json.dumps(values, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
            with session.no_autoflush:
                if _event_record_exists(session, organization_id, module_key, record_type,
                                        source_model, source_id, digest):
                    continue
            event_data = {
                "source_event": True, "source_module_key": module_key,
                "source_record_type": record_type, "source_model": source_model,
                "source_model_id": int(source_id), "source_hash": digest,
                "source_snapshot": values,
            }
            session.add(Record(
                organization_id=organization_id, module_key="document_source_events",
                record_type="source_event", data=event_data,
                branch_id=str(branch_id) if branch_id else None, created_by=actor_id,
            ))
    finally:
        session.info.pop("onecore_document_source_emitting", None)
