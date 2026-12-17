import { useEffect, useMemo, useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, Download, RefreshCw, ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { EmptyNotice, PageHero, Section } from "@/components/site/blocks";
import {
  describeApiError,
  getAccessToken,
  getActiveOrganizationId,
  getActiveBranchId,
  getApiBaseUrl,
} from "@/lib/api";
import { pageHead } from "@/lib/site";

type ReportDefinition = { key: string; label: string; module: string };
type DashboardCard = { key: string; module: string; [key: string]: unknown };
type ReportResponse = { report: string; row_count: number; rows: Array<Record<string, unknown>> };
type DashboardResponse = {
  period: { start_date: string; end_date: string };
  cards: DashboardCard[];
  currency_note: string;
};
type ReconciliationResponse = {
  invoice_count: number;
  unlinked_count: number;
  unbalanced_journal_count: number;
  source_gl_mismatch_count: number;
  rows: Array<Record<string, unknown>>;
};
type WorkspaceAccess = { branches: Array<{ id: string; code: string; name: string }> };

const today = new Date();
const isoDate = (value: Date) => value.toISOString().slice(0, 10);
const monthStart = new Date(today.getFullYear(), today.getMonth(), 1);
const initialStart = isoDate(monthStart);
const initialEnd = isoDate(today);
const labelFor = (value: string) =>
  value
    .replaceAll("_", " ")
    .replaceAll("-", " ")
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
const queryString = (start: string, end: string, branch: string) => {
  const params = new URLSearchParams({ start_date: start, end_date: end });
  if (branch) params.set("branch_id", branch);
  return params.toString();
};

async function biApiRequest<T>(path: string): Promise<T> {
  const base = getApiBaseUrl();
  const token = getAccessToken();
  const organizationId = getActiveOrganizationId();
  if (!base || !token || !organizationId) throw new Error("Your API session is not available.");
  const headers: Record<string, string> = {
    Accept: "application/json",
    Authorization: "Bearer " + token,
    "X-Organization-ID": organizationId,
  };
  const response = await fetch(base + "/api/v1" + path, { headers, cache: "no-store" });
  const raw = await response.text();
  let payload: unknown = null;
  try {
    payload = raw ? JSON.parse(raw) : null;
  } catch {
    payload = raw;
  }
  if (!response.ok) {
    const detail =
      payload && typeof payload === "object" && "detail" in payload
        ? String((payload as { detail: unknown }).detail)
        : "Report request failed (" + response.status + ")";
    throw new Error(detail);
  }
  return payload as T;
}

export const Route = createFileRoute("/app/reports")({
  head: () =>
    pageHead({
      title: "Reports & Analytics",
      description: "Permission-aware executive and operational reporting.",
      path: "/app/reports",
      noindex: true,
    }),
  component: BusinessIntelligenceWorkspace,
});

function BusinessIntelligenceWorkspace() {
  const token = getAccessToken();
  const organizationId = getActiveOrganizationId();
  const [startDate, setStartDate] = useState(initialStart);
  const [endDate, setEndDate] = useState(initialEnd);
  const [branchId, setBranchId] = useState(getActiveBranchId() ?? "");
  const [reportKey, setReportKey] = useState("finance");
  const [showReconciliation, setShowReconciliation] = useState(false);
  const params = queryString(startDate, endDate, branchId);
  const access = useQuery({
    queryKey: ["bi-workspace-access", organizationId],
    queryFn: () => biApiRequest<WorkspaceAccess>("/workspace/access"),
    enabled: !!token && !!organizationId,
    retry: false,
  });
  const catalog = useQuery({
    queryKey: ["bi-report-catalog", organizationId],
    queryFn: () => biApiRequest<ReportDefinition[]>("/bi/reports"),
    enabled: !!token && !!organizationId,
    retry: false,
  });
  const dashboard = useQuery({
    queryKey: ["bi-dashboard", organizationId, startDate, endDate, branchId],
    queryFn: () => biApiRequest<DashboardResponse>("/bi/dashboard?" + params),
    enabled: !!token && !!organizationId && !!startDate && !!endDate && startDate <= endDate,
    retry: false,
  });
  const report = useQuery({
    queryKey: ["bi-report", organizationId, reportKey, startDate, endDate, branchId],
    queryFn: () =>
      biApiRequest<ReportResponse>("/bi/reports/" + encodeURIComponent(reportKey) + "?" + params),
    enabled:
      !!token &&
      !!organizationId &&
      !!catalog.data?.some((item) => item.key === reportKey) &&
      !!startDate &&
      !!endDate &&
      startDate <= endDate,
    retry: false,
  });
  const reconciliation = useQuery({
    queryKey: ["bi-invoice-gl-reconciliation", organizationId, startDate, endDate, branchId],
    queryFn: () => biApiRequest<ReconciliationResponse>("/bi/reconciliation/invoices?" + params),
    enabled:
      !!token &&
      !!organizationId &&
      showReconciliation &&
      !!startDate &&
      !!endDate &&
      startDate <= endDate,
    retry: false,
  });
  const branches = useMemo(() => access.data?.branches ?? [], [access.data]);
  useEffect(() => {
    if (catalog.data?.length && !catalog.data.some((item) => item.key === reportKey))
      setReportKey(catalog.data[0].key);
  }, [catalog.data, reportKey]);

  async function exportReport(format: "csv" | "pdf") {
    const base = getApiBaseUrl();
    if (!base || !token) return;
    const headers: Record<string, string> = {
      Accept: format === "pdf" ? "application/pdf" : "text/csv",
      Authorization: "Bearer " + token,
    };
    if (organizationId) headers["X-Organization-ID"] = organizationId;
    const response = await fetch(
      base +
        "/api/v1/bi/reports/" +
        encodeURIComponent(reportKey) +
        "?" +
        params +
        "&export=" +
        format,
      { headers, cache: "no-store" },
    );
    if (!response.ok) {
      const message = await response.text();
      throw new Error(message || "Report export failed (" + response.status + ")");
    }
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = "report-" + reportKey + "-" + startDate + "-" + endDate + "." + format;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    URL.revokeObjectURL(url);
  }

  if (!token)
    return (
      <SiteLayout>
        <Section>
          <EmptyNotice
            title="Sign in required"
            body="Reports are available to authenticated organization members with reporting permissions."
            action={
              <Link to="/login" className="text-primary underline">
                Sign in
              </Link>
            }
          />
        </Section>
      </SiteLayout>
    );
  if (!organizationId)
    return (
      <SiteLayout>
        <Section>
          <EmptyNotice
            title="Select an organization"
            body="Choose an organization in the workspace switcher to view its authorized reports."
            action={
              <Link to="/app" className="text-primary underline">
                Return to workspace
              </Link>
            }
          />
        </Section>
      </SiteLayout>
    );

  const rows = showReconciliation ? (reconciliation.data?.rows ?? []) : (report.data?.rows ?? []);
  const columns = rows.length ? Object.keys(rows[0]) : [];
  const busy = dashboard.isFetching || report.isFetching || reconciliation.isFetching;

  return (
    <SiteLayout>
      <PageHero
        eyebrow="Organization reporting"
        title="Reports & Analytics"
        intro="Explore operational performance and financial activity from your organisation's records. Every report is restricted by your organization, branch scope, module permissions and selected date range."
      >
        <Link
          to="/app"
          className="inline-flex items-center gap-2 text-sm font-semibold text-primary-foreground underline"
        >
          <ArrowLeft className="size-4" /> Back to workspace
        </Link>
      </PageHero>
      <Section>
        <div className="space-y-5">
          <div className="rounded-xl border bg-card p-4">
            <div className="flex items-center gap-2 font-semibold">
              <ShieldCheck className="size-4 text-primary" /> Report filters
            </div>
            <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <label className="text-sm">
                Start date
                <input
                  className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                  type="date"
                  value={startDate}
                  max={endDate || undefined}
                  onChange={(event) => setStartDate(event.target.value)}
                />
              </label>
              <label className="text-sm">
                End date
                <input
                  className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                  type="date"
                  value={endDate}
                  min={startDate || undefined}
                  max={initialEnd}
                  onChange={(event) => setEndDate(event.target.value)}
                />
              </label>
              <label className="text-sm">
                Branch scope
                <select
                  className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                  value={branchId}
                  onChange={(event) => setBranchId(event.target.value)}
                >
                  <option value="">All authorized branches</option>
                  {branches.map((branch) => (
                    <option key={branch.id} value={branch.id}>
                      {branch.code} — {branch.name}
                    </option>
                  ))}
                </select>
              </label>
              <label className="text-sm">
                Report
                <select
                  className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                  value={reportKey}
                  onChange={(event) => {
                    setReportKey(event.target.value);
                    setShowReconciliation(false);
                  }}
                  disabled={catalog.isPending || catalog.isError}
                >
                  <option value="" disabled>
                    Select a report
                  </option>
                  {catalog.data?.map((item) => (
                    <option key={item.key} value={item.key}>
                      {item.label}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            {startDate > endDate && (
              <p role="alert" className="mt-3 text-sm text-destructive">
                Start date must be on or before end date.
              </p>
            )}
            <div className="mt-4 flex flex-wrap gap-2">
              <Button
                variant="outline"
                onClick={() => {
                  void dashboard.refetch();
                  void report.refetch();
                  if (showReconciliation) void reconciliation.refetch();
                }}
                disabled={busy || startDate > endDate}
              >
                <RefreshCw className="mr-2 size-4" /> Refresh reports
              </Button>
              <Button variant="outline" onClick={() => setShowReconciliation((value) => !value)}>
                {showReconciliation ? "Back to selected report" : "Invoice-to-GL reconciliation"}
              </Button>
              <Button
                variant="outline"
                onClick={() =>
                  void exportReport("csv").catch((error) => window.alert(describeApiError(error)))
                }
                disabled={!report.data || showReconciliation}
              >
                <Download className="mr-2 size-4" /> Export CSV
              </Button>
              <Button
                variant="outline"
                onClick={() =>
                  void exportReport("pdf").catch((error) => window.alert(describeApiError(error)))
                }
                disabled={!report.data || showReconciliation}
              >
                <Download className="mr-2 size-4" /> Export PDF
              </Button>
            </div>
          </div>

          <div>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-xl font-semibold">Executive overview</h2>
              <span className="text-xs text-muted-foreground">
                {startDate} to {endDate}
              </span>
            </div>
            {dashboard.isPending ? (
              <p className="mt-3 text-sm text-muted-foreground">
                Loading authorized dashboard metrics…
              </p>
            ) : dashboard.isError ? (
              <p role="alert" className="mt-3 text-sm text-destructive">
                {describeApiError(dashboard.error)}
              </p>
            ) : (
              <div className="mt-3 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
                {dashboard.data.cards.map((card) => (
                  <article key={card.key} className="rounded-xl border bg-card p-4">
                    <p className="text-sm text-muted-foreground">{labelFor(card.key)}</p>
                    <div className="mt-2 space-y-1 text-sm">
                      {Object.entries(card)
                        .filter(([key]) => !["key", "module"].includes(key))
                        .map(([key, value]) => (
                          <p key={key}>
                            <span className="text-muted-foreground">{labelFor(key)}:</span>{" "}
                            <span className="font-semibold tabular-nums">
                              {typeof value === "object" ? JSON.stringify(value) : String(value)}
                            </span>
                          </p>
                        ))}
                    </div>
                    <p className="mt-3 text-xs text-muted-foreground">
                      Source module: {card.module}
                    </p>
                  </article>
                ))}
              </div>
            )}
          </div>

          <div className="rounded-xl border bg-card p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-xl font-semibold">
                  {showReconciliation
                    ? "Invoice-to-General-Ledger reconciliation"
                    : (catalog.data?.find((item) => item.key === reportKey)?.label ??
                      "Operational report")}
                </h2>
                <p className="mt-1 text-sm text-muted-foreground">
                  {showReconciliation
                    ? "Checks source invoice linkage, control-account amount and journal debit/credit balance."
                    : "Live source records; totals are not fabricated or combined across unlike currencies."}
                </p>
              </div>
              <span className="text-xs text-muted-foreground">
                {showReconciliation
                  ? (reconciliation.data?.invoice_count ?? 0)
                  : (report.data?.row_count ?? 0)}{" "}
                rows
              </span>
            </div>
            {showReconciliation && reconciliation.data && (
              <div className="mt-4 grid gap-3 sm:grid-cols-3">
                <Summary label="Unlinked invoices" value={reconciliation.data.unlinked_count} />
                <Summary
                  label="Unbalanced journals"
                  value={reconciliation.data.unbalanced_journal_count}
                />
                <Summary
                  label="Source / GL mismatches"
                  value={reconciliation.data.source_gl_mismatch_count}
                />
              </div>
            )}
            {catalog.isPending ? (
              <p className="mt-4 text-sm text-muted-foreground">Loading available reports…</p>
            ) : catalog.isError ? (
              <p role="alert" className="mt-4 text-sm text-destructive">
                {describeApiError(catalog.error)}
              </p>
            ) : !catalog.data?.length ? (
              <p className="mt-4 text-sm text-muted-foreground">
                No reports are available for your current organization permissions and entitlements.
              </p>
            ) : (showReconciliation ? reconciliation.isPending : report.isPending) ? (
              <p className="mt-4 text-sm text-muted-foreground">Loading report rows…</p>
            ) : (showReconciliation ? reconciliation.isError : report.isError) ? (
              <p role="alert" className="mt-4 text-sm text-destructive">
                {describeApiError(showReconciliation ? reconciliation.error : report.error)}
              </p>
            ) : !rows.length ? (
              <p className="mt-4 rounded-lg border border-dashed p-5 text-sm text-muted-foreground">
                No records match these filters and your reporting permissions.
              </p>
            ) : (
              <div className="mt-4 overflow-x-auto">
                <table className="w-full min-w-[720px] border-collapse text-left text-sm">
                  <thead>
                    <tr>
                      {columns.map((column) => (
                        <th key={column} className="border-b px-3 py-2 font-semibold">
                          {labelFor(column)}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((row, index) => (
                      <tr
                        key={String(row.id ?? row.invoice_id ?? index)}
                        className="border-b last:border-0"
                      >
                        {columns.map((column) => (
                          <td key={column} className="px-3 py-2 align-top tabular-nums">
                            {typeof row[column] === "boolean"
                              ? row[column]
                                ? "Yes"
                                : "No"
                              : row[column] === null || row[column] === undefined
                                ? "—"
                                : String(row[column])}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
          <p className="text-xs text-muted-foreground">
            {dashboard.data?.currency_note ?? "Financial values remain grouped by currency."}{" "}
            Scheduled report delivery and saved report definitions are being added in a later BI
            increment; this page does not imply they are enabled.
          </p>
        </div>
      </Section>
    </SiteLayout>
  );
}

function Summary({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-lg border bg-muted/20 p-3">
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className="mt-1 text-2xl font-semibold tabular-nums">{value}</p>
    </div>
  );
}
