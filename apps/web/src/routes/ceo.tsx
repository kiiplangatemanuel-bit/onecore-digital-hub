import { useMemo, useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiRequest, getAccessToken, getActiveOrganizationId } from "@/lib/api";
import { pageHead } from "@/lib/site";
import { toast } from "sonner";

type Dashboard = {
  generated_at: string;
  kpis: Record<string, number>;
  pipeline: { stage_counts: Record<string, number>; open_value_kes: string; won_value_kes: string };
  contracts: { active_value_kes: string };
  projects: { status_counts: Record<string, number> };
};
type Workflow = {
  id: number; title?: string; name?: string; description?: string; module_key?: string;
  resource_type?: string; resource_id?: string; status?: string; current_step?: number;
  steps?: Array<{name:string}>; due_at?: string; maker_user_id?: number;
  history?: Array<{decision:string; actor_user_id:number; comment?:string; at:string}>;
};
type Trends = { months: Array<{month:string; leads:number; contracts:number; projects:number}> };

export const Route = createFileRoute("/ceo")({
  head: () => pageHead({ title: "CEO Executive Dashboard", description: "OneCore executive overview, approvals and reporting.", path: "/ceo", noindex: true }),
  component: CeoDashboard,
});

function money(value: unknown) {
  const n = Number(value ?? 0);
  return new Intl.NumberFormat("en-KE", { style:"currency", currency:"KES", maximumFractionDigits:0 }).format(Number.isFinite(n) ? n : 0);
}
function label(value: string) { return value.replaceAll("_"," ").replace(/\\b\\w/g, c => c.toUpperCase()); }

