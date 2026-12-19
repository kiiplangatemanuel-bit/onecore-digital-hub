## Project rules (OneCore)

- `apps/web/` (`apps/web/src/`) is the single canonical frontend source. Never maintain a competing root `src/` directory; root `package.json` delegates workspace scripts (`dev`, `build`, `lint`, `test`) to `apps/web`.
- OneCore has one canonical public domain: `https://onecore.co.ke`. Public marketing pages and private company administration are route paths on this domain. Customer-facing service applications are independently deployed from their own repositories.
- Canonical platform administration paths are `/admin/login` and `/admin`. Keep them out of public navigation, search and sitemaps; enforce platform permissions and MFA through the backend.
- OneCore Digital Hub manages company website content, recruitment, internal staff access, manual client/quotation records, official company documents and service marketing. It does not host a customer organization portal or customer operational workspaces.
- Customer-facing service applications are independently deployed. Preserve shared backend identity, tenant, organization, branch, RLS and API foundations where service repositories depend on them; do not expose the retired `/app` organization workspace in this website.
- Client intake is a manual internal workflow based on quotations/requests received by OneCore. Do not provision a customer organization or portal login as a substitute for a CRM client record.

- Public links (header, footer, search) come only from `apps/web/src/lib/site.ts`; keep route definitions centralized there so every surface stays consistent.
- Private areas (internal client records, recruitment administration and company administration) are never added to `site.ts`, robots.txt, or any public component — `apps/web/src/test/site-navigation.test.ts` guards this.
- All backend calls go through `apps/web/src/lib/api.ts` against the existing OneCore API (`VITE_ONECORE_API_URL` + `/api/v1`); when not configured, UI must show a "not connected" state, never mock data.
- Public pages wrap content in `SiteLayout`; auth pages use `AuthShell`. Page metadata uses `pageHead()` for canonical onecore.co.ke URLs.
- Ink hero/footer bands use the `surface-ink` utility and `ink-*` tokens so they stay dark in both themes.
