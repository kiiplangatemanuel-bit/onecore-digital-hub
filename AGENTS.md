<!-- LOVABLE:BEGIN -->
> [!IMPORTANT]
> This project is connected to [Lovable](https://lovable.dev). Avoid rewriting
> published git history — force pushing, or rebasing/amending/squashing commits
> that are already pushed — as it rewrites history on Lovable's side and the
> user will likely lose their project history.
>
> Commits you push to the connected branch sync back to Lovable and show up in
> the editor, so keep the branch in a working state.

## What Lovable manages

Rules outside this block are the project's own. Change the pieces below in
Lovable, not by hand. With the [Lovable MCP](https://mcp.lovable.dev)
connected, `send_message` asks Lovable to do it; otherwise ask the user to
use the editor.

- **Database.** Do not add or edit `supabase/migrations/` or `drizzle/`.
  Ask Lovable to change the schema.
- **Generated files.** Do not edit a file whose header says it is automatically
  generated.
- **AI gateway.** Keep model calls on Lovable's gateway, and keep
  `LOVABLE_API_KEY` out of browser code.
- **Connectors.** Lovable provides native connectors. `list_connectors` shows
  which are enabled; `add_connector` only returns the dashboard link. When a
  connector is enabled, calls go through the connector gateway and need
  `LOVABLE_API_KEY`. When Lovable does not provide one, users can bring their
  own key and store it in Secrets.
- **Secrets.** Lovable manages them. Do not put secret values in the repo.
<!-- LOVABLE:END -->

## Project rules (OneCore)

- The root frontend remains the Lovable editing source. The `sync-lovable-frontend` workflow mirrors changed root files into `apps/web/` only when the destination has not independently diverged. It must preserve app-only files and skip divergent destinations; never use destructive `rsync --delete`. Reconcile a skipped file deliberately in the root source and deployed app.
- OneCore has one canonical public domain: `https://onecore.co.ke`. Support, status, developers, docs, customer workspace and administration are route paths, not separate portal domains or frontend deployments.
- Canonical platform administration paths are `/admin/login` and `/admin`. Keep them out of public navigation, search and sitemaps; enforce platform permissions and MFA through the backend.
- Use role-, organization-, branch-, permission- and entitlement-driven navigation. Do not create an independent operational portal for an industry, team or job title.

- Public links (header, footer, search) come only from `src/lib/site.ts`; keep route definitions centralized there so every surface stays consistent.
- Private areas (customer workspace, administration) are never added to `site.ts`, robots.txt, or any public component — `src/test/site-navigation.test.ts` guards this.
- All backend calls go through `src/lib/api.ts` against the existing OneCore API (`VITE_ONECORE_API_URL` + `/api/v1`); when not configured, UI must show a "not connected" state, never mock data.
- Public pages wrap content in `SiteLayout`; auth pages use `AuthShell`. Page metadata uses `pageHead()` for canonical onecore.co.ke URLs.
- Ink hero/footer bands use the `surface-ink` utility and `ink-*` tokens so they stay dark in both themes.
