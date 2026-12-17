import { useEffect, useState } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Globe2, RefreshCw, Save, ShieldCheck, ShieldX } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { Section, EmptyNotice } from "@/components/site/blocks";
import { apiRequest, describeApiError, getAccessToken } from "@/lib/api";
import { pageHead } from "@/lib/site";
import { toast } from "sonner";

type Domain = {
  id: number;
  organization_id: number;
  organization_name: string;
  hostname: string;
  status: string;
  tls_status: string;
  is_primary: boolean;
};
type Org = {
  organization_id: number;
  organization_name: string;
  slug: string;
  active: boolean;
  subscription_status: string;
  plan_code: string | null;
  branding: { enabled: boolean; source: string; override_enabled: boolean | null };
  custom_domain: { enabled: boolean; source: string; override_enabled: boolean | null };
  domains: Domain[];
};
type Overview = { organizations: Org[]; count: number };
type Edit = { branding_enabled: boolean; custom_domain_enabled: boolean; reason: string };

export const Route = createFileRoute("/superadmin-white-label")({
  ssr: false,
  head: () =>
    pageHead({
      title: "Organisation White-Label Controls",
      description: "Manage organisation branding and custom-domain entitlements.",
      path: "/superadmin-white-label",
      noindex: true,
    }),
  component: WhiteLabelAdmin,
});

