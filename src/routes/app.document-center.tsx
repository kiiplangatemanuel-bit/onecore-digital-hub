import { useEffect, useMemo, useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileText, FilePlus2, ShieldCheck, Download } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section } from "@/components/site/blocks";
import { apiRequest, apiUpload, describeApiError, getAccessToken, getActiveOrganizationId, getActiveBranchId, getApiBaseUrl } from "@/lib/api";
import { pageHead } from "@/lib/site";
import { toast } from "sonner";

type Template = {id:number;template_key:string;version:number;name:string;category:string;description:string;body:string;placeholders:string[];status:string;approval_workflow_id?:number|null};
type DocumentRecord = {id:number;document_key:string;version:number;template_id:number;title:string;category:string;status:string;values:Record<string,string|number|boolean>;approval_workflow_id?:number|null;signed_file_id?:number|null;signer_name?:string|null;signed_at?:string|null};
type WorkflowDefinition = {id:number;name:string;module_keys:string[];status:string;maker_checker:boolean};
const CATEGORIES = [
  ["employment_contract","Employment contract"],["offer_letter","Offer / appointment letter"],["nda","Confidentiality / NDA"],
  ["service_agreement","Service agreement"],["partnership_agreement","Partnership agreement"],["supplier_agreement","Supplier agreement"],
  ["customer_agreement","Customer agreement"],["leave_approval","Leave approval"],["warning_letter","Warning letter"],
  ["termination_letter","Termination letter"],["clearance_form","Employee clearance"],["policy","Company policy"],
  ["procedure","Standard operating procedure"],["invoice","Invoice"],["receipt","Receipt"],["credit_note","Credit note"],
  ["payment_voucher","Payment voucher"],["purchase_order","Purchase order"],["goods_receipt","Goods receipt"],
  ["official_letter","Official letter"],["meeting_minutes","Meeting minutes"],["privacy_notice","Privacy notice"],
  ["terms_and_conditions","Terms and conditions"],["data_processing_agreement","Data processing agreement"],["other","Other"],
] as const;

export const Route = createFileRoute("/app/document-center")({
  head: () => pageHead({title:"Document Centre",description:"Manage company templates, official documents and signed records.",path:"/app/document-center",noindex:true}),
  component: DocumentCentre,
});

