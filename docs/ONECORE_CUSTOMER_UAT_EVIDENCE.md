# OneCore customer UAT and recovery evidence pack

**Release status:** NOT SIGNED OFF  
**Environment:** isolated staging only  
**Evidence rule:** record actual run IDs, sanitized screenshots/log references, test tenant IDs and timestamps. Never place credentials, patient data, national IDs, bank details or production secrets in this file.

This pack is the customer acceptance record for the 75-category master specification. A passing CI test is engineering evidence; it is not customer UAT. A category is not production-complete until its real workflow, permissions, integration behavior, operational controls and customer acceptance are evidenced.

## Test setup

- Customer organization A and customer organization B, each with at least two branches.
- Synthetic users: organization administrator, branch administrator, manager, approver/checker, ordinary user, specialist operator and read-only user.
- Distinct module entitlements for each organization; include at least one module granted to A but not B.
- Dedicated provider sandbox credentials and verified callback URLs.
- Separate staging database and separate recovery database. Never restore into production.

## UAT execution record

| ID | Acceptance scenario | Required evidence | Status |
|---|---|---|---|
| UAT-01 | Tenant isolation across two organizations | API response captures showing no cross-tenant read, update, export or file access | Not run |
| UAT-02 | Branch isolation across two branches | Selected-branch reads/writes, assigned multi-branch scope, denied cross-branch write, organization-wide row behavior | Not run |
| UAT-03 | Subscription entitlement and dynamic navigation | Plan entitlement change, refreshed module sidebar, direct API denial when entitlement is absent | Not run |
| UAT-04 | Role matrix and individual overrides | Role matrix save, member allow, member deny precedence, reason and audit record, protected org-admin access | Not run |
| UAT-05 | Role-specific dashboards | KPIs, assigned tasks, overdue alerts and notices for each representative role | Not run |
| UAT-06 | Maker/checker and escalation | Submitter cannot self-approve, independent decision, overdue escalation, notification delivery and retry evidence | Not run |
| UAT-07 | MFA and session security | Enrollment, login, challenge replay rejection, session revocation and dashboard access | Not run |
| UAT-08 | Accounting and financial controls | Balanced posting, period controls, approval, reconciliation, reversal and immutable audit evidence | Not run |
| UAT-09 | Payments and provider callbacks | Provider sandbox request, authenticated callback, duplicate callback idempotency, settlement/reconciliation | Not run |
| UAT-10 | Documents and records | Upload, malware scan, authorization, version, share expiry/revoke, retention and audit | Not run |
| UAT-11 | Communications and notifications | Resend/SMS/WhatsApp sandbox delivery, retry, dead-letter handling, duplicate prevention and delivery report | Not run |
| UAT-12 | Industry workflow acceptance | Customer-selected school, healthcare, pharmacy/lab, SACCO, property, hotel, restaurant and industry scenarios | Not run |
| UAT-13 | Backup and isolated recovery | Production backup ID/checksum, isolated restore target, schema/data verification, measured RTO/RPO and recovery approval | Not run |
| UAT-14 | Monitoring and incident response | Alert delivery, escalation, incident record, operator action and closure evidence | Not run |
| UAT-15 | Release and rollback | Approved release, smoke tests, rollback rehearsal and post-release health evidence | Not run |

## Engineering evidence already available

- Backend CI run 43686978338: 567 tests passed (8 warnings), clean PostgreSQL migration to all heads, tenant/branch RLS tests, CI backup archive checksum verification, isolated restore smoke test, FastAPI readiness and two frontend-to-backend integration tests.
- Frontend CI run 43686978397: lint, route generation/build and frontend tests passed.
- CI restore target was disposable onecore_restore_test. It is not the production Supabase backup and does not satisfy UAT-13.

## Provider and infrastructure evidence still required

- M-Pesa Daraja sandbox: request/response IDs, callback signature/token validation, duplicate callback test, reconciliation evidence.
- KRA eTIMS: authorized sandbox/onboarding status, invoice transmission response and retry/duplicate evidence. Do not claim returns or payments unless the authorized KRA API explicitly supports them.
- SHA/DHA AfyaLink: approved integration credentials, consent/authorization, test transaction and reconciliation.
- Bank integration: sandbox statement/payment evidence and reconciled balances.
- Resend: verified sender domain, SPF/DKIM/DMARC, delivered/bounced/complaint test messages and queue-age alert.
- S3-compatible storage and ClamAV: upload, scan clean/infected, quarantine, private download and restore evidence.
- Production backup: authorized backup export, checksum, restore into a separately approved recovery database, integrity report and measured RTO/RPO.

## Customer sign-off

- Customer organization: ______________________________
- Customer UAT lead and role: __________________________
- Environment and build/commit: ________________________
- UAT execution dates: _________________________________
- Open defects and severity: ___________________________
- Accepted workflows/categories: _______________________
- Deferred workflows/categories and agreed dates: _______
- Customer acceptance decision: NOT SIGNED OFF
- Customer approver and date: __________________________
- OneCore release approver and date: ___________________

Do not mark the release approved while any mandatory security, financial, privacy, recovery or customer acceptance scenario remains untested or has an unresolved critical/high defect.
