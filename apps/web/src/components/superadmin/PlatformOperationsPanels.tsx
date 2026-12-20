import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiRequest, describeApiError } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { toast } from "sonner";

type Row = Record<string, any>;
const field = "mt-1 h-10 w-full rounded-md border bg-background px-3 text-sm";
const area = "mt-1 min-h-20 w-full rounded-md border bg-background p-3 text-sm";
const humanize = (value: unknown) => String(value ?? "—").replace(/[._-]+/g, " ").replace(/\s+/g, " ").trim().replace(/\b\w/g, x => x.toUpperCase()) || "—";
const date = (value: unknown) => value ? new Date(String(value)).toLocaleString() : "—";

export function PlatformSubscriptionsPanel({ canManage }: { canManage: boolean }) {
  const qc = useQueryClient();
  const [status, setStatus] = useState("all");
  const [editingPlanId, setEditingPlanId] = useState<number | null>(null);
  const [planDraft, setPlanDraft] = useState({code:"",name:"",description:"",amount:"0",currency:"KES",interval:"monthly",entitlements:"{}",is_active:true});
  const subscriptions = useQuery({ queryKey: ["platform-subscriptions", status], queryFn: () => apiRequest<Row[]>("/admin/platform/subscriptions?status=" + status), retry: false });
  const plans = useQuery({ queryKey: ["platform-subscription-plans"], queryFn: () => apiRequest<Row[]>("/admin/platform/subscription-plans"), enabled: canManage, retry: false });
  const savePlan = useMutation({
    mutationFn: () => {
      let entitlements: Record<string, unknown>;
      try { entitlements = JSON.parse(planDraft.entitlements); } catch { throw new Error("Entitlements must be valid JSON."); }
      const body = { ...planDraft, amount: planDraft.amount, entitlements };
      return apiRequest(editingPlanId ? "/admin/platform/subscription-plans/" + editingPlanId : "/admin/platform/subscription-plans", { method: editingPlanId ? "PATCH" : "POST", body });
    },
    onSuccess: async () => { toast.success(editingPlanId ? "Subscription plan updated" : "Subscription plan created"); setEditingPlanId(null); setPlanDraft({code:"",name:"",description:"",amount:"0",currency:"KES",interval:"monthly",entitlements:"{}",is_active:true}); await qc.invalidateQueries({queryKey:["platform-subscription-plans"]}); },
    onError: e => toast.error(describeApiError(e)),
  });
  const lifecycle = useMutation({
    mutationFn: (input: { id: number; action: "suspend" | "reactivate" | "cancel"; reason: string }) => apiRequest("/admin/platform/subscriptions/" + input.id + "/lifecycle", { method: "POST", body: { action: input.action, reason: input.reason } }),
    onSuccess: async () => { toast.success("Subscription updated and audit record saved"); await qc.invalidateQueries({ queryKey: ["platform-subscriptions"] }); },
    onError: e => toast.error(describeApiError(e)),
  });
  const change = (row: Row, action: "suspend" | "reactivate" | "cancel") => {
    const why = window.prompt("Reason for " + action + "ing subscription " + row.id + " (minimum 3 characters):");
    if (why && why.trim().length >= 3) lifecycle.mutate({ id: row.id, action, reason: why.trim() });
  };
  return <div className="space-y-5">
    <section className="rounded-xl border bg-card p-4">
      <div className="flex flex-wrap items-center justify-between gap-3"><div><h3 className="font-semibold">Customer subscriptions</h3><p className="text-xs text-muted-foreground">Live subscription records and audited lifecycle controls.</p></div>
        <select aria-label="Filter subscriptions" className={field + " max-w-48"} value={status} onChange={e=>setStatus(e.target.value)}><option value="all">All statuses</option>{["pending_payment","trialing","active","past_due","suspended","cancelled","expired"].map(x=><option key={x} value={x}>{humanize(x)}</option>)}</select>
      </div>
      {subscriptions.isLoading ? <p className="py-6 text-sm text-muted-foreground">Loading subscriptions…</p> : subscriptions.error ? <p role="alert" className="py-6 text-sm text-destructive">{describeApiError(subscriptions.error)}</p> : !subscriptions.data?.length ? <p className="py-6 text-sm text-muted-foreground">No subscriptions match this filter.</p> :
      <div className="mt-3 overflow-x-auto"><table className="w-full min-w-[760px] text-left text-sm"><thead><tr className="border-b text-xs text-muted-foreground">{["Organization","Plan","Status","Start date","End date","Actions"].map(x=><th className="p-2" key={x}>{x}</th>)}</tr></thead><tbody>{subscriptions.data.map(row=><tr key={row.id} className="border-b last:border-0"><td className="p-2">{row.organization}<p className="text-xs text-muted-foreground">Organization #{row.organization_id}</p></td><td className="p-2">{row.plan}</td><td className="p-2">{humanize(row.status)}</td><td className="p-2 text-xs">{date(row.starts_at)}</td><td className="p-2 text-xs">{date(row.ends_at)}</td><td className="p-2"><div className="flex flex-wrap gap-1">{canManage && row.status!=="suspended" && row.status!=="cancelled" && <Button size="sm" variant="outline" disabled={lifecycle.isPending} onClick={()=>change(row,"suspend")}>Suspend</Button>}{canManage && row.status==="suspended" && <Button size="sm" variant="outline" disabled={lifecycle.isPending} onClick={()=>change(row,"reactivate")}>Reactivate</Button>}{canManage && !["cancelled","expired"].includes(row.status) && <Button size="sm" variant="destructive" disabled={lifecycle.isPending} onClick={()=>change(row,"cancel")}>Cancel</Button>}</div></td></tr>)}</tbody></table></div>}
    </section>
    {canManage && <section className="rounded-xl border bg-card p-4"><div className="flex items-center justify-between gap-2"><div><h3 className="font-semibold">Subscription plans</h3><p className="text-xs text-muted-foreground">Create and maintain plan pricing and entitlements.</p></div>{editingPlanId!==null&&<Button size="sm" variant="outline" onClick={()=>{setEditingPlanId(null);setPlanDraft({code:"",name:"",description:"",amount:"0",currency:"KES",interval:"monthly",entitlements:"{}",is_active:true});}}>Cancel edit</Button>}</div>
      <form className="mt-4 grid gap-3 sm:grid-cols-2" onSubmit={e=>{e.preventDefault();savePlan.mutate();}}>
        <label className="text-sm">Plan code<input className={field} required pattern="[a-z0-9][a-z0-9_-]*" value={planDraft.code} onChange={e=>setPlanDraft(v=>({...v,code:e.target.value.toLowerCase()}))}/></label>
        <label className="text-sm">Plan name<input className={field} required minLength={2} value={planDraft.name} onChange={e=>setPlanDraft(v=>({...v,name:e.target.value}))}/></label>
        <label className="text-sm">Price<input className={field} type="number" min="0" step="0.01" required value={planDraft.amount} onChange={e=>setPlanDraft(v=>({...v,amount:e.target.value}))}/></label>
        <label className="text-sm">Currency<input className={field} required maxLength={3} pattern="[A-Z]{3}" value={planDraft.currency} onChange={e=>setPlanDraft(v=>({...v,currency:e.target.value.toUpperCase()}))}/></label>
        <label className="text-sm">Billing interval<select className={field} value={planDraft.interval} onChange={e=>setPlanDraft(v=>({...v,interval:e.target.value}))}><option value="monthly">Monthly</option><option value="yearly">Yearly</option></select></label>
        <label className="text-sm">Availability<select className={field} value={planDraft.is_active?"true":"false"} onChange={e=>setPlanDraft(v=>({...v,is_active:e.target.value==="true"}))}><option value="true">Available</option><option value="false">Inactive</option></select></label>
        <label className="text-sm sm:col-span-2">Description<textarea className={area} value={planDraft.description} onChange={e=>setPlanDraft(v=>({...v,description:e.target.value}))}/></label>
        <label className="text-sm sm:col-span-2">Entitlements (JSON)<textarea className={area+" font-mono"} required value={planDraft.entitlements} onChange={e=>setPlanDraft(v=>({...v,entitlements:e.target.value}))} placeholder='{"crm":true,"max_users":10}'/></label>
        <div className="sm:col-span-2"><Button type="submit" disabled={savePlan.isPending}>{savePlan.isPending?"Saving…":editingPlanId?"Save plan changes":"Create subscription plan"}</Button></div>
      </form>
      <p className="mt-2 text-xs text-muted-foreground">Entitlements accept boolean values or objects containing enabled and/or non-negative limit fields.</p>{plans.isLoading?<p className="py-4 text-sm">Loading plans…</p>:plans.error?<p role="alert" className="py-4 text-sm text-destructive">{describeApiError(plans.error)}</p>:<div className="mt-3 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">{(plans.data??[]).map(plan=><article key={plan.id} className="rounded-lg border p-3"><div className="flex items-start justify-between gap-2"><h4 className="font-semibold">{plan.name}</h4><Button size="sm" variant="outline" onClick={()=>{setEditingPlanId(plan.id);setPlanDraft({code:plan.code,name:plan.name,description:plan.description??"",amount:String(plan.amount),currency:plan.currency,interval:plan.interval,entitlements:JSON.stringify(plan.entitlements??{},null,2),is_active:plan.is_active===true});}}>Edit</Button></div><p className="text-xs text-muted-foreground">{plan.code} · {humanize(plan.interval)}</p><p className="mt-2 text-lg font-bold">{plan.currency} {plan.amount}</p><p className="mt-1 text-xs">{plan.is_active?"Available":"Inactive"}</p></article>)}</div>}</section>}
  </div>;
}

export function PlatformMaintenancePanel({ canManage }: { canManage: boolean }) {
  const qc = useQueryClient();
  const [form, setForm] = useState({title:"",description:"",mode:"announcement_only",scopeServices:"",starts:"",ends:"",reason:""});
  const rows = useQuery({ queryKey:["platform-maintenance-windows"], queryFn:()=>apiRequest<Row[]>("/admin/platform/maintenance-windows"), retry:false });
  const create = useMutation({ mutationFn:()=>apiRequest("/admin/platform/maintenance-windows",{method:"POST",body:{title:form.title.trim(),description:form.description,mode:form.mode,scope:form.mode==="announcement_only"?{}:{services:form.scopeServices.split(",").map(x=>x.trim()).filter(Boolean)},timezone:"Africa/Nairobi",starts_at:new Date(form.starts).toISOString(),ends_at:new Date(form.ends).toISOString(),reason:form.reason.trim()}}), onSuccess:async()=>{toast.success("Maintenance window scheduled");setForm({title:"",description:"",mode:"announcement_only",scopeServices:"",starts:"",ends:"",reason:""});await qc.invalidateQueries({queryKey:["platform-maintenance-windows"]});},onError:e=>toast.error(describeApiError(e))});
  const action = useMutation({mutationFn:(input:{id:number;kind:"cancel"|"complete";reason:string})=>apiRequest("/admin/platform/maintenance-windows/"+input.id+"/"+input.kind+"?reason="+encodeURIComponent(input.reason),{method:"POST"}),onSuccess:async()=>{toast.success("Maintenance window updated");await qc.invalidateQueries({queryKey:["platform-maintenance-windows"]});},onError:e=>toast.error(describeApiError(e))});
  const close = (row:Row,kind:"cancel"|"complete")=>{const why=window.prompt("Reason for "+kind+"ing this maintenance window:");if(why&&why.trim().length>=3)action.mutate({id:row.id,kind,reason:why.trim()});};
  return <div className="space-y-5">
    {canManage && <section className="rounded-xl border bg-card p-4"><h3 className="font-semibold">Schedule maintenance</h3><p className="text-xs text-muted-foreground">All maintenance changes are recorded in the platform audit trail. Restrictive modes require an explicit service scope.</p>
      <form className="mt-4 grid gap-3 sm:grid-cols-2" onSubmit={e=>{e.preventDefault();create.mutate();}}>
        <label className="text-sm">Maintenance title<input className={field} required minLength={3} value={form.title} onChange={e=>setForm(v=>({...v,title:e.target.value}))}/></label>
        <label className="text-sm">Mode<select className={field} value={form.mode} onChange={e=>setForm(v=>({...v,mode:e.target.value}))}>{[["announcement_only","Announcement only"],["partial_restriction","Partial restriction"],["read_only","Read-only mode"],["api_maintenance","API maintenance"],["worker_maintenance","Worker maintenance"],["database_maintenance","Database maintenance"],["full_restriction","Full restriction"]].map(([v,l])=><option key={v} value={v}>{l}</option>)}</select></label>
        {form.mode!=="announcement_only"&&<label className="text-sm sm:col-span-2">Affected services (comma-separated identifiers)<input className={field} required value={form.scopeServices} onChange={e=>setForm(v=>({...v,scopeServices:e.target.value}))} placeholder="api, background-worker"/></label>}
        <label className="text-sm">Starts (East Africa time)<input className={field} type="datetime-local" required value={form.starts} onChange={e=>setForm(v=>({...v,starts:e.target.value}))}/></label>
        <label className="text-sm">Ends (East Africa time)<input className={field} type="datetime-local" required value={form.ends} onChange={e=>setForm(v=>({...v,ends:e.target.value}))}/></label>
        <label className="text-sm sm:col-span-2">Description<textarea className={area} value={form.description} onChange={e=>setForm(v=>({...v,description:e.target.value}))}/></label>
        <label className="text-sm sm:col-span-2">Reason for maintenance<textarea className={area} required minLength={3} value={form.reason} onChange={e=>setForm(v=>({...v,reason:e.target.value}))}/></label>
        <div className="sm:col-span-2"><Button type="submit" disabled={create.isPending||!form.starts||!form.ends}>{create.isPending?"Scheduling…":"Schedule maintenance"}</Button></div>
      </form>
    </section>}
    <section className="rounded-xl border bg-card p-4"><div className="flex items-center justify-between gap-2"><div><h3 className="font-semibold">Maintenance windows</h3><p className="text-xs text-muted-foreground">Scheduled, active, completed and cancelled maintenance notices.</p></div><Button size="sm" variant="outline" onClick={()=>void rows.refetch()}>Refresh</Button></div>
      {rows.isLoading?<p className="py-5 text-sm">Loading maintenance windows…</p>:rows.error?<p role="alert" className="py-5 text-sm text-destructive">{describeApiError(rows.error)}</p>:!rows.data?.length?<p className="py-5 text-sm text-muted-foreground">No maintenance windows recorded.</p>:<div className="mt-3 space-y-2">{rows.data.map(row=><article key={row.id} className="rounded-lg border p-3"><div className="flex flex-wrap items-start justify-between gap-2"><div><h4 className="font-semibold">{row.title}</h4><p className="text-xs text-muted-foreground">{humanize(row.mode)} · {humanize(row.status)}</p></div>{canManage&&!["completed","cancelled"].includes(row.status)&&<div className="flex gap-2"><Button size="sm" variant="outline" disabled={action.isPending} onClick={()=>close(row,"cancel")}>Cancel</Button><Button size="sm" disabled={action.isPending} onClick={()=>close(row,"complete")}>Mark complete</Button></div>}</div><p className="mt-2 text-xs">{date(row.starts_at)} – {date(row.ends_at)} ({row.timezone})</p><p className="mt-1 text-xs text-muted-foreground">{row.description||row.reason}</p></article>)}</div>}
    </section>
  </div>;
}

export function PlatformIncidentsPanel({ canManage }: { canManage: boolean }) {
  const qc = useQueryClient();
  const [status,setStatus] = useState("all");
  const [draft,setDraft] = useState({title:"",summary:"",severity:"SEV-3",impact:"",services:"",event_note:"Incident reported for investigation"});
  const incidents = useQuery({queryKey:["platform-incidents",status],queryFn:()=>apiRequest<Row[]>("/admin/platform/incidents?status="+status),retry:false});
  const create = useMutation({mutationFn:()=>apiRequest("/admin/platform/incidents",{method:"POST",body:{title:draft.title.trim(),summary:draft.summary.trim(),severity:draft.severity,impact:draft.impact,affected_services:draft.services.split(",").map(x=>x.trim()).filter(Boolean),event_note:draft.event_note.trim()}}),onSuccess:async()=>{toast.success("Incident created and recorded");setDraft({title:"",summary:"",severity:"SEV-3",impact:"",services:"",event_note:"Incident reported for investigation"});await qc.invalidateQueries({queryKey:["platform-incidents"]});},onError:e=>toast.error(describeApiError(e))});
  const update = useMutation({mutationFn:(input:{id:number;status:string;event_note:string})=>apiRequest("/admin/platform/incidents/"+input.id,{method:"PATCH",body:{status:input.status,event_note:input.event_note}}),onSuccess:async()=>{toast.success("Incident status updated");await qc.invalidateQueries({queryKey:["platform-incidents"]});},onError:e=>toast.error(describeApiError(e))});
  return <div className="space-y-5">
    {canManage&&<section className="rounded-xl border bg-card p-4"><h3 className="font-semibold">Report an incident</h3><form className="mt-3 grid gap-3 sm:grid-cols-2" onSubmit={e=>{e.preventDefault();create.mutate();}}>
      <label className="text-sm">Incident title<input className={field} required minLength={3} value={draft.title} onChange={e=>setDraft(v=>({...v,title:e.target.value}))}/></label>
      <label className="text-sm">Severity<select className={field} value={draft.severity} onChange={e=>setDraft(v=>({...v,severity:e.target.value}))}>{["SEV-1","SEV-2","SEV-3","SEV-4"].map(x=><option key={x}>{x}</option>)}</select></label>
      <label className="text-sm sm:col-span-2">Summary<textarea className={area} required minLength={3} value={draft.summary} onChange={e=>setDraft(v=>({...v,summary:e.target.value}))}/></label>
      <label className="text-sm">Affected services<input className={field} value={draft.services} onChange={e=>setDraft(v=>({...v,services:e.target.value}))} placeholder="API, database, email"/></label>
      <label className="text-sm">Impact<input className={field} value={draft.impact} onChange={e=>setDraft(v=>({...v,impact:e.target.value}))}/></label>
      <label className="text-sm sm:col-span-2">Initial response note<textarea className={area} required minLength={3} value={draft.event_note} onChange={e=>setDraft(v=>({...v,event_note:e.target.value}))}/></label>
      <div className="sm:col-span-2"><Button type="submit" disabled={create.isPending}>{create.isPending?"Creating…":"Create incident"}</Button></div>
    </form></section>}
    <section className="rounded-xl border bg-card p-4"><div className="flex flex-wrap items-center justify-between gap-3"><div><h3 className="font-semibold">Incident register</h3><p className="text-xs text-muted-foreground">Track severity, response and resolution history.</p></div><select className={field+" max-w-48"} value={status} onChange={e=>setStatus(e.target.value)} aria-label="Filter incidents">{["all","open","investigating","mitigated","resolved","closed"].map(x=><option key={x} value={x}>{humanize(x)}</option>)}</select></div>
      {incidents.isLoading?<p className="py-5 text-sm">Loading incidents…</p>:incidents.error?<p role="alert" className="py-5 text-sm text-destructive">{describeApiError(incidents.error)}</p>:!incidents.data?.length?<p className="py-5 text-sm text-muted-foreground">No incidents match this filter.</p>:<div className="mt-3 space-y-3">{incidents.data.map(row=><article key={row.id} className="rounded-lg border p-3"><div className="flex flex-wrap items-start justify-between gap-2"><div><p className="text-xs font-semibold text-muted-foreground">{row.incident_key} · {row.severity}</p><h4 className="font-semibold">{row.title}</h4><p className="text-xs text-muted-foreground">{humanize(row.status)} · Opened {date(row.opened_at)}</p></div>{canManage&&!["resolved","closed"].includes(row.status)&&<select aria-label={"Update status for "+row.incident_key} className={field+" max-w-44"} defaultValue={row.status} onChange={e=>{const next=e.target.value;const note=window.prompt("Add an incident timeline note (minimum 3 characters):");if(note&&note.trim().length>=3)update.mutate({id:row.id,status:next,event_note:note.trim()});e.currentTarget.value=row.status;}}>{["open","investigating","mitigated","resolved","closed"].map(x=><option key={x} value={x}>{humanize(x)}</option>)}</select>}</div><p className="mt-2 text-sm">{row.summary}</p>{row.impact&&<p className="mt-1 text-xs text-muted-foreground">Impact: {row.impact}</p>}<p className="mt-1 text-xs text-muted-foreground">Affected services: {(row.affected_services??[]).map(humanize).join(", ")||"Not specified"}</p>{row.resolution&&<p className="mt-2 text-xs">Resolution: {row.resolution}</p>}</article>)}</div>}
    </section>
  </div>;
}

export function PlatformReleasePanel({ kind, canRequest, canApprove, currentUserId }: { kind: "product" | "module"; canRequest: boolean; canApprove: boolean; currentUserId: number }) {
  const qc = useQueryClient();
  const key = kind === "product" ? "products" : "modules";
  const query = useQuery({queryKey:["platform-release-catalogue",key],queryFn:()=>apiRequest<Row[]>("/admin/platform/"+key),retry:false});
  const request = useMutation({mutationFn:(input:{id:number;reason:string})=>apiRequest("/admin/platform/"+key+"/"+input.id+"/publish-request",{method:"POST",body:{reason:input.reason}}),onSuccess:async()=>{toast.success("Publication request submitted for independent approval");await qc.invalidateQueries({queryKey:["platform-release-catalogue",key]});},onError:e=>toast.error(describeApiError(e))});
  const decide = useMutation({mutationFn:(input:{id:number;decision:"approval"|"rejection";reason?:string})=>apiRequest("/admin/platform/"+key+"/"+input.id+"/publish-"+input.decision,{method:"POST",...(input.reason?{body:{reason:input.reason}}:{})}),onSuccess:async()=>{toast.success("Publication decision recorded");await qc.invalidateQueries({queryKey:["platform-release-catalogue",key]});},onError:e=>toast.error(describeApiError(e))});
  const title = kind === "product" ? "Product releases" : "Module releases";
  return <section className="rounded-xl border bg-card p-4"><div><h3 className="font-semibold">{title}</h3><p className="text-xs text-muted-foreground">Submit releases for independent approval. The requester cannot approve their own publication.</p></div>
    {query.isLoading?<p className="py-6 text-sm">Loading release catalogue…</p>:query.error?<p role="alert" className="py-6 text-sm text-destructive">{describeApiError(query.error)}</p>:!query.data?.length?<p className="py-6 text-sm text-muted-foreground">No catalogue entries are available.</p>:<div className="mt-4 space-y-3">{query.data.map(row=>{const approval=row.metadata?.publication_approval??{};const pending=approval.status==="pending";const ownRequest=Number(approval.requested_by)===currentUserId;return <article key={row.id} className="rounded-lg border p-3"><div className="flex flex-wrap items-start justify-between gap-3"><div className="min-w-0"><h4 className="font-semibold">{row.name}</h4><p className="text-xs text-muted-foreground">{kind==="product"?row.product_key:row.module_key} · Version {kind==="product"?row.current_version:row.version}</p><p className="mt-1 text-xs text-muted-foreground">Catalogue status: {humanize(row.status)} · Publication request: {humanize(approval.status??"not requested")}</p>{pending&&<p className="mt-1 text-xs text-muted-foreground">Requested by account #{approval.requested_by} · {date(approval.requested_at)} · {approval.reason}</p>}</div><div className="flex flex-wrap gap-2">{canRequest&&row.status!=="active"&&!pending&&<Button size="sm" variant="outline" disabled={request.isPending} onClick={()=>{const reason=window.prompt("Reason for requesting publication (minimum 3 characters):");if(reason&&reason.trim().length>=3)request.mutate({id:row.id,reason:reason.trim()});}}>Request publication</Button>}{canApprove&&pending&&!ownRequest&&<><Button size="sm" disabled={decide.isPending} onClick={()=>{if(window.confirm("Approve publication of "+row.name+"?"))decide.mutate({id:row.id,decision:"approval"});}}>Approve</Button><Button size="sm" variant="destructive" disabled={decide.isPending} onClick={()=>{const reason=window.prompt("Reason for rejecting this publication request:");if(reason&&reason.trim().length>=3)decide.mutate({id:row.id,decision:"rejection",reason:reason.trim()});}}>Reject</Button></>}{pending&&ownRequest&&<span className="rounded-full border px-2 py-1 text-xs text-muted-foreground">Awaiting another approver</span>}</div></div></article>;})}</div>}
  </section>;
}
