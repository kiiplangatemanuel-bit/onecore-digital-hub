import type { ReactNode } from "react";
import { useState } from "react";
import { useRouterState } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { Activity, Bell, BookOpen, Boxes, Building2, ChartNoAxesCombined, CheckSquare, ClipboardList, FileText, GitBranch, GraduationCap, HeartPulse, Headset, LayoutDashboard, LogOut, Package, Plug, Search, Settings, ShieldCheck, ShoppingCart, Users, Workflow, X } from "lucide-react";
import { getAccessToken, getActiveOrganizationId, api } from "@/lib/api";
import { SiteHeader } from "./SiteHeader";
import { SiteFooter } from "./SiteFooter";
import { PublicSiteContentSlot } from "./PublicSiteContentSlot";
import { MaintenanceNoticeBanner } from "./MaintenanceNoticeBanner";

const moduleLabels: Record<string,string> = {
  crm:"CRM & Sales", billing:"Billing & Invoices", finance:"Finance & Accounting", hr:"HR & Payroll",
  inventory:"Inventory", procurement:"Procurement", pos:"Point of Sale", school:"School Management",
  hospital:"Hospital Operations", pharmacy:"Pharmacy", laboratory:"Laboratory", sacco:"SACCO",
  property:"Property Management", hotel:"Hotel Operations", restaurant:"Restaurant Operations",
  industry:"Industry Operations", documents:"Files & Documents", developer:"Developer APIs",
  reports:"Reports & Analytics", workflows:"Approval Workflows", ai:"OneCore AI", website:"Website"
};
const moduleIcons: Record<string, typeof Boxes> = {
  crm:Users,billing:ClipboardList,finance:ChartNoAxesCombined,hr:Users,inventory:Package,
  procurement:Boxes,pos:ShoppingCart,school:GraduationCap,hospital:HeartPulse,
  healthcare:HeartPulse,pharmacy:HeartPulse,laboratory:Activity,sacco:Building2,
  property:Building2,hotel:Building2,restaurant:ShoppingCart,industry:Settings,
  documents:FileText,developer:Plug,reports:ChartNoAxesCombined,workflows:Workflow,ai:Boxes,website:Building2
};

