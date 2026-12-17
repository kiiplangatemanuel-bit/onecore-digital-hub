import { useEffect, useMemo, useState } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { KeyRound, Copy, RefreshCw, ShieldCheck, Terminal, Ban } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section } from "@/components/site/blocks";
import {
  api,
  apiRequest,
  describeApiError,
  getAccessToken,
  getActiveOrganizationId,
  setActiveOrganizationId,
} from "@/lib/api";
import { pageHead } from "@/lib/site";
import { toast } from "sonner";

type AccessRequest = {
  id: number;
  status: string;
  requested_scopes: string[];
  requested_environment: string;
  business_justification: string;
  review_reason?: string | null;
  expires_at?: string | null;
  created_at: string;
};
type KeyRow = {
  id: number;
  name: string;
  key_prefix: string;
  environment: string;
  scopes: string[];
  expires_at: string | null;
  last_used_at: string | null;
  revoked_at: string | null;
  usage_count: number;
};
type Docs = {
  supported_scopes: string[];
  scoped_endpoints: Array<{ method: string; path: string; scope: string }>;
  authentication_header: string;
  openapi_spec_path: string;
  interactive_api_docs_path: string;
  scope_note: string;
};
const scopeOptions: [string, string][] = [
  ["organization:read", "Organization details"],
  ["inventory:read", "Inventory movements"],
  ["inventory:products:read", "Inventory products"],
  ["procurement:read", "Purchase orders"],
  ["procurement:suppliers:read", "Suppliers"],
  ["invoices:read", "Invoices"],
  ["payments:read", "Payments"],
  ["finance:accounts:read", "Finance accounts"],
  ["hr:employees:read", "Employee directory"],
  ["pos:sales:read", "POS sales"],
];
export const Route = createFileRoute("/developers/portal")({
  head: () =>
    pageHead({
      title: "Developer console",
      description: "Manage approved OneCore developer API access and credentials.",
      path: "/developers/portal",
      noindex: true,
    }),
  component: DeveloperPortal,
});
function DeveloperPortal() {
  const [ready, setReady] = useState(false);
  const [activeOrg, setActiveOrg] = useState(getActiveOrganizationId() ?? "");
  const [environment, setEnvironment] = useState<"sandbox" | "production">("sandbox");
  const [scopes, setScopes] = useState<string[]>(["organization:read"]);
  const [justification, setJustification] = useState("");
  const [keyName, setKeyName] = useState("Integration key");
  const [keyEnvironment, setKeyEnvironment] = useState<"sandbox" | "production">("sandbox");
  const [keyScopes, setKeyScopes] = useState<string[]>(["organization:read"]);
  const [oneTimeSecret, setOneTimeSecret] = useState("");
  const [usage, setUsage] = useState<
    Record<
      number,
      Array<{ endpoint: string; method: string; status_code: number; occurred_at: string }>
    >
  >({});
  const qc = useQueryClient();
  const organizations = useQuery({
    queryKey: ["developer-console-organizations"],
    queryFn: api.organizations,
    enabled: ready,
    retry: false,
  });
  const orgId = activeOrg || getActiveOrganizationId();
  useEffect(() => {
    if (!getAccessToken()) {
      window.location.replace("/developers/login");
      return;
    }
    setReady(true);
  }, []);
  useEffect(() => {
    const firstOrganization = organizations.data?.[0];
    if (!firstOrganization) return;
    if (!orgId || !organizations.data?.some((org) => String(org.id) === orgId)) {
      const first = String(firstOrganization.id);
      setActiveOrg(first);
      setActiveOrganizationId(first);
    }
  }, [organizations.data, orgId]);
  const selected = organizations.data?.find((org) => String(org.id) === orgId);
  const access = useQuery({
    queryKey: ["developer-console-access", orgId],
    queryFn: () =>
      apiRequest<{ requests: AccessRequest[]; developer_api_enabled: boolean }>(
        "/developer/access-requests?organization_id=" + encodeURIComponent(orgId || ""),
      ),
    enabled: ready && !!orgId,
    retry: false,
  });
  const keys = useQuery({
    queryKey: ["developer-console-keys", orgId],
    queryFn: () =>
      apiRequest<KeyRow[]>(
        "/developer/api-keys?organization_id=" + encodeURIComponent(orgId || ""),
      ),
    enabled: ready && !!orgId && access.data?.developer_api_enabled === true,
    retry: false,
  });
  const docs = useQuery({
    queryKey: ["developer-console-docs", orgId],
    queryFn: () => apiRequest<Docs>("/developer/documentation"),
    enabled: ready && !!orgId && access.data?.developer_api_enabled === true,
    retry: false,
  });
  const refresh = async () => {
    await Promise.all([
      qc.invalidateQueries({ queryKey: ["developer-console-access", orgId] }),
      qc.invalidateQueries({ queryKey: ["developer-console-keys", orgId] }),
      qc.invalidateQueries({ queryKey: ["developer-console-docs", orgId] }),
    ]);
  };
  const request = useMutation({
    mutationFn: () =>
      apiRequest<AccessRequest>("/developer/access-requests", {
        method: "POST",
        body: {
          organization_id: Number(orgId),
          requested_scopes: scopes,
          requested_environment: environment,
          business_justification: justification.trim(),
        },
      }),
    onSuccess: async () => {
      toast.success("Developer access request submitted for review");
      setJustification("");
      await refresh();
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  const createKey = useMutation({
    mutationFn: () =>
      apiRequest<KeyRow & { secret: string }>("/developer/api-keys", {
        method: "POST",
        body: {
          organization_id: Number(orgId),
          name: keyName.trim(),
          environment: keyEnvironment,
          scopes: keyScopes,
          expires_in_days: 90,
        },
      }),
    onSuccess: async (result) => {
      setOneTimeSecret(result.secret);
      toast.success("API key created. Copy the secret now; it will not be shown again.");
      await refresh();
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  const revoke = useMutation({
    mutationFn: (id: number) =>
      apiRequest("/developer/api-keys/" + id + "/revoke", { method: "POST", body: {} }),
    onSuccess: refresh,
    onError: (error) => toast.error(describeApiError(error)),
  });
  const latest = access.data?.requests?.[0];
  const pending = access.data?.requests?.some((item) => item.status === "pending") === true;
  const approved = access.data?.developer_api_enabled === true;
  const toggle = (value: string, current: string[], set: (next: string[]) => void) =>
    set(current.includes(value) ? current.filter((item) => item !== value) : [...current, value]);
  const canIssueProduction = selected?.role === "org_admin";
  const endpointRows = useMemo(() => docs.data?.scoped_endpoints ?? [], [docs.data]);
  const loadUsage = async (id: number) => {
    try {
      const result = await apiRequest<{
        items: Array<{
          endpoint: string;
          method: string;
          status_code: number;
          occurred_at: string;
        }>;
      }>("/developer/api-keys/" + id + "/usage");
      setUsage((current) => ({ ...current, [id]: result.items }));
    } catch (error) {
      toast.error(describeApiError(error));
    }
  };
  const logout = () => {
    api.logout();
    window.location.assign("/developers");
  };
  return (
    <SiteLayout>
      <PageHero
        eyebrow="Developer programme"
        title="Developer console."
        intro="Request least-privilege API access, manage organisation-scoped credentials and inspect API usage. Keys are issued only after OneCore approval and active developer entitlement."
      />
      <Section className="max-w-5xl">
        {!ready || organizations.isPending ? (
          <p className="text-sm text-muted-foreground">Loading developer account…</p>
        ) : organizations.isError ? (
          <p role="alert" className="text-sm text-destructive">
            {describeApiError(organizations.error)}
          </p>
        ) : !organizations.data?.length ? (
          <div className="rounded-xl border p-5">
            <p className="font-semibold">An organisation account is required</p>
            <p className="mt-2 text-sm text-muted-foreground">
              Developer access uses your existing OneCore organisation, membership and identity.
              Register or join an organisation first.
            </p>
            <a
              href="/register"
              className="mt-4 inline-block text-sm font-semibold text-primary underline"
            >
              Register an organisation
            </a>
          </div>
        ) : (
          <>
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border bg-card p-4">
              <div>
                <p className="text-xs text-muted-foreground">Active organisation</p>
                <p className="font-semibold">{selected?.name ?? "Loading…"}</p>
                <p className="text-xs text-muted-foreground">Role: {selected?.role ?? "—"}</p>
              </div>
              <label className="text-sm">
                Switch organisation
                <select
                  value={orgId ?? ""}
                  onChange={(event) => {
                    setActiveOrg(event.target.value);
                    setActiveOrganizationId(event.target.value);
                  }}
                  className="mt-1 block h-10 rounded-md border bg-background px-3"
                >
                  {organizations.data.map((org) => (
                    <option key={org.id} value={org.id}>
                      {org.name}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            {access.isError && (
              <p role="alert" className="mt-4 text-sm text-destructive">
                {describeApiError(access.error)}
              </p>
            )}
            <div className="mt-6 rounded-xl border p-5">
              <div className="flex items-center gap-2">
                <ShieldCheck className="size-5 text-primary" />
                <h2 className="font-semibold">API access approval</h2>
              </div>
              {access.isPending ? (
                <p className="mt-3 text-sm text-muted-foreground">
                  Checking your organisation's approval…
                </p>
              ) : approved ? (
                <p className="mt-3 text-sm text-emerald-700">
                  Developer API access is approved and the tenant entitlement is active.
                </p>
              ) : (
                <>
                  <p className="mt-3 text-sm text-muted-foreground">
                    {pending
                      ? "A request is awaiting OneCore review."
                      : "Request access for the integration your organisation needs. Your organisation administrator or developer role must be active."}
                  </p>
                  {latest && (
                    <p className="mt-2 text-sm">
                      Latest request:{" "}
                      <strong className="capitalize">{latest.status.replaceAll("_", " ")}</strong> ·{" "}
                      {latest.requested_environment} ·{" "}
                      {new Date(latest.created_at).toLocaleDateString()}
                    </p>
                  )}
                  {latest?.review_reason && (
                    <p className="mt-2 text-sm text-muted-foreground">
                      Review note: {latest.review_reason}
                    </p>
                  )}
                  {!pending && (
                    <div className="mt-4 space-y-4">
                      <label className="block text-sm">
                        Requested environment
                        <select
                          value={environment}
                          onChange={(event) =>
                            setEnvironment(event.target.value as "sandbox" | "production")
                          }
                          className="mt-1 block h-10 rounded-md border bg-background px-3"
                        >
                          <option value="sandbox">Sandbox</option>
                          <option value="production">
                            Production (requires separate approval)
                          </option>
                        </select>
                      </label>
                      <fieldset>
                        <legend className="text-sm font-medium">Requested API scopes</legend>
                        <div className="mt-2 grid gap-2 sm:grid-cols-2">
                          {scopeOptions.map(([scope, label]) => (
                            <label key={scope} className="flex items-center gap-2 text-sm">
                              <input
                                type="checkbox"
                                checked={scopes.includes(scope)}
                                onChange={() => toggle(scope, scopes, setScopes)}
                              />
                              {label}
                            </label>
                          ))}
                        </div>
                      </fieldset>
                      <label className="block text-sm">
                        Business justification
                        <textarea
                          minLength={10}
                          maxLength={2000}
                          rows={4}
                          value={justification}
                          onChange={(event) => setJustification(event.target.value)}
                          className="mt-1 w-full rounded-md border bg-background p-3"
                          placeholder="Describe the system you are integrating and why these scopes are needed."
                        />
                      </label>
                      <Button
                        disabled={
                          request.isPending ||
                          scopes.length === 0 ||
                          justification.trim().length < 10 ||
                          !["org_admin", "developer"].includes(selected?.role ?? "")
                        }
                        onClick={() => request.mutate()}
                      >
                        {request.isPending ? "Submitting…" : "Submit access request"}
                      </Button>
                    </div>
                  )}
                </>
              )}
            </div>
            {approved && (
              <div className="mt-6 space-y-5">
                <div className="rounded-xl border p-5">
                  <div className="flex items-center justify-between gap-3">
                    <h2 className="font-semibold">API credentials</h2>
                    <Button size="sm" variant="outline" onClick={() => void refresh()}>
                      <RefreshCw className="mr-2 size-4" />
                      Refresh
                    </Button>
                  </div>
                  <div className="mt-4 grid gap-3 sm:grid-cols-2">
                    <label className="block text-sm">
                      Key name
                      <input
                        value={keyName}
                        onChange={(event) => setKeyName(event.target.value)}
                        maxLength={120}
                        className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                      />
                    </label>
                    <label className="block text-sm">
                      Environment
                      <select
                        value={keyEnvironment}
                        onChange={(event) =>
                          setKeyEnvironment(event.target.value as "sandbox" | "production")
                        }
                        className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                      >
                        <option value="sandbox">Sandbox</option>
                        {canIssueProduction && <option value="production">Production</option>}
                      </select>
                    </label>
                  </div>
                  <fieldset className="mt-4">
                    <legend className="text-sm font-medium">Key scopes</legend>
                    <div className="mt-2 grid gap-2 sm:grid-cols-2">
                      {scopeOptions.map(([scope, label]) => (
                        <label key={scope} className="flex items-center gap-2 text-sm">
                          <input
                            type="checkbox"
                            checked={keyScopes.includes(scope)}
                            onChange={() => toggle(scope, keyScopes, setKeyScopes)}
                          />
                          {label}
                        </label>
                      ))}
                    </div>
                  </fieldset>
                  <Button
                    className="mt-4"
                    disabled={
                      createKey.isPending ||
                      !keyName.trim() ||
                      keyScopes.length === 0 ||
                      (keyEnvironment === "production" && !canIssueProduction)
                    }
                    onClick={() => createKey.mutate()}
                  >
                    <KeyRound className="mr-2 size-4" />
                    Create API key
                  </Button>
                  {oneTimeSecret && (
                    <div className="mt-4 rounded-lg border border-primary/30 bg-muted p-4">
                      <p className="font-semibold">Copy your API key now</p>
                      <p className="mt-1 text-xs text-muted-foreground">
                        This secret is shown once. Store it in a server-side secret manager; never
                        expose it in browser code or source control.
                      </p>
                      <code className="mt-3 block break-all text-xs">{oneTimeSecret}</code>
                      <Button
                        size="sm"
                        variant="outline"
                        className="mt-3"
                        onClick={() => {
                          void navigator.clipboard.writeText(oneTimeSecret);
                          toast.success("API key copied");
                        }}
                      >
                        <Copy className="mr-2 size-3" />
                        Copy key
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        className="ml-2 mt-3"
                        onClick={() => setOneTimeSecret("")}
                      >
                        Dismiss
                      </Button>
                    </div>
                  )}
                </div>
                <div className="rounded-xl border p-5">
                  <h2 className="font-semibold">Existing keys</h2>
                  {keys.isPending ? (
                    <p className="mt-3 text-sm text-muted-foreground">Loading keys…</p>
                  ) : keys.isError ? (
                    <p role="alert" className="mt-3 text-sm text-destructive">
                      {describeApiError(keys.error)}
                    </p>
                  ) : keys.data?.length ? (
                    <div className="mt-3 space-y-3">
                      {keys.data.map((key) => (
                        <article key={key.id} className="rounded-lg border p-4">
                          <div className="flex flex-wrap items-center justify-between gap-3">
                            <div>
                              <p className="font-semibold">{key.name}</p>
                              <p className="font-mono text-xs text-muted-foreground">
                                {key.key_prefix}… · {key.environment} · {key.scopes.join(", ")}
                              </p>
                              <p className="mt-1 text-xs text-muted-foreground">
                                Requests: {key.usage_count} · Last used:{" "}
                                {key.last_used_at
                                  ? new Date(key.last_used_at).toLocaleString()
                                  : "Never"}{" "}
                                · Expires:{" "}
                                {key.expires_at
                                  ? new Date(key.expires_at).toLocaleDateString()
                                  : "No expiry"}
                              </p>
                            </div>
                            <div className="flex gap-2">
                              {!key.revoked_at && (
                                <Button
                                  size="sm"
                                  variant="outline"
                                  disabled={revoke.isPending}
                                  onClick={() => revoke.mutate(key.id)}
                                >
                                  <Ban className="mr-1 size-3" />
                                  Revoke
                                </Button>
                              )}
                              <Button
                                size="sm"
                                variant="ghost"
                                onClick={() => void loadUsage(key.id)}
                              >
                                Usage
                              </Button>
                            </div>
                          </div>
                          {(usage[key.id] ?? []).length > 0 && (
                            <div className="mt-3 space-y-1 border-t pt-3 text-xs">
                              {(usage[key.id] ?? []).map((item, index) => (
                                <p key={index}>
                                  {item.method} {item.endpoint} · HTTP {item.status_code} ·{" "}
                                  {new Date(item.occurred_at).toLocaleString()}
                                </p>
                              ))}
                            </div>
                          )}
                        </article>
                      ))}
                    </div>
                  ) : (
                    <p className="mt-3 text-sm text-muted-foreground">
                      No API keys have been issued yet.
                    </p>
                  )}
                </div>
                {docs.data && (
                  <div className="rounded-xl border p-5">
                    <div className="flex items-center gap-2">
                      <Terminal className="size-5 text-primary" />
                      <h2 className="font-semibold">API documentation</h2>
                    </div>
                    <p className="mt-2 text-sm text-muted-foreground">{docs.data.scope_note}</p>
                    <p className="mt-3 text-sm">
                      Authentication header: <code>{docs.data.authentication_header}</code>
                    </p>
                    <div className="mt-4 space-y-2">
                      {endpointRows.map((row) => (
                        <div
                          key={row.path}
                          className="flex flex-wrap justify-between gap-2 rounded-lg bg-muted p-3 text-xs"
                        >
                          <code>
                            {row.method} {row.path}
                          </code>
                          <span>{row.scope}</span>
                        </div>
                      ))}
                    </div>
                    <div className="mt-4 flex gap-3">
                      <a
                        className="text-sm font-semibold text-primary underline"
                        href={docs.data.openapi_spec_path}
                        target="_blank"
                        rel="noreferrer"
                      >
                        OpenAPI specification
                      </a>
                      <a
                        className="text-sm font-semibold text-primary underline"
                        href={docs.data.interactive_api_docs_path}
                        target="_blank"
                        rel="noreferrer"
                      >
                        Interactive API docs
                      </a>
                    </div>
                  </div>
                )}
              </div>
            )}
          </>
        )}
        <Button variant="outline" className="mt-8" onClick={logout}>
          Sign out
        </Button>
      </Section>
    </SiteLayout>
  );
}
