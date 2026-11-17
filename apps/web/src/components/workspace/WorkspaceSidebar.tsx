import { useQuery } from "@tanstack/react-query";
import { api, getAccessToken, getActiveOrganizationId, describeApiError } from "@/lib/api";

const modules = [
  ["crm", "CRM & Sales"], ["billing", "Billing & Invoices"], ["finance", "Finance & Accounting"],
  ["hr", "HR & Payroll"], ["inventory", "Inventory"], ["procurement", "Procurement"],
  ["pos", "Point of Sale"], ["school", "School Management"], ["hospital", "Hospital Operations"],
  ["pharmacy", "Pharmacy"], ["laboratory", "Laboratory"], ["sacco", "SACCO Operations"],
  ["property", "Property Management"], ["hotel", "Hotel Operations"], ["restaurant", "Restaurant Operations"],
  ["industry", "Industry Operations"], ["documents", "Documents"], ["developer", "Developer APIs"],
  ["reports", "Reports & Analytics"], ["workflows", "Approval Workflows"], ["ai", "OneCore AI"],
  ["customer-admin", "Organization Administration"], ["website", "Website & Digital Presence"], ["permissions", "Permissions"],
  ["platform-admin", "Platform Administration"], ["support", "Support"],
] as const;

export function WorkspaceSidebar() {
  const token = getAccessToken();
  const organizationId = getActiveOrganizationId();
  const access = useQuery({
    queryKey: ["workspace-access", organizationId],
    queryFn: api.workspaceAccess,
    enabled: !!token && !!organizationId,
    retry: false,
  });

  return (
    <nav aria-label="OneCore workspace navigation" className="rounded-xl border bg-card p-3">
      <a href="/app" className="mb-2 block rounded-lg px-3 py-2 text-sm font-semibold hover:bg-muted">Workspace overview</a>
      {access.isPending ? <p className="px-3 py-2 text-xs text-muted-foreground">Loading permitted modules…</p> :
       access.isError ? <p role="alert" className="px-3 py-2 text-xs text-destructive">{describeApiError(access.error)}</p> :
       <details className="group rounded-lg border">
         <summary className="flex cursor-pointer list-none items-center justify-between gap-2 rounded-lg px-3 py-2.5 text-sm font-semibold hover:bg-muted focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary">
           <span>Your modules</span><span className="text-xs font-normal text-muted-foreground">{modules.filter(([slug]) => access.data.modules.includes(slug)).length} available</span>
         </summary>
         <div className="grid gap-1 border-t p-2">
           {modules.filter(([slug]) => access.data.modules.includes(slug)).map(([slug, label]) => (
             <a key={slug} href={slug === "support" ? "/support" : `/app/${slug}`}
               className="block rounded-lg px-3 py-2 text-sm font-medium hover:bg-muted focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary">
               {label}
             </a>
           ))}
           {modules.filter(([slug]) => access.data.modules.includes(slug)).length===0&&<p className="px-2 py-2 text-xs text-muted-foreground">No modules are enabled for this organization.</p>}
         </div>
       </details>}
      {!organizationId && <p className="px-3 py-2 text-xs text-muted-foreground">Select an organization to load your modules.</p>}
    </nav>
  );
}
