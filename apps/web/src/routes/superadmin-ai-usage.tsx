import { useEffect, useState } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, Bot, Building2, RefreshCw, ShieldAlert, ShieldCheck, Save } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { EmptyNotice, Section } from "@/components/site/blocks";
import { apiRequest, describeApiError, getAccessToken } from "@/lib/api";
import { pageHead } from "@/lib/site";
import { toast } from "sonner";

type OrgAI = {
  organization_id: number;
  organization_name: string;
  organization_active: boolean;
  enabled: boolean;
  reason: string | null;
  requests_this_month: number;
  tokens_this_month: number;
  monthly_token_limit: number | null;
  remaining_tokens: number | null;
  subscription_status: string;
  plan_code: string | null;
  platform_enabled: boolean;
  override_enabled: boolean | null;
};
type Overview = {
  platform: {
    enabled: boolean;
    default_monthly_tokens: number | null;
    reason: string;
    version: number;
  };
  organizations: OrgAI[];
  organization_count: number;
  requests_this_month: number;
  tokens_this_month: number;
  generated_at: string;
};

export const Route = createFileRoute("/superadmin-ai-usage")({
  ssr: false,
  head: () =>
    pageHead({
      title: "AI Usage Management",
      description: "Root Superadmin controls for OneCore AI usage and subscription limits.",
      path: "/superadmin-ai-usage",
      noindex: true,
    }),
  component: SuperadminAIUsage,
});

