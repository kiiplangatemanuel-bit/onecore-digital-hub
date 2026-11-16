"""Idempotently seed realistic, non-transactional QA workspace records.

The script only targets the reserved marked QA tenant. It defaults to dry-run;
pass --apply after reviewing the counts. It never calls external providers.
"""
import argparse
from collections import Counter

from app.core.database import SessionLocal
from app.core.models import AuditEvent, Membership, Organization, Record, User
from app.core.platform_catalog_models import PlatformModule, PlatformProduct
from app.core.security import (
    set_verified_branch_scope,
    set_verified_organization_context,
    set_verified_user_context,
)
from app.core.tenancy import _has_active_module_entitlement

QA_SLUG = "onecore-production-qa"
SEED_BATCH = "onecore-production-qa-v1"

FIXTURE_TYPES = {
    "crm": ("contact", {"company": "Savanna Supplies", "stage": "qualified", "consent": "test_only"}),
    "billing": ("invoice", {"currency": "KES", "amount": 12500, "status": "draft", "paid": False}),
    "finance": ("journal", {"currency": "KES", "debit": 25000, "credit": 25000, "balanced": True, "posted": False}),
    "hr": ("employee", {"department": "Operations", "employment_status": "active", "payroll_status": "not_processed"}),
    "inventory": ("stock_item", {"sku_prefix": "QA-SKU", "quantity": 40, "reorder_level": 8, "unit": "piece"}),
    "procurement": ("purchase_request", {"supplier": "QA General Supplies", "currency": "KES", "status": "draft"}),
    "pos": ("sale", {"currency": "KES", "items": 2, "payment_status": "unpaid", "receipt_status": "test_only"}),
    "customer-admin": ("organization_admin_record", {"branch_code_prefix": "QA-BR", "role": "org_admin", "status": "active"}),
    "documents": ("document_metadata", {"file_name_prefix": "qa-document", "classification": "internal", "uploaded": False}),
    "reports": ("report_run", {"period": "2026-Q4", "format": "json", "status": "sample"}),
    "workflows": ("workflow_case", {"workflow": "QA approval flow", "stage": "draft", "external_notifications": False}),
    "ai": ("ai_usage_sample", {"provider": "mock", "tokens": 120, "billed": False, "external_call": False}),
    "school": ("learner_record", {"admission_prefix": "QA-STU", "class_name": "Grade 5", "enrollment_status": "sample"}),
    "hospital": ("appointment_record", {"patient_ref_prefix": "QA-PAT", "department": "Outpatient", "status": "scheduled_sample"}),
    "pharmacy": ("medicine_stock_sample", {"product_ref_prefix": "QA-MED", "batch_prefix": "QA-LOT", "quantity": 30, "dispensed": False}),
    "laboratory": ("lab_order_sample", {"sample_ref_prefix": "QA-LAB", "panel": "Full blood count", "result_status": "pending_sample"}),
    "sacco": ("member_account_sample", {"member_ref_prefix": "QA-MEM", "currency": "KES", "ledger_posted": False, "mpesa_initiated": False}),
    "property": ("property_unit_sample", {"property_ref_prefix": "QA-PROP", "unit_ref_prefix": "QA-UNIT", "lease_status": "available"}),
    "hotel": ("reservation_sample", {"reservation_ref_prefix": "QA-HOTEL", "room_prefix": "QA-ROOM", "payment_status": "unpaid"}),
    "restaurant": ("table_order_sample", {"order_ref_prefix": "QA-ORDER", "table_prefix": "QA-TABLE", "kitchen_status": "new", "payment_status": "unpaid"}),
    "industry": ("work_order_sample", {"work_order_prefix": "QA-WO", "asset_prefix": "QA-ASSET", "status": "planned"}),
    "developer": ("api_application_sample", {"application_ref_prefix": "QA-APP", "endpoint": "/api/v1/health", "api_key_created": False, "webhook_sent": False}),
}


def fixture_data(module_key: str, sequence: int) -> tuple[str, dict]:
    fixture_type, details = FIXTURE_TYPES.get(
        module_key,
        ("workspace_sample", {"status": "draft", "external_action": False}),
    )
    return fixture_type, {
        "qa_seed": True,
        "qa_seed_batch": SEED_BATCH,
        "sequence": sequence,
        "name": f"QA {module_key.replace('-', ' ').title()} Sample {sequence:02d}",
        "reference": f"QA-{module_key.upper().replace('-', '')}-{sequence:04d}",
        "status": "sample",
        "test_only": True,
        **details,
        "sample_index": sequence,
    }


