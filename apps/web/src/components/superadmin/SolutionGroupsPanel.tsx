import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { apiRequest, describeApiError } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { toast } from "sonner";

type Group={id:number;category_key:string;name:string;description:string;workflow:string;status:string;is_custom:boolean;sort_order:number};
const blank={category_key:"",name:"",description:"",workflow:"",status:"draft",sort_order:100};
export function SolutionGroupsPanel({isRoot}:{isRoot:boolean}){
 const qc=useQueryClient();
 const [rows,setRows]=useState<Group[]>([]);const [form,setForm]=useState(blank);const [editing,setEditing]=useState<number|null>(null);const [busy,setBusy]=useState(false);
 const reload=useCallback(async()=>{try{const r=await apiRequest<Group[]>("/admin/platform/solution-groups");setRows(Array.isArray(r)?r:[]);}catch(e){toast.error(describeApiError(e));}},[]);
 useEffect(()=>{void reload();},[reload]);
 function reset(){setForm(blank);setEditing(null);}
 async function save(e:FormEvent){e.preventDefault();if(!isRoot)return;setBusy(true);try{if(editing){await apiRequest("/admin/platform/solution-groups/"+editing,{method:"PATCH",body:{name:form.name,description:form.description,workflow:form.workflow,status:form.status,sort_order:Number(form.sort_order),reason:"Root Superadmin edited custom Solutions group"}});}else{await apiRequest("/admin/platform/solution-groups",{method:"POST",body:{...form,category_key:form.category_key.trim().toLowerCase().replace(/[^a-z0-9]+/g,"-").replace(/^-|-$/g,""),sort_order:Number(form.sort_order)}});}toast.success(editing?"Solutions group updated":"Solutions group created");reset();await reload();await qc.invalidateQueries({queryKey:["superadmin-solution-categories"]});await qc.invalidateQueries({queryKey:["superadmin-solution-groups"]});}catch(e){toast.error(describeApiError(e));}finally{setBusy(false);}}
 function edit(row:Group){setEditing(row.id);setForm({category_key:row.category_key,name:row.name,description:row.description??"",workflow:row.workflow??"",status:row.status,sort_order:row.sort_order});}
 async function archive(row:Group){const reason=window.prompt("Reason for archiving this group (minimum 10 characters):");if(!reason||reason.trim().length<10)return;try{await apiRequest("/admin/platform/solution-groups/"+row.id+"/archive",{method:"POST",body:{reason:reason.trim()}});toast.success("Group archived; historical references retained");await reload();await qc.invalidateQueries({queryKey:["superadmin-solution-categories"]});await qc.invalidateQueries({queryKey:["superadmin-solution-groups"]});}catch(e){toast.error(describeApiError(e));}}
 async function remove(row:Group){const reason=window.prompt("Reason for permanent deletion (minimum 10 characters):");if(!reason||reason.trim().length<10)return;try{await apiRequest("/admin/platform/solution-groups/"+row.id,{method:"DELETE",body:{reason:reason.trim()}});toast.success("Group deleted");await reload();await qc.invalidateQueries({queryKey:["superadmin-solution-categories"]});await qc.invalidateQueries({queryKey:["superadmin-solution-groups"]});}catch(e){toast.error(describeApiError(e));}}
 return <section className="rounded-xl border bg-card p-4 space-y-4">
  <div><h3 className="font-semibold">Solutions groups</h3><p className="mt-1 text-xs text-muted-foreground">Create custom service groups and organise products under them. Built-in OneCore solution groups are protected. Archive retains history; permanent deletion is allowed only when there are no dependent products, modules, prices or packages.</p></div>
  {isRoot&&<form onSubmit={save} className="grid gap-3 sm:grid-cols-2">
   {!editing&&<div><Label htmlFor="solution-group-key">Unique group key</Label><Input id="solution-group-key" required minLength={2} maxLength={80} placeholder="e.g. digital-transformation" value={form.category_key} onChange={e=>setForm(v=>({...v,category_key:e.target.value}))}/></div>}
   <div><Label htmlFor="solution-group-name">Group name</Label><Input id="solution-group-name" required minLength={2} value={form.name} onChange={e=>setForm(v=>({...v,name:e.target.value}))}/></div>
   <div className="sm:col-span-2"><Label htmlFor="solution-group-description">Description</Label><Textarea id="solution-group-description" value={form.description} onChange={e=>setForm(v=>({...v,description:e.target.value}))}/></div>
   <div className="sm:col-span-2"><Label htmlFor="solution-group-workflow">Typical workflow</Label><Textarea id="solution-group-workflow" value={form.workflow} onChange={e=>setForm(v=>({...v,workflow:e.target.value}))}/></div>
   <div><Label htmlFor="solution-group-status">Status</Label><select id="solution-group-status" className="h-10 w-full rounded-md border bg-background px-3 text-sm" value={form.status} onChange={e=>setForm(v=>({...v,status:e.target.value}))}><option value="draft">Draft</option><option value="active">Active</option><option value="disabled">Disabled</option><option value="deprecated">Archived</option></select></div>
   <div><Label htmlFor="solution-group-order">Display order</Label><Input id="solution-group-order" type="number" min={0} value={form.sort_order} onChange={e=>setForm(v=>({...v,sort_order:Number(e.target.value)}))}/></div>
   <div className="sm:col-span-2 flex flex-wrap gap-2"><Button disabled={busy}>{busy?"Saving…":editing?"Save group":"Create Solutions group"}</Button>{editing&&<Button type="button" variant="outline" onClick={reset}>Cancel edit</Button>}</div>
  </form>}
  <div className="grid gap-2 sm:grid-cols-2">{rows.map(row=><article key={row.id} className="rounded-lg border p-3">
   <div className="flex items-start justify-between gap-2"><div className="min-w-0"><p className="font-semibold text-sm">{row.name}</p><p className="text-xs text-muted-foreground">{row.category_key} · {row.status} · {row.is_custom?"Custom":"Built-in"}</p></div>{row.is_custom&&isRoot&&<span className="text-xs font-semibold text-primary">Editable</span>}</div>
   {row.description&&<p className="mt-2 text-xs text-muted-foreground">{row.description}</p>}
   {row.is_custom&&isRoot&&<div className="mt-3 flex flex-wrap gap-2"><Button size="sm" variant="outline" onClick={()=>edit(row)}>Edit</Button><Button size="sm" variant="outline" onClick={()=>void archive(row)}>Archive</Button><Button size="sm" variant="destructive" onClick={()=>void remove(row)}>Delete</Button></div>}
  </article>)}</div>
 </section>;
}
