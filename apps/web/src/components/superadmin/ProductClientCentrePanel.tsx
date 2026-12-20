import { useCallback, useEffect, useState } from "react";
import { RefreshCw, Plus, Save, FolderKanban, Building2, FileText, Rocket, MessageSquare } from "lucide-react";
import { Button } from "@/components/ui/button";
import { apiRequest, describeApiError } from "@/lib/api";

type Kind = "client" | "product" | "quotation" | "delivery" | "activity";
type RecordItem = { id:number; kind:Kind; status:string; payload:Record<string, unknown>; created_at:string; updated_at:string };
type StaffUser = {id:number;full_name:string;email:string;platform_role:string};
const humanLabel = (value: unknown) => String(value ?? "—").replace(/[._-]+/g," ").replace(/\s+/g," ").trim().replace(/\b\w/g, x => x.toUpperCase()) || "—";
const tabs: Array<{id:Kind;label:string;icon:typeof Building2}> = [
  {id:"client",label:"Internal clients",icon:Building2},
  {id:"product",label:"Product catalogue",icon:FolderKanban},
  {id:"quotation",label:"Quotation intake",icon:FileText},
  {id:"delivery",label:"Product delivery",icon:Rocket},
  {id:"activity",label:"Correspondence & follow-up",icon:MessageSquare},
];
const fields: Record<Kind,Array<{key:string;label:string;required?:boolean;placeholder?:string}>> = {
  client:[
    {key:"name",label:"Client / organisation name",required:true},
    {key:"primary_contact",label:"Primary contact name and details",required:true},
    {key:"email",label:"Email"},{key:"phone",label:"Phone"},{key:"source_reference",label:"Received request / quotation reference"},
    {key:"notes",label:"Internal notes"},
  ],
  product:[
    {key:"name",label:"Product / service name",required:true},
    {key:"description",label:"Product description"},
    {key:"frontend_repository",label:"Reusable frontend repository",required:true},
    {key:"backend_repository",label:"Reusable backend repository",required:true},
  ],
  quotation:[
    {key:"client_id",label:"Internal client record ID",required:true},
    {key:"product",label:"Requested product or service",required:true},
    {key:"request_summary",label:"Requested scope / requirements",required:true},
    {key:"source_reference",label:"Source document reference (secure file ID or reference)",required:true},
    {key:"requested_timeline",label:"Requested timeline"},
    {key:"quote_reference",label:"Quotation reference"},
    {key:"quoted_amount",label:"Quoted amount"},{key:"currency",label:"Currency (e.g. KES)"},
    {key:"valid_until",label:"Quotation valid until"},{key:"follow_up_at",label:"Next follow-up date"},
    {key:"assigned_staff_user_id",label:"Assigned OneCore staff user ID"},
    {key:"commercial_notes",label:"Commercial notes"},
  ],
  delivery:[
    {key:"client_id",label:"Internal client record ID",required:true},
    {key:"quotation_id",label:"Accepted quotation record ID",required:true},
    {key:"product_id",label:"Product catalogue record ID",required:true},
    {key:"scope",label:"Approved customization scope",required:true},
    {key:"assigned_developer_user_id",label:"Assigned OneCore developer user ID"},{key:"version",label:"Release / version"},
    {key:"acceptance_reference",label:"Test and acceptance evidence reference"},
    {key:"deployment_url",label:"Deployment URL"},{key:"environment",label:"Target environment"},
    {key:"milestones",label:"Milestones and acceptance notes"},
  ],
  activity:[
    {key:"client_id",label:"Internal client record ID",required:true},
    {key:"quotation_id",label:"Related quotation (optional)"},
    {key:"activity_type",label:"Contact method / activity type",required:true},
    {key:"summary",label:"Correspondence summary and outcome",required:true},
    {key:"occurred_at",label:"Date and time"},
    {key:"follow_up_at",label:"Next follow-up date"},
    {key:"assigned_staff_user_id",label:"Responsible OneCore staff user ID"},
  ],
};
const allowedNext: Record<Kind,Record<string,string[]>> = {
  client:{active:["inactive"],inactive:["active"]},
  product:{active:["inactive"],inactive:["active"]},
  activity:{logged:[]},
  quotation:{
    received:["reviewing","cancelled"],reviewing:["drafting","declined","cancelled"],
    drafting:["submitted","declined","cancelled"],submitted:["accepted","declined","cancelled"],
    accepted:[],declined:[],cancelled:[],
  },
  delivery:{
    planned:["repository_selected","blocked"],repository_selected:["customizing","blocked"],
    customizing:["testing","blocked"],testing:["customizing","ready_for_deployment","blocked"],
    ready_for_deployment:["deployed","blocked"],deployed:["handed_over","support"],
    handed_over:["support"],support:["support"],blocked:["planned","customizing","testing"],
  },
};
export function ProductClientCentrePanel({canManage}:{canManage:boolean}) {
  const [kind,setKind]=useState<Kind>("client");
  const [records,setRecords]=useState<RecordItem[]>([]);
  const [clients,setClients]=useState<RecordItem[]>([]);
  const [products,setProducts]=useState<RecordItem[]>([]);
  const [quotations,setQuotations]=useState<RecordItem[]>([]);
  const [staff,setStaff]=useState<StaffUser[]>([]);
  const [selected,setSelected]=useState<RecordItem|null>(null);
  const [draft,setDraft]=useState<Record<string,string>>({});
  const [creating,setCreating]=useState(false);
  const [loading,setLoading]=useState(false);
  const [saving,setSaving]=useState(false);
  const [error,setError]=useState<string|null>(null);
  const [notice,setNotice]=useState<string|null>(null);
  const load=useCallback(async()=>{
    setLoading(true);setError(null);
    try {
      const [rows,clientRows,productRows,quotationRows]=await Promise.all([
        apiRequest<RecordItem[]>(`/admin/internal-delivery?kind=${kind}`),
        apiRequest<RecordItem[]>("/admin/internal-delivery?kind=client&limit=1000"),
        apiRequest<RecordItem[]>("/admin/internal-delivery?kind=product&limit=1000"),
        apiRequest<RecordItem[]>("/admin/internal-delivery?kind=quotation&limit=1000"),
      ]);
      setRecords(rows);setClients(clientRows);setProducts(productRows);setQuotations(quotationRows);
      const staffRows=await apiRequest<StaffUser[]>("/admin/internal-delivery/staff?limit=500").catch(()=>[]);
      setStaff(staffRows.filter(person=>person.platform_role!=="customer"));
    }
    catch(e){setError(describeApiError(e));} finally{setLoading(false);}
  },[kind]);
  useEffect(()=>{void load();setSelected(null);setCreating(false);},[load]);
  function beginCreate(){setSelected(null);setDraft({});setCreating(true);setNotice(null);}
  function selectRecord(item:RecordItem){setSelected(item);setDraft(Object.fromEntries(fields[item.kind].map(f=>[f.key,String(item.payload[f.key]??"")])));setCreating(false);setNotice(null);}
  async function save(){
    setSaving(true);setError(null);setNotice(null);
    try {
      const payload=Object.fromEntries(Object.entries(draft).filter(([,v])=>v.trim()!==""));
      if(creating){
        const created=await apiRequest<RecordItem>("/admin/internal-delivery",{method:"POST",body:{kind,payload}});
        setSelected(created);setCreating(false);setNotice("Internal record created and audit event recorded.");
      } else if(selected){
        const updated=await apiRequest<RecordItem>(`/admin/internal-delivery/${selected.id}`,{method:"PATCH",body:{payload}});
        setSelected(updated);setNotice("Record updated and audit event recorded.");
      }
      await load();
    } catch(e){setError(describeApiError(e));} finally{setSaving(false);}
  }
  async function changeStatus(status:string){
    if(!selected)return;
    setSaving(true);setError(null);
    try{const updated=await apiRequest<RecordItem>(`/admin/internal-delivery/${selected.id}`,{method:"PATCH",body:{status}});setSelected(updated);await load();}
    catch(e){setError(describeApiError(e));}finally{setSaving(false);}
  }
  return <div className="space-y-5">
    <header className="rounded-xl border bg-card p-5">
      <p className="text-xs font-semibold uppercase tracking-wider text-primary">OneCore internal operations</p>
      <h2 className="mt-1 text-xl font-bold">Client intake, quotations &amp; product delivery</h2>
      <p className="mt-1 max-w-3xl text-sm text-muted-foreground">Register clients from requests received by OneCore. Track quotation review, then link approved work to the separate frontend and backend repositories used for customization, testing and independent deployment. This does not create a customer organisation or portal.</p>
    </header>
    <div className="flex flex-wrap items-center gap-2" role="tablist" aria-label="Internal delivery records">
      {tabs.map(t=>{const Icon=t.icon;return <button key={t.id} type="button" role="tab" aria-selected={kind===t.id} onClick={()=>setKind(t.id)} className={`inline-flex min-h-11 items-center gap-2 rounded-lg border px-3 text-sm font-medium ${kind===t.id?"border-primary bg-primary text-primary-foreground":"bg-card hover:bg-muted"}`}><Icon className="size-4"/>{t.label}</button>})}
      <span className="flex-1"/>
      <Button type="button" variant="outline" onClick={()=>void load()} disabled={loading}><RefreshCw className="mr-2 size-4"/>Refresh</Button>
      {canManage&&<Button type="button" onClick={beginCreate}><Plus className="mr-2 size-4"/>New {kind}</Button>}
    </div>
    {error&&<div role="alert" className="rounded-lg border border-destructive/40 bg-destructive/5 p-3 text-sm">{error}</div>}
    {notice&&<div role="status" className="rounded-lg border border-emerald-300 bg-emerald-50 p-3 text-sm text-emerald-900">{notice}</div>}
    <div className="grid gap-4 lg:grid-cols-[minmax(220px,0.8fr)_minmax(0,1.5fr)]">
      <section className="space-y-2">
        <h3 className="text-sm font-semibold">{tabs.find(t=>t.id===kind)?.label} ({records.length})</h3>
        {loading?<p className="rounded-lg border p-4 text-sm text-muted-foreground">Loading records…</p>:records.length===0?<p className="rounded-lg border border-dashed p-4 text-sm text-muted-foreground">No internal records yet. Create one from a real client request.</p>:records.map(item=><button key={item.id} type="button" onClick={()=>selectRecord(item)} className={`block w-full rounded-lg border p-3 text-left hover:border-primary ${selected?.id===item.id?"border-primary bg-primary/5":""}`}><span className="block text-sm font-semibold">{String(item.payload.name??item.payload.product??item.payload.scope??item.payload.summary??`Record #${item.id}`)}</span><span className="mt-1 block text-xs text-muted-foreground">#{item.id} · {humanLabel(item.status)} · {new Date(item.updated_at).toLocaleDateString()}</span></button>)}
      </section>
      <section className="space-y-4 rounded-xl border bg-card p-4">
        <div className="flex items-center justify-between gap-2"><h3 className="font-semibold">{creating?`New ${kind}`:selected?`Edit record #${selected.id}`:"Select a record"}</h3>{selected&&<span className="rounded-full bg-muted px-2 py-1 text-xs capitalize">{humanLabel(selected.status)}</span>}</div>
        {selected?.kind==="delivery"&&<div className="grid gap-2 rounded-lg bg-muted/40 p-3 text-xs sm:grid-cols-2"><div><span className="font-semibold">Frontend repository</span><p className="mt-1 break-all">{String(selected.payload.frontend_repository??"Not selected")}</p></div><div><span className="font-semibold">Backend repository</span><p className="mt-1 break-all">{String(selected.payload.backend_repository??"Not selected")}</p></div><div><span className="font-semibold">Deployment URL</span><p className="mt-1 break-all">{String(selected.payload.deployment_url??"Not deployed")}</p></div><div><span className="font-semibold">Assigned developer</span><p className="mt-1">{staff.find(person=>person.id===Number(selected.payload.assigned_developer_user_id))?.full_name??String(selected.payload.assigned_developer_user_id??"Not assigned")}</p></div></div>}
        {(creating||selected)?<>
          {fields[kind].map(f=><label key={f.key} className="block space-y-1 text-sm"><span className="font-medium">{f.label}{f.required?" *":""}</span>{(f.key==="assigned_staff_user_id"||f.key==="assigned_developer_user_id")?<select disabled={selected?.kind==="activity"&&!creating} value={draft[f.key]??""} onChange={e=>setDraft(d=>({...d,[f.key]:e.target.value}))} className="min-h-11 w-full rounded-lg border bg-background px-3"><option value="">Unassigned</option>{staff.filter(person=>f.key==="assigned_developer_user_id"?person.platform_role==="product_developer":person.platform_role!=="customer").map(person=><option key={person.id} value={person.id}>{person.full_name||person.email} · {humanLabel(person.platform_role)}</option>)}</select>:f.key==="client_id"?<select required={f.required} disabled={selected?.kind==="activity"&&!creating} value={draft[f.key]??""} onChange={e=>setDraft(d=>({...d,[f.key]:e.target.value,...(kind==="delivery"?{quotation_id:""}:{})}))} className="min-h-11 w-full rounded-lg border bg-background px-3"><option value="">Select internal client</option>{clients.filter(x=>x.status==="active").map(x=><option key={x.id} value={x.id}>{String(x.payload.name)} · #{x.id}</option>)}</select>:f.key==="product_id"?<select required={f.required} disabled={selected?.kind==="activity"&&!creating} value={draft[f.key]??""} onChange={e=>setDraft(d=>({...d,[f.key]:e.target.value}))} className="min-h-11 w-full rounded-lg border bg-background px-3"><option value="">Select product</option>{products.filter(x=>x.status==="active").map(x=><option key={x.id} value={x.id}>{String(x.payload.name)} · #{x.id}</option>)}</select>:f.key==="quotation_id"?<select required={f.required} disabled={selected?.kind==="activity"&&!creating} value={draft[f.key]??""} onChange={e=>setDraft(d=>({...d,[f.key]:e.target.value}))} className="min-h-11 w-full rounded-lg border bg-background px-3"><option value="">{kind==="delivery"?"Select accepted quotation":"No linked quotation"}</option>{quotations.filter(x=>String(x.payload.client_id)===String(draft.client_id??"")&&(kind!=="delivery"||x.status==="accepted")).map(x=><option key={x.id} value={x.id}>Quote #{x.id} · {String(x.payload.product)} · {humanLabel(x.status)}</option>)}</select>:kind==="activity"&&f.key==="activity_type"?<select required={f.required} disabled={selected?.kind==="activity"&&!creating} value={draft[f.key]??""} onChange={e=>setDraft(d=>({...d,[f.key]:e.target.value}))} className="min-h-11 w-full rounded-lg border bg-background px-3"><option value="">Select activity type</option>{["email","phone","meeting","message","internal_note","follow_up"].map(value=><option key={value} value={value}>{humanLabel(value)}</option>)}</select>:kind==="quotation"&&f.key==="product"?<select required={f.required} disabled={selected?.kind==="activity"&&!creating} value={draft[f.key]??""} onChange={e=>setDraft(d=>({...d,[f.key]:e.target.value}))} className="min-h-11 w-full rounded-lg border bg-background px-3"><option value="">Select requested product</option>{products.filter(x=>x.status==="active").map(x=><option key={x.id} value={String(x.payload.name)}>{String(x.payload.name)}</option>)}</select>:f.key==="request_summary"||f.key==="scope"||f.key==="summary"||f.key==="notes"||f.key==="commercial_notes"||f.key==="milestones"?<textarea required={f.required} disabled={selected?.kind==="activity"&&!creating} value={draft[f.key]??""} onChange={e=>setDraft(d=>({...d,[f.key]:e.target.value}))} rows={3} className="w-full rounded-lg border bg-background px-3 py-2" />:<input type={f.key==="occurred_at"?"datetime-local":f.key==="follow_up_at"||f.key==="valid_until"?"date":"text"} required={f.required} disabled={selected?.kind==="activity"&&!creating} value={draft[f.key]??""} onChange={e=>setDraft(d=>({...d,[f.key]:e.target.value}))} className="min-h-11 w-full rounded-lg border bg-background px-3 py-2" />}</label>)}
          {selected&&<label className="block space-y-1 text-sm"><span className="font-medium">Workflow status</span><select value={selected.status} disabled={!canManage||saving||selected.kind==="activity"} onChange={e=>void changeStatus(e.target.value)} className="min-h-11 w-full rounded-lg border bg-background px-3"><option value={selected.status}>{selected.status.replaceAll("_"," ")}</option>{(allowedNext[kind][selected.status]??[]).map(s=><option key={s} value={s}>{humanLabel(s)}</option>)}</select></label>}
          {canManage&&selected?.kind!=="activity"&&<Button type="button" onClick={()=>void save()} disabled={saving}><Save className="mr-2 size-4"/>{saving?"Saving…":creating?"Create record":"Save changes"}</Button>}
        </>:<p className="text-sm text-muted-foreground">Choose a record to review or create a new internal record. Source documents should be referenced by secure file ID; do not paste confidential document contents or credentials here.</p>}
      </section>
    </div>
    <p className="text-xs text-muted-foreground">Repository references and deployment URLs are metadata only. Store secrets in the approved secret manager. Every create, update and status transition is written to the platform audit log.</p>
  </div>;
}
