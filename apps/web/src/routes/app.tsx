import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { LogOut, Building2, UserRound, LifeBuoy, Clock3, AlertTriangle, CheckCircle2, ShieldAlert } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section, EmptyNotice } from "@/components/site/blocks";
import { api, describeApiError, getAccessToken, getActiveOrganizationId, setActiveOrganizationId, getActiveBranchId, setActiveBranchId, resolveActiveOrganizationId, resolveActiveBranchId } from "@/lib/api";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/app")({
  head: () => pageHead({ title: "Workspace", description: "Your secure OneCore customer workspace.", path: "/app", noindex: true }),
  component: Workspace,
  errorComponent: WorkspaceRouteError,
});

/** Keep workspace rendering failures recoverable without reusing the failing shell. */
export function WorkspaceRouteError({ reset }: { error: Error; reset: () => void }) {
  return <main className="flex min-h-screen items-center justify-center bg-background px-4 py-10">
    <section role="alert" className="w-full max-w-xl rounded-xl border border-destructive/30 bg-card p-6 shadow-sm">
      <div className="flex items-center gap-2 font-semibold"><ShieldAlert className="size-5 text-destructive" /> Your organization workspace could not be displayed</div>
      <p className="mt-2 text-sm text-muted-foreground">Your sign-in session has been preserved. Retry loading the workspace, or return to sign-in if your session has expired.</p>
      <div className="mt-4 flex flex-wrap gap-2">
        <Button onClick={reset}>Try again</Button>
        <Button variant="outline" onClick={() => window.location.assign("/login")}>Return to sign in</Button>
      </div>
    </section>
  </main>;
}

export function getWorkspaceDashboardState(activeOrg: string, isPending: boolean, isError: boolean, organizationAuthorized = true): "organization_required" | "loading" | "error" | "ready" {
  if (!activeOrg || !organizationAuthorized) return "organization_required";
  if (isPending) return "loading";
  if (isError) return "error";
  return "ready";
}

