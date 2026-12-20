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
  const [reason, setReason] = useState("");
  const subscriptions = useQuery({ queryKey: ["platform-subscriptions", status], queryFn: () => apiRequest<Row[]>("/admin/platform/subscriptions?status=" + status), retry: false });
  const plans = useQuery({ queryKey: ["platform-subscription-plans"], queryFn: () => apiRequest<Row[]>("/admin/platform/subscription-plans"), enabled: canManage, retry: false });
  const lifecycle = useMutation({
    mutationFn: (input: { id: number; action: "suspend" | "reactivate" | "cancel"; reason: string }) => apiRequest("/admin/platform/subscriptions/" + input.id + "/lifecycle", { method: "POST", body: { action: input.action, reason: input.reason } }),
    onSuccess: async () => { toast.success("Subscription updated and audit record saved"); setReason(""); await qc.invalidateQueries({ queryKey: ["platform-subscriptions"] }); },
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
    {canManage && <section className="rounded-xl border bg-card p-4"><h3 className="font-semibold">Subscription plans</h3><p className="text-xs text-muted-foreground">Published plan catalogue. Plan creation and editing remain governed by the existing plan API.</p>{plans.isLoading?<p className="py-4 text-sm">Loading plans…</p>:plans.error?<p role="alert" className="py-4 text-sm text-destructive">{describeApiError(plans.error)}</p>:<div className="mt-3 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">{(plans.data??[]).map(plan=><article key={plan.id} className="rounded-lg border p-3"><h4 className="font-semibold">{plan.name}</h4><p className="text-xs text-muted-foreground">{plan.code} · {plan.interval}</p><p className="mt-2 text-lg font-bold">{plan.currency} {plan.amount}</p><p className="mt-1 text-xs">{plan.is_active?"Available":"Inactive"}</p></article>)}</div>}</section>}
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
