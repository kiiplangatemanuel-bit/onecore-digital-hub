import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { ChevronDown, Menu, Search, LogOut, LayoutDashboard, Users, Building2, ShieldCheck, CreditCard, Receipt, Bell, Settings, BriefcaseBusiness } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { companyNav, primaryNav } from "@/lib/site";
import { api, getAccessToken, getActiveOrganizationId, setActiveOrganizationId } from "@/lib/api";
import { Logo } from "./Logo";
import { ThemeToggle } from "./ThemeToggle";

const linkBase = "rounded-md px-3 py-2 text-sm font-medium text-muted-foreground transition-colors hover:text-foreground";
const platformNav = [
  { label: "Overview", href: "/admin", roles: ["root_superadmin", "platform_admin", "security_admin", "cms_admin", "support_admin", "developer_api_admin", "maintenance_admin", "incident_commander", "release_manager", "analytics_admin", "recruitment_admin"], icon: LayoutDashboard },
  { label: "Organizations", href: "/admin?tab=organizations", roles: ["root_superadmin", "platform_admin"], icon: Building2 },
  { label: "Users", href: "/admin?tab=users", roles: ["root_superadmin", "platform_admin"], icon: Users },
  { label: "Platform roles", href: "/admin?tab=roles", roles: ["root_superadmin", "platform_admin"], icon: ShieldCheck },
  { label: "Subscriptions", href: "/admin?tab=subscriptions", roles: ["root_superadmin", "platform_admin"], icon: CreditCard },
  { label: "Payment reviews", href: "/admin?tab=payments", roles: ["root_superadmin", "platform_admin"], icon: Receipt },
  { label: "Plans", href: "/admin?tab=plans", roles: ["root_superadmin", "platform_admin"], icon: CreditCard },
  { label: "Notices", href: "/admin?tab=notices", roles: ["root_superadmin", "platform_admin", "cms_admin"], icon: Bell },
  { label: "Audit log", href: "/admin?tab=audit", roles: ["root_superadmin", "platform_admin"], icon: ShieldCheck },
];

const moduleTitles: Record<string, string> = {
  crm: "CRM & Sales", billing: "Billing & Invoices", finance: "Finance & Accounting", hr: "HR & Payroll",
  inventory: "Inventory", procurement: "Procurement", pos: "Point of Sale", school: "School Management",
  hospital: "Hospital Operations", pharmacy: "Pharmacy", laboratory: "Laboratory", sacco: "SACCO Operations",
  property: "Property Management", hotel: "Hotel Operations", restaurant: "Restaurant Operations",
  industry: "Industry Operations", documents: "Files & Documents", developer: "Developer API Keys",
  "customer-admin": "Customer Administration", permissions: "Permissions", reports: "Reports & Analytics",
  workflows: "Approval Workflows", support: "Support", ai: "OneCore AI",
};

