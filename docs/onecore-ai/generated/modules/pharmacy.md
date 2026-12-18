# Pharmacy — repository evidence dossier

> Generated from repository source. Discovery evidence is not proof of deployed acceptance.

**Status:** repository_discovery_only

## API routes

## Database tables

## Migrations

## Permission references

## Test references
- `test_decimal_validation_rejects_invalid_precision_and_non_finite_values`
- `test_dispense_verifier_cannot_verify_outside_own_branch_scope`
- `test_dispense_verifier_uses_verifiers_own_branch_membership`
- `test_lab_critical_result_thresholds`
- `test_pharmacy_and_laboratory_routes_are_registered`
- `test_recipient_roles_reject_inactive_or_nonmember_user`
- `test_recipient_roles_use_recipient_own_membership_and_branch_scope`
- `test_sample_acceptance_is_scoped_to_the_current_order`
- `test_specimen_custody_requires_a_valid_handoff_before_receipt`

## Source files
- `apps/api/app/api/pharmacy_lab.py`
- `apps/api/app/modules/pharmacy-and-laboratory-management/README.md`
- `apps/api/app/modules/pharmacy-and-laboratory-management/__init__.py`
- `apps/api/app/modules/pharmacy-and-laboratory-management/module.json`
- `apps/api/docs/PHARMACY_LAB_OPERATIONS.md`
- `apps/api/tests/test_pharmacy_lab_operations.py`
- `docs/STAGE_23_PHARMACY_LAB_ACCEPTANCE.md`

## Symbols
- `_active_patient_medicine_ids`
- `_audit_action`
- `_batch`
- `_check_drug_safety`
- `_controlled_event`
- `_critical_result`
- `_date`
- `_decimal`
- `_get`
- `_get_test`
- `_journal_reconciliation`
- `_medicine`
- `_movement`
- `_need_any`
- `_patient_event`
- `_patient_read`
- `_patient_write`
- `_remove_batch_stock`
- `_resource_list`
- `_update`
- `_verifier`
- `_verifier_roles`
- `acknowledge_laboratory_critical_alert`
- `adjust_pharmacy_batch`
- `cancel_pharmacy_prescription`
- `collect_laboratory_sample`
- `convert_pharmacy_replenishment`
- `create_laboratory_order`
- `create_laboratory_panel`
- `create_laboratory_test`
- `create_pharmacy_lab_invoice`
- `create_pharmacy_medicine`
- `create_pharmacy_prescription`
- `create_pharmacy_safety_rule`
- `deactivate_laboratory_test`
- `decide_laboratory_sample`
- `decide_pharmacy_lab_claim`
- `decide_pharmacy_return`
- `dispense_pharmacy_prescription`
- `enter_laboratory_result`
- `expire_pharmacy_batches`
- `get_laboratory_delivery`
- `get_laboratory_order`
- `get_patient_laboratory_delivery`
- `get_pharmacy_prescription`
- `laboratory_billing_reconciliation`
- `laboratory_operations_report`
- `list_laboratory_critical_alerts`
- `list_laboratory_instruments`
- `list_laboratory_orders`
- `list_laboratory_panels`
- `list_laboratory_samples`
- `list_laboratory_tests`
- `list_pharmacy_allergies`
- `list_pharmacy_batches`
- `list_pharmacy_medicines`
- `list_pharmacy_prescriptions`
- `module:Assign:2`
- `module:Assign:3`
- `module:Assign:34`
- `module:Assign:35`
- `module:Assign:36`
- `module:Assign:37`
- `module:Expr:1`
- `module:Import:10`
- `module:Import:3`
- `module:ImportFrom:1`
- `module:ImportFrom:12`
- `module:ImportFrom:13`
- `module:ImportFrom:14`
- `module:ImportFrom:15`
- `module:ImportFrom:17`
- `module:ImportFrom:18`
- `module:ImportFrom:25`
- `module:ImportFrom:26`
- `module:ImportFrom:27`
- `module:ImportFrom:28`
- `module:ImportFrom:32`
- `module:ImportFrom:4`
- `module:ImportFrom:6`
- `module:ImportFrom:7`
- `module:ImportFrom:8`
- `module:ImportFrom:9`
- `pharmacy_lab_traceability`
- `pharmacy_stock_reconciliation`
- `pharmacy_stock_report`
- `quarantine_pharmacy_batch`
- `queue_laboratory_result_delivery`
- `recall_pharmacy_batch`
- `receive_analyzer_result`
- `receive_pharmacy_batch`
- `record_laboratory_calibration`
- `record_laboratory_qc`
- `record_laboratory_sample_custody`
- `record_pharmacy_allergy`
- `refill_pharmacy_prescription`
- `register_laboratory_instrument`
- `request_pharmacy_replenishment`
- `return_pharmacy_dispense`
- `reverse_pharmacy_dispense`
- `revoke_laboratory_instrument`
- `rotate_laboratory_instrument_key`
- `settle_pharmacy_lab_claim`
- `start_laboratory_processing`
- `test_decimal_validation_rejects_invalid_precision_and_non_finite_values`
- `test_dispense_verifier_cannot_verify_outside_own_branch_scope`
- `test_dispense_verifier_uses_verifiers_own_branch_membership`
- `test_lab_critical_result_thresholds`
- `test_pharmacy_and_laboratory_routes_are_registered`
- `test_recipient_roles_reject_inactive_or_nonmember_user`
- `test_recipient_roles_use_recipient_own_membership_and_branch_scope`
- `test_sample_acceptance_is_scoped_to_the_current_order`
- `test_specimen_custody_requires_a_valid_handoff_before_receipt`
- `update_laboratory_test`
- `validate_laboratory_order`

Discovered symbols are not proof of complete or deployed workflows; verify handlers, policies, migrations, tests and staging evidence.
