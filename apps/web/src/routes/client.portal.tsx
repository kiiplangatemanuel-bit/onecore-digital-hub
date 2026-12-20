import { useEffect, useState } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { api, apiRequest, getAccessToken } from "@/lib/api";
import { pageHead } from "@/lib/site";

type Project = { id:number; name:string; status:string; start_date:string|null; due_date:string|null };
type Progress = {
  project:{id:number;name:string;status:string;start_date:string|null;due_date:string|null;progress_percent:number};
  milestones:Array<{id:number;title:string;description:string;status:string;progress_percent:number;starts_at:string|null;due_at:string|null;completed_at:string|null}>;
  updates:Array<{id:number;title:string;message:string;progress_percent:number;published_at:string|null}>;
};

export const humanLabel = (value: unknown) => String(value ?? "—").replace(/[._-]+/g," ").replace(/\s+/g," ").trim().replace(/\b\w/g, x => x.toUpperCase()) || "—";

export const Route = createFileRoute("/client/portal")({
  head:()=>pageHead({title:"Client Project Progress",description:"Secure client project progress workspace.",path:"/client/portal",noindex:true}),
  component:ClientProjectPortal,
});

function date(value:string|null|undefined){return value?new Date(value).toLocaleDateString():"Not scheduled";}

function ClientProjectPortal(){
  const [selected,setSelected]=useState<number|null>(null);
  useEffect(()=>{if(!getAccessToken())window.location.replace("/client/login?next=%2Fclient%2Fportal");},[]);
  const projects=useQuery({queryKey:["client-projects"],queryFn:()=>apiRequest<Project[]>("/corporate/client/projects"),enabled:!!getAccessToken(),retry:false});
  useEffect(()=>{if(selected===null&&projects.data?.length)setSelected(projects.data[0].id);},[projects.data,selected]);
  const progress=useQuery({queryKey:["client-project-progress",selected],queryFn:()=>apiRequest<Progress>("/corporate/client/projects/"+selected+"/progress"),enabled:!!selected&&!!getAccessToken(),retry:false});
  const project=progress.data?.project;
  const signOut=()=>{api.logout();window.location.assign("/client/login");};
  return <main className="min-h-screen bg-slate-50 px-4 py-8 text-slate-900 md:px-8">
    <div className="mx-auto max-w-6xl space-y-6">
      <header className="flex flex-wrap items-center justify-between gap-4 rounded-2xl bg-slate-950 p-6 text-white">
        <div><p className="text-xs font-bold uppercase tracking-[.2em] text-rose-300">OneCore · Client workspace</p><h1 className="mt-2 text-2xl font-bold">Project progress</h1><p className="mt-1 text-sm text-slate-300">View milestones and updates approved by your OneCore delivery team.</p></div>
        <button onClick={signOut} className="rounded-lg border border-white/30 px-4 py-2 text-sm">Sign out</button>
      </header>
      {projects.isLoading?<p className="rounded-xl border bg-white p-6">Loading your projects…</p>:projects.isError?<p role="alert" className="rounded-xl border border-red-200 bg-red-50 p-5 text-red-800">{projects.error instanceof Error?projects.error.message:"Could not load projects."}</p>:!projects.data?.length?<section className="rounded-xl border bg-white p-6"><h2 className="font-semibold">Project access is being prepared</h2><p className="mt-2 text-sm text-slate-600">Your project appears here after at least two authorised representatives have accepted their individual invitations. If both representatives have already accepted, contact your OneCore delivery manager.</p></section>:<>
        {projects.data.length>1&&<label className="grid max-w-xl gap-1 text-sm"><span className="font-medium">Your projects</span><select className="rounded-lg border bg-white p-3" value={selected??""} onChange={e=>setSelected(Number(e.target.value))}>{projects.data.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</select></label>}
        {progress.isLoading?<p className="rounded-xl border bg-white p-6">Loading project progress…</p>:progress.isError?<p role="alert" className="rounded-xl border bg-red-50 p-5 text-red-800">{progress.error instanceof Error?progress.error.message:"Project progress is unavailable."}</p>:progress.data&&project&&<>
          <section className="rounded-2xl border bg-white p-6 shadow-sm">
            <div className="flex flex-wrap items-start justify-between gap-4"><div><p className="text-xs uppercase tracking-wide text-slate-500">Project overview</p><h2 className="mt-1 text-xl font-bold">{project.name}</h2><p className="mt-1 text-sm text-slate-600">Status: {humanLabel(project.status)}</p></div><div className="text-right"><p className="text-3xl font-bold tabular-nums">{project.progress_percent}%</p><p className="text-xs text-slate-500">Milestone progress</p></div></div>
            <div className="mt-5 h-3 overflow-hidden rounded-full bg-slate-100"><div className="h-full rounded-full bg-rose-700 transition-all" style={{width:project.progress_percent+"%"}}/></div>
            <div className="mt-4 flex flex-wrap gap-6 text-sm"><p><span className="text-slate-500">Start:</span> {date(project.start_date)}</p><p><span className="text-slate-500">Target delivery:</span> {date(project.due_date)}</p></div>
          </section>
          <section className="rounded-2xl border bg-white p-6 shadow-sm"><h2 className="text-lg font-semibold">Development milestones</h2>{!progress.data.milestones.length?<p className="mt-3 text-sm text-slate-500">Your delivery team has not published milestones yet.</p>:<div className="mt-4 space-y-4">{progress.data.milestones.map(m=><article key={m.id} className="border-b pb-4 last:border-0"><div className="flex flex-wrap justify-between gap-2"><div><h3 className="font-semibold">{m.title}</h3><p className="mt-1 text-sm text-slate-600">{m.description}</p></div><span className="rounded-full bg-slate-100 px-3 py-1 text-xs capitalize">{humanLabel(m.status)}</span></div><div className="mt-3 flex items-center gap-3"><div className="h-2 flex-1 overflow-hidden rounded-full bg-slate-100"><div className="h-full bg-rose-700" style={{width:m.progress_percent+"%"}}/></div><span className="w-10 text-right text-sm tabular-nums">{m.progress_percent}%</span></div><p className="mt-2 text-xs text-slate-500">Due: {date(m.due_at)}{m.completed_at?" · Completed: "+date(m.completed_at):""}</p></article>)}</div>}</section>
          <section className="rounded-2xl border bg-white p-6 shadow-sm"><h2 className="text-lg font-semibold">Approved project updates</h2>{!progress.data.updates.length?<p className="mt-3 text-sm text-slate-500">No client updates have been published yet.</p>:<div className="mt-4 space-y-4">{progress.data.updates.map(u=><article key={u.id} className="rounded-xl bg-slate-50 p-4"><div className="flex flex-wrap justify-between gap-2"><h3 className="font-semibold">{u.title}</h3><span className="text-xs text-slate-500">{date(u.published_at)}</span></div><p className="mt-2 whitespace-pre-wrap text-sm text-slate-700">{u.message}</p><p className="mt-3 text-xs font-semibold text-rose-700">Project progress: {u.progress_percent}%</p></article>)}</div>}</section>
        </>}
      </>}
      <p className="text-center text-xs text-slate-500">This workspace shows only approved project progress. Internal OneCore discussions and confidential working documents are not available here.</p>
    </div>
  </main>;
}