export function SiteHeader() {
  const [open, setOpen] = useState(false);
  const [activeOrg, setActiveOrg] = useState(getActiveOrganizationId() ?? "");
  const token = getAccessToken();
  const me = useQuery({ queryKey: ["current-user"], queryFn: api.me, enabled: !!token, retry: false });
  const organizations = useQuery({ queryKey: ["organizations"], queryFn: api.organizations, enabled: !!token, retry: false });
  const access = useQuery({ queryKey: ["workspace-access", activeOrg], queryFn: api.workspaceAccess, enabled: !!token && !!activeOrg, retry: false });
  const role = me.data?.platform_role ?? "";
  const isPlatformAdmin = ["root_superadmin", "platform_admin", "security_admin", "cms_admin", "support_admin", "developer_api_admin", "maintenance_admin", "incident_commander", "release_manager", "analytics_admin", "recruitment_admin"].includes(role);
  const isApplicant = !!token && me.isSuccess && !isPlatformAdmin && organizations.isSuccess && (organizations.data?.length ?? 0) === 0;

  useEffect(() => {
    if (!activeOrg && organizations.data?.length) {
      const id = String(organizations.data[0].id);
      setActiveOrg(id);
      setActiveOrganizationId(id);
    }
  }, [activeOrg, organizations.data]);

  const signOut = () => { api.logout(); window.location.assign(isApplicant ? "/careers" : "/"); };
  const adminLinks = platformNav.filter(item => item.roles.includes(role));
  const workspaceLinks = (access.data?.modules ?? []).filter(module => !!moduleTitles[module]).map(module => ({
    label: moduleTitles[module], href: module === "support" ? "/support" : "/app/" + module,
  }));

  const authenticatedLinks = isPlatformAdmin ? adminLinks.map(item => ({ label: item.label, href: item.href, icon: item.icon })) :
    isApplicant ? [{ label: "My applications", href: "/careers/portal", icon: BriefcaseBusiness }, { label: "Open positions", href: "/careers", icon: BriefcaseBusiness }] :
    [{ label: "Dashboard", href: "/app", icon: LayoutDashboard }, ...workspaceLinks.map(item => ({ ...item, icon: BriefcaseBusiness })), { label: "Settings & account", href: "/app", icon: Settings }];

  const authenticatedMenu = (
    <>
      {authenticatedLinks.map(item => {
        const Icon = item.icon;
        return <a key={item.href} href={item.href} onClick={() => setOpen(false)} className="flex items-center gap-2 rounded-md px-3 py-2.5 text-sm font-medium hover:bg-muted"><Icon className="size-4"/>{item.label}</a>;
      })}
      <button type="button" onClick={signOut} className="flex w-full items-center gap-2 rounded-md px-3 py-2.5 text-left text-sm font-medium text-destructive hover:bg-muted"><LogOut className="size-4"/> Log out</button>
    </>
  );

  return (
    <header className="sticky top-0 z-40 border-b bg-background/85 backdrop-blur-md">
      <div className="container-page flex h-16 items-center gap-4">
        <Logo />
        {!token && <>
          <nav aria-label="Main" className="ml-6 hidden items-center xl:flex">
            {primaryNav.map(item => <Link key={item.to} to={item.to} className={linkBase} activeProps={{ className: "text-foreground" }} activeOptions={{ exact: item.to === "/" }}>{item.label}</Link>)}
            <DropdownMenu>
              <DropdownMenuTrigger className={`${linkBase} inline-flex items-center gap-1 outline-none`}>Company <ChevronDown className="size-3.5"/></DropdownMenuTrigger>
              <DropdownMenuContent align="start" className="w-72 p-1.5">
                {companyNav.map(item => <DropdownMenuItem key={item.to} asChild className="cursor-pointer flex-col items-start gap-0.5 px-3 py-2"><Link to={item.to}><span className="text-sm font-medium text-foreground">{item.label}</span><span className="text-xs text-muted-foreground">{item.description}</span></Link></DropdownMenuItem>)}
              </DropdownMenuContent>
            </DropdownMenu>
          </nav>
          <div className="ml-auto hidden items-center gap-1 sm:flex"><Button variant="ghost" size="icon" asChild><Link to="/search" aria-label="Search the site"><Search/></Link></Button><ThemeToggle/><Button variant="ghost" asChild><Link to="/login">Login</Link></Button><Button variant="hero" asChild><Link to="/register">Get Started</Link></Button></div>
        </>}
        {!!token && !me.isPending && me.isSuccess && <nav aria-label="Authenticated navigation" className="ml-auto hidden max-w-[65vw] items-center gap-1 overflow-x-auto xl:flex">
          {authenticatedLinks.map(item => <a key={item.href} href={item.href} className={linkBase + " whitespace-nowrap"}>{item.label}</a>)}
        </nav>}
        {!!token && <div className="hidden items-center gap-2 sm:flex">
          {me.isPending ? <span className="text-xs text-muted-foreground">Checking access…</span> : <span className="max-w-48 truncate text-xs text-muted-foreground">{me.data?.full_name || me.data?.email || "Authenticated account"}</span>}
          <ThemeToggle/>
        </div>}
        <Sheet open={open} onOpenChange={setOpen}>
          <SheetTrigger asChild><Button variant="ghost" size="icon" className="ml-auto xl:hidden" aria-label="Open menu"><Menu/></Button></SheetTrigger>
          <SheetContent side="right" className="w-full max-w-sm overflow-y-auto">
            <SheetHeader><SheetTitle className="text-left"><Logo/></SheetTitle></SheetHeader>
            <nav aria-label="Mobile" className="mt-6 flex flex-col gap-1 px-4 pb-8">
              {!!token ? me.isPending ? <p className="px-3 py-3 text-sm text-muted-foreground">Verifying your account and permissions…</p> :
                me.isError ? <><p role="alert" className="px-3 py-2 text-sm text-destructive">Your session could not be verified.</p><button type="button" onClick={signOut} className="rounded-md px-3 py-2.5 text-left text-sm text-destructive hover:bg-muted">Sign out</button></> :
                authenticatedMenu :
                <>
                  {primaryNav.map(item => <Link key={item.to} to={item.to} onClick={() => setOpen(false)} className="rounded-md px-3 py-2.5 text-base font-medium hover:bg-muted" activeProps={{ className: "bg-muted" }} activeOptions={{ exact: item.to === "/" }}>{item.label}</Link>)}
                  <p className="eyebrow mt-5 px-3 pb-1 text-muted-foreground">Company</p>
                  {companyNav.map(item => <Link key={item.to} to={item.to} onClick={() => setOpen(false)} className="rounded-md px-3 py-2.5 text-base font-medium hover:bg-muted" activeProps={{ className: "bg-muted" }}>{item.label}</Link>)}
                  <div className="mt-6 grid grid-cols-2 gap-2"><Button variant="outline" asChild><Link to="/login" onClick={() => setOpen(false)}>Login</Link></Button><Button variant="hero" asChild><Link to="/register" onClick={() => setOpen(false)}>Get Started</Link></Button></div>
                  <div className="mt-4 flex justify-center"><a href="/careers/login" className="text-xs text-muted-foreground underline">Job applicant sign in</a></div>
                </>
              }
            </nav>
          </SheetContent>
        </Sheet>
      </div>
    </header>
  );
}