function WhiteLabelAdmin() {
  const token = getAccessToken();
  const qc = useQueryClient();
  const overview = useQuery({
    queryKey: ["superadmin-white-label-organizations"],
    queryFn: () => apiRequest<Overview>("/admin/white-label/organizations"),
    enabled: !!token,
    retry: false,
  });
  const domains = useQuery({
    queryKey: ["superadmin-white-label-domains"],
    queryFn: () => apiRequest<Domain[]>("/admin/white-label/domains"),
    enabled: !!token,
    retry: false,
  });
  const [edits, setEdits] = useState<Record<number, Edit>>({});
  const [saving, setSaving] = useState(false);
  useEffect(() => {
    if (!overview.data) return;
    setEdits(
      Object.fromEntries(
        overview.data.organizations.map((org) => [
          org.organization_id,
          {
            branding_enabled: org.branding.override_enabled ?? org.branding.enabled,
            custom_domain_enabled: org.custom_domain.override_enabled ?? org.custom_domain.enabled,
            reason: "Approved white-label feature assignment",
          },
        ]),
      ),
    );
  }, [overview.data]);
  async function save(org: Org) {
    const edit = edits[org.organization_id];
    if (!edit || edit.reason.trim().length < 3) {
      toast.error("Enter a reason for this entitlement change");
      return;
    }
    setSaving(true);
    try {
      await apiRequest("/admin/white-label/organizations/" + org.organization_id, {
        method: "PUT",
        body: { ...edit, starts_at: null, expires_at: null },
      });
      toast.success("White-label controls updated for " + org.organization_name);
      await qc.invalidateQueries({ queryKey: ["superadmin-white-label-organizations"] });
      await qc.invalidateQueries({ queryKey: ["superadmin-white-label-domains"] });
    } catch (error) {
      toast.error(describeApiError(error));
    } finally {
      setSaving(false);
    }
  }
  async function activate(domain: Domain) {
    setSaving(true);
    try {
      await apiRequest("/admin/white-label/domains/" + domain.id + "/activate", { method: "POST" });
      toast.success(domain.hostname + " is active");
      await qc.invalidateQueries({ queryKey: ["superadmin-white-label-domains"] });
      await qc.invalidateQueries({ queryKey: ["superadmin-white-label-organizations"] });
    } catch (error) {
      toast.error(describeApiError(error));
    } finally {
      setSaving(false);
    }
  }
  if (!token)
    return (
      <SiteLayout>
        <Section>
          <EmptyNotice
            title="Root Superadmin sign-in required"
            body="Sign in using your privileged administrator account to manage organisation white-label features."
            action={
              <a href="/admin/login" className="text-primary underline">
                Administrator sign in
              </a>
            }
          />
        </Section>
      </SiteLayout>
    );
  return (
    <SiteLayout>
      <Section>
        <div className="space-y-6">
          <header className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-primary">
                Root Superadmin / Platform features
              </p>
              <h1 className="mt-1 text-3xl font-semibold">Organisation White-Label Controls</h1>
              <p className="mt-2 max-w-3xl text-sm text-muted-foreground">
                Grant or suspend organisation-owned branding and custom domains. These are
                entitlements on the existing OneCore tenant; accounts, roles, subscriptions,
                branches and records remain shared and unchanged.
              </p>
            </div>
            <Button
              variant="outline"
              onClick={() => {
                void overview.refetch();
                void domains.refetch();
              }}
              disabled={overview.isFetching || domains.isFetching}
            >
              <RefreshCw className="mr-2 size-4" />
              Refresh
            </Button>
          </header>
          {overview.isPending ? (
            <p className="rounded-xl border p-5 text-sm text-muted-foreground">
              Loading organisations…
            </p>
          ) : overview.isError ? (
            <div
              role="alert"
              className="rounded-xl border border-destructive/30 p-5 text-sm text-destructive"
            >
              {describeApiError(overview.error)}
              <p className="mt-2 text-xs text-muted-foreground">
                This endpoint is restricted to Root Superadmin and requires the existing privileged
                session/MFA.
              </p>
            </div>
          ) : (
            <section className="space-y-3">
              <h2 className="text-xl font-semibold">Organisation feature access</h2>
              {overview.data.organizations.map((org) => {
                const edit = edits[org.organization_id] ?? {
                  branding_enabled: org.branding.enabled,
                  custom_domain_enabled: org.custom_domain.enabled,
                  reason: "Approved white-label feature assignment",
                };
                return (
                  <article
                    key={org.organization_id}
                    className="space-y-4 rounded-xl border bg-card p-4"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div>
                        <h3 className="font-semibold">{org.organization_name}</h3>
                        <p className="mt-1 text-xs text-muted-foreground">
                          #{org.organization_id} · {org.slug} · Plan {org.plan_code ?? "None"} ·
                          Subscription {org.subscription_status}
                        </p>
                      </div>
                      <span
                        className={
                          "rounded-full px-3 py-1 text-xs " +
                          (org.active
                            ? "bg-emerald-500/10 text-emerald-700"
                            : "bg-amber-500/10 text-amber-700")
                        }
                      >
                        {org.active ? "Organisation active" : "Organisation suspended"}
                      </span>
                    </div>
                    <div className="grid gap-3 sm:grid-cols-2">
                      <label className="flex items-start gap-3 rounded-lg border p-3 text-sm">
                        <input
                          type="checkbox"
                          checked={edit.branding_enabled}
                          onChange={(e) =>
                            setEdits((s) => ({
                              ...s,
                              [org.organization_id]: {
                                ...edit,
                                branding_enabled: e.target.checked,
                              },
                            }))
                          }
                          className="mt-1 size-4"
                        />
                        <span>
                          <strong>White-label branding</strong>
                          <span className="mt-1 block text-xs text-muted-foreground">
                            Organisation logo, name, colours, login appearance and public website
                            content.
                          </span>
                          <span className="mt-1 block text-xs text-muted-foreground">
                            Effective: {org.branding.enabled ? "Enabled" : "Disabled"} · Source:{" "}
                            {org.branding.source}
                          </span>
                        </span>
                      </label>
                      <label className="flex items-start gap-3 rounded-lg border p-3 text-sm">
                        <input
                          type="checkbox"
                          checked={edit.custom_domain_enabled}
                          onChange={(e) =>
                            setEdits((s) => ({
                              ...s,
                              [org.organization_id]: {
                                ...edit,
                                custom_domain_enabled: e.target.checked,
                              },
                            }))
                          }
                          className="mt-1 size-4"
                        />
                        <span>
                          <strong>Custom domain</strong>
                          <span className="mt-1 block text-xs text-muted-foreground">
                            Use an organisation-owned domain for public pages and staff sign-in.
                          </span>
                          <span className="mt-1 block text-xs text-muted-foreground">
                            Effective: {org.custom_domain.enabled ? "Enabled" : "Disabled"} ·
                            Source: {org.custom_domain.source}
                          </span>
                        </span>
                      </label>
                    </div>
                    <label className="grid gap-1 text-sm">
                      Administrative reason
                      <input
                        value={edit.reason}
                        maxLength={500}
                        onChange={(e) =>
                          setEdits((s) => ({
                            ...s,
                            [org.organization_id]: { ...edit, reason: e.target.value },
                          }))
                        }
                        className="h-10 rounded-md border bg-background px-3"
                      />
                    </label>
                    <div className="flex justify-end">
                      <Button size="sm" onClick={() => void save(org)} disabled={saving}>
                        <Save className="mr-2 size-4" />
                        Save feature access
                      </Button>
                    </div>
                  </article>
                );
              })}
              {!overview.data.organizations.length && (
                <p className="rounded-xl border p-5 text-sm text-muted-foreground">
                  No organisations found.
                </p>
              )}
            </section>
          )}
          <section className="space-y-3 border-t pt-5">
            <div>
              <h2 className="text-xl font-semibold">Custom-domain activation queue</h2>
              <p className="text-sm text-muted-foreground">
                Activate only after the hostname has been attached to the OneCore production Vercel
                project, DNS is correct and a valid HTTPS certificate is live.
              </p>
            </div>
            {domains.isPending ? (
              <p className="text-sm text-muted-foreground">Loading domains…</p>
            ) : domains.isError ? (
              <p role="alert" className="text-sm text-destructive">
                {describeApiError(domains.error)}
              </p>
            ) : (
              domains.data.map((domain) => (
                <div
                  key={domain.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-lg border p-3"
                >
                  <div>
                    <p className="font-medium">{domain.hostname}</p>
                    <p className="text-xs text-muted-foreground">
                      {domain.organization_name} · {domain.status} · TLS {domain.tls_status}
                    </p>
                  </div>
                  {domain.status === "verified" && (
                    <Button size="sm" onClick={() => void activate(domain)} disabled={saving}>
                      <ShieldCheck className="mr-2 size-4" />
                      Verify HTTPS and activate
                    </Button>
                  )}
                  {domain.status === "suspended" && (
                    <span className="text-xs text-amber-700">
                      <ShieldX className="mr-1 inline size-4" />
                      Suspended by feature policy
                    </span>
                  )}
                  {domain.status === "active" && domain.tls_status === "active" && (
                    <span className="text-xs text-emerald-700">Live and HTTPS verified</span>
                  )}
                </div>
              ))
            )}
            {!domains.isPending && !domains.isError && !domains.data.length && (
              <p className="rounded-lg border p-4 text-sm text-muted-foreground">
                No organisation domains have been requested.
              </p>
            )}
          </section>
          <p className="border-t pt-4 text-xs text-muted-foreground">
            Every tenant-facing footer must retain “Powered by OneCore”. Disabling custom domains
            suspends host routing; disabling branding unpublishes the custom public website while
            preserving the organisation's saved brand settings.
          </p>
        </div>
      </Section>
    </SiteLayout>
  );
}
