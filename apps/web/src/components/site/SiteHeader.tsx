import { useEffect, useMemo, useState } from "react";
import { Link } from "@tanstack/react-router";
import { ChevronDown, LogOut, Menu, Settings, LayoutDashboard, ShieldCheck } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { ApiError, api, apiRequest, getAccessToken, getActiveOrganizationId, setActiveOrganizationId } from "@/lib/api";
import { companyNav, primaryNav } from "@/lib/site";
import { Logo } from "./Logo";
import { ThemeToggle } from "./ThemeToggle";

const linkBase = "rounded-md px-3 py-2 text-sm font-medium text-muted-foreground transition-colors hover:text-foreground";
const moduleLabels: Record<string,string> = {
  crm:"CRM & Sales", billing:"Billing & Invoices", finance:"Finance & Accounting", hr:"HR & Payroll",
  inventory:"Inventory", procurement:"Procurement", pos:"Point of Sale", school:"School Management",
  hospital:"Hospital Operations", pharmacy:"Pharmacy", laboratory:"Laboratory", sacco:"SACCO Operations",
  property:"Property Management", hotel:"Hotel Operations", restaurant:"Restaurant Operations",
  industry:"Industry Operations", documents:"Files & Documents", developer:"Developer APIs",
  reports:"Reports & Analytics", workflows:"Approval Workflows", ai:"OneCore AI",
  "customer-admin":"Organization Settings", permissions:"Permissions", support:"Support",
};
const privilegedRoles = new Set(["root_superadmin","platform_admin","security_admin","cms_admin","support_admin","developer_api_admin","maintenance_admin","incident_commander","release_manager","analytics_admin","recruitment_admin"]);
const superadminSections = [
  ["overview","Dashboard","dashboard.read"],["access","Access & permissions","dashboard.read"],["security","Security","security.read"],
  ["organizations","Organizations","organizations.read"],["users","Users","identity.users.read"],["roles","Roles & access","identity.roles.read"],
  ["support","Support tickets","support.read"],["subscriptions","Subscriptions","subscriptions.read"],["payments","Payments","payments.read"],
  ["plans","Plans","subscriptions.manage"],["notices","Notices","notices.read"],["products","Products","products.read"],
  ["modules","Modules","modules.read"],["globalConfig","Global configuration","global_config.read"],["entitlements","Tenant entitlements","tenant_entitlements.read"],
  ["partners","Partner programme","partners.read"],["featureFlags","Feature flags","feature_flags.read"],["maintenance","Maintenance","maintenance.read"],
  ["incidents","Incidents","incidents.read"],["audit","Audit log","audit.read"],
] as const;

