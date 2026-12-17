# Billing — repository evidence dossier

> Generated from repository source. Discovery evidence is not proof of deployed acceptance.

**Status:** repository_discovery_only

## API routes

## Database tables

## Migrations
- `0072_managed_file_versions`
- `0073_subscription_price_snapshot`
- `0080_mpesa_accounting_posting`
- `0081_healthcare_mpesa_invoice_intents`
- `0105_pos_peripheral_delivery_retry_lease`
- `0106_subscription_change_requests`

## Permission references
- `require_permission(membership, "create")`
- `require_permission(membership, "manage")`
- `require_permission(membership, "read")`

## Test references
- `test_expired_subscription_is_not_reported_as_active`
- `test_future_dated_subscription_is_not_reported_as_active`
- `test_naive_database_subscription_timestamps_are_treated_as_utc`
- `test_recurring_billing_does_not_convert_deterministic_conflicts_into_successful_retries`
- `test_recurring_billing_retries_transient_server_failures_with_audited_backoff`
- `test_subscription_start_boundary_is_inclusive_and_end_boundary_is_exclusive`

## Source files
- `.github/workflows/invoice-postgres-integration.yml`
- `apps/api/app/api/services_billing.py`
- `apps/api/app/modules/subscription-billing-and-licensing-engine/README.md`
- `apps/api/app/modules/subscription-billing-and-licensing-engine/__init__.py`
- `apps/api/app/modules/subscription-billing-and-licensing-engine/module.json`
- `apps/api/migrations/versions/0073_subscription_price_snapshot.py`
- `apps/api/migrations/versions/0081_healthcare_mpesa_invoice_intents.py`
- `apps/api/migrations/versions/0106_subscription_change_requests.py`
- `apps/api/tests/test_services_billing.py`
- `apps/api/tests/test_workspace_subscription_window.py`
- `apps/web/src/routes/app.billing.tsx`
- `src/routes/app.billing.tsx`

## Symbols
- `ServiceWorkOrderInvoiceIn`
- `_DB`
- `_Query`
- `_money`
- `_month_after`
- `_quotation_total`
- `_record`
- `_schedule_db`
- `_seed_schedule`
- `convert_service_quotation_to_contract`
- `create_service_contract_amendment`
- `create_service_recurring_billing`
- `decide_service_contract_amendment`
- `downgrade`
- `generate_service_recurring_invoice`
- `invoice_completed_service_work`
- `module:Assign:2`
- `module:Assign:22`
- `module:Assign:23`
- `module:Assign:3`
- `module:Assign:5`
- `module:Assign:6`
- `module:Assign:7`
- `module:Assign:8`
- `module:Expr:1`
- `module:Import:10`
- `module:Import:2`
- `module:Import:3`
- `module:ImportFrom:1`
- `module:ImportFrom:10`
- `module:ImportFrom:11`
- `module:ImportFrom:12`
- `module:ImportFrom:16`
- `module:ImportFrom:17`
- `module:ImportFrom:18`
- `module:ImportFrom:19`
- `module:ImportFrom:2`
- `module:ImportFrom:20`
- `module:ImportFrom:3`
- `module:ImportFrom:4`
- `module:ImportFrom:5`
- `module:ImportFrom:6`
- `module:ImportFrom:7`
- `module:ImportFrom:8`
- `module:ImportFrom:9`
- `reconcile_service_recurring_billing`
- `reconcile_service_work_invoice`
- `record_service_work_payment`
- `retry_service_recurring_invoice`
- `test_expired_subscription_is_not_reported_as_active`
- `test_future_dated_subscription_is_not_reported_as_active`
- `test_naive_database_subscription_timestamps_are_treated_as_utc`
- `test_recurring_billing_does_not_convert_deterministic_conflicts_into_successful_retries`
- `test_recurring_billing_retries_transient_server_failures_with_audited_backoff`
- `test_subscription_start_boundary_is_inclusive_and_end_boundary_is_exclusive`
- `upgrade`

Discovered symbols are not proof of complete or deployed workflows; verify handlers, policies, migrations, tests and staging evidence.
