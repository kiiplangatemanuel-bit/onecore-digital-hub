import { useEffect, useState, type FormEvent } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiRequest, getAccessToken } from "@/lib/api";
import { pageHead } from "@/lib/site";

type Project={id:number;name:string;status:string;start_date:string|null;due_date:string|null};
type Milestone={id:number;title:string;description:string;status:string;progress_percent:number;due_at:string|null};
type Update={id:number;title:string;message:string;progress_percent:number;visibility:string;created_at:string};

export const Route=createFileRoute("/admin/project-delivery-staff")({
  head:()=>pageHead({title:"Staff Project Delivery",description:"Assigned OneCore product delivery workspace.",path:"/admin/project-delivery-staff",noindex:true}),
  component:StaffProjectDelivery,
});

function StaffProjectDelivery(){
  const qc=useQueryClient();
  const [selected,setSelected]=useState<number|null>(null);
  const [milestone,setMilestone]=useState({title:"",description:"",status:"planned",progress_percent:"0",due_at:""});
  const [update,setUpdate]=useState({title:"",message:"",progress_percent:"0"});
  const [notice,setNotice]=useState("");
  useEffect(()=>{if(!getAccessToken())window.location.replace("/admin/login?next=%2Fadmin%2Fproject-delivery-staff");},[]);
  const projects=useQuery({queryKey:["staff-delivery-projects"],queryFn:()=>apiRequest<Project[]>("/corporate/staff/project-delivery/projects"),enabled:!!getAccessToken(),retry:false});
  useEffect(()=>{if(selected===null&&projects.data?.length)setSelected(projects.data[0].id);},[projects.data,selected]);
  const milestones=useQuery({queryKey:["staff-delivery-milestones",selected],queryFn:()=>apiRequest<Milestone[]>("/corporate/projects/"+selected+"/milestones"),enabled:!!selected&&!!getAccessToken(),retry:false});
  const updates=useQuery({queryKey:["staff-delivery-updates",selected],queryFn:()=>apiRequest<Update[]>("/corporate/projects/"+selected+"/progress-updates"),enabled:!!selected&&!!getAccessToken(),retry:false});
  async function refresh(){await Promise.all([qc.invalidateQueries({queryKey:["staff-delivery-projects"]}),qc.invalidateQueries({queryKey:["staff-delivery-milestones",selected]}),qc.invalidateQueries({queryKey:["staff-delivery-updates",selected]})]);}
  async function updateMilestone(row:Milestone){
    const raw=window.prompt("Milestone progress (0–100)",String(row.progress_percent));
    if(raw===null)return;
    const percent=Number(raw);
    if(!Number.isInteger(percent)||percent<0||percent>100){setNotice("Enter a whole percentage from 0 to 100.");return;}
    const status=window.prompt("Status: planned, in_progress, blocked or completed",row.status);
    if(status===null)return;
    if(!["planned","in_progress","blocked","completed"].includes(status)){setNotice("Choose a valid milestone status.");return;}
    try{await apiRequest("/corporate/projects/"+selected+"/milestones/"+row.id,{method:"PATCH",body:{progress_percent:percent,status}});await refresh();setNotice("Milestone progress updated.");}
    catch(e){setNotice(e instanceof Error?e.message:"Could not update milestone.");}
  }
  async function save(path:string,body:unknown){setNotice("");try{await apiRequest(path,{method:"POST",body});await refresh();setNotice("Saved. Client-visible publication remains with the CEO or Root Superadmin.");}catch(e){setNotice(e instanceof Error?e.message:"Could not save delivery update.");}}
  function addMilestone(e:FormEvent){e.preventDefault();if(!selected)return;void save("/corporate/projects/"+selected+"/milestones",{...milestone,progress_percent:Number(milestone.progress_percent),due_at:milestone.due_at?new Date(milestone.due_at).toISOString():null});setMilestone({title:"",description:"",status:"planned",progress_percent:"0",due_at:""});}
  function addUpdate(e:FormEvent){e.preventDefault();if(!selected)return;void save("/corporate/projects/"+selected+"/progress-updates",{...update,progress_percent:Number(update.progress_percent),visibility:"internal"});setUpdate({title:"",message:"",progress_percent:"0"});}
  const field=(label:string,value:string,onChange:(v:string)=>void,type="text")=><label className="grid gap-1 text-sm"><span className="font-medium">{label}</span><input required type={type} value={value} onChange={e=>onChange(e.target.value)} className="rounded-lg border bg-white p-2.5"/></label>;
  const project=projects.data?.find(p=>p.id===selected);
  return <main className="min-h-screen bg-slate-50 px-4 py-8 text-slate-900 md:px-8"><div className="mx-auto max-w-6xl space-y-6">
    <header className="rounded-2xl bg-slate-950 p-6 text-white"><p className="text-xs font-bold uppercase tracking-[.2em] text-rose-300">OneCore · Staff workspace</p><h1 className="mt-2 text-2xl font-bold">Assigned product delivery</h1><p className="mt-1 text-sm text-slate-300">Update milestones and submit internal progress notes for projects assigned to you.</p></div></header><a href="/admin/project-client-access" className="inline-block rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm">Manage client access</a>
    {notice&&<p role="status" className="rounded-lg border bg-white p-3 text-sm">{notice}</p>}
    {projects.isLoading?<p className="rounded-xl border bg-white p-6">Loading assigned projects…</p>:projects.isError?<p role="alert" className="rounded-xl bg-red-50 p-5 text-red-800">{projects.error instanceof Error?projects.error.message:"Could not load projects."}</p>:!projects.data?.length?<p className="rounded-xl border bg-white p-6">No active projects are assigned to your account. Contact your delivery manager if this is unexpected.</p>:<>
      <section className="grid gap-3 md:grid-cols-3">{projects.data.map(p=><button key={p.id} onClick={()=>setSelected(p.id)} className={"rounded-xl border p-4 text-left "+(selected===p.id?"border-rose-700 bg-rose-50":"bg-white")}><p className="font-semibold">{p.name}</p><p className="mt-1 text-xs text-slate-500">#{p.id} · {p.status}</p><p className="mt-2 text-xs text-slate-500">Due {p.due_date?new Date(p.due_date).toLocaleDateString():"Not scheduled"}</p></button>)}</section>
      {project&&<><section className="rounded-xl border bg-white p-5"><h2 className="text-lg font-bold">{project.name}</h2><p className="text-sm text-slate-500">Project #{project.id} · {project.status}</p></section>
        <section className="grid gap-5 lg:grid-cols-2"><form onSubmit={addMilestone} className="space-y-3 rounded-xl border bg-white p-5"><h2 className="font-semibold">Add development milestone</h2>{field("Milestone title",milestone.title,v=>setMilestone({...milestone,title:v}))}<label className="grid gap-1 text-sm"><span className="font-medium">Description</span><textarea rows={3} value={milestone.description} onChange={e=>setMilestone({...milestone,description:e.target.value})} className="rounded-lg border p-3"/></label><div className="grid grid-cols-2 gap-3">{field("Progress %",milestone.progress_percent,v=>setMilestone({...milestone,progress_percent:v}),"number")}<label className="grid gap-1 text-sm"><span className="font-medium">Status</span><select value={milestone.status} onChange={e=>setMilestone({...milestone,status:e.target.value})} className="rounded-lg border p-2.5"><option value="planned">Planned</option><option value="in_progress">In progress</option><option value="blocked">Blocked</option><option value="completed">Completed</option></select></label></div>{field("Due date",milestone.due_at,v=>setMilestone({...milestone,due_at:v}),"date")}<button className="rounded-lg bg-rose-700 px-4 py-2.5 text-sm font-semibold text-white">Save milestone</button></form>
        <form onSubmit={addUpdate} className="space-y-3 rounded-xl border bg-white p-5"><h2 className="font-semibold">Submit internal progress note</h2>{field("Update title",update.title,v=>setUpdate({...update,title:v}))}<label className="grid gap-1 text-sm"><span className="font-medium">Progress details</span><textarea required rows={5} value={update.message} onChange={e=>setUpdate({...update,message:e.target.value})} className="rounded-lg border p-3"/></label>{field("Progress %",update.progress_percent,v=>setUpdate({...update,progress_percent:v}),"number")}<p className="text-xs text-slate-500">Staff submissions are internal by default. The CEO or Root Superadmin reviews and publishes client-visible updates.</p><button className="rounded-lg bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white">Submit internal update</button></form></section>
        <section className="grid gap-5 lg:grid-cols-2"><div className="rounded-xl border bg-white p-5"><h2 className="font-semibold">Milestone status</h2>{(milestones.data||[]).map(m=><article key={m.id} className="border-b py-3 last:border-0"><div className="flex justify-between gap-2"><p className="font-medium">{m.title}</p><span className="text-xs">{m.progress_percent}%</span></div><p className="text-xs text-slate-500">{m.status} · Due {m.due_at?new Date(m.due_at).toLocaleDateString():"—"}</p><button type="button" onClick={()=>void updateMilestone(m)} className="mt-2 rounded border px-2 py-1 text-xs">Update progress</button></article>)}</div><div className="rounded-xl border bg-white p-5"><h2 className="font-semibold">Progress note history</h2>{(updates.data||[]).map(u=><article key={u.id} className="border-b py-3 last:border-0"><div className="flex justify-between gap-2"><p className="font-medium">{u.title}</p><span className="text-xs">{u.visibility}</span></div><p className="mt-1 whitespace-pre-wrap text-sm text-slate-600">{u.message}</p></article>)}</div></section>
      </>}
    </>}
  </div></main>;
}