function SuperadminAIUsage() {
  const token = getAccessToken();
  const qc = useQueryClient();
  const overview = useQuery({
    queryKey: ["superadmin-ai-usage"],
    queryFn: () => apiRequest<Overview>("/ai-usage-admin/overview"),
    enabled: !!token,
    retry: false,
  });
  const [platformEnabled, setPlatformEnabled] = useState(true);
  const [defaultTokens, setDefaultTokens] = useState("");
  const [platformReason, setPlatformReason] = useState("Platform AI usage policy update");
  const [orgEdits, setOrgEdits] = useState<
    Record<number, { enabled: boolean; monthlyTokens: string; reason: string }>
  >({});
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!overview.data) return;
    setPlatformEnabled(overview.data.platform.enabled);
    setDefaultTokens(
      overview.data.platform.default_monthly_tokens == null
        ? ""
        : String(overview.data.platform.default_monthly_tokens),
    );
    setOrgEdits(
      Object.fromEntries(
        overview.data.organizations.map((org) => [
          org.organization_id,
          {
            enabled: org.override_enabled ?? org.enabled,
            monthlyTokens: org.monthly_token_limit == null ? "" : String(org.monthly_token_limit),
            reason: "Approved organisation AI usage adjustment",
          },
        ]),
      ),
    );
  }, [overview.data]);

  async function savePlatform(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (platformReason.trim().length < 3) {
      toast.error("Enter a reason for this platform change");
      return;
    }
    const monthly = defaultTokens.trim() === "" ? null : Number(defaultTokens);
    if (monthly !== null && (!Number.isSafeInteger(monthly) || monthly < 0)) {
      toast.error("Enter a valid non-negative token allowance");
      return;
    }
    setSaving(true);
    try {
      await apiRequest("/ai-usage-admin/platform", {
        method: "PUT",
        body: {
          enabled: platformEnabled,
          default_monthly_tokens: monthly,
          reason: platformReason.trim(),
        },
      });
      toast.success("Platform AI controls saved");
      await qc.invalidateQueries({ queryKey: ["superadmin-ai-usage"] });
    } catch (error) {
      toast.error(describeApiError(error));
    } finally {
      setSaving(false);
    }
  }

  async function saveOrganization(org: OrgAI) {
    const edit = orgEdits[org.organization_id];
    if (!edit || edit.reason.trim().length < 3) {
      toast.error("Enter a reason for this organisation change");
      return;
    }
    const monthly = edit.monthlyTokens.trim() === "" ? null : Number(edit.monthlyTokens);
    if (monthly !== null && (!Number.isSafeInteger(monthly) || monthly < 0)) {
      toast.error("Enter a valid non-negative token allowance");
      return;
    }
    setSaving(true);
    try {
      await apiRequest("/ai-usage-admin/organizations/" + org.organization_id, {
        method: "PUT",
        body: { enabled: edit.enabled, monthly_tokens: monthly, reason: edit.reason.trim() },
      });
      toast.success("AI access updated for " + org.organization_name);
      await qc.invalidateQueries({ queryKey: ["superadmin-ai-usage"] });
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
            body="Sign in with your privileged administrator account. AI usage controls are restricted to Root Superadmin."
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
                Superadmin / AI
              </p>
              <h1 className="mt-1 text-3xl font-semibold tracking-tight">AI Usage Management</h1>
              <p className="mt-2 max-w-2xl text-sm text-muted-foreground">
                Control platform availability, organisation allowances and subscription-based AI
                access. Every change is enforced by the OneCore API and recorded in the platform
                audit log.
              </p>
            </div>
            <Button
              variant="outline"
              onClick={() => void overview.refetch()}
              disabled={overview.isFetching}
            >
              <RefreshCw className={"mr-2 size-4 " + (overview.isFetching ? "animate-spin" : "")} />
              Refresh
            </Button>
          </header>
          {overview.isPending ? (
            <div className="rounded-xl border p-6 text-sm text-muted-foreground">
              Loading AI usage records…
            </div>
          ) : overview.isError ? (
            <div
              role="alert"
              className="rounded-xl border border-destructive/30 p-5 text-sm text-destructive"
            >
              <ShieldAlert className="mr-2 inline size-4" />
              {describeApiError(overview.error)}
              <p className="mt-2 text-xs text-muted-foreground">
                The API requires a Root Superadmin session with verified MFA.
              </p>
            </div>
          ) : (
            <>
              <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
                <Metric
                  icon={<Bot />}
                  label="Platform AI"
                  value={overview.data.platform.enabled ? "Enabled" : "Disabled"}
                  detail={"Configuration version " + overview.data.platform.version}
                />
                <Metric
                  icon={<Building2 />}
                  label="Organisations"
                  value={overview.data.organization_count.toLocaleString()}
                  detail="Subscription and usage status"
                />
                <Metric
                  icon={<Activity />}
                  label="Requests this month"
                  value={overview.data.requests_this_month.toLocaleString()}
                  detail="Recorded AI requests"
                />
                <Metric
                  icon={<Activity />}
                  label="Tokens this month"
                  value={overview.data.tokens_this_month.toLocaleString()}
                  detail="Recorded prompt and completion tokens"
                />
              </div>
              <form onSubmit={savePlatform} className="space-y-4 rounded-xl border bg-card p-5">
                <div className="flex items-center gap-2">
                  <ShieldCheck className="size-5 text-primary" />
                  <h2 className="font-semibold">Platform-wide AI controls</h2>
                </div>
                <label className="flex items-center gap-3 text-sm">
                  <input
                    type="checkbox"
                    checked={platformEnabled}
                    onChange={(e) => setPlatformEnabled(e.target.checked)}
                    className="size-4"
                  />
                  Allow AI platform-wide
                </label>
                <label className="grid max-w-md gap-1 text-sm">
                  Default monthly token allowance per organisation{" "}
                  <input
                    type="number"
                    min="0"
                    step="1"
                    value={defaultTokens}
                    onChange={(e) => setDefaultTokens(e.target.value)}
                    placeholder="No platform default cap"
                    className="h-10 rounded-md border bg-background px-3"
                  />
                </label>
                <label className="grid gap-1 text-sm">
                  Reason{" "}
                  <input
                    value={platformReason}
                    onChange={(e) => setPlatformReason(e.target.value)}
                    maxLength={500}
                    className="h-10 rounded-md border bg-background px-3"
                  />
                </label>
                <Button type="submit" disabled={saving}>
                  <Save className="mr-2 size-4" />
                  Save platform controls
                </Button>
                <p className="text-xs text-muted-foreground">
                  Disabling this control blocks public and organisation AI requests. The public
                  visitor two-message allowance remains a separate quota.
                </p>
              </form>
              <section className="space-y-3">
                <div>
                  <h2 className="text-xl font-semibold">Organisation AI access</h2>
                  <p className="text-sm text-muted-foreground">
                    AI is automatically unavailable when the subscription is inactive, expired, or
                    explicitly excludes AI. Superadmin can also suspend an organisation or set a
                    manual token allowance.
                  </p>
                </div>
                {overview.data.organizations.map((org) => {
                  const edit = orgEdits[org.organization_id] ?? {
                    enabled: org.enabled,
                    monthlyTokens:
                      org.monthly_token_limit == null ? "" : String(org.monthly_token_limit),
                    reason: "Approved organisation AI usage adjustment",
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
                            Organisation #{org.organization_id} · Plan:{" "}
                            {org.plan_code ?? "No active plan"} · Subscription:{" "}
                            {org.subscription_status}
                          </p>
                        </div>
                        <span
                          className={
                            "rounded-full px-3 py-1 text-xs font-semibold " +
                            (org.enabled
                              ? "bg-emerald-500/10 text-emerald-700"
                              : "bg-amber-500/10 text-amber-700")
                          }
                        >
                          {org.enabled ? "AI enabled" : "AI blocked"}
                        </span>
                      </div>
                      <div className="grid gap-2 sm:grid-cols-3">
                        <SmallStat
                          label="Requests"
                          value={org.requests_this_month.toLocaleString()}
                        />
                        <SmallStat
                          label="Tokens used"
                          value={org.tokens_this_month.toLocaleString()}
                        />
                        <SmallStat
                          label="Remaining tokens"
                          value={
                            org.remaining_tokens == null
                              ? "Uncapped"
                              : org.remaining_tokens.toLocaleString()
                          }
                        />
                      </div>
                      {org.reason && <p className="text-xs text-amber-700">{org.reason}</p>}
                      {org.monthly_token_limit !== null &&
                        org.monthly_token_limit > 0 &&
                        org.tokens_this_month / org.monthly_token_limit >= 0.8 && (
                          <p className="text-xs font-medium text-amber-700">
                            {org.tokens_this_month / org.monthly_token_limit >= 0.9
                              ? "90% usage warning"
                              : "80% usage warning"}{" "}
                            · Monthly AI allowance is nearly exhausted.
                          </p>
                        )}
                      <div className="grid gap-3 md:grid-cols-2">
                        <label className="flex items-center gap-3 text-sm">
                          <input
                            type="checkbox"
                            checked={edit.enabled}
                            onChange={(e) =>
                              setOrgEdits((s) => ({
                                ...s,
                                [org.organization_id]: { ...edit, enabled: e.target.checked },
                              }))
                            }
                            className="size-4"
                          />
                          Allow AI for this organisation
                        </label>
                        <label className="grid gap-1 text-sm">
                          Monthly token allowance override{" "}
                          <input
                            type="number"
                            min="0"
                            step="1"
                            value={edit.monthlyTokens}
                            onChange={(e) =>
                              setOrgEdits((s) => ({
                                ...s,
                                [org.organization_id]: { ...edit, monthlyTokens: e.target.value },
                              }))
                            }
                            placeholder="Use subscription/platform allowance"
                            className="h-10 rounded-md border bg-background px-3"
                          />
                        </label>
                        <label className="grid gap-1 text-sm md:col-span-2">
                          Reason{" "}
                          <input
                            value={edit.reason}
                            onChange={(e) =>
                              setOrgEdits((s) => ({
                                ...s,
                                [org.organization_id]: { ...edit, reason: e.target.value },
                              }))
                            }
                            maxLength={500}
                            className="h-10 rounded-md border bg-background px-3"
                          />
                        </label>
                      </div>
                      <div className="flex justify-end">
                        <Button
                          size="sm"
                          disabled={saving}
                          onClick={() => void saveOrganization(org)}
                        >
                          <Save className="mr-2 size-4" />
                          Save organisation controls
                        </Button>
                      </div>
                    </article>
                  );
                })}
                {!overview.data.organizations.length && (
                  <div className="rounded-xl border p-6 text-sm text-muted-foreground">
                    No organisations found.
                  </div>
                )}
              </section>
            </>
          )}
        </div>
      </Section>
    </SiteLayout>
  );
}

function Metric({
  icon,
  label,
  value,
  detail,
}: {
  icon: React.ReactNode;
  label: string;
  value: string;
  detail: string;
}) {
  return (
    <div className="rounded-xl border bg-card p-4">
      <div className="flex items-center gap-2 text-muted-foreground">
        {icon}
        <span className="text-xs">{label}</span>
      </div>
      <p className="mt-2 text-2xl font-semibold">{value}</p>
      <p className="mt-1 text-xs text-muted-foreground">{detail}</p>
    </div>
  );
}
function SmallStat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg bg-muted/50 p-3">
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className="mt-1 font-semibold">{value}</p>
    </div>
  );
}
