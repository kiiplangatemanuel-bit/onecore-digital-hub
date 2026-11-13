import { useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, Building2, CreditCard, FileText, RefreshCw, ShieldAlert, Users } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section, EmptyNotice } from "@/components/site/blocks";
import { apiRequest, describeApiError, getAccessToken } from "@/lib/api";
import { pageHead } from "@/lib/site";
import { toast } from "sonner";

type Overview = { users: number; active_users: number; organizations: number; active_organizations: number; memberships: number; pending_subscription_payments: number; active_subscriptions: number; recent_audit_events: number };
type Organization = { id:number; name:string; slug:string; industry:string; country:string; currency:string; is_active:boolean; created_at:string; member_count:number };
type PlatformUser = { id:number; email:string; full_name:string; platform_role:string; is_active:boolean; created_at:string; organization_count:number };
type Subscription = { id:number; organization_id:number; organization:string; plan:string; status:string; starts_at?:string|null; ends_at?:string|null; created_at:string };
type Payment = { id:number; organization_id:number; subscription_id:number; amount:string; currency:string; method:string; external_reference:string; status:string; created_at:string };
type Plan = { id:number; code:string; name:string; description:string; amount:string; currency:string; interval:string; entitlements:Record<string,unknown>; is_active:boolean };
type Audit = { id:number; organization_id?:number|null; actor_user_id?:number|null; action:string; resource_type:string; resource_id:string; detail:string; created_at:string };
type Tab = "overview"|"organizations"|"users"|"subscriptions"|"payments"|"plans"|"audit"|"notices";

export const Route = createFileRoute("/superadmin")({
  head: () => pageHead({ title: "Platform administration", description: "Restricted OneCore platform administration.", path: "/superadmin", noindex: true }),
  component: Superadmin,
});

