import { useEffect, useState } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { apiRequest, describeApiError, getAccessToken } from "@/lib/api";

export const Route = createFileRoute("/superadmin-api-management")({
  component: PlatformApiManagement,
});

type ApiKey = {
  id: number;
  organization_id: number;
  organization_name: string;
  name: string;
  key_prefix: string;
  environment: string;
  scopes: string[];
  created_at: string;
  expires_at: string | null;
  last_used_at: string | null;
  revoked_at: string | null;
  requests_last_24h: number;
};
type Overview = {
  generated_at: string;
  inventory: {
    route_count: number;
    routes: { path: string; methods: string[]; tags: string[]; name: string }[];
  };
  usage_last_24h: { requests: number; errors: number; error_rate_percent: number };
  keys: { total: number; active: number; items: ApiKey[] };
  access_policy: {
    source: string;
    supported_scopes: string[];
    write_scopes_enabled: boolean;
    rate_limit_policy: string;
  };
};

function PlatformApiManagement() {
  const [token, setToken] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const [notice, setNotice] = useState("");
  const [showInventory, setShowInventory] = useState(false);
  const qc = useQueryClient();
  useEffect(() => setToken(getAccessToken()), []);
  const permissions = useQuery({
    queryKey: ["platform-api-management-permissions"],
    queryFn: () => apiRequest<{ permissions: string[] }>("/admin/platform/permissions/me"),
    enabled: !!token,
    retry: false,
  });
  const grants = permissions.data?.permissions ?? [];
  const canRead = grants.includes("*") || grants.includes("developers.read");
  const canManage = grants.includes("*") || grants.includes("developers.manage");
  const overview = useQuery({
    queryKey: ["platform-api-management-overview"],
    queryFn: () => apiRequest<Overview>("/admin/platform/api-management/overview"),
    enabled: !!token && canRead,
    retry: false,
  });
  const revoke = useMutation({
    mutationFn: (id: number) =>
      apiRequest("/admin/platform/api-management/keys/" + id + "/revoke", {
        method: "POST",
        body: { reason },
      }),
    onSuccess: () => {
      setNotice("API key revoked and audit event recorded.");
      setReason("");
      void qc.invalidateQueries({ queryKey: ["platform-api-management-overview"] });
    },
    onError: (error) => setNotice(describeApiError(error)),
  });
  if (!token)
    return (
      <SiteLayout>
        <main className="mx-auto max-w-7xl p-6">
          <h1 className="text-2xl font-semibold">Platform API management</h1>
          <p className="mt-2">Sign in to the authorized Superadmin workspace.</p>
        </main>
      </SiteLayout>
    );
  if (permissions.isPending)
    return (
      <SiteLayout>
        <main className="mx-auto max-w-7xl p-6">Checking platform permissions…</main>
      </SiteLayout>
    );
  if (permissions.isError || !canRead)
    return (
      <SiteLayout>
        <main className="mx-auto max-w-7xl p-6">
          <h1 className="text-2xl font-semibold">Platform API management</h1>
          <p role="alert" className="mt-3 text-destructive">
            The developers.read permission is required.
          </p>
        </main>
      </SiteLayout>
    );
  return (
    <SiteLayout>
      <main className="mx-auto max-w-7xl space-y-6 p-6">
        <div>
          <a href="/superadmin" className="text-sm text-primary underline">
            ← Superadmin
          </a>
          <h1 className="mt-3 text-2xl font-semibold">Platform API management</h1>
          <p className="text-sm text-muted-foreground">
            Platform API inventory, organization API credentials, access scopes and observed usage.
            Secret values are never displayed.
          </p>
        </div>
        {overview.isPending ? (
          <p>Loading API inventory…</p>
        ) : overview.isError ? (
          <p role="alert" className="text-sm text-destructive">
            {describeApiError(overview.error)}
          </p>
        ) : (
          overview.data && (
            <>
              <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <article className="rounded-xl border p-4">
                  <p className="text-sm text-muted-foreground">API routes</p>
                  <p className="text-2xl font-semibold">{overview.data.inventory.route_count}</p>
                </article>
                <article className="rounded-xl border p-4">
                  <p className="text-sm text-muted-foreground">Requests · last 24 hours</p>
                  <p className="text-2xl font-semibold">{overview.data.usage_last_24h.requests}</p>
                </article>
                <article className="rounded-xl border p-4">
                  <p className="text-sm text-muted-foreground">API errors · last 24 hours</p>
                  <p className="text-2xl font-semibold">
                    {overview.data.usage_last_24h.errors} (
                    {overview.data.usage_last_24h.error_rate_percent}%)
                  </p>
                </article>
                <article className="rounded-xl border p-4">
                  <p className="text-sm text-muted-foreground">Active API keys</p>
                  <p className="text-2xl font-semibold">
                    {overview.data.keys.active} / {overview.data.keys.total}
                  </p>
                </article>
              </section>
              <section className="space-y-3 rounded-xl border p-4">
                <h2 className="font-semibold">Access policy</h2>
                <p className="text-sm text-muted-foreground">
                  {overview.data.access_policy.source}
                </p>
                <div className="flex flex-wrap gap-2">
                  {overview.data.access_policy.supported_scopes.map((scope) => (
                    <span key={scope} className="rounded-full border px-2 py-1 text-xs">
                      {scope}
                    </span>
                  ))}
                </div>
                <p className="text-sm">Write scopes: disabled</p>
                <p className="text-sm">
                  Rate-limit policy:{" "}
                  <strong>{overview.data.access_policy.rate_limit_policy}</strong>
                </p>
                <p className="text-xs text-muted-foreground">
                  Rate limiting is not yet configured for developer API keys. This screen reports
                  that honestly; it does not imply that a limit is being enforced.
                </p>
              </section>
              <section className="space-y-3">
                <h2 className="text-lg font-semibold">Organization API keys</h2>
                {notice && (
                  <p role="status" className="text-sm">
                    {notice}
                  </p>
                )}
                {overview.data.keys.items.length === 0 ? (
                  <p className="rounded-xl border p-4 text-sm text-muted-foreground">
                    No developer API keys have been issued.
                  </p>
                ) : (
                  <div className="overflow-x-auto rounded-xl border">
                    <table className="w-full min-w-[900px] text-left text-sm">
                      <thead className="bg-muted/50">
                        <tr>
                          {[
                            "Organization",
                            "Key",
                            "Environment",
                            "Scopes",
                            "24h requests",
                            "Last used",
                            "Expires",
                            "Status",
                            "Action",
                          ].map((x) => (
                            <th key={x} className="p-3 font-medium">
                              {x}
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {overview.data.keys.items.map((key) => (
                          <tr key={key.id} className="border-t">
                            <td className="p-3">
                              {key.organization_name}
                              <div className="text-xs text-muted-foreground">
                                #{key.organization_id}
                              </div>
                            </td>
                            <td className="p-3">
                              {key.name}
                              <div className="font-mono text-xs text-muted-foreground">
                                {key.key_prefix}…
                              </div>
                            </td>
                            <td className="p-3">{key.environment}</td>
                            <td className="max-w-48 p-3 text-xs">{key.scopes.join(", ")}</td>
                            <td className="p-3 tabular-nums">{key.requests_last_24h}</td>
                            <td className="p-3">
                              {key.last_used_at
                                ? new Date(key.last_used_at).toLocaleString()
                                : "Never"}
                            </td>
                            <td className="p-3">
                              {key.expires_at
                                ? new Date(key.expires_at).toLocaleDateString()
                                : "No expiry"}
                            </td>
                            <td className="p-3">
                              {key.revoked_at
                                ? "Revoked"
                                : key.expires_at && new Date(key.expires_at) < new Date()
                                  ? "Expired"
                                  : "Active"}
                            </td>
                            <td className="p-3">
                              {canManage && !key.revoked_at && (
                                <Button
                                  size="sm"
                                  variant="destructive"
                                  disabled={revoke.isPending || reason.trim().length < 5}
                                  onClick={() => revoke.mutate(key.id)}
                                >
                                  Revoke
                                </Button>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>
              {canManage && (
                <section className="max-w-2xl space-y-2 rounded-xl border p-4">
                  <h2 className="font-semibold">Emergency revocation</h2>
                  <label className="block text-sm">
                    Reason required before selecting Revoke
                    <textarea
                      value={reason}
                      onChange={(e) => setReason(e.target.value)}
                      minLength={5}
                      maxLength={500}
                      rows={2}
                      className="mt-1 w-full rounded-md border bg-background p-2"
                    />
                  </label>
                  <p className="text-xs text-muted-foreground">
                    Revocation immediately invalidates the selected key. The action is recorded in
                    the platform audit log.
                  </p>
                </section>
              )}
              <section className="space-y-3 rounded-xl border p-4">
                <div className="flex items-center justify-between gap-3">
                  <h2 className="font-semibold">Platform API inventory</h2>
                  <Button size="sm" variant="outline" onClick={() => setShowInventory((v) => !v)}>
                    {showInventory ? "Hide routes" : "Show routes"}
                  </Button>
                </div>
                {showInventory && (
                  <div className="max-h-[520px] overflow-auto">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr>
                          <th className="p-2">Method</th>
                          <th className="p-2">Path</th>
                          <th className="p-2">Group</th>
                        </tr>
                      </thead>
                      <tbody>
                        {overview.data.inventory.routes.map((route, i) => (
                          <tr key={route.path + "-" + i} className="border-t">
                            <td className="p-2">{route.methods.join(", ")}</td>
                            <td className="break-all p-2 font-mono">{route.path}</td>
                            <td className="p-2">{route.tags.join(", ") || route.name}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>
            </>
          )
        )}
      </main>
    </SiteLayout>
  );
}
