# Shared contracts

Place versioned, framework-neutral TypeScript contracts here when an API contract has been verified against the existing OneCore backend.

Contract rules:
- Do not invent endpoint paths, payload fields, status values or permission names.
- Keep request/response DTOs separate from UI view models.
- Mark optional backend fields accurately.
- Add contract tests for serialization and compatibility.
- Do not put secrets, database credentials or server-only models in this package.

The current frontend API client remains in `src/lib/api.ts` until a separately tested extraction is approved.
