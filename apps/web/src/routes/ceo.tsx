import { useMemo, useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiRequest, apiDownload, apiDownloadAsset, getAccessToken, getActiveOrganizationId } from "@/lib/api";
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
  const [reportFormat, setReportFormat] = useState<"csv"|"pdf"|"xlsx">("xlsx");
  const [reportMonths, setReportMonths] = useState(12);
  const [exportingReport, setExportingReport] = useState(false);
  const [signatureReason, setSignatureReason] = useState("CEO confirms authority under the recorded board or company authorisation");
  const [signatureConfirmed, setSignatureConfirmed] = useState(false);
  const [signatureBusy, setSignatureBusy] = useState(false);
  const signature = useQuery({
    queryKey:["ceo-company-signature"],
    queryFn:()=>apiRequest<{
      version:number; signer_name:string; signer_title:string; authorization_reference:string;
      sha256:string; active:boolean; activated_at:string|null; deactivated_at:string|null;
      activation_key_id:string|null;
    }|null>("/api/v1/admin/legal-documents/company-signature"),
    enabled:!!token, retry:false,
  });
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
  const exportReport = async () => {
    const accessToken = getAccessToken();
    if (!accessToken) { toast.error("Sign in again to export the CEO report"); return; }
    setExportingReport(true);
    try {
      const blob = await apiDownloadAsset(`/corporate/ceo/reports/export?format=${reportFormat}&months=${reportMonths}`);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `onecore-executive-report-${reportMonths}m.${reportFormat}`;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(url);
      toast.success("CEO report exported");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "CEO report export failed");
    } finally {
      setExportingReport(false);
    }
  };
  async function activateCompanySignature() {
    if (!signatureConfirmed || signatureReason.trim().length < 8) {
      toast.error("Confirm the written authority and provide an activation reason.");
      return;
    }
    setSignatureBusy(true);
    try {
      await apiRequest("/api/v1/admin/legal-documents/company-signature/activate", {
        method:"POST", body:{reason:signatureReason.trim(),confirm_authority:true},
      });
      toast.success("CEO signature activated. Ed25519 signing is now enabled.");
      setSignatureConfirmed(false);
      await qc.invalidateQueries({queryKey:["ceo-company-signature"]});
    } catch(error) {
      toast.error(error instanceof Error?error.message:"CEO signature activation failed");
    } finally { setSignatureBusy(false); }
  }

  async function revokeCompanySignature() {
    if (!window.confirm("Revoke the active CEO signature? New document signing will stop immediately.")) return;
    setSignatureBusy(true);
    try {
      await apiRequest("/api/v1/admin/legal-documents/company-signature/revoke", {
        method:"POST", body:{reason:"CEO revoked active company signature"},
      });
      toast.success("CEO signature revoked. New document signing is blocked.");
      await qc.invalidateQueries({queryKey:["ceo-company-signature"]});
    } catch(error) {
      toast.error(error instanceof Error?error.message:"CEO signature revocation failed");
    } finally { setSignatureBusy(false); }
  }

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
        <div className="flex gap-2"><Link to="/admin/project-delivery" className="rounded-lg border border-white/20 px-4 py-2 text-sm hover:bg-white/10">Client projects</Link><Link to="/app/workflows" className="rounded-lg border border-white/20 px-4 py-2 text-sm hover:bg-white/10">Workflow workspace</Link><Link to="/staffs/messages" className="rounded-lg bg-cyan-300 px-4 py-2 text-sm font-semibold text-slate-950">Messages</Link></div>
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
      <section className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-cyan-300/20 bg-cyan-300/[.04] p-5">
        <div><h2 className="font-semibold">Executive report exports</h2><p className="mt-1 text-xs text-slate-400">Download KPIs and monthly trends, including leads, contract value, projects and client quotation requests.</p></div>
        <div className="flex flex-wrap items-center gap-2">
          <label className="text-xs text-slate-300">Period<select value={reportMonths} onChange={e=>setReportMonths(Number(e.target.value))} className="ml-2 h-10 rounded-md border border-white/15 bg-slate-950 px-2 text-sm"><option value={3}>3 months</option><option value={6}>6 months</option><option value={12}>12 months</option><option value={24}>24 months</option><option value={36}>36 months</option></select></label>
          <label className="text-xs text-slate-300">Format<select value={reportFormat} onChange={e=>setReportFormat(e.target.value as "csv"|"pdf"|"xlsx")} className="ml-2 h-10 rounded-md border border-white/15 bg-slate-950 px-2 text-sm"><option value="xlsx">Excel workbook</option><option value="pdf">PDF report</option><option value="csv">CSV data</option></select></label>
          <button disabled={exportingReport} onClick={exportReport} className="rounded-lg bg-cyan-300 px-4 py-2.5 text-sm font-semibold text-slate-950 disabled:opacity-50">{exportingReport?"Preparing…":"Export report"}</button>
        </div>
      </section>
      <section className="rounded-2xl border border-amber-300/25 bg-amber-300/[.04] p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div><h2 className="font-semibold">Official CEO signature activation</h2><p className="mt-1 max-w-3xl text-xs text-slate-400">Activation is restricted to the CEO in an MFA-verified session. It creates a versioned Ed25519 keypair; the private key is encrypted at rest. The uploaded signature image is visual artwork, not the cryptographic signature.</p></div>
          {signature.data?.active ? <span className="rounded-full bg-emerald-300/15 px-3 py-1 text-xs text-emerald-200">Active</span> : <span className="rounded-full bg-amber-300/15 px-3 py-1 text-xs text-amber-200">Not active</span>}
        </div>
        {signature.isLoading ? <p className="mt-4 text-sm text-slate-400">Checking CEO signature configuration…</p> :
          signature.error ? <p role="alert" className="mt-4 text-sm text-amber-200">{signature.error instanceof Error?signature.error.message:"Signature configuration unavailable"}</p> :
          !signature.data ? <p className="mt-4 text-sm text-slate-300">No CEO signature artwork has been uploaded. Ask Root Superadmin to upload the authorised PNG and record its written authority before activation.</p> :
          <div className="mt-4 space-y-3">
            <div className="rounded-xl border border-white/10 bg-slate-950/50 p-3 text-xs">
              <p className="font-semibold text-slate-100">{signature.data.signer_name} · {signature.data.signer_title}</p>
              <p className="mt-1 text-slate-400">Authority: {signature.data.authorization_reference}</p>
              <p className="mt-1 break-all font-mono text-slate-500">Artwork SHA-256: {signature.data.sha256}</p>
              {signature.data.activated_at&&<p className="mt-1 text-emerald-200">Activated {new Date(signature.data.activated_at).toLocaleString()} · Key {signature.data.activation_key_id}</p>}
              {signature.data.deactivated_at&&<p className="mt-1 text-rose-200">Revoked {new Date(signature.data.deactivated_at).toLocaleString()}</p>}
            </div>
            {!signature.data.active ? <div className="space-y-3">
              <label className="grid gap-1 text-xs text-slate-300">Activation reason
                <input value={signatureReason} onChange={e=>setSignatureReason(e.target.value)} minLength={8} maxLength={500} className="h-10 rounded-lg border border-white/15 bg-slate-950 px-3 text-sm text-white"/>
              </label>
              <label className="flex items-start gap-2 text-xs text-slate-300">
                <input type="checkbox" checked={signatureConfirmed} onChange={e=>setSignatureConfirmed(e.target.checked)} className="mt-0.5 size-4"/>
                <span>I am the CEO, I reviewed this signature artwork and confirm the recorded written authority to activate cryptographic signing.</span>
              </label>
              <button disabled={signatureBusy||!signatureConfirmed||signatureReason.trim().length<8} onClick={()=>void activateCompanySignature()} className="rounded-lg bg-amber-300 px-4 py-2 text-sm font-semibold text-slate-950 disabled:opacity-50">{signatureBusy?"Processing…":"Activate CEO signature"}</button>
            </div> : <button disabled={signatureBusy} onClick={()=>void revokeCompanySignature()} className="rounded-lg border border-rose-300/50 px-4 py-2 text-sm font-semibold text-rose-200 disabled:opacity-50">Revoke CEO signature</button>}
          </div>}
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
      <CeoCorporateDocumentDesk />
      <CeoQuotationInbox />
      <footer className="flex flex-wrap justify-between gap-3 border-t border-white/10 pt-4 text-xs text-slate-500"><span>Executive data is read from the existing OneCore database.</span><span>Updated {dashboard.data?.generated_at ? new Date(dashboard.data.generated_at).toLocaleString() : "—"}</span></footer>
    </div>
  </main>;
}