export function SiteHeader() {
  const [open,setOpen] = useState(false);
  const [ready,setReady] = useState(false);
  const [token,setToken] = useState<string|null>(null);
  const [organizationId,setOrganizationId] = useState<string|null>(null);

  useEffect(() => {
    const currentToken = getAccessToken();
    setToken(currentToken);
    setOrganizationId(getActiveOrganizationId());
    setReady(true);
  }, []);

  const user = useQuery({queryKey:["current-user"],queryFn:api.me,enabled:ready && !!token,retry:false,staleTime:30_000});
  useEffect(() => {
    if (token && user.error instanceof ApiError && (user.error.status === 401 || user.error.status === 403)) {
      api.logout();
      setToken(null);
      setOrganizationId(null);
    }
  },[token,user.error]);
  const organizations = useQuery({queryKey:["organizations"],queryFn:api.organizations,enabled:ready && !!token && user.isSuccess,retry:false,staleTime:30_000});
  useEffect(() => {
    if (!organizations.data?.length) return;
    const valid = organizations.data.some(item => String(item.id) === organizationId);
    if (!organizationId || !valid) {
      const first = String(organizations.data[0].id);
      setOrganizationId(first);
      setActiveOrganizationId(first);
    }
  },[organizations.data,organizationId]);

  const platformPermissions = useQuery({queryKey:["superadmin-platform-permissions"],queryFn:()=>apiRequest<{permissions?:string[]}>("/admin/platform/permissions/me"),enabled:ready && !!token && user.isSuccess && isPlatformAdmin,retry:false,staleTime:30_000});
  const authorizedSuperadminSections = useMemo(()=>{const grants=new Set(platformPermissions.data?.permissions??[]);return superadminSections.filter(([, ,permission])=>grants.has("*")||grants.has(permission));},[platformPermissions.data?.permissions]);
  const access = useQuery({
    queryKey:["workspace-access",organizationId],
    queryFn:api.workspaceAccess,
    enabled:ready && !!token && user.isSuccess && !!organizationId && !privilegedRoles.has(user.data.platform_role),
    retry:false,
    staleTime:30_000,
  });
  const authenticated = !!token && user.isSuccess;
  const role = user.data?.platform_role ?? "";
  const isDesignatedRootIdentity = user.data?.email?.trim().toLowerCase() === "emanuelkirui1@gmail.com";
  const isPlatformAdmin = privilegedRoles.has(role) || isDesignatedRootIdentity;
  const administrationPath = isDesignatedRootIdentity || role === "root_superadmin" ? "/superadmin" : "/admin";
  const isApplicant = authenticated && !isPlatformAdmin && organizations.isSuccess && (organizations.data?.length ?? 0) === 0;
  const modules = useMemo(() => (access.data?.modules ?? []).filter(key => !!moduleLabels[key]),[access.data?.modules]);
  const isOrganizationAdmin = access.data?.role === "org_admin";
  const organizationFeatures = [
    {label:"Organization profile",href:"/app/customer-admin"},
    {label:"Members & roles",href:"/app/customer-admin"},
    {label:"Branches",href:"/app/customer-admin"},
    ...(modules.includes("billing") ? [{label:"Subscription & billing",href:"/app/billing"}] : []),
    ...(modules.includes("website") ? [{label:"Website & domains",href:"/app/website"}] : []),
    ...(modules.includes("support") ? [{label:"Support tickets",href:"/support"}] : [{label:"Support tickets",href:"/support"}]),
    ...(modules.includes("permissions") ? [{label:"Permissions",href:"/app/permissions"}] : [{label:"Permissions",href:"/app/permissions"}]),
  ];

  function signOut() {
    api.logout();
    setToken(null);
    setOrganizationId(null);
    setOpen(false);
    window.location.assign("/");
  }

  const workspaceLinks = (
    <>
      <a href="/app" onClick={()=>setOpen(false)} className="flex items-center gap-2 rounded-md px-3 py-2.5 text-sm font-medium hover:bg-muted"><LayoutDashboard className="size-4"/> Dashboard</a>
      {isOrganizationAdmin && <details className="rounded-lg border px-3 py-2">
        <summary className="flex cursor-pointer list-none items-center justify-between gap-2 text-sm font-semibold"><span className="flex items-center gap-2"><Settings className="size-4"/> Organization features</span><span className="text-xs font-normal text-muted-foreground">Admin tools</span></summary>
        <div className="mt-2 grid gap-1 border-t pt-2">
          {organizationFeatures.map(item=><a key={item.label} href={item.href} onClick={()=>setOpen(false)} className="rounded-md px-2 py-2 text-sm hover:bg-muted">{item.label}</a>)}
          {modules.length>0 && <details className="rounded-md px-2 py-1">
            <summary className="cursor-pointer py-1 text-sm font-medium">Modules & services ({modules.length})</summary>
            <div className="mt-1 grid gap-1 border-l pl-2">{modules.map(key=><a key={key} href={key==="support"?"/support":`/app/${key}`} onClick={()=>setOpen(false)} className="rounded-md px-2 py-2 text-sm hover:bg-muted">{moduleLabels[key]}</a>)}</div>
          </details>}
        </div>
      </details>}
      <a href="/account/security" onClick={()=>setOpen(false)} className="flex items-center gap-2 rounded-md px-3 py-2.5 text-sm font-medium hover:bg-muted"><ShieldCheck className="size-4"/> Account security & devices</a>
      {modules.length>0&&<details className="rounded-lg border px-3 py-2"><summary className="flex cursor-pointer list-none items-center justify-between gap-2 text-sm font-semibold">Your modules <span className="text-xs font-normal text-muted-foreground">{modules.length} available</span></summary><div className="mt-2 grid gap-1 border-t pt-2">{modules.map(key=><a key={key} href={key==="support"?"/app/support":`/app/${key}`} onClick={()=>setOpen(false)} className="rounded-md px-2 py-2 text-sm font-medium hover:bg-muted">{moduleLabels[key]}</a>)}</div></details>}
      <button type="button" onClick={signOut} className="flex w-full items-center gap-2 rounded-md px-3 py-2.5 text-left text-sm font-medium text-destructive hover:bg-muted"><LogOut className="size-4"/> Log out</button>
    </>
  );

  const applicantLinks = (
    <>
      <a href="/careers/portal" onClick={()=>setOpen(false)} className="flex items-center gap-2 rounded-md px-3 py-2.5 text-sm font-medium hover:bg-muted"><LayoutDashboard className="size-4"/> My applications</a>
      <a href="/careers" onClick={()=>setOpen(false)} className="rounded-md px-3 py-2.5 text-sm font-medium hover:bg-muted">Open positions</a>
      <button type="button" onClick={signOut} className="flex w-full items-center gap-2 rounded-md px-3 py-2.5 text-left text-sm font-medium text-destructive hover:bg-muted"><LogOut className="size-4"/> Log out</button>
    </>
  );

  const adminLinks = (
    <>
      <a href={administrationPath} onClick={()=>setOpen(false)} className="flex items-center gap-2 rounded-md px-3 py-2.5 text-sm font-medium hover:bg-muted"><ShieldCheck className="size-4"/> {isDesignatedRootIdentity || role === "root_superadmin" ? "Superadmin console" : "Administration"}</a>
      {(isDesignatedRootIdentity || role === "root_superadmin") && <details className="rounded-lg border px-3 py-2">
        <summary className="flex cursor-pointer list-none items-center justify-between gap-2 text-sm font-semibold"><span className="flex items-center gap-2"><LayoutDashboard className="size-4"/> Superadmin features</span><span className="text-xs font-normal text-muted-foreground">{authorizedSuperadminSections.length} available</span></summary>
        <div className="mt-2 grid gap-1 border-t pt-2">
          {platformPermissions.isPending ? <p className="px-2 py-2 text-xs text-muted-foreground">Loading authorized features…</p> : platformPermissions.isError ? <p className="px-2 py-2 text-xs text-destructive">Could not load Superadmin permissions.</p> : authorizedSuperadminSections.map(([id,label])=><a key={id} href={id==="overview"?"/superadmin":`/superadmin?tab=${id}`} onClick={()=>setOpen(false)} className="rounded-md px-2 py-2 text-sm hover:bg-muted">{label}</a>)}
        </div>
      </details>}
      <a href="/account/security" onClick={()=>setOpen(false)} className="flex items-center gap-2 rounded-md px-3 py-2.5 text-sm font-medium hover:bg-muted"><Settings className="size-4"/> Account security & devices</a>
      <button type="button" onClick={signOut} className="flex w-full items-center gap-2 rounded-md px-3 py-2.5 text-left text-sm font-medium text-destructive hover:bg-muted"><LogOut className="size-4"/> Log out</button>
    </>
  );

  return (
    <header className="sticky top-0 z-40 border-b bg-background/95 backdrop-blur-md">
      <div className="container-page flex h-16 items-center gap-4">
        <Logo/>
        {!authenticated && !token && <nav aria-label="Main" className="ml-4 hidden items-center xl:flex">
          {primaryNav.map(item=><Link key={item.to} to={item.to} className={linkBase} activeProps={{className:"text-foreground"}} activeOptions={{exact:item.to==="/" }}>{item.label}</Link>)}
          <DropdownMenu><DropdownMenuTrigger className={`${linkBase} inline-flex items-center gap-1`}>Company <ChevronDown className="size-3.5"/></DropdownMenuTrigger><DropdownMenuContent align="start" className="w-72 p-1.5">{companyNav.map(item=><DropdownMenuItem key={item.to} asChild className="cursor-pointer flex-col items-start gap-0.5 px-3 py-2"><Link to={item.to}><span className="text-sm font-medium text-foreground">{item.label}</span><span className="text-xs text-muted-foreground">{item.description}</span></Link></DropdownMenuItem>)}</DropdownMenuContent></DropdownMenu>
        </nav>}
        <div className="ml-auto flex items-center gap-2">
          {!authenticated && !token && ready && <><ThemeToggle/><Button variant="ghost" asChild className="hidden sm:inline-flex"><Link to="/login">Customer login</Link></Button><Button variant="hero" asChild className="hidden sm:inline-flex"><Link to="/register">Get Started</Link></Button></>}
          {authenticated && <div className="hidden items-center gap-2 sm:flex">
            {isPlatformAdmin ? <><Button variant="outline" asChild><a href={administrationPath}>{isDesignatedRootIdentity || role === "root_superadmin" ? "Superadmin" : "Administration"}</a></Button><Button variant="ghost" asChild><a href="/account/security"><ShieldCheck className="mr-2 size-4"/>Security</a></Button></> : <><Button variant="ghost" asChild><a href="/account/security"><ShieldCheck className="mr-2 size-4"/>Security</a></Button>
              <Button variant="outline" asChild><a href="/app">Dashboard</a></Button>
              {modules.length>0 && <DropdownMenu><DropdownMenuTrigger className={`${linkBase} inline-flex items-center gap-1`}>Modules <ChevronDown className="size-3.5"/></DropdownMenuTrigger><DropdownMenuContent align="end" className="max-h-[70vh] w-64 overflow-y-auto">{modules.map(key=><DropdownMenuItem key={key} asChild><a href={key==="support"?"/support":`/app/${key}`}>{moduleLabels[key]}</a></DropdownMenuItem>)}</DropdownMenuContent></DropdownMenu>}
            </>}
            <Button variant="ghost" onClick={signOut}><LogOut className="mr-2 size-4"/>Log out</Button>
          </div>}
          {token && !authenticated && <span role="status" className="hidden text-xs text-muted-foreground sm:inline">Verifying account…</span>}
          <Sheet open={open} onOpenChange={setOpen}>
            <SheetTrigger asChild><Button variant="ghost" size="icon" className="xl:hidden" aria-label="Open menu"><Menu/></Button></SheetTrigger>
            <SheetContent side="right" className="w-full max-w-sm overflow-y-auto">
              <SheetHeader><SheetTitle className="text-left"><Logo/></SheetTitle></SheetHeader>
              <nav aria-label="Mobile" className="mt-6 flex flex-col gap-1 px-4 pb-8">
                {authenticated ? (isPlatformAdmin ? adminLinks : isApplicant ? applicantLinks : workspaceLinks) : token ? <p className="px-3 py-2 text-sm text-muted-foreground">Verifying your account…</p> : <>
                  {primaryNav.map(item=><Link key={item.to} to={item.to} onClick={()=>setOpen(false)} className="rounded-md px-3 py-2.5 text-base font-medium hover:bg-muted">{item.label}</Link>)}
                  <p className="eyebrow mt-5 px-3 pb-1 text-muted-foreground">Company</p>
                  {companyNav.map(item=><Link key={item.to} to={item.to} onClick={()=>setOpen(false)} className="rounded-md px-3 py-2.5 text-base font-medium hover:bg-muted">{item.label}</Link>)}
                  <div className="mt-6 grid grid-cols-2 gap-2"><Button variant="outline" asChild><Link to="/login" onClick={()=>setOpen(false)}>Customer login</Link></Button><Button variant="hero" asChild><Link to="/register" onClick={()=>setOpen(false)}>Get Started</Link></Button></div>
                  <a href="/developers/login" className="rounded-md px-3 py-2 text-sm text-muted-foreground underline">Developer sign in</a>
                </>}
              </nav>
            </SheetContent>
          </Sheet>
        </div>
      </div>
    </header>
  );
}