function Superadmin() {
  const token = getAccessToken();
  const qc = useQueryClient();
  const [tab,setTab]=useState<Tab>("overview");
  const [noticeTitle,setNoticeTitle]=useState("");
  const [noticeMessage,setNoticeMessage]=useState("");
  const [noticeSeverity,setNoticeSeverity]=useState("info");
  const [planCode,setPlanCode]=useState("");
  const [planName,setPlanName]=useState("");
  const [planDescription,setPlanDescription]=useState("");
  const [planAmount,setPlanAmount]=useState("");
  const [planCurrency,setPlanCurrency]=useState("KES");
  const [planInterval,setPlanInterval]=useState("monthly");
  const [planEntitlements,setPlanEntitlements]=useState("{\"seats\": 5}");
  const [reasons,setReasons]=useState<Record<string,string>>({});
  const [reviewNotes,setReviewNotes]=useState<Record<string,string>>({});
  const [saving,setSaving]=useState(false);

  const overview=useQuery({queryKey:["platform-admin-overview"],queryFn:()=>apiRequest<Overview>("/admin/platform/overview"),enabled:!!token,retry:false});
  const organizations=useQuery({queryKey:["platform-admin-organizations"],queryFn:()=>apiRequest<Organization[]>("/admin/platform/organizations"),enabled:!!token&&tab==="organizations",retry:false});
  const users=useQuery({queryKey:["platform-admin-users"],queryFn:()=>apiRequest<PlatformUser[]>("/admin/platform/users"),enabled:!!token&&tab==="users",retry:false});
  const subscriptions=useQuery({queryKey:["platform-admin-subscriptions"],queryFn:()=>apiRequest<Subscription[]>("/admin/platform/subscriptions"),enabled:!!token&&tab==="subscriptions",retry:false});
  const payments=useQuery({queryKey:["platform-admin-payments"],queryFn:()=>apiRequest<Payment[]>("/admin/platform/subscription-payments"),enabled:!!token&&tab==="payments",retry:false});
  const plans=useQuery({queryKey:["platform-admin-plans"],queryFn:()=>apiRequest<Plan[]>("/admin/platform/subscription-plans"),enabled:!!token&&tab==="plans",retry:false});
  const audit=useQuery({queryKey:["platform-admin-audit"],queryFn:()=>apiRequest<Audit[]>("/admin/platform/audit"),enabled:!!token&&tab==="audit",retry:false});

  async function refresh() {
    await Promise.all([
      qc.invalidateQueries({queryKey:["platform-admin-overview"]}),
      qc.invalidateQueries({queryKey:["platform-admin-organizations"]}),
      qc.invalidateQueries({queryKey:["platform-admin-users"]}),
      qc.invalidateQueries({queryKey:["platform-admin-subscriptions"]}),
      qc.invalidateQueries({queryKey:["platform-admin-payments"]}),
      qc.invalidateQueries({queryKey:["platform-admin-plans"]}),
      qc.invalidateQueries({queryKey:["platform-admin-audit"]}),
    ]);
  }

  async function publishDraft(event:React.FormEvent<HTMLFormElement>) {
    event.preventDefault();setSaving(true);
    try {
      const draft=await apiRequest<{id:number}>("/admin/notices",{method:"POST",body:{title:noticeTitle,message:noticeMessage,severity:noticeSeverity,audience:{}}});
      await apiRequest("/admin/notices/"+draft.id+"/publish",{method:"POST"});
      toast.success("Platform notice published");setNoticeTitle("");setNoticeMessage("");setNoticeSeverity("info");await refresh();
    } catch(error) { toast.error(describeApiError(error)); }
    finally { setSaving(false); }
  }

  async function setOrganizationStatus(row:Organization) {
    const reason=(reasons["org:"+row.id]??"").trim();
    if(reason.length<3){toast.error("Enter a reason of at least three characters.");return;}
    setSaving(true);
    try { await apiRequest(`/admin/platform/organizations/${row.id}/status`,{method:"PATCH",body:{is_active:!row.is_active,reason}});toast.success("Organization status updated");await refresh(); }
    catch(error){toast.error(describeApiError(error));}finally{setSaving(false);}
  }
  async function setUserStatus(row:PlatformUser) {
    const reason=(reasons["user:"+row.id]??"").trim();
    if(reason.length<3){toast.error("Enter a reason of at least three characters.");return;}
    setSaving(true);
    try { await apiRequest(`/admin/platform/users/${row.id}/status`,{method:"PATCH",body:{is_active:!row.is_active,reason}});toast.success("User status updated");await refresh(); }
    catch(error){toast.error(describeApiError(error));}finally{setSaving(false);}
  }
  async function reviewPayment(row:Payment,decision:"verified"|"rejected") {
    setSaving(true);
    try { await apiRequest(`/admin/platform/subscription-payments/${row.id}/review`,{method:"POST",body:{decision,note:reviewNotes[String(row.id)]??""}});toast.success(`Payment ${decision}`);await refresh(); }
    catch(error){toast.error(describeApiError(error));}finally{setSaving(false);}
  }
  async function createPlan(event:React.FormEvent<HTMLFormElement>) {
    event.preventDefault();setSaving(true);
    try {
      const entitlements=JSON.parse(planEntitlements) as Record<string,unknown>;
      await apiRequest("/admin/platform/subscription-plans",{method:"POST",body:{code:planCode.trim(),name:planName.trim(),description:planDescription,amount:Number(planAmount),currency:planCurrency,interval:planInterval,entitlements,is_active:true}});
      toast.success("Subscription plan created");setPlanCode("");setPlanName("");setPlanDescription("");setPlanAmount("");setPlanEntitlements("{\"seats\": 5}");await refresh();
    } catch(error) { toast.error(error instanceof SyntaxError?"Entitlements must be valid JSON.":describeApiError(error)); }
    finally { setSaving(false); }
  }

  const tabs: {id:Tab;label:string}[]=[{id:"overview",label:"Overview"},{id:"organizations",label:"Organizations"},{id:"users",label:"Users"},{id:"subscriptions",label:"Subscriptions"},{id:"payments",label:"Payments"},{id:"plans",label:"Plans"},{id:"audit",label:"Audit"},{id:"notices",label:"Notices"}];

  return <SiteLayout>
    <PageHero eyebrow="Restricted administration" title="OneCore platform control" intro="This private route is intentionally absent from public navigation. Every operation is protected by the platform administrator API and audited server-side." />
    <Section>
      {!token?<EmptyNotice title="Administrator sign-in required" body="Sign in with an authorized platform administrator account. Ordinary customer accounts cannot access this area." action={<Link to="/login" className="text-primary underline">Sign in</Link>}/>:
      overview.isPending?<div className="rounded-xl border bg-card p-6 text-sm text-muted-foreground">Verifying platform administrator permissions…</div>:
      overview.isError?<div role="alert" className="rounded-xl border border-destructive/30 bg-card p-6"><div className="flex items-center gap-2 font-semibold"><ShieldAlert className="size-5 text-destructive"/> Access denied or API unavailable</div><p className="mt-2 text-sm text-muted-foreground">{describeApiError(overview.error)}</p><p className="mt-2 text-xs text-muted-foreground">The server must authorize root_superadmin or platform_admin. Hiding this URL is not a security control.</p></div>:
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3"><p className="text-sm text-muted-foreground">Live platform records · privileged actions require server authorization</p><Button variant="outline" onClick={()=>{void refresh();void overview.refetch();}}><RefreshCw className="mr-2 size-4"/> Refresh</Button></div>
        <div className="flex flex-wrap gap-2">{tabs.map(item=><Button key={item.id} size="sm" variant={tab===item.id?"default":"outline"} onClick={()=>setTab(item.id)}>{item.label}</Button>)}</div>
        {tab==="overview"&&<div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <Metric icon={<Building2 className="size-5"/>} label="Organizations" value={overview.data.organizations} detail={`${overview.data.active_organizations} active`}/>
          <Metric icon={<Users className="size-5"/>} label="User accounts" value={overview.data.users} detail={`${overview.data.active_users} active`}/>
          <Metric icon={<CreditCard className="size-5"/>} label="Active subscriptions" value={overview.data.active_subscriptions} detail={`${overview.data.pending_subscription_payments} payments pending review`}/>
          <Metric icon={<Activity className="size-5"/>} label="Audit events today" value={overview.data.recent_audit_events} detail={`${overview.data.memberships} active memberships`}/>
        </div>}
        {tab==="organizations"&&<DataPanel title="Organizations" loading={organizations.isPending} error={organizations.error} rows={organizations.data??[]} columns={["id","name","slug","industry","country","currency","member_count","is_active"]}>{(organizations.data??[]).map(row=><div key={row.id} className="grid gap-2 border-b py-3 md:grid-cols-[1fr_2fr_auto]"><div className="text-sm"><b>{row.name}</b><p className="text-xs text-muted-foreground">{row.slug} · {row.member_count} members</p></div><input aria-label={`Reason for organization ${row.name}`} placeholder="Reason for status change" value={reasons["org:"+row.id]??""} onChange={e=>setReasons(v=>({...v,["org:"+row.id]:e.target.value}))} className="h-9 rounded-md border bg-background px-3 text-sm"/><Button size="sm" variant="outline" disabled={saving} onClick={()=>void setOrganizationStatus(row)}>{row.is_active?"Suspend":"Activate"}</Button></div>)}</DataPanel>}
        {tab==="users"&&<DataPanel title="Platform users" loading={users.isPending} error={users.error} rows={users.data??[]} columns={["id","email","full_name","platform_role","organization_count","is_active"]}>{(users.data??[]).map(row=><div key={row.id} className="grid gap-2 border-b py-3 md:grid-cols-[1fr_2fr_auto]"><div className="text-sm"><b>{row.full_name||row.email}</b><p className="text-xs text-muted-foreground">{row.email} · {row.platform_role} · {row.organization_count} organizations</p></div><input aria-label={`Reason for user ${row.email}`} placeholder="Reason for status change" value={reasons["user:"+row.id]??""} onChange={e=>setReasons(v=>({...v,["user:"+row.id]:e.target.value}))} className="h-9 rounded-md border bg-background px-3 text-sm"/><Button size="sm" variant="outline" disabled={saving||row.platform_role==="root_superadmin"} onClick={()=>void setUserStatus(row)}>{row.is_active?"Suspend":"Activate"}</Button></div>)}</DataPanel>}
        {tab==="subscriptions"&&<DataPanel title="Organization subscriptions" loading={subscriptions.isPending} error={subscriptions.error} rows={subscriptions.data??[]} columns={["id","organization_id","organization","plan","status","starts_at","ends_at"]}/>}
        {tab==="payments"&&<DataPanel title="Subscription payment verification" loading={payments.isPending} error={payments.error} rows={payments.data??[]} columns={["id","organization_id","subscription_id","amount","currency","method","external_reference","status"]}>{(payments.data??[]).map(row=><div key={row.id} className="grid gap-2 border-b py-3"><div className="text-sm"><b>{row.currency} {row.amount} · {row.method}</b><p className="text-xs text-muted-foreground">Organization #{row.organization_id} · Subscription #{row.subscription_id} · {row.external_reference} · {row.status}</p></div>{row.status==="pending_verification"&&<><input aria-label={`Review note for payment ${row.id}`} placeholder="Verification note" value={reviewNotes[String(row.id)]??""} onChange={e=>setReviewNotes(v=>({...v,[String(row.id)]:e.target.value}))} className="h-9 rounded-md border bg-background px-3 text-sm"/><div className="flex gap-2"><Button size="sm" disabled={saving} onClick={()=>void reviewPayment(row,"verified")}>Verify settlement</Button><Button size="sm" variant="outline" disabled={saving} onClick={()=>void reviewPayment(row,"rejected")}>Reject reference</Button></div></>}</div>)}</DataPanel>}
        {tab==="plans"&&<div className="grid gap-5 xl:grid-cols-2"><div className="rounded-xl border bg-card p-5"><h2 className="font-semibold">Create subscription plan</h2><p className="mt-1 text-sm text-muted-foreground">Plan creation is a platform-admin-only operation. Entitlements are stored as configuration; centralized enforcement remains a separate release gate.</p><form onSubmit={createPlan} className="mt-4 grid gap-3"><label className="text-sm">Plan code<input required minLength={2} pattern="[a-z0-9][a-z0-9_-]*" value={planCode} onChange={e=>setPlanCode(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label><label className="text-sm">Plan name<input required minLength={2} value={planName} onChange={e=>setPlanName(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label><label className="text-sm">Description<textarea rows={2} value={planDescription} onChange={e=>setPlanDescription(e.target.value)} className="mt-1 w-full rounded-md border bg-background p-3"/></label><div className="grid grid-cols-2 gap-2"><label className="text-sm">Amount<input required type="number" min="0" step="0.01" value={planAmount} onChange={e=>setPlanAmount(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label><label className="text-sm">Currency<select value={planCurrency} onChange={e=>setPlanCurrency(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"><option>KES</option><option>USD</option><option>EUR</option><option>GBP</option></select></label></div><label className="text-sm">Billing interval<select value={planInterval} onChange={e=>setPlanInterval(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"><option value="monthly">Monthly</option><option value="yearly">Yearly</option></select></label><label className="text-sm">Entitlements JSON<textarea rows={4} value={planEntitlements} onChange={e=>setPlanEntitlements(e.target.value)} className="mt-1 w-full rounded-md border bg-background p-3 font-mono text-xs"/></label><Button disabled={saving}>Create plan</Button></form></div><DataPanel title="Subscription plans" loading={plans.isPending} error={plans.error} rows={plans.data??[]} columns={["id","code","name","amount","currency","interval","is_active"]}/></div>}
        {tab==="audit"&&<DataPanel title="Platform audit log" loading={audit.isPending} error={audit.error} rows={audit.data??[]} columns={["id","organization_id","actor_user_id","action","resource_type","resource_id","detail","created_at"]}/>}
        {tab==="notices"&&<div className="rounded-xl border bg-card p-6"><h2 className="text-lg font-semibold">Publish a platform notice</h2><p className="mt-1 text-sm text-muted-foreground">Creates a draft and publishes it through the protected platform notice workflow.</p><form onSubmit={publishDraft} className="mt-5 grid gap-4"><label className="text-sm">Title<input required minLength={3} maxLength={180} value={noticeTitle} onChange={e=>setNoticeTitle(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label><label className="text-sm">Message<textarea required maxLength={5000} rows={4} value={noticeMessage} onChange={e=>setNoticeMessage(e.target.value)} className="mt-1 w-full rounded-md border bg-background p-3"/></label><label className="text-sm">Severity<select value={noticeSeverity} onChange={e=>setNoticeSeverity(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"><option value="info">Information</option><option value="success">Success</option><option value="warning">Warning</option><option value="critical">Critical</option></select></label><div><Button type="submit" disabled={saving}>{saving?"Publishing…":"Publish notice"}</Button></div></form></div>}
        <p className="text-xs text-muted-foreground">Privileged actions are enforced by platform-admin dependencies and audited by the backend. Root Superadmin protections and payment verification rules remain server-side.</p>
      </div>}
    </Section>
  </SiteLayout>;
}

function Metric({icon,label,value,detail}:{icon:React.ReactNode;label:string;value:number;detail:string}) { return <div className="rounded-xl border bg-card p-5"><div className="flex items-center gap-2 text-muted-foreground">{icon}<span className="text-sm">{label}</span></div><p className="mt-3 text-3xl font-semibold tabular-nums">{value.toLocaleString()}</p><p className="mt-1 text-xs text-muted-foreground">{detail}</p></div>; }
function DataPanel({title,loading,error,rows,columns,children}:{title:string;loading:boolean;error:unknown;rows:unknown[];columns:string[];children?:React.ReactNode}) {
  return <div className="rounded-xl border bg-card p-5"><h2 className="font-semibold">{title}</h2>{loading?<p className="mt-3 text-sm text-muted-foreground">Loading live platform records…</p>:error?<p role="alert" className="mt-3 text-sm text-destructive">{describeApiError(error)}</p>:children?<div className="mt-3">{children}</div>:rows.length===0?<p className="mt-3 text-sm text-muted-foreground">No records returned by the platform API.</p>:<div className="mt-3 overflow-x-auto"><table className="w-full min-w-[700px] text-left text-xs"><thead><tr className="border-b text-muted-foreground">{columns.map(c=><th key={c} className="px-2 py-2 capitalize">{c.replaceAll("_"," ")}</th>)}</tr></thead><tbody>{rows.map((row,index)=><tr key={String((row as Record<string,unknown>).id??index)} className="border-b last:border-0">{columns.map(c=><td key={c} className="max-w-[220px] truncate px-2 py-3">{String((row as Record<string,unknown>)[c]??"—")}</td>)}</tr>)}</tbody></table></div>}</div>;
}
