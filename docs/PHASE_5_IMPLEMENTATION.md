# Phase 5 implementation increment

**Status:** Code and automated tests added; CI execution and staging evidence pending.  
**Parent specification:** [Phase 5 Enterprise Operations](./PHASE_5_ENTERPRISE_OPERATIONS.md)

## Implemented in this increment

### 1. Read-only API performance probe

New files:

- `apps/api/scripts/performance_check.py`
- `apps/api/tests/test_performance_check.py`

The probe makes bounded concurrent GET requests to:

- `/health` — expects HTTP 200.
- `/ready` — expects HTTP 200.
- `/api/v1/auth/me` without credentials — expects HTTP 401 or 403.

It emits a JSON report with total requests, successful/failed requests, wall-clock duration, throughput, per-endpoint status counts, and min/mean/p50/p95/p99/max latency. Defaults are 90 requests and 10 workers; hard bounds prevent more than 3,000 requests or 50 workers. It refuses non-loopback HTTP, URLs containing credentials/query/fragments and API path prefixes. It sends no authentication headers and does not mutate business records.

This is a repeatable infrastructure/API baseline, **not** a POS checkout, database saturation, full capacity, or production SLO certification. No arbitrary latency pass threshold is imposed; the team must approve targets before comparing results.

Run locally against an isolated API:
```bash
cd apps/api
python scripts/performance_check.py --base-url http://127.0.0.1:8000 --requests 90 --concurrency 10 --report /tmp/onecore-api-performance.json
python -m pytest -q tests/test_performance_check.py
```

### 2. CI performance measurement

Backend CI now runs the probe after the API is started and smoke checks pass. It runs 90 read-only requests at concurrency 10, prints the measured JSON, and uploads `/tmp/onecore-api-performance.json` with the backend diagnostics artifact. The step outcome is included in the GitHub Actions job summary.

The CI report is an observed result for that disposable runner and commit; it must not be presented as production capacity evidence.

### 3. Backup and restore timing evidence

`apps/api/scripts/postgres_backup.py` now includes:

- `backup_duration_seconds` in the backup manifest.
- `restore_duration_seconds` in the successful restore report, measured across archive verification, empty-target validation, restore and core-table smoke check.
- `recovery_point_age_seconds`, calculated from the archive manifest timestamp to the start of the restore.

The restore report also includes the archive SHA-256. Existing safeguards remain: restore requires explicit opt-in, exact target database confirmation, a verified checksum and an empty target; it does not clean or overwrite existing objects.

**Interpretation:** restore duration is a measured technical component of RTO, not end-to-end service RTO. Recovery-point age is the age of the selected archive, not proof it was the newest available backup; it is not a validated business RPO until backup inventory, schedule and missing-change window are independently checked. The CI drill uses a disposable PostgreSQL service and is not a production recovery exercise.

## Automated tests added

- Local HTTP server test verifies successful concurrent requests and percentile/throughput output.
- URL safety tests reject credential-bearing, path-prefixed, query-bearing, non-HTTP and remote plain-HTTP targets.
- Workload-bound tests reject invalid request counts, worker counts and timeouts.
- Existing backup restore tests continue to exercise checksum verification, empty-target refusal and restore schema smoke checks; the successful restore case now verifies timing and archive metadata.

### 4. Real-browser offline POS recovery and replay

The existing POS implementation is exercised in Chromium using the production
`apps/api/app/web/pos.html` and `pos-sw.js` files (not a rewritten test UI).
The browser suite is `apps/api/tests/test_pos_browser_recovery.py`; CI installs
Chromium through Playwright and runs the suite against an isolated local HTTP
fixture. API responses are deterministic test fixtures, and no production API,
database, payment provider or customer data is contacted.

Coverage includes:

- A full persistent-browser-context close and relaunch using the same browser
  profile, with the POS shell served from the service-worker cache while offline.
- Recovery of the encrypted cashier session, open-shift snapshot and queued sale.
  Assertions inspect IndexedDB to verify AES-GCM ciphertext storage and a
  non-extractable CryptoKey; sale/session fields are not stored as plaintext.
- FIFO foreground replay of two queued sales. Queue ordering is based on the
  encrypted sale's monotonic `offline_created_at`, not IndexedDB's UUID key order.
  The service worker applies the same decrypt-and-sort rule before Background Sync.
- Lost-response replay: the fixture models a server commit followed by a dropped
  response, then verifies the browser retries the same client transaction ID.
- Conflict handling: a 409 response stops replay at the first conflicted item and
  preserves both that item and later queued sales for review.

This is repeatable browser acceptance against the actual browser implementation,
but the API is fixture-backed. It does not replace PostgreSQL-backed concurrent
idempotency tests, multi-device/network fault testing, real device entitlement
expiry, or staging/customer UAT. The CI result must be inspected on the exact PR
head before calling the suite passed.

## Not implemented or certified by this increment

- No new mobile layouts, screen-reader remediation or real-device accessibility certification.
- The existing encrypted offline POS queue now has real Chromium browser-restart, ciphertext/session recovery, FIFO replay, lost-response duplicate replay and conflict-stop coverage. Fixture-backed browser tests do not replace PostgreSQL-backed idempotency, device/network fault testing or staging/customer UAT.
- No new printer driver or acquirer-specific payment integration; real hardware/provider certification remains required.
- No production load test, database saturation benchmark, approved numeric SLO or production RPO/RTO.
- No live backup/restore against production, deployment, schema migration or secret change.

## Verification status

The PR adds automated tests and CI execution steps. Results must be read from the workflow run on the exact PR head. A workflow that fails before executing steps is blocked, not a pass. Do not close Phase 5 until staging/device tests, the isolated recovery drill, approved performance targets and customer UAT have evidence.
