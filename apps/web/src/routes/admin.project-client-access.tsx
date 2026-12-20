import { useEffect, useState, type FormEvent } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiRequest, getAccessToken } from "@/lib/api";
import { pageHead } from "@/lib/site";

type Project = { id:number; name:string; status:string; start_date:string|null; due_date:string|null; representatives_total:number; representatives_accepted:number };
type Representative = { id:number; project_id:number; full_name:string; email:string; phone:string; status:string; created_at:string; email_delivery?:{status:string;attempts:number;provider_status:string;last_error:string;next_attempt_at:string|null;delivered_at:string|null}|null };
type Update = { id:number; title:string; message:string; progress_percent:number; visibility:string; created_at:string; published_at:string|null };

export const Route = createFileRoute("/admin/project-client-access")({
  head:()=>pageHead({title:"Client Project Access",description:"Manage authorised client representatives and approved project updates.",path:"/admin/project-client-access",noindex:true}),
  component:ProjectClientAccess,
});

function ProjectClientAccess(){
  const qc=useQueryClient();
  const [selected,setSelected]=useState<number|null>(null);
  const [contact,setContact]=useState({full_name:"",email:"",phone:""});
  const [update,setUpdate]=useState({title:"",message:"",progress_percent:"0"});
  const [notice,setNotice]=useState("");
  const [error,setError]=useState("");
  const [resending,setResending]=useState<number|null>(null);
  useEffect(()=>{if(!getAccessToken())window.location.replace("/admin/login?next=%2Fadmin%2Fproject-client-access");},[]);
  const projects=useQuery({queryKey:["project-client-access-projects"],queryFn:()=>apiRequest<Project[]>("/corporate/projects/client-portal"),enabled:!!getAccessToken(),retry:false});
  useEffect(()=>{if(selected===null&&projects.data?.length)setSelected(projects.data[0].id);},[projects.data,selected]);
  const reps=useQuery({queryKey:["project-client-representatives",selected],queryFn:()=>apiRequest<Representative[]>("/corporate/projects/"+selected+"/client-representatives"),enabled:!!selected&&!!getAccessToken(),retry:false});
  const updates=useQuery({queryKey:["project-client-updates",selected],queryFn:()=>apiRequest<Update[]>("/corporate/projects/"+selected+"/progress-updates"),enabled:!!selected&&!!getAccessToken(),retry:false});
  const project=projects.data?.find(p=>p.id===selected);
  async function refresh(){
    await Promise.all([
      qc.invalidateQueries({queryKey:["project-client-access-projects"]}),
      qc.invalidateQueries({queryKey:["project-client-representatives",selected]}),
      qc.invalidateQueries({queryKey:["project-client-updates",selected]}),
    ]);
  }
  async function invite(e:FormEvent){
    e.preventDefault();setError("");setNotice("");
    if(!selected)return;
    try{
      const result=await apiRequest<{delivery_status:string}>("/corporate/projects/"+selected+"/client-representatives",{method:"POST",body:contact});
      setContact({full_name:"",email:"",phone:""});
      await refresh();
      setNotice(result.delivery_status==="queued"?"Invitation securely queued for email delivery. The representative receives an individual seven-day invitation.":"Invitation created.");
    }catch(e){setError(e instanceof Error?e.message:"Could not send the invitation.");}
  }
  async function resendInvitation(row:Representative){
    setError("");setNotice("");setResending(row.id);
    try{
      await apiRequest("/corporate/projects/"+selected+"/client-representatives/"+row.id+"/resend",{method:"POST"});
      await refresh();setNotice("A fresh seven-day invitation has been queued. The previous link is invalidated.");
    }catch(e){setError(e instanceof Error?e.message:"Could not resend the invitation.");}
    finally{setResending(null);}
  }
  async function changeStatus(row:Representative,status:"suspended"|"revoked"){
    setError("");setNotice("");
    if(!window.confirm(status==="suspended"?"Suspend this representative's project access?":"Revoke this representative's project access?"))return;
    try{await apiRequest("/corporate/projects/"+selected+"/client-representatives/"+row.id,{method:"PATCH",body:{status}});await refresh();setNotice("Representative access updated.");}
    catch(e){setError(e instanceof Error?e.message:"Could not update access.");}
  }
  async function publish(e:FormEvent){
    e.preventDefault();setError("");setNotice("");
    if(!selected)return;
    try{
      await apiRequest("/corporate/projects/"+selected+"/progress-updates",{method:"POST",body:{...update,progress_percent:Number(update.progress_percent),visibility:"approved"}});
      setUpdate({title:"",message:"",progress_percent:"0"});await refresh();setNotice("Approved progress update published to all active representatives on this project.");
    }catch(e){setError(e instanceof Error?e.message:"Could not publish the update.");}
  }
  const field=(label:string,value:string,onChange:(value:string)=>void,type="text")=><label className="grid gap-1 text-sm"><span className="font-medium">{label}</span><input required type={type} value={value} onChange={e=>onChange(e.target.value)} className="rounded-lg border bg-white p-3"/></label>;
  return <main className="min-h-screen bg-slate-50 px-4 py-8 text-slate-900 md:px-8"><div className="mx-auto max-w-6xl space-y-6">
    <header className="flex flex-wrap items-center justify-between gap-4 rounded-2xl bg-slate-950 p-6 text-white"><div><p className="text-xs font-bold uppercase tracking-[.2em] text-rose-300">OneCore · CEO / Superadmin</p><h1 className="mt-2 text-2xl font-bold">Client project access</h1><p className="mt-1 text-sm text-slate-300">Invite representatives, control access and publish shared project updates.</p></div><a href="/admin/project-delivery-staff" className="rounded-lg border border-white/30 px-4 py-2 text-sm">Staff delivery workspace</a></header>
    {notice&&<p role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-900">{notice}</p>}
    {error&&<p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">{error}</p>}
    {projects.isLoading?<p className="rounded-xl border bg-white p-6">Loading projects…</p>:projects.isError?<p role="alert" className="rounded-xl border bg-red-50 p-5 text-red-800">{projects.error instanceof Error?projects.error.message:"Could not load project access."} This workspace is restricted to the CEO and Root Superadmin.</p>:!projects.data?.length?<p className="rounded-xl border bg-white p-6">No projects are available for client access yet.</p>:<>
      <label className="grid max-w-2xl gap-1 text-sm"><span className="font-medium">Select project</span><select value={selected??""} onChange={e=>setSelected(Number(e.target.value))} className="rounded-lg border bg-white p-3">{projects.data.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</select></label>
      {project&&<section className="grid gap-3 sm:grid-cols-3">
        <article className="rounded-xl border bg-white p-4"><p className="text-xs text-slate-500">Representatives</p><p className="mt-1 text-2xl font-bold">{project.representatives_total}</p><p className="text-xs text-slate-500">Invited or active</p></article>
        <article className="rounded-xl border bg-white p-4"><p className="text-xs text-slate-500">Accepted invitations</p><p className="mt-1 text-2xl font-bold">{project.representatives_accepted}</p><p className="text-xs text-slate-500">Project visibility requires at least two</p></article>
        <article className="rounded-xl border bg-white p-4"><p className="text-xs text-slate-500">Client visibility</p><p className="mt-1 text-lg font-bold">{project.representatives_accepted>=2?"Enabled":"Waiting for acceptance"}</p><p className="text-xs text-slate-500">Both representatives see the same approved updates</p></article>
      </section>}
      <section className="grid gap-5 lg:grid-cols-2">
        <form onSubmit={invite} className="space-y-3 rounded-xl border bg-white p-5"><h2 className="text-lg font-semibold">Invite client representative</h2><p className="text-sm text-slate-600">Each contact receives a separate invitation and creates or activates their own account.</p>{field("Full name",contact.full_name,v=>setContact({...contact,full_name:v}))}{field("Email address",contact.email,v=>setContact({...contact,email:v}),"email")}{field("Phone number",contact.phone,v=>setContact({...contact,phone:v}),"tel")}<button className="rounded-lg bg-rose-700 px-4 py-3 text-sm font-semibold text-white">Send secure invitation</button></form>
        <form onSubmit={publish} className="space-y-3 rounded-xl border bg-white p-5"><h2 className="text-lg font-semibold">Publish approved progress update</h2><p className="text-sm text-slate-600">This update is shared with every active representative on this project. Do not include confidential internal notes.</p>{field("Update title",update.title,v=>setUpdate({...update,title:v}))}<label className="grid gap-1 text-sm"><span className="font-medium">Client-visible update</span><textarea required minLength={2} rows={5} value={update.message} onChange={e=>setUpdate({...update,message:e.target.value})} className="rounded-lg border p-3"/></label>{field("Project progress (%)",update.progress_percent,v=>setUpdate({...update,progress_percent:v}),"number")}<button className="rounded-lg bg-slate-900 px-4 py-3 text-sm font-semibold text-white">Publish to client portal</button></form>
      </section>
      <section className="rounded-xl border bg-white p-5"><h2 className="text-lg font-semibold">Authorised representatives</h2>{reps.isLoading?<p className="py-4 text-sm text-slate-500">Loading representatives…</p>:reps.isError?<p role="alert" className="py-4 text-sm text-red-700">Could not load representatives.</p>:!reps.data?.length?<p className="py-4 text-sm text-slate-500">No representatives have been invited.</p>:<div className="mt-3 divide-y">{reps.data.map(r=><article key={r.id} className="flex flex-wrap items-center justify-between gap-3 py-4"><div><p className="font-semibold">{r.full_name}</p><p className="text-sm text-slate-600">{r.email}{r.phone?" · "+r.phone:""}</p><span className="mt-1 inline-block rounded-full bg-slate-100 px-2 py-1 text-xs capitalize">{r.status}</span>{r.status==="invited"&&<div className="mt-2 text-xs text-slate-600"><p>Email delivery: <strong className="capitalize">{r.email_delivery?.status??"not queued"}</strong> · Provider: <span className="capitalize">{r.email_delivery?.provider_status??"pending"}</span> · Attempts: {r.email_delivery?.attempts??0}/8</p>{r.email_delivery?.last_error&&<p className="mt-1 text-rose-700">Last delivery error: {r.email_delivery.last_error}</p>}{r.email_delivery?.next_attempt_at&&r.email_delivery.status==="pending"&&<p>Next retry: {new Date(r.email_delivery.next_attempt_at).toLocaleString()}</p>}</div>}</div>{(r.status==="active"||r.status==="invited")&&<div className="flex flex-wrap gap-2">{r.status==="invited"&&<button type="button" disabled={resending===r.id} onClick={()=>void resendInvitation(r)} className="rounded-lg border border-rose-300 px-3 py-2 text-xs text-rose-700 disabled:opacity-50">{resending===r.id?"Resending…":"Resend invitation"}</button>}<button type="button" onClick={()=>void changeStatus(r,"suspended")} className="rounded-lg border px-3 py-2 text-xs">Suspend</button><button type="button" onClick={()=>void changeStatus(r,"revoked")} className="rounded-lg border border-red-200 px-3 py-2 text-xs text-red-700">Remove access</button></div>}</article>)}</div>}</section>
      <section className="rounded-xl border bg-white p-5"><h2 className="text-lg font-semibold">Project update history</h2>{updates.isLoading?<p className="py-3 text-sm text-slate-500">Loading updates…</p>:updates.data?.length?<div className="mt-3 divide-y">{updates.data.map(u=><article key={u.id} className="py-3"><div className="flex flex-wrap justify-between gap-2"><p className="font-semibold">{u.title}</p><span className="text-xs capitalize text-slate-500">{u.visibility}</span></div><p className="mt-1 whitespace-pre-wrap text-sm text-slate-600">{u.message}</p><p className="mt-2 text-xs text-slate-500">Progress {u.progress_percent}% · {new Date(u.created_at).toLocaleString()}</p></article>)}</div>:<p className="mt-3 text-sm text-slate-500">No progress updates have been recorded.</p>}</section>
    </>}
    <p className="text-center text-xs text-slate-500">Suspended and revoked representatives cannot access project progress. Internal staff notes are never published from this screen.</p>
  </div></main>;
}
