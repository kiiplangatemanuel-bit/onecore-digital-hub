# OneCore User Guide

## Sign in and choose an organization

1. Open the official OneCore website and choose Sign in.
2. Enter your work email and password. Complete email verification or MFA when requested.
3. If you belong to more than one organization, select the organization you are authorized to use.
4. Select a branch when the workflow requires one.
5. Use the workspace navigation to open only the modules enabled for your organization and role.

If a module is missing, ask your organization administrator to check the subscription entitlement, module activation, branch assignment and role permissions. Do not share passwords or MFA codes.

## Everyday records

Use the module's live register to search and open records. Create or update records only when your role allows it. Check required fields, dates, currency, branch and attachments before submitting. If the service is unavailable, use Refresh or retry after checking connectivity; do not repeatedly submit a financial action unless its status is confirmed.

## HR and payroll

HR users maintain employee records, approved attendance, leave and payroll adjustments. Payroll preparers select a complete pay period and eligible employees, review the calculation, then submit it for independent approval. An authorized approver reviews totals and exceptions before approval.

After approval, an authorized payroll user can load payslips for the run, download the server-generated PDF, or open that PDF in the browser print dialog. The PDF endpoint returns an attachment only for approved/paid runs and requires the same authenticated organization and branch permissions as the payroll workspace. A separate HTML preview print remains available. Store downloaded payslips securely; they contain confidential employee data.

A payment reference typed by a user is not proof that salary was paid. Record settlements only after checking the bank/provider confirmation. Payroll statutory schedules are calculation/export records and are not proof that a return was filed or statutory money was paid.

## POS and receipts

A cashier signs in, selects the authorized branch, opens their shift and checks the till/device status. Add products and quantities; the server validates catalogue prices, stock and totals. Confirm each payment using the actual provider result. Issue the receipt only after the sale is successfully recorded. Returns, refunds, cash controls and shift closure may require supervisor approval.

A cash/card/bank tender record can be a manual record. It does not mean a card terminal has approved the transaction. Follow the terminal's approved provider workflow and reconcile the terminal receipt/reference against OneCore.

## Printers and peripherals

Ordinary documents can be printed through the browser and operating-system print dialog. For receipt printers and cash drawers, install the OneCore local POS bridge from `apps/pos-bridge/` on the cashier workstation, register and approve the POS device in OneCore, and configure the bridge with the one-time device token. It supports OS print queues (USB/office printers), fixed private-LAN TCP 9100 receipt printers, paired Bluetooth Serial Port Profile devices exposed as COM/rfcomm serial ports, and BLE printers whose vendor documents a writable GATT service/characteristic UUID. Proprietary or undocumented BLE protocols still require a vendor adapter. The bridge listens only on localhost and must not be exposed to the LAN.

Never pair an unknown terminal or install an untrusted driver. Report paper jams, incorrect printer mappings, repeated commands or device loss to the administrator. Administrators should revoke a lost device immediately when it is online and investigate any offline terminal before reconnecting it.

## Payments and account safety

Use only payment methods shown by your organization. Never send card numbers, PINs, CVVs, M-Pesa PINs, passwords or provider secrets through OneCore support messages. Verify the amount and currency on the terminal before the customer enters a PIN. Do not retry a payment when its result is pending or unknown; ask an authorized finance user to check provider status first.

## Support and troubleshooting

- Sign-in problem: check email verification, MFA, account status and password recovery.
- Missing module: ask an administrator to review subscription, module entitlement and role access.
- Record not loading: check internet connection and selected organization/branch, then refresh.
- Permission denied: ask the relevant administrator; do not use another employee's account.
- Payslip not available: confirm the payroll run is approved and your role can view payslips.
- Printer unavailable: check power, paper, pairing, driver/bridge health and selected print destination.
- Payment pending: do not repeat the charge; verify with the payment provider and finance administrator.

Provide support with the affected module, approximate time, non-sensitive record reference and error message. Do not attach payroll, health, identity or payment secrets unless an approved secure upload workflow specifically requires the information.


### Card-terminal use

An administrator must first configure the provider on the server and add the branch's terminal in POS → Card Payment Terminals. A cashier can then open POS Payments & Settlement and authorize an unsettled card payment against the configured terminal. Check the status until the provider confirms approval or decline. Do not repeat an unknown/pending payment or mark it paid using a typed reference. Only a verified provider result or an authorized manual bank reconciliation may settle the payment.


### POS returns and refunds

Cash refunds are recorded when cash is handed back. Card and bank refunds remain pending until the acquirer/bank confirms the refund; an authorized finance/POS manager records the external reference and evidence in POS Refunds & Reconciliation. M-Pesa refunds must complete through the provider callback. A pending refund does not post as a completed settlement in the general ledger.
