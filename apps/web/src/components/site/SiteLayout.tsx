import type { ReactNode } from "react";
import { useRouterState } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { Building2, ChartNoAxesCombined, CheckSquare, Blocks, Users, GitBranch, Settings, LifeBuoy, LayoutDashboard } from "lucide-react";
import { getAccessToken, getActiveOrganizationId, api } from "@/lib/api";
import { SiteHeader } from "./SiteHeader";
import { SiteFooter } from "./SiteFooter";

const moduleLabels: Record<string,string> = {
  crm:"CRM & Sales", billing:"Billing & Invoices", finance:"Finance & Accounting", hr:"HR & Payroll",
  inventory:"Inventory", procurement:"Procurement", pos:"Point of Sale", school:"School Management",
  hospital:"Hospital Operations", pharmacy:"Pharmacy", laboratory:"Laboratory", sacco:"SACCO",
  property:"Property Management", hotel:"Hotel Operations", restaurant:"Restaurant Operations",
  industry:"Industry Operations", documents:"Files & Documents", developer:"Developer APIs",
  reports:"Reports & Analytics", workflows:"Approval Workflows", ai:"OneCore AI", website:"Website"
};

function OrganizationWorkspaceNavigation() {
  const token = getAccessToken();
  const organizationId = getActiveOrganizationId();
  const user = useQuery({queryKey:["current-user"],queryFn:api.me,enabled:!!token,retry:false,staleTime:30_000});
  const access = useQuery({queryKey:["workspace-access",organizationId],queryFn:api.workspaceAccess,enabled:!!token && !!organizationId && user.isSuccess,retry:false,staleTime:15_000});
  const modules = [...new Set(access.data?.modules ?? [])].filter(key=>/^[a-z0-9][a-z0-9-]{0,63}$/.test(key) && key!=="platform-admin");
  const items = [
    {label:"Dashboard",href:"/app",icon:LayoutDashboard},
    {label:"Tasks & approvals",href:"/app/workflows",icon:CheckSquare},
    {label:"Users, roles & permissions",href:"/app/customer-admin",icon:Users},
    {label:"Permissions matrix",href:"/app/permissions",icon:Settings},
    {label:"Branches & departments",href:"/app/customer-admin#branches",icon:GitBranch},
    {label:"Reports & analytics",href:"/app/reports",icon:ChartNoAxesCombined,enabled:true},
    {label:"Organisation settings",href:"/app/customer-admin#settings",icon:Building2},
    {label:"Support centre",href:"/app/support",icon:LifeBuoy,enabled:true},
  ];
  return <aside aria-label="Organisation workspace navigation" className="hidden w-64 shrink-0 border-r bg-card lg:block">
    <div className="sticky top-16 max-h-[calc(100vh-4rem)] overflow-y-auto p-4">
      <p className="mb-3 px-3 text-xs font-semibold uppercase tracking-wider text-muted-foreground">OneCore Organisation Workspace</p>
      <nav className="space-y-1">
        {items.filter(item=>item.enabled!==false).map(item=><a key={item.href} href={item.href} className="flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium text-foreground/80 hover:bg-muted hover:text-foreground"><item.icon className="size-4 shrink-0"/>{item.label}</a>)}
      </nav>
      <div className="my-4 border-t"/>
      <p className="mb-2 flex items-center gap-2 px-3 text-xs font-semibold uppercase tracking-wider text-muted-foreground"><Blocks className="size-3.5"/> Business modules</p>
      {access.isPending ? <p className="px-3 py-2 text-xs text-muted-foreground">Loading enabled modules…</p> :
       access.isError ? <p role="alert" className="px-3 py-2 text-xs text-destructive">Modules could not be loaded.</p> :
       modules.length ? <nav className="space-y-1">{modules.filter(key=>!["customer-admin","permissions","support"].includes(key)).map(key=><a key={key} href={"/app/"+key} className="block rounded-lg px-3 py-2 text-sm text-muted-foreground hover:bg-muted hover:text-foreground">{moduleLabels[key]??key}</a>)}</nav> :
       <p className="px-3 py-2 text-xs text-muted-foreground">No business modules are assigned to this organisation.</p>}
    </div>
  </aside>;
}

export function SiteLayout({ children }: { children: ReactNode }) {
  const authenticated = !!getAccessToken();
  const pathname = useRouterState({select:state=>state.location.pathname});
  const inWorkspace = authenticated && (pathname === "/app" || pathname.startsWith("/app/"));
  return (
    <div className="flex min-h-screen flex-col">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded-md focus:bg-primary focus:px-3 focus:py-2 focus:text-primary-foreground">Skip to content</a>
      {pathname !== "/app" && <SiteHeader />}
      {inWorkspace ? <div className="flex min-h-0 flex-1">{pathname !== "/app" && <OrganizationWorkspaceNavigation/>}<main id="main" className="min-w-0 flex-1">{children}</main></div> : <main id="main" className="flex-1">{children}</main>}
      {pathname !== "/app" && <SiteFooter minimal={authenticated} />}
    </div>
  );
}
