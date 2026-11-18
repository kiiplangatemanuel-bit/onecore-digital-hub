# Maintenance Control Centre

Master specification category: **51**

## Implemented in the Superadmin increment
- Durable maintenance window records with explicit time range, timezone, mode and target scope.
- Announcement-only scheduling and high-impact pending-approval workflow.
- Independent second-administrator approval for restrictive maintenance modes.
- Cancellation with an audit event and reason.
- PostgreSQL constraints, indexes and role-scoped row-level security.
- Superadmin UI for scheduling, reviewing, approving and cancelling windows.

## Important operational boundary
These APIs record and govern maintenance windows; they do **not** yet apply traffic restrictions, switch APIs to read-only, stop workers, pause database services, or automatically reopen services. Do not represent restrictive modes as active until an execution controller, health checks, rollback and recovery verification are implemented. Offline POS must remain locally operational.

## Remaining scope
Recurring schedules, affected module/tenant/branch/environment selectors in the UI, countdown/targeted notices, temporary exemptions, maintenance execution controller, backup/migration checks, automatic reopening, rollback, operational reports and end-to-end tests.
