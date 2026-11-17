import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, apiRequest, getAccessToken, getActiveOrganizationId, describeApiError } from "@/lib/api";
import { Bell, ChevronDown, ChevronUp, X } from "lucide-react";

type Notice = { id: number; title: string; message: string; severity: "info"|"success"|"warning"|"critical"; starts_at: string; expires_at?: string|null };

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
  const queryClient = useQueryClient();
  const [showNotifications, setShowNotifications] = useState(false);
  const access = useQuery({
    queryKey: ["workspace-access", organizationId],
    queryFn: api.workspaceAccess,
    enabled: !!token && !!organizationId,
    retry: false,
  });
  const notices = useQuery({
    queryKey: ["workspace-notices", organizationId],
    queryFn: () => apiRequest<Notice[]>("/notices"),
    enabled: !!token,
    refetchInterval: 60000,
    retry: false,
  });
  async function dismissNotice(id: number) {
    try {
      await apiRequest(`/notices/${id}/dismiss`, { method: "POST" });
      await queryClient.invalidateQueries({ queryKey: ["workspace-notices"] });
    } catch {
      // Keep the notice visible if dismissal was not persisted.
    }
  }
  const unreadCount = notices.data?.length ?? 0;

  return (
    <nav aria-label="OneCore workspace navigation" className="rounded-xl border bg-card p-3">
      <a href="/app" className="mb-2 block rounded-lg px-3 py-2 text-sm font-semibold hover:bg-muted">Workspace overview</a>
      <section className="mb-3 overflow-hidden rounded-lg border">
        <button type="button" aria-expanded={showNotifications} onClick={() => setShowNotifications(v => !v)}
          className="flex w-full items-center gap-2 rounded-lg px-3 py-2.5 text-left text-sm font-semibold hover:bg-muted focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary">
          <Bell className="h-4 w-4" aria-hidden="true" />
          <span className="flex-1">Notifications</span>
          {unreadCount > 0 && <span aria-label={`${unreadCount} unread notifications`} className="rounded-full bg-primary px-2 py-0.5 text-xs text-primary-foreground">{unreadCount > 99 ? "99+" : unreadCount}</span>}
          {showNotifications ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
        </button>
        {showNotifications && <div className="border-t p-2">
          {notices.isPending ? <p className="px-2 py-2 text-xs text-muted-foreground">Loading notifications…</p> :
           notices.isError ? <p role="alert" className="px-2 py-2 text-xs text-destructive">{describeApiError(notices.error)}</p> :
           !notices.data?.length ? <p className="px-2 py-2 text-xs text-muted-foreground">You’re all caught up.</p> :
           <div className="grid gap-2">{notices.data.map(notice => (
             <article key={notice.id} className="rounded-md bg-muted/60 p-2">
               <div className="flex items-start gap-2"><div className="min-w-0 flex-1">
                 <p className="text-xs font-semibold">{notice.title}</p>
                 <p className="mt-1 whitespace-pre-wrap text-xs text-muted-foreground">{notice.message}</p>
                 <p className="mt-1 text-[10px] uppercase tracking-wide text-muted-foreground">{notice.severity}</p>
               </div><button type="button" aria-label={`Dismiss ${notice.title}`} onClick={() => dismissNotice(notice.id)} className="rounded p-1 hover:bg-background"><X className="h-3.5 w-3.5"/></button></div>
             </article>
           ))}</div>}
        </div>}
      </section>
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
