import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { LogOut, Building2, UserRound, LifeBuoy, BriefcaseBusiness, Boxes, Wallet, Users, ShoppingCart, BarChart3, Receipt, Headset, Sparkles, FolderOpen, KeyRound, Settings, GraduationCap, Hospital, Pill, Microscope, Landmark, Building, Hotel, Utensils, Factory, ShieldCheck, Workflow, Clock3, AlertTriangle, CheckCircle2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section, EmptyNotice } from "@/components/site/blocks";
import { api, describeApiError, getAccessToken, getActiveOrganizationId, setActiveOrganizationId, getActiveBranchId, setActiveBranchId } from "@/lib/api";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/app")({
  head: () => pageHead({ title: "Workspace", description: "Your secure OneCore customer workspace.", path: "/app", noindex: true }),
  component: Workspace,
});

const workspaceModules = [
  { slug:"crm", title:"CRM & Sales", description:"Contacts, leads, quotes and sales pipeline.", icon:Users },
  { slug:"billing", title:"Billing & Invoices", description:"Receivables, payables, balances and approvals.", icon:Receipt },
  { slug:"finance", title:"Finance & Accounting", description:"Accounts, journals and financial controls.", icon:Wallet },
  { slug:"hr", title:"HR & Payroll", description:"Employees, attendance, payroll and statutory runs.", icon:BriefcaseBusiness },
  { slug:"inventory", title:"Inventory", description:"Products, stock and inventory operations.", icon:Boxes },
  { slug:"procurement", title:"Procurement", description:"Suppliers, requisitions and purchase orders.", icon:ShoppingCart },
  { slug:"pos", title:"Point of Sale", description:"Sales, shifts, customers, devices and settlement.", icon:Wallet },
  { slug:"school", title:"School Management", description:"Admissions, student records, fees, attendance and assessments.", icon:GraduationCap },
  { slug:"hospital", title:"Hospital Operations", description:"Patients, clinical encounters, admissions and patient billing.", icon:Hospital },
  { slug:"pharmacy", title:"Pharmacy", description:"Prescriptions, dispensing, batches, expiry and pharmacy stock.", icon:Pill },
  { slug:"laboratory", title:"Laboratory", description:"Test orders, specimens, results, validation and quality control.", icon:Microscope },
  { slug:"sacco", title:"SACCO Operations", description:"Members, savings, loans, repayments and dividends.", icon:Landmark },
  { slug:"property", title:"Property Management", description:"Properties, tenants, leases, rent and maintenance.", icon:Building },
  { slug:"hotel", title:"Hotel Operations", description:"Reservations, room management, housekeeping and guest folios.", icon:Hotel },
  { slug:"restaurant", title:"Restaurant Operations", description:"Menu, tables, kitchen tickets, orders and settlement.", icon:Utensils },
  { slug:"industry", title:"Other Industries", description:"Work orders, assets, quality checks and field operations.", icon:Factory },
  { slug:"documents", title:"Files & Documents", description:"Private files, folders, versions and expiring shares.", icon:FolderOpen },
  { slug:"developer", title:"Developer API Keys", description:"Issue, inspect and revoke organization API credentials.", icon:KeyRound },
  { slug:"customer-admin", title:"Customer Administration", description:"Members, roles, branches, invitations and domains.", icon:Settings },
  { slug:"permissions", title:"Permissions", description:"Manage role permissions and individual member overrides.", icon:ShieldCheck },
  { slug:"platform-admin", title:"OneCore Platform Administration", description:"Restricted customer, user, subscription, plan and platform audit controls.", icon:ShieldCheck },
  { slug:"reports", title:"Reports & Analytics", description:"Financial, operational and audit reports.", icon:BarChart3 },
  { slug:"workflows", title:"Approval Workflows", description:"Assigned approvals, maker/checker controls, approval chains and overdue tasks.", icon:Workflow },
  { slug:"support", title:"Support", description:"Your account's support requests.", icon:Headset },
  { slug:"ai", title:"OneCore AI", description:"Organization-aware AI chat, document analysis, writing and multilingual assistance.", icon:Sparkles },
  { slug:"website", title:"Website & Digital Presence", description:"Build your branded public website, manage pages and connect your own domain.", icon:Settings },
];

