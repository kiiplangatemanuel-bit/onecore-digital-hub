# Central Notification Engine

Master specification category: **48**

## Source scope
admin.onecore.co.ke/notifications: in-app/web/email/SMS/WhatsApp/push/webhooks; scheduled/recurring multilingual templates; preferences/opt-out; essential security/service alerts; payments/subscriptions/maintenance; tracking/retries/read history/audience targeting/broadcast analytics.

## Implementation status
Partial implementation. The shared workflow engine now writes tenant/branch-scoped in-app assignment, decision and overdue-escalation notifications, with per-user read state. A PostgreSQL advisory lock prevents duplicate scheduled escalation dispatch. This does not yet implement the complete multi-channel notification engine.

## Required implementation
- Define the remaining domain entities, constraints, indexes and migrations.
- Add the remaining domain services and versioned API routes.
- Enforce tenant, branch and role authorization at the service layer.
- Add validation, approval workflows, audit events and idempotency where needed.
- Build responsive user/admin workflows and accessible states.
- Add unit, integration, security and end-to-end tests for every delivery channel and audience rule.
- Add monitoring, retention, backup/restore and operational documentation.
- Implement email, SMS, WhatsApp, push and webhook outbox delivery with provider receipts, retries and opt-out preferences.
- Complete sandbox/UAT and release approval for external dependencies.
