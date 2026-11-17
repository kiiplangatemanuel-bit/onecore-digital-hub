import { useEffect, useMemo, useState } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, Building2, RefreshCw, ShieldAlert, Users, CreditCard, FileText, Package, Bell, CheckCircle2, XCircle, LayoutDashboard, Search } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section, EmptyNotice } from "@/components/site/blocks";
import { api, apiRequest, describeApiError, getAccessToken } from "@/lib/api";
import { pageHead } from "@/lib/site";
import { toast } from "sonner";

type Tab = "overview"|"organizations"|"users"|"roles"|"subscriptions"|"payments"|"plans"|"notices"|"audit"|"ai";
type Row = Record<string,unknown>;
const tabs: {id:Tab;label:string}[] = [
  {id:"overview",label:"Overview"},{id:"organizations",label:"Organizations"},{id:"users",label:"Users"},{id:"roles",label:"Platform roles"},
  {id:"subscriptions",label:"Subscriptions"},{id:"payments",label:"Payments"},{id:"plans",label:"Plans"},
  {id:"notices",label:"Notices"},{id:"audit",label:"Audit log"},{id:"ai",label:"OneCore AI"}
];
export const Route = createFileRoute("/superadmin")({
  head: () => pageHead({ title: "Platform administration", description: "Restricted OneCore platform administration.", path: "/superadmin", noindex: true }),
  component: Superadmin,
});

