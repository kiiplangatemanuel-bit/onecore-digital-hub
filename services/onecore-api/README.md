# Existing OneCore API integration

This directory is the architectural boundary for the existing OneCore backend; it is not a second API implementation.

The frontend currently calls the existing service through `VITE_ONECORE_API_URL` and `/api/v1` in `src/lib/api.ts`. Keep that integration intact.

Before wiring a module, verify its backend route, request/response schema, authentication, tenant scoping, permission checks, persistence behavior and error semantics against the actual backend. Do not replace missing endpoints with mocks or claim a module is live when only its interface exists.

Backend deployment, database migrations and business logic remain owned by the existing backend repository/service.
