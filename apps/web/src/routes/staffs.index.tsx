import { createFileRoute, Link } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { apiRequest, getAccessToken, getActiveOrganizationId } from "@/lib/api";
import { pageHead } from "@/lib/site";

type Task = {id:number;title?:string;description?:string;status?:string;priority?:string;due_at?:string;department_id?:number;milestones?:Array<{title:string;status:string;due_at?:string}>};
type Employee = {employee_user_id:number;summary:Record<string,number>;status_counts:Record<string,number>;recent_tasks:Task[]};
export const Route=createFileRoute("/staffs/")({
  head:()=>pageHead({title:"Staff Workspace",description:"Personal OneCore tasks and team workspace.",path:"/staffs",noindex:true}),
  component:StaffWorkspace,
});
function StaffWorkspace(){
  const token=getAccessToken(),org=getActiveOrganizationId();
  const dashboard=useQuery({queryKey:["staff-home",org],queryFn:()=>apiRequest<Employee>("/departments/my-dashboard"),enabled:!!token&&!!org,retry:false});
  const tasks=useQuery({queryKey:["staff-home-tasks",org],queryFn:()=>apiRequest<Task[]>("/department-tasks?assigned_to_me=true"),enabled:!!token&&!!org,retry:false});
  const summary=dashboard.data?.summary??{};
  const list=tasks.data??dashboard.data?.recent_tasks??[];
  return <main className="min-h-screen bg-slate-50 px-4 py-7 text-slate-900 md:px-8"><div className="mx-auto max-w-6xl space-y-6">
    <header className="flex flex-wrap items-center justify-between gap-4 rounded-2xl bg-slate-950 p-6 text-white"><div><p className="text-xs font-bold uppercase tracking-[.22em] text-cyan-300">OneCore · Employee portal</p><h1 className="mt-2 text-3xl font-bold">My Workspace</h1><p className="mt-1 text-sm text-slate-300">Your assignments, progress and team communication.</p></div><nav className="flex gap-2"><Link to="/staffs/messages" className="rounded-lg border border-white/30 px-4 py-2 text-sm">Messages</Link><Link to="/app/workflows" className="rounded-lg bg-cyan-300 px-4 py-2 text-sm font-semibold text-slate-950">Workflows</Link></nav></header>
    {!org&&<div className="rounded-xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900">Choose your organization workspace to load your assigned work.</div>}
    {dashboard.error&&<div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">{dashboard.error instanceof Error?dashboard.error.message:"Staff workspace could not be loaded."}</div>}
    <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">{[["Assigned tasks",summary.assigned_tasks],["Awaiting review",summary.awaiting_review],["Overdue",summary.overdue_tasks],["Completion",`${summary.completion_rate??0}%`]].map(([label,value])=><article key={String(label)} className="rounded-xl border bg-white p-5 shadow-sm"><p className="text-sm text-slate-500">{label}</p><p className="mt-2 text-2xl font-bold">{value??"—"}</p></article>)}</section>
    <section className="grid gap-5 lg:grid-cols-[1.5fr_1fr]"><article className="rounded-2xl border bg-white p-5 shadow-sm"><div className="flex items-center justify-between"><h2 className="text-lg font-semibold">My assigned tasks</h2><span className="text-xs text-slate-500">{list.length} records</span></div>
      {tasks.isLoading?<p className="py-8 text-sm text-slate-500">Loading assignments…</p>:list.length===0?<p className="py-8 text-sm text-slate-500">No tasks assigned yet.</p>:<div className="mt-4 divide-y">{list.map(task=><div key={task.id} className="py-4"><div className="flex flex-wrap justify-between gap-2"><h3 className="font-semibold">{task.title??`Task #${task.id}`}</h3><span className="rounded-full bg-slate-100 px-2 py-1 text-xs capitalize">{(task.status??"assigned").replaceAll("_"," ")}</span></div>{task.description&&<p className="mt-1 text-sm text-slate-600">{task.description}</p>}<p className="mt-2 text-xs text-slate-500">Priority: {task.priority??"normal"} · Due: {task.due_at?new Date(task.due_at).toLocaleString():"Not scheduled"}</p>{!!task.milestones?.length&&<ul className="mt-2 space-y-1 text-xs text-slate-600">{task.milestones.map((m,i)=><li key={i}>• {m.title} — {m.status}{m.due_at? ` · ${new Date(m.due_at).toLocaleDateString()}`:""}</li>)}</ul>}</div>)}</div>}
    </article><aside className="space-y-5"><article className="rounded-2xl border bg-white p-5 shadow-sm"><h2 className="font-semibold">My profile</h2><p className="mt-2 text-sm text-slate-500">Signed-in employee account</p><p className="mt-1 font-semibold">{dashboard.data?.employee_user_id? `User #${dashboard.data.employee_user_id}`:"Profile details are managed by your organization administrator."}</p><Link to="/app/settings" className="mt-4 inline-block text-sm font-semibold text-cyan-700">Account settings →</Link></article>
      <article className="rounded-2xl border bg-white p-5 shadow-sm"><h2 className="font-semibold">Schedule & milestones</h2><p className="mt-2 text-sm text-slate-600">Task due dates and milestones are shown with each assignment. A dedicated staff calendar is not exposed by the current API yet.</p></article>
      <article className="rounded-2xl border bg-white p-5 shadow-sm"><h2 className="font-semibold">Progress</h2><div className="mt-3 h-3 overflow-hidden rounded-full bg-slate-100"><div className="h-full rounded-full bg-emerald-500" style={{width:`${Math.max(0,Math.min(100,summary.completion_rate??0))}%`}}/></div><p className="mt-2 text-sm text-slate-500">{summary.approved_tasks??0} approved · {summary.on_time_approved_tasks??0} completed on time</p></article></aside></section>
  </div></main>;
}