function DocumentCentre() {
  const token = getAccessToken();
  const orgId = getActiveOrganizationId();
  const client = useQueryClient();
  const [templateName,setTemplateName] = useState("");
  const [editingTemplateId,setEditingTemplateId] = useState<number|null>(null);
  const [category,setCategory] = useState("employment_contract");
  const [description,setDescription] = useState("");
  const [templateBody,setTemplateBody] = useState("EMPLOYMENT AGREEMENT\n\nThis agreement is made between {{ employer_name }} and {{ employee_name }}.\n\nPosition: {{ job_title }}\nStart date: {{ start_date }}\nWork location: {{ work_location }}\nSalary: {{ salary }}\n\nTerms and conditions:\n{{ terms }}\n\nEmployer signature: ____________________\nEmployee signature: ____________________");
  const [selectedTemplate,setSelectedTemplate] = useState("");
  const [documentTitle,setDocumentTitle] = useState("");
  const [values,setValues] = useState<Record<string,string>>({});
  const [workflowId,setWorkflowId] = useState("");
  const [selectedDocument,setSelectedDocument] = useState<number|null>(null);
  const [editingVersion,setEditingVersion] = useState<DocumentRecord|null>(null);
  const [versionTitle,setVersionTitle] = useState("");
  const [versionValues,setVersionValues] = useState<Record<string,string>>({});
  const [signerName,setSignerName] = useState("");
  const [signatureReference,setSignatureReference] = useState("");
  const templates = useQuery({queryKey:["document-templates",orgId],queryFn:()=>apiRequest<Template[]>("/workspace/documents/templates"),enabled:!!token&&!!orgId,retry:false});
  const documents = useQuery({queryKey:["documents",orgId],queryFn:()=>apiRequest<DocumentRecord[]>("/workspace/documents"),enabled:!!token&&!!orgId,retry:false});
  const workflows = useQuery({queryKey:["document-workflows",orgId],queryFn:()=>apiRequest<WorkflowDefinition[]>("/workflows/definitions"),enabled:!!token&&!!orgId,retry:false});
  const selected = templates.data?.find(item=>String(item.id)===selectedTemplate);
  const placeholders = useMemo(()=>selected?.placeholders??[],[selected]);
  useEffect(()=>{setValues(Object.fromEntries(placeholders.map(key=>[key,""])));},[selectedTemplate,placeholders.join("|")]);
  const approvalDefinitions = workflows.data?.filter(item=>item.status==="active"&&item.module_keys.includes("document_center")&&item.maker_checker)??[];
  const refresh=()=>{void client.invalidateQueries({queryKey:["document-templates",orgId]});void client.invalidateQueries({queryKey:["documents",orgId]});};
  const createTemplate=useMutation({mutationFn:()=>apiRequest<Template>(editingTemplateId?("/workspace/documents/templates/"+editingTemplateId+"/versions"):"/workspace/documents/templates",{method:"POST",body:{name:templateName.trim(),category,description:description.trim(),body:templateBody,placeholders:[...new Set(Array.from(templateBody.matchAll(/{{\s*([a-zA-Z][a-zA-Z0-9_]*)\s*}}/g)).map(match=>match[1]))]}}),onSuccess:()=>{toast.success(editingTemplateId?"New template version saved as a draft":"Document template saved as a draft");setTemplateName("");setEditingTemplateId(null);refresh();},onError:e=>toast.error(describeApiError(e))});
  const submitTemplate=useMutation({mutationFn:(template:Template)=>apiRequest<Template>("/workspace/documents/templates/"+template.id+"/submit-review",{method:"POST",body:{workflow_definition_id:Number(workflowId)}}),onSuccess:()=>{toast.success("Template submitted for independent review");refresh();},onError:e=>toast.error(describeApiError(e))});
  const publishTemplate=useMutation({mutationFn:(template:Template)=>apiRequest<Template>("/workspace/documents/templates/"+template.id+"/publish",{method:"POST"}),onSuccess:()=>{toast.success("Template published");refresh();},onError:e=>toast.error(describeApiError(e))});
  const createDocument=useMutation({mutationFn:()=>apiRequest<DocumentRecord>("/workspace/documents",{method:"POST",body:{template_id:Number(selectedTemplate),title:documentTitle.trim(),values}}),onSuccess:()=>{toast.success("Document draft created");setDocumentTitle("");refresh();},onError:e=>toast.error(describeApiError(e))});
  const createDocumentVersion=useMutation({mutationFn:()=>apiRequest<DocumentRecord>("/workspace/documents/"+editingVersion!.id+"/versions",{method:"POST",body:{title:versionTitle.trim(),values:versionValues}}),onSuccess:()=>{toast.success("New document version saved as a draft");setEditingVersion(null);setVersionTitle("");setVersionValues({});refresh();},onError:e=>toast.error(describeApiError(e))});
  const submitDocument=useMutation({mutationFn:(document:DocumentRecord)=>apiRequest<DocumentRecord>("/workspace/documents/"+document.id+"/submit-review",{method:"POST",body:{workflow_definition_id:Number(workflowId)}}),onSuccess:()=>{toast.success("Document submitted for independent review");refresh();},onError:e=>toast.error(describeApiError(e))});
  const publishDocument=useMutation({mutationFn:(document:DocumentRecord)=>apiRequest<DocumentRecord>("/workspace/documents/"+document.id+"/publish",{method:"POST"}),onSuccess:()=>{toast.success("Document published");refresh();},onError:e=>toast.error(describeApiError(e))});
  const uploadSigned=useMutation({mutationFn:(input:{document:DocumentRecord;file:File})=>
    apiUpload<DocumentRecord>("/workspace/documents/"+input.document.id+"/signed-file/upload",input.file,{signer_name:signerName.trim(),signature_reference:signatureReference.trim()}),
  onSuccess:()=>{toast.success("Signed PDF attached to the document record");setSelectedDocument(null);setSignerName("");setSignatureReference("");refresh();},onError:e=>toast.error(describeApiError(e))});
  const downloadSignedPdf=async(document:DocumentRecord)=>{
    const result=await apiRequest<{url:string}>("/workspace/documents/"+document.id+"/signed-file");
    const response=await fetch(result.url,{cache:"no-store"});
    if(!response.ok)throw new Error("Signed PDF download failed");
    const url=URL.createObjectURL(await response.blob());
    const anchor=window.document.createElement("a");anchor.href=url;anchor.download=document.title.replace(/[^A-Za-z0-9_-]+/g,"-")+"-signed.pdf";anchor.click();URL.revokeObjectURL(url);
  };
  const downloadPdf=async(document:DocumentRecord)=>{
    const base=getApiBaseUrl();if(!base)throw new Error("OneCore API is not configured");
    const headers:Record<string,string>={Accept:"application/pdf"};if(token)headers.Authorization="Bearer "+token;if(orgId)headers["X-Organization-ID"]=orgId;const branchId=getActiveBranchId();if(branchId)headers["X-Branch-ID"]=branchId;
    const response=await fetch(base+"/api/v1/workspace/documents/"+document.id+"/pdf",{headers,cache:"no-store"});
    if(!response.ok)throw new Error("PDF download failed ("+response.status+")");
    const blob=await response.blob();const url=URL.createObjectURL(blob);const anchor=window.document.createElement("a");anchor.href=url;anchor.download=document.title.replace(/[^A-Za-z0-9_-]+/g,"-")+"-v"+document.version+".pdf";anchor.click();URL.revokeObjectURL(url);
  };
  if(!token)return <SiteLayout><Section><p className="text-sm text-muted-foreground">Sign in to access your organisation's Document Centre.</p><Link to="/login" className="mt-3 inline-block text-primary underline">Sign in</Link></Section></SiteLayout>;
  return <SiteLayout>
    <PageHero eyebrow="Organisation administration" title="Document Centre" intro="Create controlled document templates, issue official company documents, collect independent approvals and retain signed PDFs."/>
    <Section>
      <div className="mb-5 flex flex-wrap gap-3"><Link to="/app/organization-admin" className="text-sm text-primary underline">Company identity and logo settings</Link><Link to="/app/workflows" className="text-sm text-primary underline">Approval workflows</Link></div>
      <div className="grid gap-6 xl:grid-cols-2">
        <section className="rounded-xl border bg-card p-5">
          <h2 className="flex items-center gap-2 text-lg font-semibold"><FilePlus2 className="size-5 text-primary"/> Create a document template</h2>
          <p className="mt-1 text-sm text-muted-foreground">Use placeholders such as {"{{ employee_name }}"} and {"{{ start_date }}"}. Templates remain drafts until independently approved and published.</p>
          <div className="mt-4 space-y-3">
            <label className="block text-sm font-medium">Template name<input value={templateName} onChange={e=>setTemplateName(e.target.value)} maxLength={180} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
            <label className="block text-sm font-medium">Document category<select value={category} onChange={e=>setCategory(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3">{CATEGORIES.map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></label>
            <label className="block text-sm font-medium">Description<input value={description} onChange={e=>setDescription(e.target.value)} maxLength={1000} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
            <label className="block text-sm font-medium">Template content<textarea value={templateBody} onChange={e=>setTemplateBody(e.target.value)} rows={10} maxLength={30000} className="mt-1 w-full rounded-md border bg-background p-3 font-mono text-xs"/></label>
            <Button disabled={createTemplate.isPending||templateName.trim().length<2||!templateBody.trim()} onClick={()=>createTemplate.mutate()}>{createTemplate.isPending?"Saving…":editingTemplateId?"Save new template version":"Save template draft"}</Button>{editingTemplateId?<Button variant="ghost" onClick={()=>{setEditingTemplateId(null);setTemplateName("");}}>Cancel version edit</Button>:null}
          </div>
        </section>
        <section className="rounded-xl border bg-card p-5">
          <h2 className="flex items-center gap-2 text-lg font-semibold"><ShieldCheck className="size-5 text-primary"/> Independent review</h2>
          <p className="mt-1 text-sm text-muted-foreground">Choose an active approval workflow configured for the document centre. The workflow's maker/checker rule prevents the submitter from approving their own work.</p>
          <label className="mt-4 block text-sm font-medium">Approval workflow<select value={workflowId} onChange={e=>setWorkflowId(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"><option value="">Select workflow</option>{approvalDefinitions.map(item=><option key={item.id} value={item.id}>{item.name} {item.maker_checker?"· maker/checker":""}</option>)}</select></label>
          {!approvalDefinitions.length?<p className="mt-3 text-sm text-amber-700">No active document-centre approval workflow is configured yet. Create one in Approval Workflows and include the document_center module key.</p>:null}
          <h3 className="mt-5 font-semibold">Template library</h3>
          {templates.isError?<p role="alert" className="mt-2 text-sm text-destructive">{describeApiError(templates.error)}</p>:!templates.data?.length?<p className="mt-2 text-sm text-muted-foreground">No templates created yet.</p>:<div className="mt-2 space-y-2">{templates.data.map(item=><div key={item.id} className="rounded-lg border p-3"><div className="flex flex-wrap items-start justify-between gap-2"><div><p className="font-medium">{item.name} · v{item.version}</p><p className="text-xs text-muted-foreground">{item.category.replaceAll("_"," ")} · {item.status}</p></div><div className="flex flex-wrap gap-2"><Button size="sm" variant="ghost" onClick={()=>{setEditingTemplateId(item.id);setTemplateName(item.name);setCategory(item.category);setDescription(item.description);setTemplateBody(item.body);}}>New version</Button>{item.status==="draft"?<Button size="sm" disabled={!workflowId||submitTemplate.isPending} onClick={()=>submitTemplate.mutate(item)}>Submit review</Button>:null}{item.status==="in_review"?<Button size="sm" variant="outline" disabled={publishTemplate.isPending} onClick={()=>publishTemplate.mutate(item)}>Publish after approval</Button>:null}</div></div></div>)}</div>}
        </section>
      </div>
      <section className="mt-6 rounded-xl border bg-card p-5">
        <h2 className="text-lg font-semibold">Create an official document</h2>
        <p className="mt-1 text-sm text-muted-foreground">Only published templates can be used. Each generated PDF receives the organisation's private logo and identity plus the mandatory OneCore footer.</p>
        <div className="mt-4 grid gap-3 md:grid-cols-2">
          <label className="text-sm font-medium">Published template<select value={selectedTemplate} onChange={e=>setSelectedTemplate(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"><option value="">Select template</option>{templates.data?.filter(item=>item.status==="published").map(item=><option key={item.id} value={item.id}>{item.name} · v{item.version}</option>)}</select></label>
          <label className="text-sm font-medium">Document title<input value={documentTitle} onChange={e=>setDocumentTitle(e.target.value)} maxLength={180} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
        </div>
        {selected?<div className="mt-4 grid gap-3 sm:grid-cols-2">{placeholders.map(key=><label key={key} className="text-sm font-medium">{key.replaceAll("_"," ")}<input value={values[key]??""} onChange={e=>setValues(current=>({...current,[key]:e.target.value}))} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>)}</div>:null}
        <Button className="mt-4" disabled={createDocument.isPending||!selectedTemplate||documentTitle.trim().length<2||placeholders.some(key=>!String(values[key]??"").trim())} onClick={()=>createDocument.mutate()}>Create document draft</Button>
      </section>
      <section className="mt-6 rounded-xl border bg-card p-5">
        <h2 className="flex items-center gap-2 text-lg font-semibold"><FileText className="size-5 text-primary"/> Document register</h2>
        {documents.isError?<p role="alert" className="mt-2 text-sm text-destructive">{describeApiError(documents.error)}</p>:!documents.data?.length?<p className="mt-2 text-sm text-muted-foreground">No official documents have been created yet.</p>:<div className="mt-3 space-y-3">{documents.data.map(item=><div key={item.id} className="rounded-lg border p-3"><div className="flex flex-wrap items-start justify-between gap-3"><div><p className="font-medium">{item.title} · v{item.version}</p><p className="text-xs text-muted-foreground">{item.category.replaceAll("_"," ")} · {item.status}{item.signer_name?" · signed by "+item.signer_name:""}</p></div><div className="flex flex-wrap gap-2">{["published","in_review"].includes(item.status)?<Button size="sm" variant="outline" onClick={()=>void downloadPdf(item).catch(e=>toast.error(String(e)))}><Download className="mr-1 size-4"/> PDF</Button>:null}{item.status==="draft"?<Button size="sm" disabled={!workflowId||submitDocument.isPending} onClick={()=>submitDocument.mutate(item)}>Submit review</Button>:null}{item.status==="in_review"?<Button size="sm" variant="outline" disabled={publishDocument.isPending} onClick={()=>publishDocument.mutate(item)}>Publish after approval</Button>:null}{item.signed_file_id?<Button size="sm" variant="outline" onClick={()=>void downloadSignedPdf(item).catch(e=>toast.error(describeApiError(e)))}>Signed PDF</Button>:null}{item.status==="published"&&!item.signed_file_id?<Button size="sm" variant="outline" onClick={()=>setSelectedDocument(item.id)}>Attach signed PDF</Button>:null}{item.status!=="in_review"?<Button size="sm" variant="ghost" onClick={()=>{setEditingVersion(item);setVersionTitle(item.title);setVersionValues(Object.fromEntries(Object.entries(item.values??{}).map(([key,value])=>[key,String(value)])));}}>New version</Button>:null}</div></div>
          {editingVersion?.id===item.id?<div className="mt-3 rounded-lg bg-muted/30 p-3"><p className="text-sm font-semibold">Create version {item.version+1}</p><label className="mt-2 block text-sm">Document title<input value={versionTitle} onChange={e=>setVersionTitle(e.target.value)} className="mt-1 h-9 w-full rounded-md border bg-background px-2"/></label><div className="mt-2 grid gap-2 sm:grid-cols-2">{Object.keys(versionValues).map(key=><label key={key} className="text-sm">{key.replaceAll("_"," ")}<input value={versionValues[key]??""} onChange={e=>setVersionValues(current=>({...current,[key]:e.target.value}))} className="mt-1 h-9 w-full rounded-md border bg-background px-2"/></label>)}</div><div className="mt-3 flex gap-2"><Button size="sm" disabled={createDocumentVersion.isPending||versionTitle.trim().length<2} onClick={()=>createDocumentVersion.mutate()}>Save new draft version</Button><Button size="sm" variant="ghost" onClick={()=>setEditingVersion(null)}>Cancel</Button></div></div>:null}
          {selectedDocument===item.id?<div className="mt-3 grid gap-2 sm:grid-cols-2"><label className="text-sm">Signer name<input value={signerName} onChange={e=>setSignerName(e.target.value)} className="mt-1 h-9 w-full rounded-md border bg-background px-2"/></label><label className="text-sm">Signature reference (optional)<input value={signatureReference} onChange={e=>setSignatureReference(e.target.value)} className="mt-1 h-9 w-full rounded-md border bg-background px-2"/></label><label className="text-sm sm:col-span-2">Signed PDF<input type="file" accept="application/pdf,.pdf" className="mt-1 block w-full text-xs" onChange={e=>{const file=e.target.files?.[0];if(file&&file.type==="application/pdf")uploadSigned.mutate({document:item,file});else if(file)toast.error("Choose a PDF file");e.currentTarget.value="";}}/></label><p className="text-xs text-muted-foreground">Selecting a PDF starts the secure upload and scan automatically.</p><Button size="sm" variant="ghost" onClick={()=>setSelectedDocument(null)}>Cancel</Button></div>:null}
        </div>)}</div>}
      </section>
      <p className="mt-4 text-xs text-muted-foreground">Legal and employment templates are configurable drafts, not legal advice. Have the final clauses reviewed for the applicable jurisdiction before publishing. Signed PDFs are retained in private restricted file storage.</p>
    </Section>
  </SiteLayout>;
}