function Workspace() {
  const token = getAccessToken();
  const [activeOrg, setActiveOrg] = useState(getActiveOrganizationId() ?? "");
  const [activeBranch, setActiveBranch] = useState(getActiveBranchId() ?? "");
  const queryClient = useQueryClient();
  const user = useQuery({ queryKey: ["current-user"], queryFn: api.me, enabled: !!token, retry: false });
  const organizations = useQuery({ queryKey: ["organizations"], queryFn: api.organizations, enabled: !!token, retry: false });
  const access = useQuery({ queryKey: ["workspace-access", activeOrg], queryFn: api.workspaceAccess, enabled: !!token && !!activeOrg, retry: false });
  const dashboard = useQuery({ queryKey: ["workspace-dashboard", activeOrg, activeBranch], queryFn: api.workspaceDashboard, enabled: !!token && !!activeOrg, retry: false });
  useEffect(() => {
    if (!activeOrg && organizations.data?.length) {
      const first = String(organizations.data[0].id);
      setActiveOrg(first); setActiveOrganizationId(first);
    }
  }, [activeOrg, organizations.data]);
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
        {dashboard.isPending ? <div className="rounded-xl border bg-card p-6 text-sm text-muted-foreground">Loading your role-specific dashboard…</div> :
          dashboard.isError ? <div role="alert" className="rounded-xl border border-destructive/30 bg-card p-5 text-sm text-destructive">{describeApiError(dashboard.error)}</div> :
          <section className="space-y-4" aria-label="Role-specific workspace dashboard">
            <div className="flex flex-wrap items-end justify-between gap-3"><div><p className="eyebrow text-primary">Your operations</p><h2 className="mt-2 text-xl font-semibold">Dashboard · {dashboard.data.role.replaceAll("_", " ")}</h2><p className="mt-1 text-sm text-muted-foreground">{dashboard.data.pending_task_count} assigned tasks · {dashboard.data.overdue_task_count} overdue · {dashboard.data.active_branch_id ? "Selected branch scope" : "Assigned organization scope"}</p></div><a href="/app/workflows" className="text-sm font-semibold text-primary underline">Open task queue</a></div>
            <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">{dashboard.data.kpis.map(item=><div key={item.key} className="rounded-xl border bg-card p-4"><p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">{item.label}</p><p className="mt-2 text-2xl font-semibold tabular-nums">{item.value.toLocaleString()}</p><p className="mt-1 text-xs text-muted-foreground">{item.module}</p></div>)}</div>
            <div className="grid gap-4 lg:grid-cols-2">
              <div className="rounded-xl border bg-card p-5"><h3 className="flex items-center gap-2 font-semibold"><Clock3 className="size-4 text-primary"/> My tasks & approvals</h3>{dashboard.data.tasks.length ? <ul className="mt-3 space-y-2">{dashboard.data.tasks.slice(0,6).map(task=><li key={task.id} className="flex items-start justify-between gap-3 rounded-lg border p-3"><div className="min-w-0"><p className="text-sm font-medium">{task.title}</p><p className="mt-1 text-xs text-muted-foreground">{task.module_key ?? "Workflow"}{task.due_at ? " · Due "+new Date(task.due_at).toLocaleString() : ""}</p></div>{task.overdue ? <span className="shrink-0 text-xs font-semibold text-destructive">Overdue</span> : null}</li>)}</ul> : <p className="mt-3 text-sm text-muted-foreground">No pending tasks are assigned to your user or role.</p>}</div>
              <div className="rounded-xl border bg-card p-5"><h3 className="flex items-center gap-2 font-semibold"><AlertTriangle className="size-4 text-primary"/> Alerts & notices</h3>{dashboard.data.alerts.length ? <ul className="mt-3 space-y-2">{dashboard.data.alerts.slice(0,6).map(alert=><li key={alert.key} className="rounded-lg border p-3"><div className="flex items-center gap-2"><span className={"size-2 rounded-full "+(alert.severity==="critical"||alert.severity==="warning"?"bg-destructive":"bg-primary")}/><p className="text-sm font-medium">{alert.title}</p></div><p className="mt-1 text-xs text-muted-foreground">{alert.message}</p></li>)}</ul> : <p className="mt-3 flex items-center gap-2 text-sm text-muted-foreground"><CheckCircle2 className="size-4"/> No active alerts.</p>}</div>
            </div>
          </section>}
        {dashboard.data?.role === "org_admin" && access.data && (
          <section aria-label="Organization administration" className="space-y-4 rounded-xl border border-primary/20 bg-card p-6">
            <div>
              <p className="eyebrow text-primary">Owner & administrator tools</p>
              <h2 className="mt-2 text-xl font-semibold">Manage your organization</h2>
              <p className="mt-1 text-sm text-muted-foreground">Open the administration areas available to your organization. Changes are saved through the secured OneCore API and recorded in the audit trail.</p>
            </div>
            <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
              <a href="/app/customer-admin" className="rounded-lg border p-4 transition-colors hover:border-primary/60 hover:bg-muted/30">
                <h3 className="font-semibold">Organization profile & members</h3>
                <p className="mt-1 text-sm text-muted-foreground">Update organization details, manage staff, invitations, branches and domains.</p>
                <span className="mt-3 inline-block text-sm font-semibold text-primary">Open administration →</span>
              </a>
              <a href="/app/permissions" className="rounded-lg border p-4 transition-colors hover:border-primary/60 hover:bg-muted/30">
                <h3 className="font-semibold">Roles & permissions</h3>
                <p className="mt-1 text-sm text-muted-foreground">Configure role permissions and individual member access overrides.</p>
                <span className="mt-3 inline-block text-sm font-semibold text-primary">Manage access →</span>
              </a>
              <a href="/app/customer-admin" className="rounded-lg border p-4 transition-colors hover:border-primary/60 hover:bg-muted/30">
                <h3 className="font-semibold">Subscriptions & modules</h3>
                <p className="mt-1 text-sm text-muted-foreground">Review enabled modules and the organization’s subscription entitlements.</p>
                <span className="mt-3 inline-block text-sm font-semibold text-primary">Review modules →</span>
              </a>
            </div>
            <p className="text-xs text-muted-foreground">Your administrator role does not bypass subscription limits or API permissions. Staff access is still checked on every request.</p>
          </section>
        )}
        <div><div className="mb-4 flex items-end justify-between gap-3"><div><p className="eyebrow text-primary">Business operations</p><h2 className="mt-2 text-2xl font-semibold">Your connected modules</h2><p className="mt-1 text-sm text-muted-foreground">Each module loads records from the live OneCore API for your selected organization.</p></div></div>
          {access.isPending ? <p className="rounded-xl border bg-card p-6 text-sm text-muted-foreground">Resolving your organization entitlements and permissions…</p> : access.isError ? <p role="alert" className="rounded-xl border border-destructive/40 bg-card p-6 text-sm text-destructive">{describeApiError(access.error)} Your modules are hidden until access can be verified.</p> : <><p className="mb-3 text-xs text-muted-foreground">{access.data.module_count} modules available · {access.data.role} · subscription: {access.data.subscription.status}</p><div className="grid gap-5 lg:grid-cols-[220px_minmax(0,1fr)]"><nav aria-label="Workspace modules" className="space-y-1 rounded-xl border bg-card p-3"><p className="px-3 py-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">Modules</p>{workspaceModules.filter(item=>access.data.modules.includes(item.slug)).map(item=><a key={item.slug} href={item.slug==="support"?"/support":"/app/"+item.slug} className="block rounded-lg px-3 py-2 text-sm font-medium hover:bg-muted">{item.title}</a>)}</nav><div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">{workspaceModules.filter(item=>access.data.modules.includes(item.slug)).map(item=>{const Icon=item.icon;return <a key={item.slug} href={"/app/"+item.slug} className="group rounded-xl border bg-card p-5 transition-colors hover:border-primary/60 hover:bg-muted/30"><div className="flex items-center gap-3"><span className="rounded-lg bg-primary/10 p-2 text-primary"><Icon className="size-5"/></span><h3 className="font-semibold">{item.title}</h3></div><p className="mt-3 text-sm text-muted-foreground">{item.description}</p><span className="mt-5 inline-block text-sm font-semibold text-primary">Open module →</span></a>;})}</div></div>{access.data.module_count===0 && <p className="mt-4 rounded-xl border bg-card p-6 text-sm text-muted-foreground">No business modules are currently enabled for this organization. Ask your organization administrator to review its subscription entitlements.</p>}</>}
        </div>
        <div className="rounded-xl border bg-card p-6"><div className="flex items-center gap-2"><LifeBuoy className="size-5 text-primary"/><h2 className="text-lg font-semibold">Support centre</h2></div><p className="mt-2 text-sm text-muted-foreground">Get help and track your OneCore support requests.</p><a href="/support" className="mt-3 inline-block text-sm font-semibold text-primary underline">Visit support centre</a></div>
      </div>}
    </Section>
  </SiteLayout>;
}