type Quotation = {
  id:number; reference:string; project_name:string; project_description:string;
  client_name:string; client_email:string; client_phone:string; preferred_call_time:string;
  status:string; call_status:string; call_notes:string; next_call_at:string|null;
  last_called_at:string|null; created_at:string;
};

function CeoQuotationInbox() {
  const qc = useQueryClient();
  const [outcomes,setOutcomes] = useState<Record<number,string>>({});
  const [notes,setNotes] = useState<Record<number,string>>({});
  const [nextCalls,setNextCalls] = useState<Record<number,string>>({});
  const rows = useQuery({
    queryKey:["ceo-project-quotations"],
    queryFn:()=>apiRequest<Quotation[]>("/corporate/ceo/quotations"),
    retry:false,
  });
  const saveCall = useMutation({
    mutationFn:({id,call_status,call_notes,next_call_at}:{id:number;call_status:string;call_notes:string;next_call_at:string|null})=>
      apiRequest<Quotation>(`/corporate/ceo/quotations/${id}/call`,{method:"PATCH",body:{call_status,call_notes,next_call_at}}),
    onSuccess:async()=>{toast.success("Client call outcome saved");await qc.invalidateQueries({queryKey:["ceo-project-quotations"]});},
    onError:e=>toast.error(e instanceof Error?e.message:"Call outcome could not be saved"),
  });
  const items=rows.data??[];
  return <section className="rounded-2xl border border-cyan-300/20 bg-cyan-300/[.04] p-5">
    <div className="flex flex-wrap items-center justify-between gap-3"><div><h2 className="text-lg font-semibold">Client project quotations</h2><p className="mt-1 text-xs text-slate-400">Requests submitted by clients. CEO and Root Superadmin can review and contact every requester.</p></div><span className="rounded-full bg-cyan-300/15 px-3 py-1 text-xs text-cyan-200">{items.filter(x=>x.status!=="closed").length} open</span></div>
    {rows.isLoading?<p className="mt-5 text-sm text-slate-400">Loading client requests…</p>:rows.error?<p role="alert" className="mt-5 text-sm text-amber-200">{rows.error instanceof Error?rows.error.message:"Quotation inbox unavailable"}</p>:items.length===0?<p className="mt-5 rounded-xl bg-white/5 p-4 text-sm text-slate-400">No client quotation requests have been submitted yet.</p>:
    <div className="mt-5 space-y-4">{items.map(q=><article key={q.id} className="rounded-xl border border-white/10 bg-slate-900/80 p-4">
      <div className="flex flex-wrap items-start justify-between gap-2"><div><p className="text-xs font-semibold text-cyan-300">{q.reference}</p><h3 className="mt-1 text-base font-semibold">{q.project_name}</h3><p className="mt-1 text-xs text-slate-400">{q.client_name} · {new Date(q.created_at).toLocaleString()}</p></div><span className="rounded-full bg-white/10 px-2 py-1 text-xs capitalize">{q.status.replaceAll("_"," ")}</span></div>
      <p className="mt-3 whitespace-pre-wrap text-sm text-slate-300">{q.project_description}</p>
      <div className="mt-3 grid gap-2 text-sm sm:grid-cols-2"><p><span className="text-slate-500">Email:</span> <a className="text-cyan-200 underline" href={`mailto:${q.client_email}`}>{q.client_email}</a></p><p><span className="text-slate-500">Phone:</span> <a className="text-cyan-200 underline" href={`tel:${q.client_phone}`}>{q.client_phone}</a></p><p className="text-slate-400 sm:col-span-2">Preferred call time: {q.preferred_call_time||"Not specified"}</p></div>
      <div className="mt-4 grid gap-3 border-t border-white/10 pt-4 sm:grid-cols-2">
        <label className="text-xs text-slate-300">Call outcome<select value={outcomes[q.id]??"called"} onChange={e=>setOutcomes(v=>({...v,[q.id]:e.target.value}))} className="mt-1 h-10 w-full rounded-md border border-white/15 bg-slate-950 px-2 text-sm"><option value="called">Called — spoke to client</option><option value="no_answer">No answer</option><option value="left_message">Left a message</option><option value="follow_up">Follow-up required</option></select></label>
        <label className="text-xs text-slate-300">Next call (optional)<input type="datetime-local" value={nextCalls[q.id]??""} onChange={e=>setNextCalls(v=>({...v,[q.id]:e.target.value}))} className="mt-1 h-10 w-full rounded-md border border-white/15 bg-slate-950 px-2 text-sm"/></label>
      </div>
      <label className="mt-3 block text-xs text-slate-300">Call notes<textarea value={notes[q.id]??q.call_notes??""} onChange={e=>setNotes(v=>({...v,[q.id]:e.target.value}))} rows={2} placeholder="Record discussion, requirements, next steps…" className="mt-1 w-full rounded-md border border-white/15 bg-slate-950 px-3 py-2 text-sm"/></label>
      <div className="mt-3 flex flex-wrap gap-2"><a href={`tel:${q.client_phone}`} className="rounded-lg bg-cyan-300 px-4 py-2 text-sm font-semibold text-slate-950">Call client</a><a href={`mailto:${q.client_email}?subject=${encodeURIComponent("OneCore project enquiry "+q.reference)}`} className="rounded-lg border border-white/20 px-4 py-2 text-sm">Email client</a><button disabled={saveCall.isPending} onClick={()=>saveCall.mutate({id:q.id,call_status:outcomes[q.id]??"called",call_notes:notes[q.id]??q.call_notes??"",next_call_at:nextCalls[q.id]?new Date(nextCalls[q.id]).toISOString():null})} className="rounded-lg border border-emerald-300/50 px-4 py-2 text-sm font-semibold text-emerald-200 disabled:opacity-50">Save call outcome</button></div>
      {q.last_called_at&&<p className="mt-2 text-xs text-slate-500">Last call logged: {new Date(q.last_called_at).toLocaleString()} · {q.call_status.replaceAll("_"," ")}</p>}
    </article>)}</div>}
  </section>;
}


