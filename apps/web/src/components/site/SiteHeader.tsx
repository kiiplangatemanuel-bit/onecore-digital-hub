import { useEffect,useState } from "react";
import { Link } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { LogOut,Menu,ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { DropdownMenu,DropdownMenuContent,DropdownMenuItem,DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { Sheet,SheetContent,SheetHeader,SheetTitle,SheetTrigger } from "@/components/ui/sheet";
import { ApiError,api,apiRequest,getAccessToken,getActiveOrganizationId,setActiveOrganizationId } from "@/lib/api";
import { companyNav,primaryNav } from "@/lib/site";
import { Logo } from "./Logo";
import { ThemeToggle } from "./ThemeToggle";

const modules=[
  ["crm","CRM & Sales"],["billing","Billing"],["finance","Finance & Accounting"],["hr","HR & Payroll"],
  ["inventory","Inventory"],["procurement","Procurement"],["pos","Point of Sale"],["school","School Management"],
  ["hospital","Hospital"],["pharmacy","Pharmacy"],["laboratory","Laboratory"],["sacco","SACCO"],
  ["property","Property"],["hotel","Hotel"],["restaurant","Restaurant"],["industry","Industry"],
  ["documents","Documents"],["developer","Developer APIs"],["reports","Reports"],["workflows","Workflows"],
  ["ai","OneCore AI"],["customer-admin","Settings"],["permissions","Permissions"],["support","Support"],
] as const;
const adminSections=[["organizations","Organizations"],["users","Users"],["subscriptions","Subscriptions"],["payments","Payments"],["plans","Plans"],["notices","Notices"],["audit","Audit log"]] as const;
const privilegedRoles=["root_superadmin","platform_admin"];
const isAdmin=(role:string)=>privilegedRoles.includes(role.toLowerCase());
const linkClass="rounded-md px-3 py-2 text-sm font-medium text-muted-foreground hover:bg-muted hover:text-foreground";

export function SiteHeader(){
  const [open,setOpen]=useState(false);
  const [ready,setReady]=useState(false);
  const [token,setToken]=useState<string|null>(null);
  const [org,setOrg]=useState<string|null>(null);
  useEffect(()=>{setToken(getAccessToken());setOrg(getActiveOrganizationId());setReady(true);},[]);
  useEffect(()=>{const syncOrg=()=>setOrg(getActiveOrganizationId());window.addEventListener("onecore:organization-change",syncOrg);return()=>window.removeEventListener("onecore:organization-change",syncOrg);},[]);
  const account=useQuery({queryKey:["site-auth-user"],queryFn:api.me,enabled:ready&&!!token,retry:false,staleTime:20_000});
  const organizations=useQuery({queryKey:["site-auth-organizations"],queryFn:api.organizations,enabled:ready&&!!token&&!org,retry:false});
  useEffect(()=>{if(!org&&organizations.data?.length){const first=String(organizations.data[0].id);setActiveOrganizationId(first);setOrg(first);}},[org,organizations.data]);
  useEffect(()=>{if(token&&account.error instanceof ApiError&&(account.error.status===401||account.error.status===403)){api.logout();setToken(null);setOrg(null);}},[token,account.error]);
  const role=account.data?.platform_role??"";
  const admin=isAdmin(role);
  const rootAdmin=["root_superadmin","platform_admin"].includes(role.toLowerCase());
  const access=useQuery({queryKey:["site-workspace-access",org],queryFn:()=>apiRequest<{modules:string[]}>("/workspace/access"),enabled:ready&&!!token&&!!org&&account.isSuccess&&!admin,retry:false,staleTime:20_000});
  const authenticated=!!token&&account.isSuccess;
  const allowed=access.data?.modules??[];
  const links=admin
    ? rootAdmin?[{label:"Dashboard",href:"/superadmin"},...adminSections.map(([key,label])=>({label,href:`/superadmin#${key}`}))]:[{label:"Platform notices",href:"/superadmin#notices"}]
    : [{label:"Dashboard",href:"/app"},...modules.filter(([key])=>allowed.includes(key)).map(([key,label])=>({label,href:key==="support"?"/support":`/app/${key}`}))];
  const signOut=()=>{api.logout();setToken(null);setOpen(false);window.location.assign("/");};

  return <header className="sticky top-0 z-40 border-b bg-background/95 backdrop-blur">
    <div className="container-page flex min-h-16 items-center gap-3 py-2">
      <Logo/>
      {authenticated?<nav aria-label="Workspace features" className="ml-3 hidden min-w-0 flex-1 items-center gap-1 overflow-x-auto lg:flex">
        {links.map(item=><a key={item.label} href={item.href} className={linkClass+" whitespace-nowrap"}>{item.label}</a>)}
      </nav>:ready&&!token?<nav aria-label="Main" className="ml-3 hidden items-center xl:flex">
        {primaryNav.map(item=><Link key={item.to} to={item.to} className={linkClass}>{item.label}</Link>)}
        <DropdownMenu><DropdownMenuTrigger className={linkClass}>Company</DropdownMenuTrigger><DropdownMenuContent align="start">{companyNav.map(item=><DropdownMenuItem key={item.to} asChild><Link to={item.to}>{item.label}</Link></DropdownMenuItem>)}</DropdownMenuContent></DropdownMenu>
      </nav>:null}
      <div className="ml-auto flex shrink-0 items-center gap-2">
        {authenticated?<><span className="hidden max-w-36 truncate text-xs text-muted-foreground md:inline">{account.data.full_name||account.data.email}</span><Button variant="ghost" size="sm" onClick={signOut}><LogOut className="mr-2 size-4"/>Log out</Button></>
        :ready&&!token?<><ThemeToggle/><Button variant="ghost" asChild><Link to="/login">Login</Link></Button><Button variant="hero" asChild><Link to="/register">Get Started</Link></Button></>
        :<span role="status" className="text-xs text-muted-foreground">Verifying session…</span>}
        <Sheet open={open} onOpenChange={setOpen}>
          <SheetTrigger asChild><Button variant="ghost" size="icon" className="xl:hidden" aria-label="Open navigation"><Menu/></Button></SheetTrigger>
          <SheetContent side="right" className="w-full max-w-sm overflow-y-auto">
            <SheetHeader><SheetTitle className="text-left"><Logo/></SheetTitle></SheetHeader>
            <nav aria-label="Mobile navigation" className="mt-6 flex flex-col gap-1 px-2 pb-8">
              {authenticated?links.map(item=><a key={item.label} href={item.href} onClick={()=>setOpen(false)} className="rounded-md px-3 py-3 text-base font-medium hover:bg-muted">{item.label}</a>)
              :ready&&!token?<>{primaryNav.map(item=><Link key={item.to} to={item.to} onClick={()=>setOpen(false)} className="rounded-md px-3 py-3 text-base font-medium hover:bg-muted">{item.label}</Link>)}{companyNav.map(item=><Link key={item.to} to={item.to} onClick={()=>setOpen(false)} className="rounded-md px-3 py-3 text-base font-medium hover:bg-muted">{item.label}</Link>)}<div className="mt-5 grid grid-cols-2 gap-2"><Button variant="outline" asChild><Link to="/login">Login</Link></Button><Button variant="hero" asChild><Link to="/register">Get Started</Link></Button></div></>
              :<p className="px-3 py-2 text-sm text-muted-foreground">Verifying your session…</p>}
              {authenticated&&<Button variant="outline" className="mt-4" onClick={signOut}><LogOut className="mr-2 size-4"/>Log out</Button>}
            </nav>
          </SheetContent>
        </Sheet>
      </div>
    </div>
    {authenticated&&!admin&&access.isPending&&<div className="container-page pb-2 text-xs text-muted-foreground">Loading features granted to your role…</div>}
    {authenticated&&!admin&&access.isError&&<div className="container-page pb-2 text-xs text-destructive">Feature permissions could not be verified. Your modules remain hidden.</div>}
    {authenticated&&admin&&<div className="container-page pb-2 text-xs text-muted-foreground"><ShieldCheck className="mr-1 inline size-3"/>Platform administration</div>}
  </header>;
}
