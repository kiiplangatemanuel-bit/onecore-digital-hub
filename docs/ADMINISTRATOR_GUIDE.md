# OneCore Administrator Guide

## Administrator roles

OneCore separates platform-level administration from customer-organization administration.

- **Root Superadmin:** manages platform-wide organizations, platform users, subscription plans, payment reviews, global notices, platform audit and operational controls. Use a dedicated protected account and MFA.
- **Organization Owner:** completes the first organization setup, selects licensed modules, creates branches, appoints administrators and invites staff.
- **Organization Administrator:** manages only the assigned organization and branches, staff memberships, roles, module settings and approved integrations.
- **Branch Manager:** manages permitted workflows within assigned branches.
- **Finance/HR/POS and specialist roles:** receive only the permissions required for their work.

Never share a Superadmin account with a customer organization. Do not grant global administrator access to solve a branch permission problem.

## First organization setup

1. The owner submits the organization registration and selects the modules required.
2. Verify the organization's legal/business profile, billing contact, requested modules and subscription status.
3. Complete the owner account verification and sign-in.
4. Confirm the organization's module entitlements are active in the database; hiding a frontend menu is not an authorization control.
5. Create branches and assign the owner/administrators to the correct branches.
6. Configure organization currency, timezone, fiscal year, statutory settings and approval limits.
7. Configure verified email delivery and invitation templates.
8. Invite staff using their intended email addresses and least-privilege roles.
9. Verify the invitation email is delivered, the recipient verifies their email, accepts the invitation and can access only assigned modules/branches.
10. Run the cross-organization access test using a separate test organization before production use.

## Staff, roles and permissions

- Assign one role per job function where possible; avoid broad administrator roles.
- Review create/read/update/delete/export/approve/manage permissions separately.
- Require independent approval for payroll, supplier payments, refunds, journals, subscription changes and other high-risk actions.
- Review staff membership and branch assignments when an employee transfers or leaves.
- Disable access promptly for terminated staff and revoke device/API credentials.
- Review audit events for role changes, exports, approvals, payment changes, device commands and failed access.
- Test negative permissions: a staff user must not read another employee's payslip, another branch's restricted records or another organization's data.

## Module and subscription administration

Use the module catalogue and subscription entitlements as the source of truth. Module selection can include multiple modules; the selected plan and amount must be computed server-side from current database pricing. A frontend selection is not proof of entitlement. Confirm subscription payment, invoice and entitlement activation before enabling a paid module. Do not edit a customer's subscription directly in SQL except through an approved, audited migration or support procedure.

## HR and payroll administration

1. Maintain employee records and branch/department assignments.
2. Approve attendance, leave and payroll adjustments before the payroll run.
3. Verify payroll rule effective dates and statutory configuration for the applicable jurisdiction.
4. Separate payroll preparation from approval; do not approve your own run.
5. Review the immutable payroll calculation snapshot, exceptions and totals.
6. Approve the run, then create and reconcile the payment batch.
7. Confirm bank/provider settlement independently before marking payments paid.
8. Download or print payslips only for authorized payroll roles. Treat PDFs as confidential personal data and store them in approved private storage.

## POS and hardware administration

1. Register a POS device against the correct organization and branch.
2. Approve the device and deliver its one-time credential to the trusted workstation using a secure channel.
3. Install the local bridge from the reviewed repository release; do not run an unverified binary or script.
4. Pair the printer in the operating system/vendor utility, then configure the exact CUPS/Windows queue, private LAN IP, SPP COM/rfcomm port or documented BLE GATT profile.
5. Configure cash drawer pulse only for the approved printer/drawer combination.
6. Run a test print and verify the bridge heartbeat, command acknowledgement and branch mapping.
7. Bind the approved device to the cashier shift.
8. Confirm a cash sale prints the receipt and opens the drawer; confirm a non-cash sale does not open the drawer.
9. Revoke a lost or replaced device and rotate its credential. Do not retry a print command until checking whether the physical output already occurred.

A printer model is supported only after the exact model, firmware, OS, connection and bridge version pass the hardware acceptance matrix.

## Card terminal administration

1. Obtain the acquirer's official API/SDK, terminal pairing instructions, sandbox credentials, callback signing rules and certification requirements.
2. Configure the provider secret JSON in Render's secret manager under ONECORE_CARD_TERMINAL_PROVIDERS. Never put it in a tenant record, frontend environment variable or repository.
3. Add the terminal to the POS module with the correct provider slug, branch, terminal ID and currency.
4. Test approved, declined, cancelled, timeout, pending/unknown, reversal, duplicate callback and amount/currency mismatch in the provider sandbox.
5. Confirm the provider transaction reference, OneCore POS payment and general-ledger journal reconcile exactly.
6. Card refunds must be executed against the original approved terminal transaction and confirmed by the configured acquirer adapter. Cash refunds require an exact authorized till cash-out movement with reference `POS-REFUND-{refund_id}` before the refund is recorded. Bank refunds require independent bank-statement evidence; M-Pesa refunds use their verified provider callback.
7. Move to live mode only after acquirer approval and signed customer UAT.

The generic adapter is a compatibility contract, not certification for any named acquirer. A vendor-specific adapter may be required.

## OneCore AI administration

- Enable only providers and agent capabilities that have been reviewed.
- Require human approval for actions that change business records or create external side effects.
- Configure ONECORE_AI_WORKER_TOKEN only in Render's server-side secret manager.
- Review proposed, approved, running, completed and failed jobs; inspect audit details and read-after-write verification.
- Do not enable autonomous payroll, clinical, financial disbursement, identity or permission changes without a separate security review and approval workflow.
- Revoke the worker token immediately if execution is unexpected.

AI output is not guaranteed to be correct. The executing service must revalidate permissions and business rules independently of the model.

## Backup, restore and release administration

- Confirm encrypted backups and retention with the database provider.
- Schedule restore rehearsals into an isolated database and verify migrations, RLS, attachments and application startup.
- Before release, verify CI, Alembic single-head status, migration upgrade, tenant-isolation tests, provider sandbox, health/readiness and rollback.
- Never use production data or live payment credentials in ordinary tests.
- Keep a change log, approver, deployment commit, migration head and rollback reference for every production release.

## Incident response

For a suspected tenant data leak, payment mismatch, lost device, compromised API key or unauthorized AI action:
1. Contain access: revoke the relevant user/device/key/token or disable the integration.
2. Preserve audit events and provider references; do not delete evidence.
3. Identify affected organizations, branches, records and time range.
4. Notify the authorized platform/security owner and follow legal/regulatory notification requirements.
5. Restore from backup only after the recovery plan is approved.
6. Record root cause, customer impact, remediation and regression tests.

See [System Setup and Operations](./OPERATIONS_SETUP.md), [Hardware Integration](./HARDWARE_INTEGRATION.md), [QA Release Gates](./QA_RELEASE_GATES.md) and [Current Release QA Status](./QA_CURRENT_RELEASE_STATUS.md) for detailed technical acceptance criteria.
