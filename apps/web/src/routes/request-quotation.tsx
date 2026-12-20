import { useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation } from "@tanstack/react-query";
import { publicApiRequest } from "@/lib/api";
import { pageHead } from "@/lib/site";
import { toast } from "sonner";

type FormState = {
  project_name: string; project_description: string; client_name: string;
  client_email: string; client_phone: string; preferred_call_time: string; website: string;
};
const initial: FormState = { project_name:"", project_description:"", client_name:"",
  client_email:"", client_phone:"", preferred_call_time:"", website:"" };

export const Route = createFileRoute("/request-quotation")({
  head: () => pageHead({ title:"Request a Project Quotation", description:"Tell OneCore about your project and request a call from our team.", path:"/request-quotation" }),
  component: RequestQuotation,
});

function RequestQuotation() {
  const [form,setForm] = useState<FormState>(initial);
  const [reference,setReference] = useState("");
  const submit = useMutation({
    mutationFn: () => publicApiRequest<{accepted:boolean;reference?:string;message:string}>("/corporate/public/quotations",{method:"POST",body:form}),
    onSuccess: (result) => { setReference(result.reference ?? ""); setForm(initial); toast.success("Project request received"); },
    onError: (error) => toast.error(error instanceof Error ? error.message : "Unable to submit request"),
  });
  const field = (key:keyof FormState,value:string) => setForm(v=>({...v,[key]:value}));
  if (reference) return <main className="min-h-screen bg-slate-950 px-4 py-16 text-white"><section className="mx-auto max-w-xl rounded-2xl border border-white/10 bg-white/5 p-8 text-center"><p className="text-sm font-semibold uppercase tracking-widest text-cyan-300">OneCore Technologies</p><h1 className="mt-4 text-3xl font-bold">Request received</h1><p className="mt-3 text-slate-300">Thank you. Our team will review your project and contact you using the phone number provided.</p><p className="mt-6 rounded-lg bg-slate-900 p-4 text-lg font-bold">Reference: {reference}</p><button onClick={()=>setReference("")} className="mt-6 rounded-lg bg-cyan-300 px-5 py-3 font-semibold text-slate-950">Submit another request</button></section></main>;
  return <main className="min-h-screen bg-slate-950 px-4 py-10 text-white"><div className="mx-auto max-w-3xl">
    <header className="mb-8"><Link to="/" className="text-sm text-cyan-300">← OneCore home</Link><p className="mt-6 text-xs font-bold uppercase tracking-[.24em] text-cyan-300">OneCore Technologies Ltd</p><h1 className="mt-2 text-3xl font-bold md:text-4xl">Request a Project Quotation</h1><p className="mt-3 max-w-2xl text-slate-300">Share your project requirements and the best number and time to reach you. Our CEO or authorised team will review the request and arrange a call.</p></header>
    <form onSubmit={e=>{e.preventDefault();submit.mutate();}} className="space-y-5 rounded-2xl border border-white/10 bg-white/[.06] p-6">
      <div className="grid gap-4 sm:grid-cols-2">
        <label className="text-sm">Your name<input required minLength={2} maxLength={180} value={form.client_name} onChange={e=>field("client_name",e.target.value)} className="mt-2 w-full rounded-lg border border-white/15 bg-slate-950 px-3 py-3" /></label>
        <label className="text-sm">Company / organisation<input required minLength={3} maxLength={180} value={form.project_name} onChange={e=>field("project_name",e.target.value)} className="mt-2 w-full rounded-lg border border-white/15 bg-slate-950 px-3 py-3" /></label>
        <label className="text-sm">Email address<input required type="email" maxLength={320} value={form.client_email} onChange={e=>field("client_email",e.target.value)} className="mt-2 w-full rounded-lg border border-white/15 bg-slate-950 px-3 py-3" /></label>
        <label className="text-sm">Phone number<input required type="tel" minLength={7} maxLength={40} placeholder="+254 7xx xxx xxx" value={form.client_phone} onChange={e=>field("client_phone",e.target.value)} className="mt-2 w-full rounded-lg border border-white/15 bg-slate-950 px-3 py-3" /></label>
      </div>
      <label className="block text-sm">Project requirements<textarea required minLength={20} maxLength={8000} rows={6} value={form.project_description} onChange={e=>field("project_description",e.target.value)} placeholder="Describe the solution, services, features, scope and expected outcome…" className="mt-2 w-full rounded-lg border border-white/15 bg-slate-950 px-3 py-3" /></label>
      <label className="block text-sm">Preferred time for a call<input maxLength={180} value={form.preferred_call_time} onChange={e=>field("preferred_call_time",e.target.value)} placeholder="e.g. Weekdays, 10am–2pm EAT" className="mt-2 w-full rounded-lg border border-white/15 bg-slate-950 px-3 py-3" /></label>
      <div aria-hidden="true" className="hidden"><label>Website<input tabIndex={-1} autoComplete="off" value={form.website} onChange={e=>field("website",e.target.value)} /></label></div>
      <button disabled={submit.isPending} className="w-full rounded-lg bg-cyan-300 px-5 py-3 font-bold text-slate-950 disabled:opacity-50">{submit.isPending?"Submitting…":"Submit project request"}</button>
      <p className="text-xs text-slate-400">Submitting this form allows OneCore to contact you about this project enquiry.</p>
    </form>
  </div></main>;
}