def seed_qa_tenant(organization_id: int, actor_user_id: int, reason: str, apply: bool) -> dict:
    db = SessionLocal()
    try:
        set_verified_user_context(db, actor_user_id)
        set_verified_organization_context(db, organization_id)
        org = db.query(Organization).filter_by(
            id=organization_id, slug=QA_SLUG, is_test_tenant=True, is_active=True
        ).with_for_update().first()
        if org is None:
            raise RuntimeError("Target must be the active, marked OneCore Production QA organization.")

        actor = db.query(User).filter_by(id=actor_user_id, is_active=True).first()
        if actor is None:
            raise RuntimeError("Seed actor must be an existing active user.")
        membership = db.query(Membership).filter_by(
            user_id=actor.id, organization_id=org.id, is_active=True
        ).first()
        if membership is None or membership.role != "org_admin":
            raise RuntimeError("Seed actor must be an active organization administrator.")

        set_verified_user_context(db, actor.id)
        set_verified_organization_context(db, org.id)
        set_verified_branch_scope(db, membership.branch_scope)

        catalog = (
            db.query(PlatformModule, PlatformProduct.product_key)
            .join(PlatformProduct, PlatformProduct.id == PlatformModule.product_id)
            .filter(
                PlatformModule.status == "active",
                PlatformProduct.status == "active",
            )
            .order_by(PlatformModule.module_key)
            .all()
        )
        enabled_modules = [
            (module, product_key)
            for module, product_key in catalog
            if _has_active_module_entitlement(db, org.id, module.module_key)
        ]
        if not enabled_modules:
            raise RuntimeError("No active entitled modules found; verify catalogue migrations and tenant entitlements.")

        planned = Counter()
        inserts = []
        for module, _product_key in enabled_modules:
            rows = db.query(Record).filter_by(
                organization_id=org.id,
                module_key=module.module_key,
                record_type="qa_fixture",
            ).all()
            existing_sequences = {
                (row.data or {}).get("sequence")
                for row in rows
                if (row.data or {}).get("qa_seed_batch") == SEED_BATCH
            }
            missing = [n for n in range(1, 11) if n not in existing_sequences]
            planned[module.module_key] = len(missing)
            for sequence in missing:
                fixture_type, data = fixture_data(module.module_key, sequence)
                data["fixture_type"] = fixture_type
                inserts.append(Record(
                    organization_id=org.id,
                    module_key=module.module_key,
                    record_type="qa_fixture",
                    data=data,
                    branch_id=None,
                    created_by=actor.id,
                ))

        result = {
            "organization_id": org.id,
            "slug": org.slug,
            "modules": len(enabled_modules),
            "records_to_create": len(inserts),
            "records_by_module": dict(planned),
            "mode": "apply" if apply else "dry_run",
        }
        if apply:
            db.add_all(inserts)
            db.add(AuditEvent(
                organization_id=org.id,
                actor_user_id=actor.id,
                action="qa.test_fixtures_seeded",
                resource_type="qa_tenant",
                resource_id=str(org.id),
                detail=f"batch={SEED_BATCH};reason={reason.strip()};modules={len(enabled_modules)};records={len(inserts)}",
            ))
            db.commit()
        else:
            db.rollback()
        return result
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--organization-id", type=int, required=True)
    parser.add_argument("--actor-user-id", type=int, required=True)
    parser.add_argument("--confirm-slug", required=True)
    parser.add_argument("--reason", required=True)
    parser.add_argument("--apply", action="store_true", help="Write the planned fixtures; otherwise perform a dry run.")
    args = parser.parse_args()
    if args.confirm_slug != QA_SLUG:
        parser.error(f"--confirm-slug must equal {QA_SLUG}")
    if len(args.reason.strip()) < 8:
        parser.error("--reason must contain at least 8 non-whitespace characters")
    print(seed_qa_tenant(args.organization_id, args.actor_user_id, args.reason, args.apply))


if __name__ == "__main__":
    main()
