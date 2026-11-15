import { useEffect, useState } from "react";
import { Link } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { LogOut, Menu, ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { api, apiRequest, getAccessToken, getActiveOrganizationId, setActiveOrganizationId } from "@/lib/api";
import { companyNav, primaryNav } from "@/lib/site";
import { Logo } from "./Logo";
import { ThemeToggle } from "./ThemeToggle";

const workspaceModules = [
  ["crm","CRM & Sales"],["billing","Billing"],["finance","Finance & Accounting"],["hr","HR & Payroll"],
  ["inventory","Inventory"],["procurement","Procurement"],["pos","Point of Sale"],["school","School Management"],
  ["hospital","Hospital"],["pharmacy","Pharmacy"],["laboratory","Laboratory"],["sacco","SACCO"],
  ["property","Property"],["hotel","Hotel"],["restaurant","Restaurant"],["industry","Industry"],
  ["documents","Documents"],["developer","Developer APIs"],["reports","Reports"],["workflows","Workflows"],
  ["ai","OneCore AI"],["customer-admin","Settings"],["permissions","Permissions"],["support","Support"],
] as const;
const adminLinks = [
  ["organizations","Organizations"],["users","Users"],["subscriptions","Subscriptions"],
  ["payments","Payments"],["plans","Plans"],["notices","Notices"],["audit","Audit log"],
] as const;
const privilegedRoles=["root_superadmin","platform_admin","cms_admin"];
const isPlatformAdmin=(role:string)=>privilegedRoles.includes(role.toLowerCase());

export function SiteHeader(){
  const [open,setOpen]=useState(false);
  const [ready,setReady]=useState(false);
  const [token,setToken]=useState<string|null>(null);
  const [activeOrg,setActiveOrg]=useState<string|null>(null);
  useEffect(()=>{setToken(getAccessToken());setActiveOrg(getActiveOrganizationId());setReady(true);},[]);
  const user=useQuery({queryKey:["workspace-nav-user"],queryFn:api.me,enabled:ready&&!!token,retry:false,staleTime:20_000});
  const organizations=useQuery({queryKey:["workspace-nav-organizations"],queryFn:api.organizations,enabled:ready&&!!token&&!activeOrg,retry:false});
  useEffect(()=>{
    if(!activeOrg&&organizations.data?.length){
      const first=String(organizations.data[0].id);
      setActiveOrganizationId(first);
      setActiveOrg(first);
    }
  },[activeOrg,organizations.data]);
  const admin=isPlatformAdmin(user.data?.platform_role??"");
  const access=useQuery({
    queryKey:["workspace-nav-access",activeOrg],
    queryFn:()=>apiRequest<{modules:string[]}>("/workspace/access"),
    enabled:ready&&!!token&&!!activeOrg&&user.isSuccess&&!admin,
    retry:false,staleTime:20_000,
  });
  const authenticated=!!token&&user.isSuccess;
  const allowed=access.data?.modules??[];
  const fullPlatformAdmin=["root_superadmin","platform_admin"].includes(user.data?.platform_role?.toLowerCase()??"");
  const links=admin
    ? fullPlatformAdmin ? [{label:"Dashboard",to:"/superadmin"},...adminLinks.map(([slug,label])=>({label,to:`/superadmin#${slug}`}))] : [{label:"Platform notices",to:"/superadmin#notices"}]
    : [{label:"Dashboard",to:"/app"},...workspaceModules.filter(([slug])=>allowed.includes(slug)).map(([slug,label])=>({label,to:slug==="support"?"/support":`/app/${slug}`}))];
  const signOut=()=>{api.logout();setToken(null);setOpen(false);window.location.assign("/");};

  return <header className="sticky top-0 z-40 border-b bg-background/95 backdrop-blur">
    <div className="container-page flex min-h-16 items-center gap-3 py-2">
      <Logo/>
      {authenticated?<nav aria-label="Workspace features" className="ml-3 hidden min-w-0 flex-1 items-center gap-1 overflow-x-auto lg:flex">
        {links.map(item=><a key={item.label} href={item.to} className="whitespace-nowrap rounded-md px-3 py-2 text-sm font-medium hover:bg-muted">{item.label}</a>)}
      </nav>:ready&&!token?<nav aria-label="Main" className="ml-3 hidden items-center xl:flex">
        {primaryNav.map(item=><Link key={item.to} to={item.to} className="rounded-md px-3 py-2 text-sm font-medium text-muted-foreground hover:text-foreground">{item.label}</Link>)}
        {companyNav.slice(0,2).map(item=><Link key={item.to} to={item.to} className="px-2 py-2 text-sm text-muted-foreground">{item.label}</Link>)}
      </nav>:null}
      <div className="ml-auto flex shrink-0 items-center gap-2">
        {authenticated?<><span className="hidden max-w-36 truncate text-xs text-muted-foreground md:inline">{user.data.full_name||user.data.email}</span><Button variant="ghost" size="sm" onClick={signOut}><LogOut className="mr-2 size-4"/>Log out</Button></>
        :ready&&!token?<><ThemeToggle/><Button variant="ghost" asChild><Link to="/login">Login</Link></Button><Button variant="hero" asChild><Link to="/register">Get Started</Link></Button></>
        :<span role="status" className="text-xs text-muted-foreground">Checking session…</span>}
        <Sheet open={open} onOpenChange={setOpen}>
          <SheetTrigger asChild><Button variant="ghost" size="icon" aria-label="Open navigation"><Menu/></Button></SheetTrigger>
          <SheetContent side="right" className="w-full max-w-sm overflow-y-auto">
            <SheetHeader><SheetTitle className="text-left"><Logo/></SheetTitle></SheetHeader>
            <nav aria-label="Mobile navigation" className="mt-6 flex flex-col gap-1">
              {authenticated?links.map(item=><a key={item.label} href={item.to} onClick={()=>setOpen(false)} className="rounded-md px-3 py-3 text-base font-medium hover:bg-muted">{item.label}</a>)
              :ready&&!token?<>{primaryNav.map(item=><Link key={item.to} to={item.to} onClick={()=>setOpen(false)} className="rounded-md px-3 py-3 text-base font-medium hover:bg-muted">{item.label}</Link>)}{companyNav.map(item=><Link key={item.to} to={item.to} onClick={()=>setOpen(false)} className="rounded-md px-3 py-3 text-base font-medium hover:bg-muted">{item.label}</Link>)}<div className="mt-5 grid grid-cols-2 gap-2"><Button variant="outline" asChild><Link to="/login">Login</Link></Button><Button variant="hero" asChild><Link to="/register">Get Started</Link></Button></div></>
              :<p className="px-3 py-2 text-sm text-muted-foreground">Checking your session…</p>}
              {authenticated&&<Button variant="outline" className="mt-4" onClick={signOut}><LogOut className="mr-2 size-4"/>Log out</Button>}
            </nav>
          </SheetContent>
        </Sheet>
      </div>
    </div>
    {authenticated&&!admin&&access.isPending&&<div className="container-page pb-2 text-xs text-muted-foreground">Loading features granted to your role…</div>}
    {authenticated&&!admin&&access.isError&&<div className="container-page pb-2 text-xs text-destructive">Your feature permissions could not be loaded. Contact your organization administrator.</div>}
    {authenticated&&admin&&<div className="container-page pb-2 text-xs text-muted-foreground"><ShieldCheck className="mr-1 inline size-3"/>Platform administration</div>}
  </header>;
}
