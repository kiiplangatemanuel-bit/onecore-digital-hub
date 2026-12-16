## Project rules (OneCore)

- The root frontend is the canonical source. The `sync-canonical-frontend` workflow mirrors changed root files into `apps/web/` only when the destination has not independently diverged. It must preserve app-only files and skip divergent destinations; never use destructive `rsync --delete`. Reconcile a skipped file deliberately in the root source and deployed app.
- OneCore has one canonical public domain: `https://onecore.co.ke`. Support, status, developers, docs, customer workspace and administration are route paths, not separate portal domains or frontend deployments.
- Canonical platform administration paths are `/admin/login` and `/admin`. Keep them out of public navigation, search and sitemaps; enforce platform permissions and MFA through the backend.
- Use role-, organization-, branch-, permission- and entitlement-driven navigation. Do not create an independent operational portal for an industry, team or job title.

- Public links (header, footer, search) come only from `src/lib/site.ts`; keep route definitions centralized there so every surface stays consistent.
- Private areas (customer workspace, administration) are never added to `site.ts`, robots.txt, or any public component — `src/test/site-navigation.test.ts` guards this.
- All backend calls go through `src/lib/api.ts` against the existing OneCore API (`VITE_ONECORE_API_URL` + `/api/v1`); when not configured, UI must show a "not connected" state, never mock data.
- Public pages wrap content in `SiteLayout`; auth pages use `AuthShell`. Page metadata uses `pageHead()` for canonical onecore.co.ke URLs.
- Ink hero/footer bands use the `surface-ink` utility and `ink-*` tokens so they stay dark in both themes.