function Workspace() {
  const token = getAccessToken();
  const [activeOrg, setActiveOrg] = useState(getActiveOrganizationId() ?? "");
  const [activeBranch, setActiveBranch] = useState(getActiveBranchId() ?? "");
  const queryClient = useQueryClient();
  const user = useQuery({ queryKey: ["current-user"], queryFn: api.me, enabled: !!token, retry: false });
  const organizations = useQuery({ queryKey: ["organizations"], queryFn: api.organizations, enabled: !!token, retry: false });
  const organizationAuthorized = !!activeOrg && !!organizations.data?.some(org => String(org.id) === activeOrg);
  const access = useQuery({ queryKey: ["workspace-access", activeOrg], queryFn: api.workspaceAccess, enabled: !!token && organizationAuthorized, retry: false });
  const dashboard = useQuery({ queryKey: ["workspace-dashboard", activeOrg, activeBranch], queryFn: api.workspaceDashboard, enabled: !!token && organizationAuthorized, retry: false });
  const dashboardState = getWorkspaceDashboardState(activeOrg, dashboard.isPending, dashboard.isError, organizationAuthorized);
  useEffect(() => {
    if (!organizations.isSuccess) return;
    const authorizedOrganizationId = resolveActiveOrganizationId(activeOrg, organizations.data);
    if (authorizedOrganizationId === activeOrg) return;

    // Membership can be revoked while a browser session remains open. Do not
    // keep sending a stale tenant or branch header; move only to a membership
    // returned by the authenticated organizations endpoint.
    setActiveOrg(authorizedOrganizationId ?? "");
    setActiveOrganizationId(authorizedOrganizationId);
    setActiveBranch("");
    setActiveBranchId(null);
    void queryClient.removeQueries({ queryKey: ["workspace-access"] });
    void queryClient.removeQueries({ queryKey: ["workspace-dashboard"] });
  }, [activeOrg, organizations.data, organizations.isSuccess, queryClient]);
  useEffect(() => {
    if (!access.isSuccess) return;
    const authorizedBranchId = resolveActiveBranchId(activeBranch, access.data.branches);
    if (authorizedBranchId === activeBranch || !activeBranch) return;

    // Branch assignments can be revoked independently of organization access.
    // Drop the stale branch header and reload the dashboard at the remaining
    // organization-wide scope rather than repeatedly querying a forbidden branch.
    setActiveBranch("");
    setActiveBranchId(null);
    void queryClient.removeQueries({ queryKey: ["workspace-dashboard", activeOrg] });
  }, [activeBranch, access.data, access.isSuccess, activeOrg, queryClient]);
  const signOut = () => { api.logout(); window.location.assign("/login"); };

  return <SiteLayout>
    <PageHero eyebrow="Customer workspace" title="Your OneCore workspace" intro="Manage your organization and connected business services from one secure workspace." />
    <Section>
      {!token ? <EmptyNotice title="Sign in to continue" body="Your workspace is private. Sign in with your OneCore account to view your organization and services." action={<a className="font-semibold text-primary underline" href="/login">Go to sign in</a>} /> :
      user.isPending ? <div className="rounded-xl border bg-card p-6 text-sm text-muted-foreground">Loading your secure account…</div> :
      user.isError ? <EmptyNotice title="Your session could not be verified" body={describeApiError(user.error)} action={<Button onClick={signOut} variant="outline">Return to sign in</Button>} /> :
      <div className="space-y-7">
        <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border bg-card p-6">
          <div className="flex items-center gap-3"><UserRound className="size-8 text-primary" /><div><h2 className="font-semibold">{user.data.full_name || user.data.email}</h2><p className="text-sm text-muted-foreground">{user.data.email} · {user.data.platform_role}</p></div></div>
          <Button variant="outline" onClick={signOut}><LogOut className="mr-2 size-4" /> Sign out</Button>
        </div>
        <div className="rounded-xl border bg-card p-6">
          <div className="flex items-center gap-2"><Building2 className="size-5 text-primary" /><h2 className="text-lg font-semibold">Your organizations</h2></div>
          {organizations.isPending ? <p className="mt-4 text-sm text-muted-foreground">Loading organizations…</p> :
           organizations.isError ? <p role="alert" className="mt-4 text-sm text-destructive">{describeApiError(organizations.error)}</p> :
           organizations.data.length===0 ? <p className="mt-4 text-sm text-muted-foreground">No active organization memberships were found.</p> :
           <><label className="mt-4 block text-sm font-medium" htmlFor="active-organization">Active organization</label><select id="active-organization" className="mt-2 h-10 w-full rounded-md border bg-background px-3 text-sm" value={activeOrg} onChange={e=>{setActiveOrg(e.target.value);setActiveOrganizationId(e.target.value);setActiveBranch("");setActiveBranchId(null);}}><option value="" disabled>Select an organization</option>{organizations.data.map(org=><option key={org.id} value={String(org.id)}>{org.name} — {org.role}</option>)}</select><p className="mt-2 text-xs text-muted-foreground">The selected organization is sent as X-Organization-ID on tenant-scoped API requests.</p>{access.data?.branches?.length ? <><label className="mt-4 block text-sm font-medium" htmlFor="active-branch">Active branch</label><select id="active-branch" className="mt-2 h-10 w-full rounded-md border bg-background px-3 text-sm" value={activeBranch} onChange={e=>{setActiveBranch(e.target.value);setActiveBranchId(e.target.value || null);void queryClient.invalidateQueries();}}><option value="">All branches in my assigned scope</option>{access.data.branches.map(branch=><option key={branch.id} value={branch.id}>{branch.name} ({branch.code})</option>)}</select><p className="mt-2 text-xs text-muted-foreground">The API validates X-Branch-ID against your organization and assigned branch scope. PostgreSQL row-level security applies that scope to branch-owned records, including direct API requests.</p></> : null}</>}
        </div>
        {dashboardState === "organization_required" ? <div className="rounded-xl border bg-card p-6 text-sm text-muted-foreground">Select an active organization above to load its role-specific dashboard.</div> :
          dashboardState === "loading" ? <div className="rounded-xl border bg-card p-6 text-sm text-muted-foreground">Loading your role-specific dashboard…</div> :
          dashboard.isError ? <div role="alert" className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-destructive/30 bg-card p-5 text-sm text-destructive"><span>{describeApiError(dashboard.error)}</span><Button variant="outline" size="sm" onClick={() => void dashboard.refetch()} disabled={dashboard.isFetching}>{dashboard.isFetching ? "Retrying…" : "Retry dashboard"}</Button></div> :
          <section className="space-y-4" aria-label="Role-specific workspace dashboard">
            <div className="flex flex-wrap items-end justify-between gap-3"><div><p className="eyebrow text-primary">Your operations</p><h2 className="mt-2 text-xl font-semibold">Dashboard · {dashboard.data.role.replaceAll("_", " ")}</h2><p className="mt-1 text-sm text-muted-foreground">{dashboard.data.pending_task_count} assigned tasks · {dashboard.data.overdue_task_count} overdue · {dashboard.data.active_branch_id ? "Selected branch scope" : "Assigned organization scope"}</p></div><a href="/app/workflows" className="text-sm font-semibold text-primary underline">Open task queue</a></div>
            <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">{dashboard.data.kpis.map(item=><div key={item.key} className="rounded-xl border bg-card p-4"><p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">{item.label}</p><p className="mt-2 text-2xl font-semibold tabular-nums">{item.value.toLocaleString()}</p><p className="mt-1 text-xs text-muted-foreground">{item.module}</p></div>)}</div>
            <div className="grid gap-4 lg:grid-cols-2">
              <div className="rounded-xl border bg-card p-5"><h3 className="flex items-center gap-2 font-semibold"><Clock3 className="size-4 text-primary"/> My tasks & approvals</h3>{dashboard.data.tasks.length ? <ul className="mt-3 space-y-2">{dashboard.data.tasks.slice(0,6).map(task=><li key={task.id} className="flex items-start justify-between gap-3 rounded-lg border p-3"><div className="min-w-0"><p className="text-sm font-medium">{task.title}</p><p className="mt-1 text-xs text-muted-foreground">{task.module_key ?? "Workflow"}{task.due_at ? " · Due "+new Date(task.due_at).toLocaleString() : ""}</p></div>{task.overdue ? <span className="shrink-0 text-xs font-semibold text-destructive">Overdue</span> : null}</li>)}</ul> : <p className="mt-3 text-sm text-muted-foreground">No pending tasks are assigned to your user or role.</p>}</div>
              <div className="rounded-xl border bg-card p-5"><h3 className="flex items-center gap-2 font-semibold"><AlertTriangle className="size-4 text-primary"/> Alerts & notices</h3>{dashboard.data.alerts.length ? <ul className="mt-3 space-y-2">{dashboard.data.alerts.slice(0,6).map(alert=><li key={alert.key} className="rounded-lg border p-3"><div className="flex items-center gap-2"><span className={"size-2 rounded-full "+(alert.severity==="critical"||alert.severity==="warning"?"bg-destructive":"bg-primary")}/><p className="text-sm font-medium">{alert.title}</p></div><p className="mt-1 text-xs text-muted-foreground">{alert.message}</p></li>)}</ul> : <p className="mt-3 flex items-center gap-2 text-sm text-muted-foreground"><CheckCircle2 className="size-4"/> No active alerts.</p>}</div>
            </div>
          </section>}
        <div className="rounded-xl border bg-card p-6"><div className="flex items-center gap-2"><LifeBuoy className="size-5 text-primary"/><h2 className="text-lg font-semibold">Support centre</h2></div><p className="mt-2 text-sm text-muted-foreground">Get help and track your OneCore support requests.</p><a href="/support" className="mt-3 inline-block text-sm font-semibold text-primary underline">Visit support centre</a></div>
      </div>}
    </Section>
  </SiteLayout>;
}
