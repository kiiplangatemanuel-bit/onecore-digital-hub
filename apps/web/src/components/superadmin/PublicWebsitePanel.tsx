import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiRequest, describeApiError } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { toast } from "sonner";

type Content = {id:number;section:string;title:string;slug:string;summary:string;body:string;status:string;scheduled_at?:string|null};
const sections=["homepage","pages","news","community","events","careers","docs","partners","developers","trust","status","maintenance"];
export function PublicWebsitePanel(){
 const qc=useQueryClient(); const [status,setStatus]=useState("all"); const [busy,setBusy]=useState<number|null>(null);
 const [form,setForm]=useState({section:"news",title:"",slug:"",summary:"",body:"",audience:"public",seo_title:"",seo_description:""});
 const [schedule,setSchedule]=useState<Record<number,string>>({});
 const query=useQuery({queryKey:["superadmin-public-site-content",status],queryFn:()=>apiRequest<Content[]>("/admin/public-site/content"+(status==="all"?"":"?status="+status)),retry:false});
 async function refresh(){await qc.invalidateQueries({queryKey:["superadmin-public-site-content"]});}
 async function create(e:React.FormEvent){e.preventDefault();try{await apiRequest("/admin/public-site/content",{method:"POST",body:form});setForm({...form,title:"",slug:"",summary:"",body:""});toast.success("Draft saved");await refresh();}catch(err){toast.error(describeApiError(err));}}
 async function action(id:number,kind:string,reason="Reviewed and approved for publication"){
  setBusy(id);try{const suffix=kind==="review"?"/review?decision=approve&reason="+encodeURIComponent(reason):kind==="reject"?"/review?decision=reject&reason="+encodeURIComponent(reason):kind==="publish"?"/publish?reason="+encodeURIComponent(reason):kind==="withdraw"?"/withdraw?reason="+encodeURIComponent(reason):"/submit";
   await apiRequest("/admin/public-site/content/"+id+suffix,{method:"POST"});toast.success("Content workflow updated");await refresh();
  }catch(err){toast.error(describeApiError(err));}finally{setBusy(null);}
 }
 async function scheduleItem(id:number){const value=schedule[id];if(!value)return;try{await apiRequest("/admin/public-site/content/"+id+"/schedule?scheduled_at="+encodeURIComponent(new Date(value).toISOString())+"&reason="+encodeURIComponent("Scheduled by Superadmin"),{method:"POST"});toast.success("Publication scheduled");await refresh();}catch(err){toast.error(describeApiError(err));}}
 return <div className="space-y-6">
  <div><h2 className="text-lg font-semibold">Public website content</h2><p className="text-sm text-muted-foreground">Manage global public content in the existing OneCore database. Drafts remain private until a separate reviewer approves and publishes them.</p></div>
  <form onSubmit={create} className="space-y-3 rounded-xl border bg-card p-4">
   <h3 className="font-semibold">Create content draft</h3>
   <div className="grid gap-3 sm:grid-cols-2">
    <label className="text-xs font-medium">Section<select value={form.section} onChange={e=>setForm({...form,section:e.target.value})} className="mt-1 h-10 w-full rounded-md border bg-background px-3 text-sm">{sections.map(s=><option key={s}>{s}</option>)}</select></label>
    <label className="text-xs font-medium">Title<input required minLength={2} value={form.title} onChange={e=>setForm({...form,title:e.target.value})} className="mt-1 h-10 w-full rounded-md border bg-background px-3 text-sm"/></label>
    <label className="text-xs font-medium">URL slug<input required pattern="[a-z0-9]+(-[a-z0-9]+)*" value={form.slug} onChange={e=>setForm({...form,slug:e.target.value})} className="mt-1 h-10 w-full rounded-md border bg-background px-3 text-sm"/></label>
    <label className="text-xs font-medium">Audience<select value={form.audience} onChange={e=>setForm({...form,audience:e.target.value})} className="mt-1 h-10 w-full rounded-md border bg-background px-3 text-sm"><option value="public">Public website</option></select></label>
   </div>
   <label className="block text-xs font-medium">Summary<input value={form.summary} onChange={e=>setForm({...form,summary:e.target.value})} maxLength={1000} className="mt-1 h-10 w-full rounded-md border bg-background px-3 text-sm"/></label>
   <label className="block text-xs font-medium">Content body<textarea required minLength={1} rows={6} value={form.body} onChange={e=>setForm({...form,body:e.target.value})} className="mt-1 w-full rounded-md border bg-background p-3 text-sm"/></label>
   <div className="grid gap-3 sm:grid-cols-2"><label className="text-xs font-medium">SEO title<input value={form.seo_title} onChange={e=>setForm({...form,seo_title:e.target.value})} className="mt-1 h-10 w-full rounded-md border bg-background px-3 text-sm"/></label><label className="text-xs font-medium">SEO description<input value={form.seo_description} onChange={e=>setForm({...form,seo_description:e.target.value})} className="mt-1 h-10 w-full rounded-md border bg-background px-3 text-sm"/></label></div>
   <Button type="submit">Save draft</Button>
  </form>
  <div className="flex flex-wrap items-center justify-between gap-3"><h3 className="font-semibold">Publishing queue</h3><select value={status} onChange={e=>setStatus(e.target.value)} className="h-9 rounded-md border bg-background px-3 text-sm"><option value="all">All statuses</option>{["draft","pending_review","approved","scheduled","published"].map(s=><option key={s} value={s}>{s.replace("_"," ")}</option>)}</select></div>
  {query.isPending?<p className="text-sm text-muted-foreground">Loading publishing queue…</p>:query.isError?<p role="alert" className="text-sm text-destructive">{describeApiError(query.error)}</p>:(query.data??[]).map(item=><article key={item.id} className="space-y-3 rounded-xl border bg-card p-4">
   <div className="flex flex-wrap items-start justify-between gap-2"><div><p className="font-semibold">{item.title}</p><p className="text-xs text-muted-foreground">{item.section} · /{item.slug} · #{item.id}</p></div><span className="rounded-full border px-2 py-1 text-xs capitalize">{item.status.replace("_"," ")}</span></div>
   {item.summary&&<p className="text-sm text-muted-foreground">{item.summary}</p>}
   <p className="whitespace-pre-wrap text-sm">{item.body}</p>
   <div className="flex flex-wrap gap-2">
    {item.status==="draft"&&<Button size="sm" variant="outline" disabled={busy===item.id} onClick={()=>action(item.id,"submit")}>Submit for review</Button>}
    {item.status==="pending_review"&&<><Button size="sm" disabled={busy===item.id} onClick={()=>action(item.id,"review")}>Approve</Button><Button size="sm" variant="destructive" disabled={busy===item.id} onClick={()=>action(item.id,"reject","Content does not meet publishing requirements")}>Reject</Button></>}
    {item.status==="approved"&&<><Button size="sm" disabled={busy===item.id} onClick={()=>action(item.id,"publish")}>Publish now</Button><input aria-label="Schedule publication" type="datetime-local" value={schedule[item.id]??""} onChange={e=>setSchedule({...schedule,[item.id]:e.target.value})} className="h-9 rounded-md border bg-background px-2 text-xs"/><Button size="sm" variant="outline" disabled={!schedule[item.id]} onClick={()=>scheduleItem(item.id)}>Schedule</Button></>}
    {["published","scheduled","approved","pending_review"].includes(item.status)&&<Button size="sm" variant="destructive" disabled={busy===item.id} onClick={()=>action(item.id,"withdraw")}>Withdraw</Button>}
   </div>
  </article>)}
  {!query.isPending&&!query.isError&&!query.data?.length&&<p className="rounded-xl border p-5 text-sm text-muted-foreground">No content in this publishing queue yet.</p>}
 </div>;
}
