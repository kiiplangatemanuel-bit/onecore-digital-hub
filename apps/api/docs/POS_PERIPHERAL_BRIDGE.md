# OneCore POS peripheral bridge

The local workstation bridge polls the OneCore API with its approved POS device credential. It does not need a human access token for the device poll or acknowledgement endpoints.

## Authentication

Send both headers on every device request:

- `X-Organization-ID: <organization id>`
- `X-POS-Device-Token: <device credential>`

The credential is issued through the device registration and approval lifecycle. The API stores only its hash. Revoked, unapproved, expired or cross-tenant credentials are rejected.

## Command polling

`GET /api/v1/pos/devices/{device_id}/peripherals/commands`

Poll at a bounded interval (for example, every 5–10 seconds). A successful response contains command IDs, peripheral type, command, payload, sale reference and the delivery attempt number.

A command is leased for 60 seconds after delivery. If the bridge does not acknowledge it before the lease expires, a subsequent poll may receive the same command ID again. Delivery is therefore at-least-once, not exactly-once: the bridge must make execution idempotent by command ID and must not print or open a drawer twice for a repeated ID.

After five deliveries without acknowledgement, the API marks the command failed with `acknowledgement_timeout` metadata. An operator can then inspect and re-issue an appropriate command through the authenticated organization workflow.

## Acknowledgement

`POST /api/v1/pos/devices/{device_id}/peripherals/commands/{command_id}/ack`

Send the device's terminal result (`completed` or `failed`), the exact `delivery_attempt` value returned by the poll, and a bounded result object. Acknowledgements from an earlier attempt are rejected after the command has been reclaimed. Repeated acknowledgement of an already terminal command is idempotent. Keep provider secrets and device credentials out of logs and peripheral payloads.

## Local bridge idempotency and recovery

The workstation bridge persists command receipts in a local SQLite journal. When the API re-leases a command because an acknowledgement was lost, the bridge replays the terminal acknowledgement with the new `delivery_attempt` and does not repeat the physical action. The acknowledgement always includes the exact attempt number returned by the current poll.

If the bridge process stops while a physical print or drawer action is in progress, the device outcome cannot be proven from software alone. The bridge records an uncertain result, fails closed and requires operator inspection before a replacement command is issued. This avoids silently duplicating receipts or cash-drawer pulses.

The receipt journal must remain on durable workstation storage across upgrades and restarts. It is not a cloud backup or a substitute for physical device inspection.

## Security boundaries

Every poll and acknowledgement is scoped to the registered device's organization, branch and device ID. The API applies the device's approved authorization expiry and does not trust organization or branch identifiers supplied in the command body.
