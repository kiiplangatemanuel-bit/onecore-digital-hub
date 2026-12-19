import { useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { publicApiRequest } from "@/lib/api";
import { pageHead } from "@/lib/site";
import { toast } from "sonner";

export const Route = createFileRoute("/project-quotation")({
  head: () => pageHead({ title: "Request a Project Quotation", description: "Tell OneCore about your project and request a call from our executive team.", path: "/project-quotation" }),
  component: ProjectQuotation,
});

type FormState = {client_name:string;company_name:string;email:string;phone:string;project_title:string;project_description:string;budget_range:string;preferred_call_time:string};
const initial:FormState={client_name:"",company_name:"",email:"",phone:"",project_title:"",project_description:"",budget_range:"",preferred_call_time:""};

function ProjectQuotation(){
  const [form,setForm]=useState(initial);
  const [busy,setBusy]=useState(false);
  const [reference,setReference]=useState("");
  const update=(key:keyof FormState,value:string)=>setForm(v=>({...v,[key]:value}));
  async function submit(e:React.FormEvent){
    e.preventDefault();setBusy(true);
    try{
      const result=await publicApiRequest<{reference:string;message:string}>("/quotations/public",{method:"POST",body:form});
      setReference(result.reference);setForm(initial);toast.success("Project request received");
    }catch(err){toast.error(err instanceof Error?err.message:"Unable to submit your request");}
    finally{setBusy(false);}
  }
  const field="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-900 outline-none focus:border-cyan-600 focus:ring-2 focus:ring-cyan-100";
  return <main className="min-h-screen bg-slate-950 px-4 py-10 text-slate-100"><div className="mx-auto max-w-3xl">
    <Link to="/" className="text-sm text-cyan-300 hover:underline">← OneCore home</Link>
    <header className="mt-6"><p className="text-xs font-bold uppercase tracking-[.2em] text-cyan-300">OneCore Technologies</p><h1 className="mt-2 text-3xl font-bold">Request a Project Quotation</h1><p className="mt-2 text-sm text-slate-400">Share your project requirements. Our executive team will review your request and contact you directly by phone.</p></header>
    {reference?<section role="status" className="mt-8 rounded-2xl border border-emerald-300/30 bg-emerald-300/10 p-6"><h2 className="text-xl font-semibold text-emerald-200">Request received</h2><p className="mt-2 text-sm text-slate-200">Your reference is <strong>{reference}</strong>. The OneCore executive team can now review your request and arrange a call.</p><button onClick={()=>setReference("")} className="mt-4 rounded-lg bg-cyan-300 px-4 py-2 text-sm font-semibold text-slate-950">Submit another request</button></section>:
    <form onSubmit={submit} className="mt-8 grid gap-5 rounded-2xl border border-white/10 bg-white p-5 text-slate-900 shadow-xl sm:grid-cols-2 sm:p-7">
      <label className="text-sm font-medium">Your full name *<input required minLength={2} maxLength={180} value={form.client_name} onChange={e=>update("client_name",e.target.value)} className={field}/></label>
      <label className="text-sm font-medium">Company / organisation<input maxLength={200} value={form.company_name} onChange={e=>update("company_name",e.target.value)} className={field}/></label>
      <label className="text-sm font-medium">Email address *<input required type="email" value={form.email} onChange={e=>update("email",e.target.value)} className={field}/></label>
      <label className="text-sm font-medium">Phone number *<input required type="tel" minLength={7} maxLength={40} value={form.phone} onChange={e=>update("phone",e.target.value)} placeholder="+254…" className={field}/></label>
      <label className="text-sm font-medium sm:col-span-2">Project title *<input required minLength={3} maxLength={180} value={form.project_title} onChange={e=>update("project_title",e.target.value)} className={field}/></label>
      <label className="text-sm font-medium sm:col-span-2">Project description and requirements *<textarea required minLength={20} maxLength={10000} rows={5} value={form.project_description} onChange={e=>update("project_description",e.target.value)} placeholder="Describe what you want OneCore to design, build or deliver…" className={field}/></label>
      <label className="text-sm font-medium">Estimated budget (optional)<input maxLength={100} value={form.budget_range} onChange={e=>update("budget_range",e.target.value)} placeholder="e.g. KES 100,000–300,000" className={field}/></label>
      <label className="text-sm font-medium">Preferred time for a call<input maxLength={120} value={form.preferred_call_time} onChange={e=>update("preferred_call_time",e.target.value)} placeholder="e.g. Weekdays, 10am–2pm EAT" className={field}/></label>
      <div className="sm:col-span-2"><p className="text-xs text-slate-500">By submitting, you ask OneCore to contact you about this project enquiry. Do not include passwords or sensitive personal information.</p><button disabled={busy} className="mt-4 w-full rounded-lg bg-slate-950 px-5 py-3 font-semibold text-white disabled:opacity-50">{busy?"Submitting…":"Submit project request"}</button></div>
    </form>}
  </div></main>;
}