export function Superadmin() {
  const token = getAccessToken();
  const qc = useQueryClient();
  const [tab,setTab]=useState<Tab>("overview");
  const [reason,setReason]=useState("Administrative action approved");
  const [plan,setPlan]=useState({code:"starter-monthly",name:"Starter",description:"",amount:"0",currency:"KES",interval:"monthly",entitlements:"{}"});
  const [notice,setNotice]=useState({title:"",message:"",severity:"info"});
  const [paymentNote,setPaymentNote]=useState("Settlement confirmed against provider statement");
  const [organizationSearch,setOrganizationSearch]=useState("");
  const [selectedOrganizationId,setSelectedOrganizationId]=useState<number|null>(null);
  const [aiQuestion,setAiQuestion]=useState("");
  const [aiAnswer,setAiAnswer]=useState("");

  const me=useQuery({queryKey:["current-user"],queryFn:api.me,enabled:!!token,retry:false});
  const role=me.data?.platform_role??"";
  const isRootSuperadmin=role==="root_superadmin";
  const isPlatformAdmin=role==="platform_admin";
  const visibleTabs=useMemo(()=>isRootSuperadmin?tabs:isPlatformAdmin?tabs.filter(item=>item.id!=="ai"):role==="cms_admin"?tabs.filter(item=>item.id==="notices"):[],[role,isRootSuperadmin,isPlatformAdmin]);
  useEffect(()=>{if(role==="cms_admin"){if(tab!=="notices")setTab("notices");return;}if(visibleTabs.length&&!visibleTabs.some(item=>item.id===tab))setTab(visibleTabs[0].id);},[role,tab,visibleTabs]);
  useEffect(()=>{const requested=new URLSearchParams(window.location.search).get("tab");if(requested&&tabs.some(item=>item.id===requested))setTab(requested as Tab);},[]);
  const overview=useQuery({queryKey:["superadmin-overview"],queryFn:()=>apiRequest<Row>("/admin/platform/overview"),enabled:!!token&&(isRootSuperadmin||isPlatformAdmin),retry:false});
  const organizations=useQuery({queryKey:["superadmin-organizations",organizationSearch],queryFn:()=>apiRequest<Row[]>(`/admin/platform/organizations?q=${encodeURIComponent(organizationSearch.trim())}&limit=200`),enabled:!!token&&tab==="organizations",retry:false});
  const organizationProfile=useQuery({queryKey:["superadmin-organization-profile",selectedOrganizationId],queryFn:()=>apiRequest<Row>(`/admin/platform/organizations/${selectedOrganizationId}`),enabled:!!token&&tab==="organizations"&&selectedOrganizationId!==null,retry:false});
  const users=useQuery({queryKey:["superadmin-users"],queryFn:()=>apiRequest<Row[]>("/admin/platform/users"),enabled:!!token&&(tab==="users"||tab==="roles"),retry:false});
  const roles=useQuery({queryKey:["superadmin-roles"],queryFn:()=>apiRequest<Row[]>("/admin/platform/roles"),enabled:!!token&&tab==="roles",retry:false});
  const subscriptions=useQuery({queryKey:["superadmin-subscriptions"],queryFn:()=>apiRequest<Row[]>("/admin/platform/subscriptions"),enabled:!!token&&tab==="subscriptions",retry:false});
  const payments=useQuery({queryKey:["superadmin-payments"],queryFn:()=>apiRequest<Row[]>("/admin/platform/subscription-payments?status=pending_verification"),enabled:!!token&&tab==="payments",retry:false});
  const plans=useQuery({queryKey:["superadmin-plans"],queryFn:()=>apiRequest<Row[]>("/admin/platform/subscription-plans"),enabled:!!token&&tab==="plans",retry:false});
  const notices=useQuery({queryKey:["superadmin-notices"],queryFn:()=>apiRequest<Row[]>("/admin/notices"),enabled:!!token&&tab==="notices",retry:false});
  const audit=useQuery({queryKey:["superadmin-audit"],queryFn:()=>apiRequest<Row[]>("/admin/platform/audit?limit=200"),enabled:!!token&&tab==="audit",retry:false});
  const aiOverview=useQuery({queryKey:["superadmin-ai-overview"],queryFn:()=>apiRequest<Row>("/ai-platform/admin/overview"),enabled:!!token&&tab==="ai"&&isRootSuperadmin,retry:false});
  const aiUsageRows={...aiOverview,data:Array.isArray(aiOverview.data?.organizations)?aiOverview.data.organizations as Row[]:[]};
  const aiAssistant=useMutation({
    mutationFn:()=>apiRequest<{answer:string}>("/ai-platform/admin/assistant",{method:"POST",body:{question:aiQuestion}}),
    onSuccess:(result)=>setAiAnswer(result.answer),
    onError:(error)=>toast.error(describeApiError(error)),
  });
  const aiProviderTest=useMutation({
    mutationFn:()=>apiRequest<{providers:Array<{name:string;model:string;status:string;error_type?:string}>}>("/ai-platform/providers/test",{method:"POST"}),
    onSuccess:(result)=>{toast.success("AI provider connectivity test completed");setAiAnswer(result.providers.map(p=>p.name+" ("+p.model+"): "+p.status+(p.error_type?" — "+p.error_type:"")).join("\\n"));},
    onError:(error)=>toast.error(describeApiError(error)),
  });
  const aiAnomalies=Array.isArray(aiOverview.data?.anomalies)?aiOverview.data.anomalies as Row[]:[];
  const aiJobs=aiOverview.data?.agent_jobs as Row|undefined;
  const aiActivity=aiOverview.data?.platform_activity as Row|undefined;
  const busy=overview.isFetching||organizations.isFetching||users.isFetching||roles.isFetching||subscriptions.isFetching||payments.isFetching||plans.isFetching||notices.isFetching||audit.isFetching||aiOverview.isFetching;
  async function refresh(){await qc.invalidateQueries({queryKey:["superadmin"]});await Promise.all(["superadmin-overview","superadmin-organizations","superadmin-users","superadmin-roles","superadmin-subscriptions","superadmin-payments","superadmin-plans","superadmin-notices","superadmin-audit","superadmin-ai-overview"].map(queryKey=>qc.invalidateQueries({queryKey:[queryKey]})));}
  async function setStatus(kind:"organizations"|"users",row:Row){
    const id=Number(row.id);const isActive=Boolean(row.is_active);
    if(!window.confirm(`${isActive?"Suspend":"Reactivate"} ${kind==="users"?String(row.email):String(row.name)}?`))return;
    try{await apiRequest(`/admin/platform/${kind}/${id}/status`,{method:"PATCH",body:{is_active:!isActive,reason:reason.trim()||"Administrative action"}});toast.success("Platform record updated");await refresh();}
    catch(error){toast.error(describeApiError(error));}
  }
  async function changePlatformRole(id:number,platform_role:string){
    if(!window.confirm("Change this user's platform role? Their existing sessions will be invalidated and privileged roles require MFA enrollment or verification."))return;
    try{
      await apiRequest(`/admin/platform/users/${id}/role`,{method:"PATCH",body:{platform_role,reason:reason.trim()||"Approved platform role change"}});
      toast.success("Platform role updated. The user must sign in again.");
      await refresh();
    }catch(error){toast.error(describeApiError(error));}
  }

  async function reviewPayment(id:number,decision:"verified"|"rejected"){
    try{await apiRequest(`/admin/platform/subscription-payments/${id}/review`,{method:"POST",body:{decision,note:paymentNote}});toast.success("Payment review recorded");await refresh();}
    catch(error){toast.error(describeApiError(error));}
  }
  async function createPlan(event:React.FormEvent<HTMLFormElement>){
    event.preventDefault();
    try{const entitlements=JSON.parse(plan.entitlements);await apiRequest("/admin/platform/subscription-plans",{method:"POST",body:{...plan,amount:plan.amount,currency:plan.currency,entitlements,is_active:true}});toast.success("Subscription plan created");await refresh();}
    catch(error){toast.error(error instanceof SyntaxError?"Entitlements must be valid JSON":describeApiError(error));}
  }
  async function createNotice(event:React.FormEvent<HTMLFormElement>){
    event.preventDefault();
    try{
      await apiRequest("/admin/notices",{method:"POST",body:{...notice,audience:{}}});
      toast.success("Notice draft saved. A different authorized administrator must publish it.");
      setNotice({title:"",message:"",severity:"info"});
      await refresh();
    }catch(error){toast.error(describeApiError(error));}
  }
  async function publishNotice(id:number){
    try{await apiRequest(`/admin/notices/${id}/publish`,{method:"POST"});toast.success("Notice published");await refresh();}
    catch(error){toast.error(describeApiError(error));}
  }

  return <SiteLayout>
    <PageHero eyebrow="Restricted administration" title="Superadmin command centre" intro="A secure operations workspace for organizations, users, subscriptions, payments, platform notices and audit." />
    <Section>
      {!token?<EmptyNotice title="Administrator sign-in required" body="Sign in with an authorized platform administrator account. Customer accounts cannot access this area. The administrator sign-in address is intentionally not linked from the workspace."/>:
      me.isPending?<div className="rounded-xl border bg-card p-6 text-sm text-muted-foreground">Verifying your privileged account…</div>:
      me.isError||visibleTabs.length===0?<div role="alert" className="rounded-xl border border-destructive/30 bg-card p-6"><div className="flex items-center gap-2 font-semibold"><ShieldAlert className="size-5 text-destructive"/> Access denied</div><p className="mt-2 text-sm text-muted-foreground">This account does not have a platform operations workspace enabled. Contact the Root Superadmin if access is required.</p></div>:
      tab==="overview"&&overview.isPending?<div className="rounded-xl border bg-card p-6 text-sm text-muted-foreground">Loading platform analytics…</div>:
      tab==="overview"&&overview.isError?<div role="alert" className="rounded-xl border border-destructive/30 bg-card p-6"><div className="flex items-center gap-2 font-semibold"><ShieldAlert className="size-5 text-destructive"/> Access denied or API unavailable</div><p className="mt-2 text-sm text-muted-foreground">{describeApiError(overview.error)}</p><p className="mt-2 text-xs text-muted-foreground">Backend platform role and MFA requirements determine access. Hiding this URL is not a security control.</p></div>:
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3"><p className="text-sm text-muted-foreground">Live platform database · privileged operations are audited</p><Button variant="outline" onClick={refresh} disabled={busy}><RefreshCw className={busy?"mr-2 size-4 animate-spin":"mr-2 size-4"}/> Refresh data</Button></div>
        <nav className="grid grid-cols-2 gap-2 rounded-2xl border bg-card p-3 shadow-sm sm:grid-cols-3 xl:grid-cols-10" aria-label="Platform administration sections">{visibleTabs.map(item=><button key={item.id} onClick={()=>setTab(item.id)} className={"flex min-h-11 items-center justify-center rounded-xl border px-3 py-2 text-sm font-medium transition-colors "+(tab===item.id?"border-primary bg-primary text-primary-foreground shadow-sm":"bg-background text-muted-foreground hover:bg-muted hover:text-foreground")}>{item.label}</button>)}</nav>
        {tab==="overview"&&<div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <Metric icon={<Users className="size-5"/>} label="Users" value={overview.data.users}/>
          <Metric icon={<Building2 className="size-5"/>} label="Organizations" value={overview.data.organizations}/>
          <Metric icon={<CreditCard className="size-5"/>} label="Active subscriptions" value={overview.data.active_subscriptions}/>
          <Metric icon={<Activity className="size-5"/>} label="Pending payment reviews" value={overview.data.pending_subscription_payments}/>
          <Metric icon={<CheckCircle2 className="size-5"/>} label="Active users" value={overview.data.active_users}/>
          <Metric icon={<Building2 className="size-5"/>} label="Active organizations" value={overview.data.active_organizations}/>
          <Metric icon={<Users className="size-5"/>} label="Active memberships" value={overview.data.memberships}/>
          <Metric icon={<FileText className="size-5"/>} label="Today's audit events" value={overview.data.recent_audit_events}/>
        </div>}
        {tab==="organizations"&&<div className="space-y-5">
          <div className="rounded-2xl border bg-card p-4 shadow-sm sm:p-5">
            <div className="flex flex-wrap items-start justify-between gap-3"><div><h2 className="font-semibold">Organization directory</h2><p className="mt-1 text-sm text-muted-foreground">Search organizations by name or unique slug. Select a record to inspect its profile, owner, branches and memberships.</p></div><span className="rounded-full bg-muted px-3 py-1 text-xs text-muted-foreground">{organizations.data?.length??0} shown</span></div>
            <label className="relative mt-4 block"><span className="sr-only">Search organizations</span><Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground"/><input value={organizationSearch} onChange={e=>setOrganizationSearch(e.target.value)} placeholder="Search organization name or slug…" className="h-11 w-full rounded-xl border bg-background pl-10 pr-3 text-sm outline-none transition focus:border-primary focus:ring-2 focus:ring-primary/15"/></label>
          </div>
          <div className="overflow-hidden rounded-2xl border bg-card shadow-sm">
            <div className="flex items-center justify-between border-b px-4 py-3"><h3 className="text-sm font-semibold">Organizations</h3><Button size="sm" variant="outline" onClick={()=>organizations.refetch()} disabled={organizations.isFetching}><RefreshCw className={organizations.isFetching?"mr-2 size-3.5 animate-spin":"mr-2 size-3.5"}/>Refresh</Button></div>
            {organizations.isPending?<div className="space-y-3 p-5"><div className="h-4 w-40 animate-pulse rounded bg-muted"/><div className="h-12 animate-pulse rounded-lg bg-muted"/><div className="h-12 animate-pulse rounded-lg bg-muted"/></div>:organizations.isError?<div role="alert" className="p-6"><p className="font-medium text-destructive">Organizations could not be loaded</p><p className="mt-1 text-sm text-muted-foreground">{describeApiError(organizations.error)}</p><Button className="mt-3" size="sm" variant="outline" onClick={()=>organizations.refetch()}>Try again</Button></div>:!organizations.data?.length?<div className="p-8 text-center"><Building2 className="mx-auto size-8 text-muted-foreground"/><p className="mt-2 font-medium">{organizationSearch?"No matching organizations":"No organizations yet"}</p><p className="mt-1 text-sm text-muted-foreground">{organizationSearch?"Try a different organization name or slug.":"New customer organizations will appear here after onboarding."}</p></div>:<div className="overflow-x-auto"><table className="w-full min-w-[760px] text-left text-sm"><thead className="bg-muted/50 text-xs uppercase tracking-wide text-muted-foreground"><tr>{["Organization","Slug","Industry","Members","Status",""].map((label,index)=><th key={index} className="px-4 py-3 font-semibold">{label}</th>)}</tr></thead><tbody>{organizations.data.map(row=><tr key={String(row.id)} className={"border-t transition-colors hover:bg-muted/30 "+(selectedOrganizationId===Number(row.id)?"bg-primary/5":"")}><td className="px-4 py-3"><button onClick={()=>setSelectedOrganizationId(Number(row.id))} className="text-left font-semibold text-primary hover:underline">{String(row.name??"Unnamed organization")}</button><p className="mt-0.5 text-xs text-muted-foreground">ID {String(row.id)}</p></td><td className="px-4 py-3 font-mono text-xs">{String(row.slug??"—")}</td><td className="px-4 py-3">{String(row.industry??"—")}</td><td className="px-4 py-3 tabular-nums">{String(row.member_count??0)}</td><td className="px-4 py-3"><span className={"rounded-full px-2.5 py-1 text-xs font-medium "+(row.is_active?"bg-emerald-500/10 text-emerald-700":"bg-muted text-muted-foreground")}>{row.is_active?"Active":"Suspended"}</span></td><td className="px-4 py-3"><div className="flex gap-2"><Button size="sm" variant="outline" onClick={()=>setSelectedOrganizationId(Number(row.id))}>Profile</Button><Button size="sm" variant="outline" onClick={()=>setStatus("organizations",row)}>{row.is_active?"Suspend":"Reactivate"}</Button></div></td></tr>)}</tbody></table></div>}
          </div>
          {selectedOrganizationId!==null&&<div className="space-y-4 rounded-2xl border bg-card p-4 shadow-sm sm:p-6">
            <div className="flex flex-wrap items-start justify-between gap-3"><div><p className="text-xs font-semibold uppercase tracking-wider text-primary">Organization profile</p><h3 className="mt-1 text-xl font-semibold">{String(organizationProfile.data?.name??"Loading organization…")}</h3><p className="text-sm text-muted-foreground">Detailed tenant administration view</p></div><Button size="sm" variant="outline" onClick={()=>setSelectedOrganizationId(null)}>Close profile</Button></div>
            {organizationProfile.isPending?<div className="grid gap-3 sm:grid-cols-2"><div className="h-24 animate-pulse rounded-xl bg-muted"/><div className="h-24 animate-pulse rounded-xl bg-muted"/></div>:organizationProfile.isError?<div role="alert" className="rounded-xl border border-destructive/20 p-4"><p className="font-medium text-destructive">Could not load organization profile</p><p className="mt-1 text-sm text-muted-foreground">{describeApiError(organizationProfile.error)}</p><Button className="mt-3" size="sm" variant="outline" onClick={()=>organizationProfile.refetch()}>Retry</Button></div>:organizationProfile.data&&<div className="space-y-5">
              <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">{[["Organization ID",organizationProfile.data.id],["Slug",organizationProfile.data.slug],["Industry",organizationProfile.data.industry],["Country / Currency",String(organizationProfile.data.country??"—")+" / "+String(organizationProfile.data.currency??"—")],["Timezone",organizationProfile.data.timezone],["Created",organizationProfile.data.created_at],["Active members",organizationProfile.data.member_count],["Tenant status",organizationProfile.data.is_active?"Active":"Suspended"]].map(([label,value])=><div key={String(label)} className="rounded-xl border bg-background p-3"><p className="text-xs text-muted-foreground">{label}</p><p className="mt-1 break-words text-sm font-semibold">{String(value??"—")}</p></div>)}</div>
              <div className="rounded-xl border p-4"><h4 className="font-semibold">Organization owner</h4>{organizationProfile.data.owner?<div className="mt-2 text-sm"><p className="font-medium">{String((organizationProfile.data.owner as Row).full_name??"—")}</p><p className="text-muted-foreground">{String((organizationProfile.data.owner as Row).email??"—")}</p><p className="mt-1 text-xs text-muted-foreground">{(organizationProfile.data.owner as Row).is_active?"Account active":"Account inactive"}</p></div>:<p className="mt-2 text-sm text-muted-foreground">No owner account is currently assigned.</p>}</div>
              <div><h4 className="font-semibold">Branches <span className="text-xs font-normal text-muted-foreground">({Array.isArray(organizationProfile.data.branches)?organizationProfile.data.branches.length:0})</span></h4>{Array.isArray(organizationProfile.data.branches)&&organizationProfile.data.branches.length>0?<div className="mt-2 grid gap-2 md:grid-cols-2">{(organizationProfile.data.branches as Row[]).map(branch=><div key={String(branch.id)} className="rounded-xl border p-3"><p className="font-medium">{String(branch.name)}</p><p className="text-xs text-muted-foreground">{String(branch.code)} · {String(branch.address||"No address")}</p><p className="mt-1 text-xs">{branch.is_active?"Active":"Inactive"}</p></div>)}</div>:<p className="mt-2 rounded-xl bg-muted/40 p-4 text-sm text-muted-foreground">No branches registered for this organization.</p>}</div>
              <div><h4 className="font-semibold">Organization members <span className="text-xs font-normal text-muted-foreground">({Array.isArray(organizationProfile.data.members)?organizationProfile.data.members.length:0}{organizationProfile.data.member_count_truncated?" · first 100 shown":""})</span></h4>{Array.isArray(organizationProfile.data.members)&&organizationProfile.data.members.length>0?<div className="mt-2 overflow-x-auto rounded-xl border"><table className="w-full min-w-[600px] text-left text-sm"><thead className="bg-muted/50"><tr>{["Member","Role","Branch scope","Status"].map(x=><th key={x} className="px-3 py-2.5 text-xs font-semibold">{x}</th>)}</tr></thead><tbody>{(organizationProfile.data.members as Row[]).map(member=><tr key={String(member.id)} className="border-t"><td className="px-3 py-3"><p className="font-medium">{String(member.full_name??"—")}</p><p className="text-xs text-muted-foreground">{String(member.email)}</p></td><td className="px-3 py-3">{String(member.role)}</td><td className="px-3 py-3 font-mono text-xs">{String(member.branch_scope)}</td><td className="px-3 py-3">{member.is_active?"Active":"Inactive"}</td></tr>)}</tbody></table></div>:<p className="mt-2 rounded-xl bg-muted/40 p-4 text-sm text-muted-foreground">No memberships found.</p>}</div>
              <div className="grid gap-4 xl:grid-cols-2">
                <section className="rounded-xl border p-4"><h4 className="font-semibold">Organization administrators</h4>{Array.isArray(organizationProfile.data.administrators)&&organizationProfile.data.administrators.length>0?<div className="mt-3 space-y-2">{(organizationProfile.data.administrators as Row[]).map(admin=><div key={String(admin.user_id)} className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-muted/40 p-3"><div><p className="text-sm font-medium">{String(admin.full_name??"—")}</p><p className="text-xs text-muted-foreground">{String(admin.email)}</p></div><span className="rounded-full border px-2 py-1 text-xs">{String(admin.role)}</span></div>)}</div>:<p className="mt-2 text-sm text-muted-foreground">No active administrators assigned.</p>}</section>
                <section className="rounded-xl border p-4"><h4 className="font-semibold">Current subscription</h4>{organizationProfile.data.subscription?<div className="mt-3 grid grid-cols-2 gap-3 text-sm">{Object.entries({Plan:((organizationProfile.data.subscription as Row).plan_name),Status:((organizationProfile.data.subscription as Row).status),Amount:String((organizationProfile.data.subscription as Row).amount)+" "+String((organizationProfile.data.subscription as Row).currency),Interval:((organizationProfile.data.subscription as Row).billing_interval), "Starts":((organizationProfile.data.subscription as Row).starts_at),"Ends":((organizationProfile.data.subscription as Row).ends_at),"Auto renew":((organizationProfile.data.subscription as Row).auto_renew?"Yes":"No")}).map(([label,value])=><div key={label}><p className="text-xs text-muted-foreground">{label}</p><p className="mt-1 break-words font-medium">{String(value??"—")}</p></div>)}</div>:<p className="mt-2 text-sm text-muted-foreground">No subscription record found.</p>}</section>
              </div>
              <section className="rounded-xl border p-4"><h4 className="font-semibold">Subscription payments</h4>{Array.isArray(organizationProfile.data.payments)&&organizationProfile.data.payments.length>0?<div className="mt-3 overflow-x-auto"><table className="w-full min-w-[650px] text-left text-sm"><thead className="bg-muted/50"><tr>{["Date","Amount","Method","Reference","Status"].map(x=><th key={x} className="px-3 py-2 text-xs font-semibold">{x}</th>)}</tr></thead><tbody>{(organizationProfile.data.payments as Row[]).map(payment=><tr key={String(payment.id)} className="border-t"><td className="px-3 py-2">{String(payment.created_at)}</td><td className="px-3 py-2">{String(payment.amount)} {String(payment.currency)}</td><td className="px-3 py-2">{String(payment.method)}</td><td className="px-3 py-2 font-mono text-xs">{String(payment.reference||"—")}</td><td className="px-3 py-2">{String(payment.status)}</td></tr>)}</tbody></table></div>:<p className="mt-2 text-sm text-muted-foreground">No payment history found.</p>}</section>
              <div className="grid gap-4 xl:grid-cols-2">
                <section className="rounded-xl border p-4"><h4 className="font-semibold">Enabled products and modules</h4>{Array.isArray(organizationProfile.data.modules)&&organizationProfile.data.modules.length>0?<div className="mt-3 space-y-2">{(organizationProfile.data.modules as Row[]).map(module=><div key={String(module.module_key)} className="flex items-center justify-between gap-3 rounded-lg bg-muted/40 p-3"><div><p className="text-sm font-medium">{String(module.name)}</p><p className="text-xs text-muted-foreground">{String(module.product_name??"Product unavailable")} · {String(module.module_key)}</p></div><span className={"rounded-full px-2 py-1 text-xs "+(module.enabled?"bg-emerald-500/10 text-emerald-700":"bg-muted text-muted-foreground")}>{module.enabled?"Enabled":"Not entitled"}</span></div>)}</div>:<p className="mt-2 text-sm text-muted-foreground">No modules are currently catalogued.</p>}</section>
                <section className="rounded-xl border p-4"><h4 className="font-semibold">Effective entitlements</h4>{Array.isArray(organizationProfile.data.effective_entitlements)&&organizationProfile.data.effective_entitlements.length>0?<div className="mt-3 space-y-2">{(organizationProfile.data.effective_entitlements as Row[]).map(item=><div key={String(item.key)} className="flex items-center justify-between gap-3 border-b pb-2 last:border-0"><div><p className="text-sm font-medium">{String(item.key)}</p><p className="text-xs text-muted-foreground">Source: {String(item.source)}{item.limit!==null&&item.limit!==undefined?" · Limit "+String(item.limit):""}</p></div><span className="text-xs font-semibold">{item.enabled?"Granted":"Not granted"}</span></div>)}</div>:<p className="mt-2 text-sm text-muted-foreground">No effective entitlements are configured.</p>}</section>
              </div>
              <section className="rounded-xl border p-4"><h4 className="font-semibold">Organization activity and audit history</h4>{Array.isArray(organizationProfile.data.activity)&&organizationProfile.data.activity.length>0?<div className="mt-3 space-y-3">{(organizationProfile.data.activity as Row[]).map(event=><div key={String(event.id)} className="border-l-2 border-primary/30 pl-3"><div className="flex flex-wrap justify-between gap-2"><p className="text-sm font-medium">{String(event.action)}</p><time className="text-xs text-muted-foreground">{String(event.created_at)}</time></div><p className="mt-0.5 text-xs text-muted-foreground">{String(event.resource_type)} · {String(event.resource_id)} · Actor #{String(event.actor_user_id??"system")}</p>{Boolean(event.detail)&&<p className="mt-1 break-words text-xs text-muted-foreground">{String(event.detail)}</p>}</div>)}</div>:<p className="mt-2 text-sm text-muted-foreground">No organization-scoped audit events recorded.</p>}</section>
            </div>}
          </div>}
        </div>}
        {tab==="users"&&<><div className="rounded-lg border bg-card p-3"><label className="text-sm">Reason for status changes<input value={reason} onChange={e=>setReason(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label></div><DataPanel title="Platform user accounts" query={users} columns={["id","email","full_name","platform_role","organization_count","is_active"]} action={(row)=><Button size="sm" variant="outline" onClick={()=>setStatus("users",row)}>{row.is_active?"Suspend":"Reactivate"}</Button>}/></>}
        {tab==="roles"&&<div className="space-y-5">
          <div className="rounded-xl border bg-card p-5">
            <h2 className="font-semibold">Privileged platform role catalogue</h2>
            {roles.isPending?<p className="mt-3 text-sm text-muted-foreground">Loading supported roles…</p>:roles.isError?<p role="alert" className="mt-3 text-sm text-destructive">{describeApiError(roles.error)}</p>:<div className="mt-4 grid gap-3 md:grid-cols-2">{roles.data.map(role=><div key={String(role.code)} className="rounded-lg border p-4"><p className="font-semibold">{String(role.name)}</p><p className="mt-1 text-xs font-mono text-muted-foreground">{String(role.code)}</p><p className="mt-2 text-sm text-muted-foreground">{String(role.scope)}</p><p className="mt-2 text-xs text-primary">MFA required</p><p className="mt-1 text-xs text-muted-foreground">{role.assignable===true?"Available for assignment":"Not enabled for assignment"}</p></div>)}</div>}
          </div>
          <div className="rounded-lg border bg-card p-3"><p className="text-sm">Role changes require Root Superadmin approval and a reason. Changing a role increments the account authentication version, invalidating existing access tokens.</p><label className="mt-3 block text-sm">Reason for role change<input value={reason} onChange={e=>setReason(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label></div>
          <DataPanel title="Assign platform roles" query={users} columns={["id","email","full_name","platform_role","is_active"]} action={me.data?.platform_role==="root_superadmin"?(row)=><UserRoleAction row={row} roles={roles.data??[]} onSave={(value)=>changePlatformRole(Number(row.id),value)}/>:undefined}/>
          {me.data?.platform_role!=="root_superadmin"&&<p className="text-sm text-muted-foreground">Role assignment is restricted to Root Superadmin. Your current platform role is read-only here.</p>}
        </div>}
        {tab==="subscriptions"&&<DataPanel title="Customer subscriptions" query={subscriptions} columns={["id","organization_id","organization","plan","status","starts_at","ends_at"]}/>}
        {tab==="payments"&&<><div className="rounded-lg border bg-card p-3"><label className="text-sm">Payment review note<input value={paymentNote} onChange={e=>setPaymentNote(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label></div><DataPanel title="Payments awaiting verification" query={payments} columns={["id","organization_id","subscription_id","amount","currency","method","external_reference","created_at"]} action={(row)=><div className="flex gap-2"><Button size="sm" onClick={()=>reviewPayment(Number(row.id),"verified")}><CheckCircle2 className="mr-1 size-4"/> Verify</Button><Button size="sm" variant="destructive" onClick={()=>reviewPayment(Number(row.id),"rejected")}><XCircle className="mr-1 size-4"/> Reject</Button></div>}/></>}
        {tab==="plans"&&<div className="space-y-5"><DataPanel title="Subscription plans" query={plans} columns={["id","code","name","amount","currency","interval","is_active"]}/><form onSubmit={createPlan} className="space-y-3 rounded-xl border bg-card p-5"><h2 className="font-semibold">Create subscription plan</h2><div className="grid gap-3 sm:grid-cols-2"><Field label="Plan code" value={plan.code} onChange={v=>setPlan({...plan,code:v})}/><Field label="Name" value={plan.name} onChange={v=>setPlan({...plan,name:v})}/><Field label="Amount" value={plan.amount} onChange={v=>setPlan({...plan,amount:v})} type="number"/><Field label="Currency" value={plan.currency} onChange={v=>setPlan({...plan,currency:v.toUpperCase()})}/><label className="text-sm">Billing interval<select value={plan.interval} onChange={e=>setPlan({...plan,interval:e.target.value})} className="mt-1 h-10 w-full rounded-md border bg-background px-3"><option value="monthly">Monthly</option><option value="yearly">Yearly</option></select></label></div><label className="block text-sm">Description<input value={plan.description} onChange={e=>setPlan({...plan,description:e.target.value})} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label><label className="block text-sm">Entitlements JSON<textarea rows={4} value={plan.entitlements} onChange={e=>setPlan({...plan,entitlements:e.target.value})} className="mt-1 w-full rounded-md border bg-background p-3 font-mono text-xs"/></label><Button type="submit"><Package className="mr-2 size-4"/> Create plan</Button></form></div>}
        {tab==="notices"&&<div className="space-y-5"><DataPanel title="Platform notice drafts and publication history" query={notices} columns={["id","title","severity","status","created_by","approved_by","created_at"]} action={(row)=>row.status==="draft"?(Number(row.created_by)===Number(me.data?.id)?<span className="text-xs text-muted-foreground">Awaiting a second approver</span>:<Button size="sm" onClick={()=>publishNotice(Number(row.id))}>Approve and publish</Button>):undefined}/><form onSubmit={createNotice} className="space-y-3 rounded-xl border bg-card p-5"><div className="flex items-center gap-2"><Bell className="size-5 text-primary"/><h2 className="font-semibold">Create platform notice draft</h2></div><Field label="Title" value={notice.title} onChange={v=>setNotice({...notice,title:v})}/><label className="block text-sm">Message<textarea required minLength={1} maxLength={5000} rows={5} value={notice.message} onChange={e=>setNotice({...notice,message:e.target.value})} className="mt-1 w-full rounded-md border bg-background p-3"/></label><label className="block text-sm">Severity<select value={notice.severity} onChange={e=>setNotice({...notice,severity:e.target.value})} className="mt-1 h-10 w-full rounded-md border bg-background px-3"><option value="info">Information</option><option value="success">Success</option><option value="warning">Warning</option><option value="critical">Critical</option></select></label><Button type="submit">Save notice draft</Button></form></div>}
        {tab==="audit"&&<DataPanel title="Platform audit log" query={audit} columns={["id","organization_id","actor_user_id","action","resource_type","resource_id","detail","created_at"]}/>}
         {tab==="ai"&&<div className="space-y-5">
           {aiOverview.isError?<div role="alert" className="rounded-xl border border-destructive/30 bg-card p-5 text-sm text-destructive">{describeApiError(aiOverview.error)}</div>:
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
              <div className="rounded-xl border bg-card p-5"><p className="text-sm text-muted-foreground">Provider status</p><p className="mt-2 text-2xl font-semibold">{aiOverview.data?.provider_configured ? "Configured" : "Not configured"}</p></div>
              <div className="rounded-xl border bg-card p-5"><p className="text-sm text-muted-foreground">Providers</p><p className="mt-2 text-2xl font-semibold">{String(aiOverview.data?.provider_count ?? "—")}</p></div>
              <div className="rounded-xl border bg-card p-5"><p className="text-sm text-muted-foreground">AI requests</p><p className="mt-2 text-2xl font-semibold">{String(aiOverview.data?.requests ?? "—")}</p></div>
              <div className="rounded-xl border bg-card p-5"><p className="text-sm text-muted-foreground">Tokens</p><p className="mt-2 text-2xl font-semibold">{Number(aiOverview.data?.tokens ?? 0).toLocaleString()}</p></div>
            </div>}
           <div className="grid gap-3 sm:grid-cols-3">
             <div className="rounded-xl border bg-card p-4"><p className="text-xs text-muted-foreground">Queued agent jobs</p><p className="mt-2 text-2xl font-semibold">{String(aiJobs?.queued??0)}</p></div>
             <div className="rounded-xl border bg-card p-4"><p className="text-xs text-muted-foreground">Failed jobs</p><p className="mt-2 text-2xl font-semibold">{String(aiJobs?.failed??0)}</p></div>
             <div className="rounded-xl border bg-card p-4"><p className="text-xs text-muted-foreground">Stale running jobs</p><p className="mt-2 text-2xl font-semibold">{String(aiJobs?.stale??0)}</p></div>
           </div>
           <div className="grid gap-3 sm:grid-cols-3">
             <div className="rounded-xl border bg-card p-4"><p className="text-xs text-muted-foreground">Platform audit events (24h)</p><p className="mt-2 text-2xl font-semibold">{String(aiActivity?.audit_events_24h??0)}</p></div>
             <div className="rounded-xl border bg-card p-4"><p className="text-xs text-muted-foreground">Security failures (24h)</p><p className="mt-2 text-2xl font-semibold">{String(aiActivity?.security_failures_24h??0)}</p></div>
             <div className="rounded-xl border bg-card p-4"><p className="text-xs text-muted-foreground">Open support tickets</p><p className="mt-2 text-2xl font-semibold">{String(aiActivity?.open_support_tickets??0)}</p></div>
           </div>
           <section className="rounded-xl border bg-card p-4"><h3 className="font-semibold">Detected anomalies</h3>
             {aiAnomalies.length===0?<p className="mt-2 text-sm text-muted-foreground">No anomalies detected by current usage and worker-health rules.</p>:
              <div className="mt-3 space-y-2">{aiAnomalies.map((item,index)=><div key={index} className="rounded-lg border p-3"><div className="flex items-center justify-between gap-2"><strong className="text-sm">{String(item.type)}</strong><span className="text-xs">{String(item.severity)}</span></div><p className="mt-1 text-sm text-muted-foreground">{String(item.recommendation||"Review platform activity")}</p></div>)}</div>}
           </section>
           <DataPanel title="Organisation AI usage" query={aiUsageRows as never} columns={["organization_id","requests","tokens"]}/>
           <section className="rounded-xl border bg-card p-4 space-y-3"><h3 className="font-semibold">Superadmin AI assistant</h3><p className="text-sm text-muted-foreground">Ask for operational analysis using aggregate AI usage, provider status and worker-health signals. The assistant cannot change platform settings.</p>
             <textarea value={aiQuestion} onChange={e=>setAiQuestion(e.target.value)} rows={3} placeholder="What operational risks should I investigate?" className="w-full rounded-md border bg-background p-3"/>
             <div className="flex flex-wrap gap-2"><Button disabled={aiAssistant.isPending||aiQuestion.trim().length<5} onClick={()=>aiAssistant.mutate()}>Ask OneCore AI</Button><Button variant="outline" disabled={aiProviderTest.isPending} onClick={()=>aiProviderTest.mutate()}>Test providers</Button><Button variant="outline" onClick={()=>void aiOverview.refetch()}><RefreshCw className="mr-2 size-4"/> Refresh monitoring</Button></div>
             {aiAnswer&&<pre className="whitespace-pre-wrap rounded-lg bg-muted/40 p-3 text-sm">{aiAnswer}</pre>}
           </section>
           <p className="text-xs text-muted-foreground">Provider credentials remain server-side in Render. Provider tests report connectivity only; no secrets are displayed. AI recommendations never automatically alter platform settings.</p>
         </div>}
        <p className="text-xs text-muted-foreground">Administrative state changes, subscription-plan changes and payment reviews are written to the platform audit log. Sensitive role changes and root account suspension are intentionally excluded from these general controls.</p>
      </div>}
    </Section>
  </SiteLayout>;
}
function UserRoleAction({row,roles,onSave}:{row:Row;roles:Row[];onSave:(value:string)=>void}){
  const current=String(row.platform_role??"");
  const [value,setValue]=useState(current);
  const assignable=roles.filter(role=>role.assignable===true);
  if(current==="root_superadmin")return <span className="text-xs text-muted-foreground">Root role is bootstrap-managed</span>;
  return <div className="flex min-w-[220px] items-center gap-2">
    <select aria-label={`Platform role for ${String(row.email)}`} value={value} onChange={e=>setValue(e.target.value)} className="h-9 min-w-0 flex-1 rounded-md border bg-background px-2 text-xs">
      <option value="">Select role</option>
      {value&&!assignable.some(role=>String(role.code)===value)&&<option value={value}>{value}</option>}
      {assignable.map(role=><option key={String(role.code)} value={String(role.code)}>{String(role.name)}</option>)}
    </select>
    <Button size="sm" variant="outline" disabled={!value||value===current} onClick={()=>onSave(value)}>Save</Button>
  </div>;
}
function Metric({icon,label,value}:{icon:React.ReactNode;label:string;value:unknown}){return <div className="rounded-xl border bg-card p-5"><div className="flex items-center gap-2 text-muted-foreground">{icon}<span className="text-sm">{label}</span></div><p className="mt-3 text-3xl font-semibold tabular-nums">{Number(value??0).toLocaleString()}</p></div>;}
function Field({label,value,onChange,type="text"}:{label:string;value:string;onChange:(v:string)=>void;type?:string}){return <label className="block text-sm">{label}<input type={type} required value={value} onChange={e=>onChange(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>;}
function DataPanel({title,query,columns,action}:{title:string;query:{data?:Row[];isPending:boolean;isError:boolean;error:unknown};columns:string[];action?:(row:Row)=>React.ReactNode}){
  return <div className="rounded-xl border bg-card p-5"><h2 className="font-semibold">{title}</h2>{query.isPending?<p className="mt-4 text-sm text-muted-foreground">Loading live platform records…</p>:query.isError?<p role="alert" className="mt-4 text-sm text-destructive">{describeApiError(query.error)}</p>:!query.data?.length?<p className="mt-4 text-sm text-muted-foreground">No records returned by the platform API.</p>:<div className="mt-4 overflow-x-auto"><table className="w-full min-w-[720px] text-left text-sm"><thead className="bg-muted/60"><tr>{columns.map(c=><th key={c} className="px-3 py-3 font-semibold capitalize">{c.replaceAll("_"," ")}</th>)}{action&&<th className="px-3 py-3">Action</th>}</tr></thead><tbody>{query.data.map((row,i)=><tr key={String(row.id??i)} className="border-t">{columns.map(c=><td key={c} className="max-w-[280px] truncate px-3 py-3">{row[c]==null?"—":typeof row[c]==="object"?JSON.stringify(row[c]):String(row[c])}</td>)}{action&&<td className="px-3 py-3">{action(row)}</td>}</tr>)}</tbody></table></div>}</div>;
}
