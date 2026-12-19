import { useCallback, useEffect, useState } from "react";
import { ClipboardList, RefreshCw, Save, Rocket } from "lucide-react";
import { Button } from "@/components/ui/button";
import { apiRequest, describeApiError } from "@/lib/api";

type Delivery = {
  id:number;
  status:string;
  payload:Record<string,unknown>;
  client_name:string;
  product_name:string;
  quotation_reference:string;
  updated_at:string;
};
const transitions:Record<string,string[]> = {
  planned:["repository_selected","blocked"],
  repository_selected:["customizing","blocked"],
  customizing:["testing","blocked"],
  testing:["customizing","ready_for_deployment","blocked"],
  blocked:["customizing","testing"],
};
const evidenceFields = [
  {key:"version",label:"Release / build version",required:true},
  {key:"environment",label:"Target environment",required:true},
  {key:"acceptance_reference",label:"Test and acceptance evidence reference",required:true},
  {key:"deployment_url",label:"Independent deployment URL (HTTPS)"},
  {key:"milestones",label:"Progress and milestone notes"},
] as const;

export function AssignedDeliveriesPanel(){
  const [items,setItems]=useState<Delivery[]>([]);
  const [selected,setSelected]=useState<Delivery|null>(null);
  const [draft,setDraft]=useState<Record<string,string>>({});
  const [loading,setLoading]=useState(false);
  const [saving,setSaving]=useState(false);
  const [error,setError]=useState("");
  const [notice,setNotice]=useState("");
  const load=useCallback(async()=>{
    setLoading(true);setError("");
    try{
      const rows=await apiRequest<Delivery[]>("/admin/internal-delivery/assigned?limit=250");
      setItems(rows);
      if(selected){
        const fresh=rows.find(row=>row.id===selected.id)??null;
        setSelected(fresh);
        if(fresh)setDraft(Object.fromEntries(evidenceFields.map(field=>[field.key,String(fresh.payload[field.key]??"")])));
      }
    }catch(e){setError(describeApiError(e));}
    finally{setLoading(false);}
  },[selected]);
  useEffect(()=>{void load();},[]);
  function choose(item:Delivery){
    setSelected(item);
    setDraft(Object.fromEntries(evidenceFields.map(field=>[field.key,String(item.payload[field.key]??"")])));
    setNotice("");
  }
  async function saveEvidence(){
    if(!selected)return;
    setSaving(true);setError("");setNotice("");
    try{
      const payload=Object.fromEntries(Object.entries(draft).filter(([,value])=>value.trim()!==""));
      const updated=await apiRequest<Delivery>("/admin/internal-delivery/"+selected.id+"/assigned",{method:"PATCH",body:{payload}});
      setSelected(updated);setNotice("Release evidence and progress notes saved.");await load();
    }catch(e){setError(describeApiError(e));}
    finally{setSaving(false);}
  }
  async function advance(status:string){
    if(!selected)return;
    setSaving(true);setError("");setNotice("");
    try{
      const updated=await apiRequest<Delivery>("/admin/internal-delivery/"+selected.id+"/assigned",{method:"PATCH",body:{status}});
      setSelected(updated);setNotice("Delivery moved to "+status.replaceAll("_"," ")+". Management approval is still required for deployment.");await load();
    }catch(e){setError(describeApiError(e));}
    finally{setSaving(false);}
  }
  return <div className="space-y-5">
    <header className="rounded-xl border bg-card p-5">
      <p className="text-xs font-semibold uppercase tracking-wider text-primary">OneCore developer workspace</p>
      <h2 className="mt-1 text-xl font-bold">My assigned deliveries</h2>
      <p className="mt-1 max-w-3xl text-sm text-muted-foreground">Only work assigned to your staff account appears here. Update progress, version and test evidence. Client records, quotations, scope changes, assignments and final deployment approval remain management-controlled.</p>
    </header>
    {error&&<div role="alert" className="rounded-lg border border-destructive/40 p-3 text-sm text-destructive">{error}</div>}
    {notice&&<div role="status" className="rounded-lg border p-3 text-sm">{notice}</div>}
    <div className="flex justify-end"><Button type="button" variant="outline" disabled={loading} onClick={()=>void load()}><RefreshCw className="mr-2 size-4"/>Refresh assignments</Button></div>
    <div className="grid gap-4 lg:grid-cols-[minmax(220px,0.8fr)_minmax(0,1.5fr)]">
      <section className="space-y-2">
        <h3 className="text-sm font-semibold">Assigned work ({items.length})</h3>
        {loading?<p className="rounded-lg border p-4 text-sm text-muted-foreground">Loading assigned deliveries…</p>:items.length===0?<p className="rounded-lg border border-dashed p-4 text-sm text-muted-foreground">No deliveries are currently assigned to your account.</p>:items.map(item=><button key={item.id} type="button" onClick={()=>choose(item)} className={"block w-full rounded-lg border p-3 text-left hover:border-primary "+(selected?.id===item.id?"border-primary bg-primary/5":"")}><span className="block text-sm font-semibold">{item.client_name} · {item.product_name}</span><span className="mt-1 block text-xs text-muted-foreground">#{item.id} · {item.status.replaceAll("_"," ")} · {new Date(item.updated_at).toLocaleDateString()}</span></button>)}
      </section>
      <section className="space-y-4 rounded-xl border bg-card p-4">
        <div className="flex items-center gap-2"><ClipboardList className="size-4 text-primary"/><h3 className="font-semibold">{selected?"Delivery #"+selected.id:"Select an assigned delivery"}</h3></div>
        {selected?<>
          <div className="grid gap-2 rounded-lg bg-muted/40 p-3 text-sm sm:grid-cols-2">
            <div><span className="text-xs text-muted-foreground">Client</span><p className="font-medium">{selected.client_name}</p></div>
            <div><span className="text-xs text-muted-foreground">Product</span><p className="font-medium">{selected.product_name}</p></div>
            <div><span className="text-xs text-muted-foreground">Quotation</span><p className="font-medium">{selected.quotation_reference}</p></div>
            <div><span className="text-xs text-muted-foreground">Status</span><p className="font-medium capitalize">{selected.status.replaceAll("_"," ")}</p></div>
            <div className="sm:col-span-2"><span className="text-xs text-muted-foreground">Approved scope</span><p className="mt-1 whitespace-pre-wrap">{String(selected.payload.scope??"")}</p></div>
            <div><span className="text-xs text-muted-foreground">Frontend repository</span><p className="mt-1 break-all text-xs">{String(selected.payload.frontend_repository??"")}</p></div>
            <div><span className="text-xs text-muted-foreground">Backend repository</span><p className="mt-1 break-all text-xs">{String(selected.payload.backend_repository??"")}</p></div>
          </div>
          <div className="space-y-3">
            <h4 className="font-semibold">Release evidence and progress</h4>
            {evidenceFields.map(field=><label key={field.key} className="block space-y-1 text-sm"><span className="font-medium">{field.label}{field.required?" *":""}</span>{field.key==="milestones"?<textarea rows={3} maxLength={12000} value={draft[field.key]??""} onChange={e=>setDraft(current=>({...current,[field.key]:e.target.value}))} className="w-full rounded-lg border bg-background px-3 py-2"/>:<input type="text" required={field.required} value={draft[field.key]??""} onChange={e=>setDraft(current=>({...current,[field.key]:e.target.value}))} className="min-h-11 w-full rounded-lg border bg-background px-3"/>}</label>)}
            <Button type="button" disabled={saving} onClick={()=>void saveEvidence()}><Save className="mr-2 size-4"/>Save evidence</Button>
          </div>
          <div className="border-t pt-3">
            <h4 className="font-semibold">Progress stage</h4>
            <p className="mt-1 text-xs text-muted-foreground">You can move work through implementation and testing. Only management can approve deployment, handover or support transitions.</p>
            <div className="mt-3 flex flex-wrap gap-2">{(transitions[selected.status]??[]).map(status=><Button key={status} type="button" variant="outline" disabled={saving} onClick={()=>void advance(status)}><Rocket className="mr-2 size-3.5"/>{status.replaceAll("_"," ")}</Button>)}</div>
          </div>
        </>:<p className="text-sm text-muted-foreground">Choose a delivery from the list to view its approved scope, product repositories and current release requirements.</p>}
      </section>
    </div>
  </div>;
}