type CorporateSignature = { sha256:string; file_sha256?:string|null; algorithm:string; key_id:string; signer_user_id:number; signed_at:string };
type CorporateGovernanceRow = {
  id:number; title?:string; name?:string; contract_number?:string; document_key?:string;
  status:string; version?:number; created_by?:number; uploaded_by?:number; approved_by_user_id?:number|null;
  approved_at?:string|null; signature?:CorporateSignature|null; content_sha256?:string|null;
};

function CeoCorporateDocumentDesk() {
  const qc = useQueryClient();
  const contracts = useQuery({
    queryKey:["ceo-corporate-contracts"],
    queryFn:()=>apiRequest<CorporateGovernanceRow[]>("/corporate/contracts"),
    retry:false,
  });
  const documents = useQuery({
    queryKey:["ceo-corporate-documents"],
    queryFn:()=>apiRequest<CorporateGovernanceRow[]>("/corporate/documents"),
    retry:false,
  });
  const [busy,setBusy] = useState<string|null>(null);

  async function downloadSignedFile(path:string, filename:string) {
    try {
      const blob = await apiDownloadAsset(path);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = filename;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(url);
      toast.success("Verified document download started");
    } catch(error) {
      toast.error(error instanceof Error?error.message:"Document download failed");
    }
  }

  async function action(path:string, key:string, method:"POST"|"GET"="POST") {
    setBusy(key);
    try {
      if(method==="GET") {
        const result = await apiRequest<{verified:boolean}>(path);
        if(!result.verified) throw new Error("The stored file does not match its digital signature");
        toast.success("Digital signature verified against the stored document bytes");
      } else {
        await apiRequest(path,{method:"POST"});
        toast.success("Document governance action recorded");
      }
      await Promise.all([
        qc.invalidateQueries({queryKey:["ceo-corporate-contracts"]}),
        qc.invalidateQueries({queryKey:["ceo-corporate-documents"]}),
      ]);
    } catch(error) {
      toast.error(error instanceof Error?error.message:"Document action could not be completed");
    } finally {
      setBusy(null);
    }
  }

  async function downloadDocument(id:number, name:string) {
    const accessToken=getAccessToken();
    if(!accessToken){toast.error("Sign in again to download the signed document");return;}
    try {
      const blob=await apiDownloadAsset(`/corporate/documents/${id}/download`);
      const url=URL.createObjectURL(blob);
      const link=document.createElement("a");
      link.href=url;link.download=name||`onecore-document-${id}`;
      document.body.appendChild(link);link.click();link.remove();URL.revokeObjectURL(url);
      toast.success("Verified corporate document downloaded");
    } catch(error) {
      toast.error(error instanceof Error?error.message:"Signed document download failed");
    }
  }

  async function downloadContract(id:number, contractNumber:string) {
    const accessToken=getAccessToken();
    if(!accessToken){toast.error("Sign in again to download the signed contract");return;}
    try {
      const blob=await apiDownload(`/corporate/contracts/${id}/pdf`);
      const url=URL.createObjectURL(blob);
      const link=document.createElement("a");
      link.href=url;link.download=`onecore-contract-${contractNumber}.pdf`;
      document.body.appendChild(link);link.click();link.remove();URL.revokeObjectURL(url);
      toast.success("Signed contract PDF downloaded");
    } catch(error) {
      toast.error(error instanceof Error?error.message:"Signed contract download failed");
    }
  }

  const contractRows=contracts.data??[];
  const documentRows=documents.data??[];
  return <section className="rounded-2xl border border-violet-300/20 bg-violet-300/[.04] p-5">
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div><h2 className="text-lg font-semibold">Corporate document approvals & signing</h2><p className="mt-1 text-xs text-slate-400">Review independently prepared contracts and private corporate documents. CEO signing requires an active signature and an MFA-verified session.</p></div>
      <span className="rounded-full bg-violet-300/15 px-3 py-1 text-xs text-violet-200">{contractRows.filter(x=>x.status==="draft").length+documentRows.filter(x=>x.status==="draft").length} drafts awaiting review</span>
    </div>
    {(contracts.error||documents.error)&&<p role="alert" className="mt-4 text-sm text-amber-200">{contracts.error instanceof Error?contracts.error.message:documents.error instanceof Error?documents.error.message:"Corporate document inbox unavailable"}</p>}
    {contracts.isLoading||documents.isLoading?<p className="mt-4 text-sm text-slate-400">Loading corporate document records…</p>:(
      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <div className="space-y-2">
          <h3 className="text-sm font-semibold text-violet-200">Contracts</h3>
          {contractRows.length===0?<p className="rounded-lg bg-white/5 p-3 text-xs text-slate-400">No corporate contracts.</p>:contractRows.map(row=><article key={row.id} className="rounded-lg border border-white/10 bg-slate-950/60 p-3">
            <div className="flex flex-wrap justify-between gap-2"><div><p className="text-xs text-violet-200">{row.contract_number}</p><p className="font-medium">{row.title}</p></div><span className="text-xs capitalize text-slate-400">{row.status}</span></div>
            {row.signature&&<p className="mt-2 break-all text-[10px] text-emerald-200">Ed25519 manifest {row.signature.sha256} · PDF {row.signature.file_sha256??"—"} · {new Date(row.signature.signed_at).toLocaleString()}</p>}
            <div className="mt-3 flex flex-wrap gap-2">
              {row.status==="draft"&&<button disabled={!!busy} onClick={()=>void action(`/corporate/contracts/${row.id}/approve?reason=Independent%20CEO%20review`,`contract-approve-${row.id}`)} className="rounded border border-white/20 px-3 py-1.5 text-xs disabled:opacity-50">Approve</button>}
              {row.status==="approved"&&!row.signature&&<button disabled={!!busy} onClick={()=>void action(`/corporate/contracts/${row.id}/sign?reason=CEO%20authorised%20contract%20signature`,`contract-sign-${row.id}`)} className="rounded bg-violet-300 px-3 py-1.5 text-xs font-semibold text-slate-950 disabled:opacity-50">CEO sign</button>}
              {row.signature&&<button disabled={!!busy} onClick={()=>void action(`/corporate/contracts/${row.id}/verify`,`contract-verify-${row.id}`,"GET")} className="rounded border border-emerald-300/50 px-3 py-1.5 text-xs text-emerald-200 disabled:opacity-50">Verify signature</button>}
              {row.signature&&<button onClick={()=>void downloadSignedFile(`/corporate/contracts/${row.id}/pdf`,`onecore-contract-${row.id}.pdf`)} className="rounded border border-white/20 px-3 py-1.5 text-xs text-slate-200">Download signed PDF</button>}
              {row.signature&&<button onClick={()=>void downloadContract(row.id,row.contract_number??String(row.id))} className="rounded border border-white/20 px-3 py-1.5 text-xs">Download signed PDF</button>}
            </div>
          </article>)}
        </div>
        <div className="space-y-2">
          <h3 className="text-sm font-semibold text-violet-200">Registered corporate documents</h3>
          {documentRows.length===0?<p className="rounded-lg bg-white/5 p-3 text-xs text-slate-400">No registered corporate documents.</p>:documentRows.map(row=><article key={row.id} className="rounded-lg border border-white/10 bg-slate-950/60 p-3">
            <div className="flex flex-wrap justify-between gap-2"><div><p className="font-medium">{row.name}</p><p className="text-[10px] text-slate-500">Document #{row.id} · Version {row.version ?? 1}</p></div><span className="text-xs capitalize text-slate-400">{row.status}</span></div>
            {row.signature&&<p className="mt-2 break-all text-[10px] text-emerald-200">Ed25519 manifest {row.signature.sha256} · file {row.signature.file_sha256??"—"} · {new Date(row.signature.signed_at).toLocaleString()}</p>}
            <div className="mt-3 flex flex-wrap gap-2">
              {row.status==="draft"&&<button disabled={!!busy} onClick={()=>void action(`/corporate/documents/${row.id}/approve?reason=Independent%20document%20review`,`document-approve-${row.id}`)} className="rounded border border-white/20 px-3 py-1.5 text-xs disabled:opacity-50">Approve</button>}
              {row.status==="approved"&&!row.signature&&<button disabled={!!busy} onClick={()=>void action(`/corporate/documents/${row.id}/sign?reason=CEO%20authorised%20document%20signature`,`document-sign-${row.id}`)} className="rounded bg-violet-300 px-3 py-1.5 text-xs font-semibold text-slate-950 disabled:opacity-50">CEO sign</button>}
              {row.signature&&<button disabled={!!busy} onClick={()=>void action(`/corporate/documents/${row.id}/verify`,`document-verify-${row.id}`,"GET")} className="rounded border border-emerald-300/50 px-3 py-1.5 text-xs text-emerald-200 disabled:opacity-50">Verify signature</button>}
              {row.signature&&<button onClick={()=>void downloadSignedFile(`/corporate/documents/${row.id}/download`,(row.name || `onecore-document-${row.id}`))} className="rounded border border-white/20 px-3 py-1.5 text-xs text-slate-200">Download signed file</button>}
              {row.signature&&<button onClick={()=>void downloadDocument(row.id,row.name??String(row.id))} className="rounded border border-white/20 px-3 py-1.5 text-xs">Download verified file</button>}
            </div>
          </article>)}
        </div>
      </div>
    )}
  </section>;
}