function CeoDashboard() {
  const token = getAccessToken();
  const organizationId = getActiveOrganizationId();
  const qc = useQueryClient();
  const [comments, setComments] = useState<Record<number,string>>({});
  const dashboard = useQuery({
    queryKey:["ceo-executive-dashboard"],
    queryFn:()=>apiRequest<Dashboard>("/corporate/ceo/dashboard"),
    enabled:!!token, retry:false,
  });
  const trends = useQuery({
    queryKey:["ceo-executive-trends"],
    queryFn:()=>apiRequest<Trends>("/corporate/ceo/trends?months=12"),
    enabled:!!token, retry:false,
  });
  const approvals = useQuery({
    queryKey:["ceo-approval-inbox",organizationId],
    queryFn:()=>apiRequest<Workflow[]>("/workflows/tasks?status=pending"),
    enabled:!!token && !!organizationId, retry:false,
  });
  const decision = useMutation({
    mutationFn:({id,decision,comment}:{id:number;decision:"approve"|"reject";comment:string})=>
      apiRequest<Workflow>(`/workflows/instances/${id}/decision`,{method:"POST",body:{decision,comment}}),
    onSuccess:async()=>{toast.success("Decision recorded");await qc.invalidateQueries({queryKey:["ceo-approval-inbox"]});},
    onError:(e)=>toast.error(e instanceof Error?e.message:"Decision could not be recorded"),
  });
  const kpis=dashboard.data?.kpis ?? {};
  const monthly=trends.data?.months ?? [];
  const maxTrend=Math.max(1,...monthly.flatMap(m=>[m.leads,m.contracts,m.projects]));
  const approvalRows=approvals.data ?? [];
  const error = dashboard.error instanceof Error ? dashboard.error.message : "";
  const trendSummary=useMemo(()=>monthly.reduce((a,m)=>({leads:a.leads+m.leads,contracts:a.contracts+m.contracts,projects:a.projects+m.projects}),{leads:0,contracts:0,projects:0}),[monthly]);

  return <main className="min-h-screen bg-slate-950 text-slate-100">
    <div className="mx-auto max-w-7xl space-y-7 px-4 py-6 md:px-8">
      <header className="flex flex-wrap items-center justify-between gap-4 border-b border-white/10 pb-6">
        <div><p className="text-xs font-bold uppercase tracking-[.24em] text-cyan-300">OneCore · Executive Office</p>
          <h1 className="mt-2 text-3xl font-bold md:text-4xl">CEO Dashboard</h1>
          <p className="mt-2 text-sm text-slate-400">Executive performance, decisions and business health.</p></div>
        <div className="flex gap-2"><Link to="/app/workflows" className="rounded-lg border border-white/20 px-4 py-2 text-sm hover:bg-white/10">Workflow workspace</Link><Link to="/staffs/messages" className="rounded-lg bg-cyan-300 px-4 py-2 text-sm font-semibold text-slate-950">Messages</Link></div>
      </header>
      {error && <div role="alert" className="rounded-xl border border-amber-400/40 bg-amber-400/10 p-4 text-sm text-amber-100">{error}. Sign in using a CEO-authorized account.</div>}
      <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {[
          ["Leads",kpis.leads],["Customers",kpis.customers],["Active contracts",kpis.active_contracts],
          ["Active projects",kpis.active_projects],["Active staff",kpis.active_staff],
          ["Open support tickets",kpis.open_support_tickets],["Overdue follow-ups",kpis.overdue_followups],
          ["Contract value",money(dashboard.data?.contracts.active_value_kes)]
        ].map(([name,value])=><article key={String(name)} className="rounded-2xl border border-white/10 bg-white/[.06] p-5">
          <p className="text-sm text-slate-400">{name}</p><p className="mt-3 text-2xl font-bold tabular-nums">{value ?? "—"}</p>
        </article>)}
      </section>
      <section className="grid gap-5 lg:grid-cols-[1.5fr_1fr]">
        <article className="rounded-2xl border border-white/10 bg-white/[.06] p-5">
          <div className="flex flex-wrap items-start justify-between gap-3"><div><h2 className="text-lg font-semibold">Business activity · 12 months</h2><p className="text-xs text-slate-400">New leads, contracts and projects recorded each month</p></div>
            <div className="flex gap-3 text-xs"><span className="text-cyan-300">● Leads</span><span className="text-violet-300">● Contracts</span><span className="text-emerald-300">● Projects</span></div></div>
          {monthly.length ? <div className="mt-6 space-y-3">{monthly.map(m=><div key={m.month} className="grid grid-cols-[76px_1fr] items-center gap-3">
            <span className="text-xs text-slate-400">{m.month}</span><div className="space-y-1">
              {([["leads",m.leads,"bg-cyan-300"],["contracts",m.contracts,"bg-violet-300"],["projects",m.projects,"bg-emerald-300"]] as const).map(([key,val,color])=><div key={key} className="flex items-center gap-2"><div className="h-2 flex-1 overflow-hidden rounded-full bg-white/10"><div className={`h-full rounded-full ${color}`} style={{width:`${Math.max(val?2:0,val/maxTrend*100)}%`}}/></div><span className="w-6 text-right text-[10px] text-slate-400">{val}</span></div>)}
            </div></div>)}</div> : <p className="mt-8 text-sm text-slate-400">Trend history will appear when dated records are available.</p>}
          <p className="mt-4 text-xs text-slate-500">Period totals: {trendSummary.leads} leads · {trendSummary.contracts} contracts · {trendSummary.projects} projects</p>
        </article>
        <article className="rounded-2xl border border-white/10 bg-white/[.06] p-5">
          <h2 className="text-lg font-semibold">Sales pipeline</h2><p className="mt-1 text-xs text-slate-400">Current opportunity distribution</p>
          <div className="mt-5 space-y-4">{Object.entries(dashboard.data?.pipeline.stage_counts ?? {}).map(([stage,count])=><div key={stage}><div className="mb-1 flex justify-between text-sm"><span className="capitalize text-slate-300">{label(stage)}</span><strong>{count}</strong></div><div className="h-2 rounded-full bg-white/10"><div className="h-2 rounded-full bg-cyan-300" style={{width:`${Math.min(100,Number(count)/Math.max(1,...Object.values(dashboard.data?.pipeline.stage_counts ?? {}))*100)}%`}}/></div></div>)}</div>
          <div className="mt-6 grid grid-cols-2 gap-3 border-t border-white/10 pt-4"><div><p className="text-xs text-slate-400">Open pipeline</p><p className="mt-1 font-semibold">{money(dashboard.data?.pipeline.open_value_kes)}</p></div><div><p className="text-xs text-slate-400">Won sales</p><p className="mt-1 font-semibold">{money(dashboard.data?.pipeline.won_value_kes)}</p></div></div>
        </article>
      </section>
      <section className="rounded-2xl border border-white/10 bg-white/[.06] p-5">
        <div className="flex flex-wrap items-center justify-between gap-2"><div><h2 className="text-lg font-semibold">Approval inbox</h2><p className="text-xs text-slate-400">Decisions are permission-checked and maker/checker protected by the workflow service.</p></div><span className="rounded-full bg-cyan-300/15 px-3 py-1 text-xs text-cyan-200">{approvalRows.length} pending</span></div>
        {!organizationId ? <p className="mt-5 rounded-xl bg-white/5 p-4 text-sm text-slate-300">Select an organization workspace to load assigned workflow approvals. Corporate executive metrics remain available independently.</p> :
          approvals.isLoading ? <p className="mt-5 text-sm text-slate-400">Loading assigned approvals…</p> :
          approvals.error ? <p role="alert" className="mt-5 text-sm text-amber-200">{approvals.error instanceof Error?approvals.error.message:"Approval inbox unavailable"}</p> :
          approvalRows.length===0 ? <p className="mt-5 text-sm text-slate-400">No pending approvals assigned to this account.</p> :
          <div className="mt-5 space-y-3">{approvalRows.map(row=><div key={row.id} className="rounded-xl border border-white/10 bg-slate-900/70 p-4">
            <div className="flex flex-wrap justify-between gap-2"><div><h3 className="font-semibold">{row.title ?? row.name ?? `Approval #${row.id}`}</h3><p className="mt-1 text-xs text-slate-400">{row.module_key ?? row.resource_type ?? "Workflow"} · {row.steps?.[row.current_step ?? 0]?.name ?? "Current step"}</p></div><span className="text-xs text-slate-400">{row.due_at ? new Date(row.due_at).toLocaleDateString() : "No due date"}</span></div>
            {row.description && <p className="mt-2 text-sm text-slate-300">{row.description}</p>}
            <textarea aria-label={`Decision comment for approval ${row.id}`} value={comments[row.id]??""} onChange={e=>setComments(v=>({...v,[row.id]:e.target.value}))} placeholder="Decision note (required when rejecting)" className="mt-3 w-full rounded-lg border border-white/15 bg-slate-950 px-3 py-2 text-sm text-white"/>
            <div className="mt-3 flex gap-2"><button disabled={decision.isPending} onClick={()=>decision.mutate({id:row.id,decision:"approve",comment:comments[row.id]??""})} className="rounded-lg bg-emerald-300 px-4 py-2 text-sm font-semibold text-slate-950 disabled:opacity-50">Approve</button><button disabled={decision.isPending || !(comments[row.id]??"").trim()} onClick={()=>decision.mutate({id:row.id,decision:"reject",comment:comments[row.id]??""})} className="rounded-lg border border-rose-400/50 px-4 py-2 text-sm font-semibold text-rose-200 disabled:opacity-50">Reject</button></div>
          </div>)}</div>}
      </section>
      <footer className="flex flex-wrap justify-between gap-3 border-t border-white/10 pt-4 text-xs text-slate-500"><span>Executive data is read from the existing OneCore database.</span><span>Updated {dashboard.data?.generated_at ? new Date(dashboard.data.generated_at).toLocaleString() : "—"}</span></footer>
    </div>
  </main>;
}
