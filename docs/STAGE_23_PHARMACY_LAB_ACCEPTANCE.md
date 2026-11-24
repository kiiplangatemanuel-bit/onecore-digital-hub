# Stage 23 — Pharmacy and Laboratory Operations Acceptance

**Scope:** Pharmacy and laboratory operations as integrated healthcare systems.
**Implementation branch:** `fix/stage-23-pharmacy-lab-acceptance`
**Release state:** Implementation correction prepared; acceptance remains conditional on CI, isolated PostgreSQL, clinical UAT and external-provider evidence. Do not represent this stage as production-certified until every release gate below has evidence.

## Delivered workflow surface

### Pharmacy
- Tenant medicine catalogue mapped to shared inventory products.
- Branch-scoped batch receipts, FEFO allocation, expiry exclusion, quarantine, recall and verified stock adjustment.
- Clinician/encounter-bound prescriptions, allergy and configured interaction checks, pharmacist dispense with independent verifier, partial fills, refill limits and cancellation.
- Traceable returns, independent return disposition, sealed-stock restocking and dispense reversal.
- Append-only inventory movements, controlled-medicine event history, patient audit events and pharmacy invoice posting to the shared accounting ledger.
- Supplier replenishment requests linked to procurement purchase orders.

### Laboratory
- Test catalogue, reference/critical ranges, specimen types, pricing, turnaround targets and specimen-compatible panels.
- Encounter-bound orders, multiple samples/accessions, accept/reject decisions and custody handoffs.
- Processing, result entry, independent validation, critical alert queue and secure clinician/patient delivery.
- Analyzer credential rotation/revocation, QC and calibration gates before result ingestion.
- Laboratory invoicing after validation, claims workflow and operations/billing reports.

## Correction included in this increment

Pharmacy stock adjustment previously checked the second verifier's healthcare role using the initiating user's membership. The adjustment path now resolves the verifier's own active organisation membership and branch scope.

The follow-up hardening also fixes two additional authorization/workflow defects:
- Laboratory sample custody and clinician result delivery now evaluate the recipient's own active organisation membership and branch-scoped role, not the requesting actor's membership.
- Specimen custody now requires a valid handoff before receipt and prevents a second handoff while already in transit.
- Sample acceptance is now scoped to the current laboratory order; an accepted specimen belonging to another order can no longer make the current order appear ready for processing.

Regression tests were added for recipient membership resolution, non-member rejection, custody transition rules and order-scoped sample acceptance.

## Automated checks

Run from `apps/api`:

```bash
python -m pytest -q tests/test_pharmacy_lab_operations.py
python -m pytest -q tests/test_postgres_tenant_rls_behavior.py
python -m pytest -q
```

Run migration checks using the repository's CI migration workflow against disposable PostgreSQL, including upgrade, downgrade and re-upgrade. Run frontend lint, typecheck, route tests and production build from `apps/web`.

The pharmacy/lab route tests assert registration of catalogue, batch, prescription, dispense, returns, lab order/sample/result/QC, billing, reconciliation, operations and traceability routes. Targeted regression tests cover verifier and recipient membership resolution, recipient non-membership rejection, custody transition rules and order-scoped sample acceptance. These tests have been added but have not yet been executed in CI or a local test environment.

## Mandatory end-to-end acceptance matrix

| Workflow | Required evidence |
|---|---|
| Batch receiving | API receipt, batch balance and inventory receipt movement agree; duplicate client key does not double-post |
| FEFO dispensing | Earliest eligible expiry is consumed first; expired, recalled, quarantined and insufficient stock are rejected |
| Concurrent dispensing | Two simultaneous dispenses cannot oversell a batch or exceed prescription authorization; one request is rejected/retried safely |
| Prescription safety | Allergy/interaction blockers stop issue/dispense; warning cases are visible to pharmacist |
| Four-eyes controls | Initiator cannot verify own dispense/adjustment; verifier must be active, correctly permissioned and assigned to the same branch |
| Returns/reversal | Original dispense/batch lineage retained; no unauthorised restock; compensating movements and invoice reversal reconcile |
| Laboratory custody | Accession uniqueness, accept/reject and custody sequence are enforced and auditable |
| Result validation | Only accepted samples can receive results; author cannot validate own result; critical thresholds create durable alerts |
| Analyzer integration | Invalid/revoked key, failed/expired QC and overdue calibration are rejected; duplicate analyzer result ID is idempotent |
| Billing/accounting | Pharmacy/lab invoices, claims, settlements and shared journal postings reconcile by tenant, branch, source and currency |
| Tenant/branch isolation | Cross-tenant and out-of-branch read/write attempts fail under the non-owner NOBYPASSRLS PostgreSQL runtime role |
| Recovery | Isolated restore retains clinical resources, audit/stock movements and accounting postings; no production restore test |
| Browser UAT | Pharmacist, prescriber, lab technician, clinician and billing officer complete guided workflows on desktop/mobile |

## External and governance gates

- Clinical governance must maintain and approve the allergy, interaction, dose, formulary and controlled-medicine rules. The configurable rules are not a licensed drug-interaction knowledge base.
- Analyzer ingestion is an authenticated integration contract, not a vendor-certified HL7/ASTM/POCT adapter. Each instrument model needs adapter mapping and site acceptance.
- Critical alerts are queued in-app. SMS, pager and voice escalation require a monitored notification provider and tested on-call routing.
- Payer eligibility, e-claims and settlement need real insurer credentials and sandbox/UAT evidence. No provider confirmation is implied by internal claim status.
- Complete applicable Kenya Pharmacy and Poisons Board, data-protection, privacy, security and clinical governance reviews before live clinical use.

## Release decision

**Not yet accepted for production.** Source-level implementation and a targeted authorization correction do not prove live PostgreSQL concurrency, real browser workflows, external payment/insurer/analyzer delivery, clinical safety or regulatory compliance. Attach passing CI run URLs, isolated staging test results, signed role-based UAT, reconciliation evidence and recovery-drill results before marking Stage 23 accepted.