function OrganizationWorkspaceNavigation({ pathname, onNavigate }: { pathname:string; onNavigate:()=>void }) {
  const token = getAccessToken();
  const organizationId = getActiveOrganizationId();
  const user = useQuery({queryKey:["current-user"],queryFn:api.me,enabled:!!token,retry:false,staleTime:30_000});
  const access = useQuery({queryKey:["workspace-access",organizationId],queryFn:api.workspaceAccess,enabled:!!token && !!organizationId && user.isSuccess,retry:false,staleTime:15_000});
  const modules = [...new Set(access.data?.modules ?? [])].filter(key=>/^[a-z0-9][a-z0-9-]{0,63}$/.test(key) && !["platform-admin","customer-admin","permissions","support"].includes(key));
  const role=String(access.data?.role??"").toLowerCase();
  const isOrgAdmin=role==="org_admin";
  const isManager=["branch_admin","manager","accountant","hr_admin","hr_manager","payroll_manager","payroll_approver","school_admin","sacco_manager"].includes(role);
  const navGroups = [
    {title:"Organization Administration",visible:isOrgAdmin,items:[
      {label:"Organization Profile",href:"/app/customer-admin#org-profile",icon:Building2},
      {label:"Module Management",href:"/app/customer-admin#org-modules-settings",icon:Boxes},
      {label:"Users & Roles",href:"/app/customer-admin#org-members",icon:Users},
      {label:"Roles & Permissions",href:"/app/permissions",icon:ShieldCheck},
      {label:"Branches & Departments",href:"/app/customer-admin#org-branches",icon:GitBranch},
      {label:"Approval Workflows",href:"/app/workflows",icon:Workflow},
      {label:"Audit Logs",href:"/app/customer-admin#audit",icon:FileText},
    ]},
    {title:"My Work",visible:true,items:[
      {label:"Tasks & Approvals",href:"/app/workflows",icon:CheckSquare},
    ]},
    {title:"Team & Operations",visible:isManager||isOrgAdmin||modules.includes("reports"),items:[
      {label:"Reports & Analytics",href:"/app/reports",icon:ChartNoAxesCombined},
    ]},
    {title:"Business Modules",visible:true,items:modules.map(key=>({label:moduleLabels[key]??key.replaceAll("-"," ").replaceAll("_"," "),href:"/app/"+key,icon:moduleIcons[key]??Package}))},
    {title:"Support",visible:true,items:[
      {label:"Notifications",href:"/app/notifications",icon:Bell},
      {label:"Help & Support",href:"/app/support",icon:Headset},
      {label:"Knowledge Base",href:"/app/knowledge-base",icon:BookOpen},
    ]},
  ];
  const [search,setSearch]=useState("");
  return <nav aria-label="OneCore workspace navigation" className="min-h-0 flex-1 space-y-5 overflow-y-auto px-3 py-4">
    <div><p className="mb-2 px-2 text-[10px] font-bold uppercase tracking-[.14em] text-slate-400">Main</p>
      <a href="/app" onClick={onNavigate} aria-current={pathname==="/app"?"page":undefined} className={`flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm ${pathname==="/app"?"bg-[#d92332] font-semibold text-white shadow":"text-slate-700 hover:bg-slate-100"}`}><LayoutDashboard className="size-4"/>Dashboard</a>
    </div>
    <label className="relative block"><Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-slate-400"/><input aria-label="Search workspace navigation" value={search} onChange={e=>setSearch(e.target.value)} placeholder="Search sections…" className="h-9 w-full rounded-full border border-slate-200 bg-slate-50 pl-9 pr-3 text-xs text-slate-900 placeholder:text-slate-400 outline-none focus:border-[#d92332]"/></label>
    {navGroups.filter(group=>group.visible).map(group=>{
      const items=group.items.filter(item=>!search.trim()||item.label.toLowerCase().includes(search.trim().toLowerCase()));
      if(!items.length)return null;
      return <section key={group.title}><p className="mb-2 px-2 text-[10px] font-bold uppercase tracking-[.12em] text-slate-400">{group.title}</p><div className="space-y-1">{items.map(item=><a key={item.href+item.label} href={item.href} onClick={onNavigate} aria-current={pathname===item.href.split("#")[0]?"page":undefined} className={`flex items-center gap-3 rounded-lg px-3 py-2 text-[13px] transition ${pathname===item.href.split("#")[0]?"bg-[#d92332] font-semibold text-white":"text-slate-700 hover:bg-slate-100"}`}><item.icon className="size-4 shrink-0"/><span className="min-w-0 flex-1 truncate">{item.label}</span></a>)}</div></section>;
    })}
    {access.isError&&<p role="alert" className="px-2 text-xs text-amber-200">Workspace access could not be loaded. Your access controls remain enforced by the API.</p>}
  </nav>;
}

export function SiteLayout({ children }: { children: ReactNode }) {
  const authenticated = !!getAccessToken();
  const pathname = useRouterState({select:state=>state.location.pathname});
  const inWorkspace = authenticated && (pathname === "/app" || pathname.startsWith("/app/"));
  const inSuperadmin = authenticated && pathname.startsWith("/superadmin");
  const inControlWorkspace = inWorkspace || inSuperadmin;
  const [sidebarOpen,setSidebarOpen]=useState(false);
  const token=getAccessToken();
  const me=useQuery({queryKey:["current-user"],queryFn:api.me,enabled:inControlWorkspace&&!!token,retry:false,staleTime:30_000});
  const activeOrg=getActiveOrganizationId();
  const orgAccess=useQuery({queryKey:["workspace-access",activeOrg],queryFn:api.workspaceAccess,enabled:inWorkspace&&!!token&&!!activeOrg&&me.isSuccess,retry:false,staleTime:15_000});
  const displayName=String(me.data?.full_name??"Workspace user");
  return (
    <div className={inControlWorkspace?"min-h-screen bg-white text-slate-900":"flex min-h-screen flex-col"}>
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded-md focus:bg-primary focus:px-3 focus:py-2 focus:text-primary-foreground">Skip to content</a>
      {!inControlWorkspace&&<SiteHeader/>}
      {inControlWorkspace ? <div className="flex min-h-screen">
        <aside className={`fixed inset-y-0 left-0 z-50 flex w-72 max-w-[88vw] shrink-0 flex-col border-r border-slate-200 bg-white text-slate-900 shadow-2xl transition-transform duration-200 ${sidebarOpen?"translate-x-0":"-translate-x-full"}`}>
          <div className="flex h-[76px] items-center gap-3 border-b border-slate-200 px-5"><div className="grid size-10 place-items-center rounded-xl bg-[#d92332] shadow-sm"><Boxes className="size-6 text-white"/></div><div><p className="text-lg font-bold leading-tight text-slate-900">OneCore</p><p className="text-[11px] text-slate-500">Digital Hub</p></div><button type="button" aria-label="Close navigation" onClick={()=>setSidebarOpen(false)} className="ml-auto rounded-md p-2 text-slate-500 hover:bg-slate-100"><X className="size-4"/></button></div>
          <div className="border-b border-slate-200 p-3"><div className="flex items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-700"><ShieldCheck className="size-4 text-emerald-600"/>{inSuperadmin?"Restricted platform access":orgAccess.data?.role?String(orgAccess.data.role).replaceAll("_"," "):"Secure workspace"}</div></div>
          {inSuperadmin ? <nav aria-label="Superadmin navigation" className="min-h-0 flex-1 space-y-1 overflow-y-auto px-3 py-4">{[{label:"Dashboard",href:"/superadmin"},{label:"Platform Knowledge Base",href:"/superadmin-knowledge-base"},{label:"OneCore AI Administration",href:"/superadmin-ai-usage"},{label:"Developer Access Reviews",href:"/superadmin-developer-access"},{label:"Platform API Management",href:"/superadmin-api-management"},{label:"Custom Domains & Branding",href:"/superadmin-white-label"}].map(item=><a key={item.href} href={item.href} onClick={()=>setSidebarOpen(false)} aria-current={pathname===item.href?"page":undefined} className={`flex items-center rounded-lg px-3 py-2.5 text-sm transition ${pathname===item.href?"bg-[#d92332] font-semibold text-white shadow-sm":"text-slate-700 hover:bg-slate-100"}`}>{item.label}</a>)}</nav> : <OrganizationWorkspaceNavigation pathname={pathname} onNavigate={()=>setSidebarOpen(false)}/>}
          <div className="border-t border-slate-200 px-4 py-3 text-[10px] text-slate-500">Secure · Scalable · Reliable</div>
        </aside>
        {sidebarOpen&&<button type="button" aria-label="Close navigation overlay" onClick={()=>setSidebarOpen(false)} className="fixed inset-0 z-40 bg-slate-950/55"/>}
        <div className="min-w-0 flex-1">
          <header className="sticky top-0 z-20 flex min-h-[76px] flex-wrap items-center gap-3 border-b border-slate-200 bg-white/95 px-4 py-3 shadow-sm backdrop-blur sm:px-6">
            <button type="button" aria-label="Open navigation" onClick={()=>setSidebarOpen(true)} className="rounded-lg border border-slate-200 p-2 text-slate-600 hover:bg-slate-50"><LayoutDashboard className="size-4"/></button>
            <div className="min-w-0 flex-1"><p className="text-[10px] font-semibold uppercase tracking-[.14em] text-[#d92332]">OneCore Digital Hub</p><h1 className="truncate text-xl font-bold tracking-tight text-slate-900 sm:text-2xl">{inSuperadmin?(pathname==="/superadmin"?"Superadmin Dashboard":pathname.split("/").filter(Boolean).slice(-1)[0]?.replaceAll("-"," ").replace(/\b\w/g,c=>c.toUpperCase())??"Superadmin"):(pathname==="/app"?"Workspace Dashboard":pathname.split("/").filter(Boolean).slice(-1)[0]?.replaceAll("-"," ").replace(/\b\w/g,c=>c.toUpperCase())??"Workspace")}</h1><p className="hidden text-xs text-slate-500 sm:block">{inSuperadmin?"Privileged platform administration. All actions remain permission-checked and audited.":"Secure workspace for your organization and assigned responsibilities."}</p></div>
            <span className="inline-flex items-center gap-2 rounded-full bg-emerald-50 px-3 py-2 text-xs font-semibold text-emerald-700"><span className="size-2 rounded-full bg-emerald-500"/>{me.isSuccess?"Connected":"Checking session"}</span>
            <a href={inSuperadmin?"/superadmin":"/app/notifications"} aria-label={inSuperadmin?"Superadmin dashboard":"Notifications"} title={inSuperadmin?"Superadmin dashboard":"Notifications"} className="grid size-10 place-items-center rounded-full border border-slate-200 bg-white text-slate-600 hover:bg-rose-50"><Bell className="size-4"/></a>
            <div className="hidden items-center gap-2 rounded-full border border-slate-200 px-3 py-2 text-xs text-slate-600 sm:flex"><span className="grid size-7 place-items-center rounded-full bg-rose-50 font-bold text-[#d92332]">{displayName.slice(0,1).toUpperCase()}</span><span className="max-w-32 truncate">{displayName}</span></div><button type="button" onClick={()=>{api.logout();window.location.assign(inSuperadmin?"/":"/login");}} className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-[#b91c2b] transition hover:bg-rose-50" aria-label="Log out"><LogOut className="size-4"/>Log out</button>
          </header>
          <main id="main" className="min-w-0 px-3 py-5 sm:px-5 lg:px-7">{children}</main>
          {inWorkspace && <div data-testid="maintenance-notice-floating-host" className="pointer-events-none fixed right-3 top-20 z-40 w-[min(92vw,30rem)] sm:right-5"><div className="pointer-events-auto"><MaintenanceNoticeBanner /></div></div>}
        </div>
      </div> : <main id="main" className="flex-1">{children}<PublicSiteContentSlot /></main>}
      {!inControlWorkspace&&<SiteFooter minimal={authenticated}/>}
    </div>
  );
}
