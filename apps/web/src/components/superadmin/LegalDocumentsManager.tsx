import { useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Download, FilePlus2, FileText, Globe, Pencil, Plus, RefreshCw, Send, ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { apiRequest, describeApiError, getApiBaseUrl } from "@/lib/api";
import { toast } from "sonner";

type LegalDocument = {
  id:number; document_key:string; document_type:string; title:string; slug:string;
  summary:string; body:string; version:number; status:string; effective_at:string|null;
  published_version:LegalDocument|null;
  signed_at?:string|null;
  signed_by_user_id?:number|null;
  signed_pdf_sha256?:string|null;
  signature_key_id?:string|null;
  signature_algorithm?:string|null;
};
const types = ["terms","privacy","cookies","refund","dpa","contract","agreement","notice","policy","master_plan"];
const labels:Record<string,string> = {
  terms:"Terms & Conditions",privacy:"Privacy Policy",cookies:"Cookie Policy",refund:"Refund & Cancellation",
  dpa:"Data Processing Agreement",contract:"Contract",agreement:"Agreement",notice:"Official Notice",
  policy:"Company Policy",master_plan:"Company Master Plan",
};
const empty = {document_type:"policy",title:"",slug:"",summary:"",body:"",effective_at:""};

export function LegalDocumentsManager({enabled,canSignDocuments=false,canManageDocuments=enabled}:{enabled:boolean;canSignDocuments?:boolean;canManageDocuments?:boolean}) {
  const qc=useQueryClient();
  const [draft,setDraft]=useState(empty);
  const [editingKey,setEditingKey]=useState<string|null>(null);
  const [reason,setReason]=useState("Reviewed and authorized for publication by OneCore");
  const [saving,setSaving]=useState(false);
  const docs=useQuery({
    queryKey:["onecore-legal-documents"],
    queryFn:()=>apiRequest<LegalDocument[]>("/api/v1/admin/legal-documents"),
    enabled,retry:false,
  });
  async function refresh(){await qc.invalidateQueries({queryKey:["onecore-legal-documents"]});}
  async function createStarterDrafts(){
    setSaving(true);
    try{
      const result=await apiRequest<{created_count:number}>("/api/v1/admin/legal-documents/starter-drafts",{method:"POST"});
      toast.success(`${result.created_count} starter draft(s) created. Complete and obtain legal review before approval.`);
      await refresh();
    }catch(e){toast.error(describeApiError(e));}
    finally{setSaving(false);}
  }
  async function save(event:FormEvent<HTMLFormElement>){
    event.preventDefault();setSaving(true);
    try{
      const payload={...draft,effective_at:draft.effective_at||null};
      if(editingKey){
        await apiRequest(`/api/v1/admin/legal-documents/${editingKey}`,{method:"PATCH",body:payload});
        toast.success("New document version saved as a draft.");
      }else{
        await apiRequest("/api/v1/admin/legal-documents",{method:"POST",body:payload});
        toast.success("Document draft created.");
      }
      setDraft(empty);setEditingKey(null);await refresh();
    }catch(e){toast.error(describeApiError(e));}
    finally{setSaving(false);}
  }
  function edit(doc:LegalDocument){
    setEditingKey(doc.document_key);
    setDraft({
      document_type:doc.document_type,title:doc.title,slug:doc.slug,summary:doc.summary??"",
      body:doc.body??"",effective_at:doc.effective_at?String(doc.effective_at).slice(0,16):"",
    });
  }
  async function action(doc:LegalDocument,verb:"approve"|"sign"|"publish"|"unpublish"){
    setSaving(true);
    try{
      await apiRequest(`/api/v1/admin/legal-documents/${doc.id}/${verb}`,{method:"POST",body:{reason}});
      toast.success(verb === "sign" ? "Exact document PDF cryptographically signed by the CEO." : `Document ${verb} action recorded.`);
      await refresh();
    }catch(e){toast.error(describeApiError(e));}
    finally{setSaving(false);}
  }
  if(!enabled)return null;
  return <section className="space-y-4 rounded-xl border bg-card p-5">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div><div className="flex items-center gap-2"><FileText className="size-5 text-primary"/><h3 className="text-lg font-semibold">Official company documents</h3></div><p className="mt-1 text-sm text-muted-foreground">Create versioned terms, policies, agreements and official notices. Drafts require an independent reviewer, then the CEO activates the signature asset and cryptographically signs the exact PDF bytes before publication.</p></div>
      <div className="flex flex-wrap gap-2">{canManageDocuments&&<Button type="button" variant="outline" disabled={saving} onClick={()=>void createStarterDrafts()}><FilePlus2 className="mr-2 size-4"/>Create legal starter drafts</Button>}<Button type="button" variant="outline" disabled={docs.isFetching} onClick={()=>void refresh()}><RefreshCw className="mr-2 size-4"/>Refresh</Button></div>
    </div>
    {docs.isPending?<p role="status" className="text-sm text-muted-foreground">Loading official documents…</p>:docs.isError?<p role="alert" className="text-sm text-destructive">{describeApiError(docs.error)}</p>:(
      <div className="space-y-2">
        {(docs.data??[]).length===0?<p className="rounded-lg border border-dashed p-4 text-sm text-muted-foreground">No official document drafts or published versions yet.</p>:(docs.data??[]).map(doc=><article key={doc.document_key} className="space-y-3 rounded-lg border p-3">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div className="min-w-0"><h4 className="font-semibold">{doc.title}</h4><p className="text-xs text-muted-foreground">{labels[doc.document_type]??doc.document_type} · /{doc.slug} · Version {doc.version}</p>{doc.published_version&&<p className="mt-1 text-xs text-emerald-700">Published version {doc.published_version.version}</p>}</div>
            <span className="rounded-full bg-muted px-2 py-1 text-xs capitalize">{doc.status.replaceAll("_"," ")}</span>
          </div>
          {doc.summary&&<p className="text-sm text-muted-foreground">{doc.summary}</p>}
          {doc.signed_at && <div className="rounded-md border border-emerald-500/30 bg-emerald-500/5 p-3 text-xs">
            <p className="font-semibold text-emerald-700">Digitally signed · {doc.signature_algorithm ?? "Ed25519"}</p>
            <p className="mt-1 text-muted-foreground">CEO signer user #{doc.signed_by_user_id} · {new Date(doc.signed_at).toLocaleString()} · key {doc.signature_key_id}</p>
            <p className="mt-1 break-all font-mono text-[10px] text-muted-foreground">PDF SHA-256: {doc.signed_pdf_sha256}</p>
          </div>}
          <div className="flex flex-wrap gap-2">
            {canManageDocuments&&<><Button type="button" size="sm" variant="outline" disabled={saving} onClick={()=>edit(doc)}><Pencil className="mr-1.5 size-3.5"/>Edit / new version</Button>
            {doc.status==="draft"&&<Button type="button" size="sm" variant="outline" disabled={saving} onClick={()=>void action(doc,"approve")}><CheckCircle2 className="mr-1.5 size-3.5"/>Approve</Button>}</>}
            {doc.status==="approved"&&canSignDocuments&&!doc.signed_at&&<Button type="button" size="sm" disabled={saving} onClick={()=>void action(doc,"sign")}><ShieldCheck className="mr-1.5 size-3.5"/>CEO sign exact PDF</Button>}
            {canManageDocuments&&doc.status==="approved"&&doc.signed_at&&<Button type="button" size="sm" disabled={saving} onClick={()=>void action(doc,"publish")}><Send className="mr-1.5 size-3.5"/>Publish signed version</Button>}
            {canManageDocuments&&doc.status==="published"&&<Button type="button" size="sm" variant="outline" disabled={saving} onClick={()=>void action(doc,"unpublish")}><ShieldCheck className="mr-1.5 size-3.5"/>Unpublish</Button>}
            {doc.published_version&&<><a href={`/legal-documents/${doc.slug}`} target="_blank" rel="noreferrer" className="inline-flex min-h-9 items-center gap-1.5 rounded-md border px-3 text-xs font-medium"><Globe className="size-3.5"/>Public page</a><a href={`/legal-documents/${doc.slug}/pdf`} className="inline-flex min-h-9 items-center gap-1.5 rounded-md border px-3 text-xs font-medium"><Download className="size-3.5"/>PDF</a><a href={`${getApiBaseUrl()}/api/v1/legal-documents/${doc.slug}/verify`} target="_blank" rel="noreferrer" className="inline-flex min-h-9 items-center gap-1.5 rounded-md border px-3 text-xs font-medium">Verify signature</a></>}
          </div>
        </article>)}
      </div>
    )}
    {canManageDocuments&&<div className="border-t pt-4">
      <div className="mb-3 flex items-center justify-between gap-2"><h4 className="font-semibold">{editingKey?"Edit document / create new version":"Create an official document"}</h4>{editingKey&&<Button type="button" size="sm" variant="ghost" onClick={()=>{setDraft(empty);setEditingKey(null);}}>Cancel edit</Button>}</div>
      <form onSubmit={save} className="grid gap-3 md:grid-cols-2">
        <label className="grid gap-1 text-sm font-medium">Document type<select required disabled={!!editingKey} value={draft.document_type} onChange={e=>setDraft(d=>({...d,document_type:e.target.value}))} className="min-h-11 rounded-lg border bg-background px-3">{types.map(t=><option key={t} value={t}>{labels[t]}</option>)}</select></label>
        <label className="grid gap-1 text-sm font-medium">Document title<input required minLength={3} maxLength={200} value={draft.title} onChange={e=>setDraft(d=>({...d,title:e.target.value}))} className="min-h-11 rounded-lg border bg-background px-3"/></label>
        <label className="grid gap-1 text-sm font-medium">Public URL slug<input required pattern="[a-z0-9]+(?:-[a-z0-9]+)*" minLength={2} maxLength={100} value={draft.slug} onChange={e=>setDraft(d=>({...d,slug:e.target.value}))} className="min-h-11 rounded-lg border bg-background px-3"/></label>
        <label className="grid gap-1 text-sm font-medium">Effective date (optional)<input type="datetime-local" value={draft.effective_at} onChange={e=>setDraft(d=>({...d,effective_at:e.target.value}))} className="min-h-11 rounded-lg border bg-background px-3"/></label>
        <label className="grid gap-1 text-sm font-medium md:col-span-2">Summary<textarea maxLength={1000} rows={2} value={draft.summary} onChange={e=>setDraft(d=>({...d,summary:e.target.value}))} className="rounded-lg border bg-background px-3 py-2"/></label>
        <label className="grid gap-1 text-sm font-medium md:col-span-2">Document content (Markdown)<textarea required minLength={1} rows={10} value={draft.body} onChange={e=>setDraft(d=>({...d,body:e.target.value}))} className="rounded-lg border bg-background px-3 py-2 font-mono text-xs"/></label>
        <label className="grid gap-1 text-sm font-medium md:col-span-2">Approval / publication reason<input required minLength={3} maxLength={500} value={reason} onChange={e=>setReason(e.target.value)} className="min-h-11 rounded-lg border bg-background px-3"/></label>
        <div className="md:col-span-2"><Button type="submit" disabled={saving||!draft.title.trim()||!draft.slug.trim()||!draft.body.trim()}><Plus className="mr-2 size-4"/>{saving?"Saving…":editingKey?"Save new draft version":"Create document draft"}</Button></div>
      </form>
    </div>}
    <p className="text-xs text-muted-foreground">Do not publish legal templates with unresolved placeholders. Obtain the required legal and executive review. Publishing requires an active CEO signature and a verified detached Ed25519 signature over the exact stored PDF bytes. The PDF hash, key ID, signer identity and timestamp are retained for verification.</p>
  </section>;
}
