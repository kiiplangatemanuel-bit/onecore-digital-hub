import { useEffect, useMemo, useState } from "react";
import { Button } from "@/components/ui/button";
import { apiRequest, apiUpload, describeApiError } from "@/lib/api";
import { toast } from "sonner";

type Article = { id:number; audience:string; organization_id:number|null; title:string; summary:string; content:string; category:string; tags:string[]; status:string; relevance?:number };
type SearchResult = { query:string; mode:string; reason?:string; results:Article[] };
type Props = { audience:"platform"|"organization" };

export function KnowledgeBasePanel({ audience }:Props) {
  const platform = audience === "platform";
  const [query,setQuery] = useState("");
  const [aiAssist,setAiAssist] = useState(true);
  const [results,setResults] = useState<Article[]>([]);
  const [selected,setSelected] = useState<Article|null>(null);
  const [articles,setArticles] = useState<Article[]>([]);
  const [title,setTitle] = useState("");
  const [summary,setSummary] = useState("");
  const [content,setContent] = useState("");
  const [category,setCategory] = useState("general");
  const [tags,setTags] = useState("");
  const [targetRoles,setTargetRoles] = useState("");
  const [articleLanguage,setArticleLanguage] = useState<"en"|"sw">("en");
  const [translationOf,setTranslationOf] = useState("");
  const [status,setStatus] = useState("draft");
  const [visibility,setVisibility] = useState("platform_internal");
  const tutorialTemplate = "## Goal and expected outcome\nDescribe what the user will complete.\n\n## Audience and permissions\nState the role and required permission.\n\n## Prerequisites\nList setup, access and required records.\n\n## Step-by-step instructions\n1. First action\n2. Next action\n3. Verify the result\n\n## Screenshots and video lesson\nAdd approved screenshot callouts or an attached lesson. Include captions/transcript and chapter timestamps for video.\n\n## Troubleshooting and safe recovery\nList common errors, recovery steps and escalation route.\n\n## Related articles\nLink approved related guidance.";
  const [busy,setBusy] = useState(false);
  const [editingId,setEditingId] = useState<number|null>(null);
  const [mode,setMode] = useState("");
  const [reason,setReason] = useState("");
  const [moduleResults,setModuleResults] = useState<any[]>([]);
  const [versions,setVersions] = useState<any[]>([]);
  const [sources,setSources] = useState<any[]>([]);
  const [attachments,setAttachments] = useState<any[]>([]);
  const [knowledgeStatus,setKnowledgeStatus] = useState<any>(null);
  const [sourceLabel,setSourceLabel] = useState("");
  const [sourceReference,setSourceReference] = useState("");
  const [managedFileId,setManagedFileId] = useState("");
  const [availableFiles,setAvailableFiles] = useState<any[]>([]);
  const [platformAttachmentFile,setPlatformAttachmentFile] = useState<File|null>(null);
  const [feedbackRating,setFeedbackRating] = useState("5");
  const [feedbackComment,setFeedbackComment] = useState("");
  const [feedbackEvidence,setFeedbackEvidence] = useState("");
  const [feedbackQueue,setFeedbackQueue] = useState<any[]>([]);
  const [selectedIds,setSelectedIds] = useState<number[]>([]);
  const [assistantQuestion,setAssistantQuestion] = useState("");
  const [assistantLanguage,setAssistantLanguage] = useState<"en"|"sw">("en");
  const [assistantAnswer,setAssistantAnswer] = useState<any>(null);
  const [assistantBusy,setAssistantBusy] = useState(false);
  const [relatedArticles,setRelatedArticles] = useState<Article[]>([]);

  const base = platform ? "/knowledge-base/platform" : "/knowledge-base/organization";
  const refresh = async () => {
    try {
      setArticles(await apiRequest<Article[]>(base+"/articles"));
      setKnowledgeStatus(await apiRequest<any>(platform?"/knowledge-base/platform/status":"/knowledge-base/status"));
      if(platform) setFeedbackQueue(await apiRequest<any[]>("/knowledge-base/lifecycle/platform/feedback"));
    } catch(error) { toast.error(describeApiError(error)); }
  };
  const search = async () => {
    if(!query.trim()) return;
    setBusy(true);
    try {
      const endpoint = platform
        ? (aiAssist?"/knowledge-base/platform/search/ai":"/knowledge-base/platform/search")
        : (aiAssist?"/knowledge-base/search/ai":"/knowledge-base/search");
      const result = aiAssist
        ? await apiRequest<SearchResult>(endpoint,{method:"POST",body:{query,ai_assist:true,limit:20}})
        : await apiRequest<SearchResult>(endpoint+"?q="+encodeURIComponent(query)+"&limit=20");
      setResults(result.results||[]);
      try {
        const combined = await apiRequest<any>((platform?"/knowledge-base/platform/search/all":"/knowledge-base/search/all")+"?q="+encodeURIComponent(query)+"&limit=20");
        setModuleResults((combined.results||[]).filter((x:any)=>x.result_type==="module_or_workflow"));
      } catch { setModuleResults([]); }
      setMode(result.mode||"keyword");
      setReason(result.reason||"");
      setSelected(null);
    } catch(error) { toast.error(describeApiError(error)); }
    finally { setBusy(false); }
  };
  const openArticle = async (id:number) => {
    try {
      const item = await apiRequest<Article>(platform?base+"/articles/"+id:"/knowledge-base/articles/"+id);
      setSelected(item);
      const relatedEndpoint=platform?"/knowledge-base/platform/articles/"+id+"/related":"/knowledge-base/articles/"+id+"/related";
      const related=await apiRequest<any>(relatedEndpoint).catch(()=>({results:[]}));
      setRelatedArticles(related.results||[]);
      const prefix=platform?"/knowledge-base/lifecycle/platform/articles/":"/knowledge-base/lifecycle/articles/";
      const sourcePrefix=platform?prefix:item.audience==="developer"?"/knowledge-base/lifecycle/developer/articles/":prefix;
      const versionPrefix=!platform&&item.audience==="developer"?"/knowledge-base/lifecycle/developer/articles/":prefix;
      const attachmentPrefix=!platform&&item.audience==="developer"?"/knowledge-base/lifecycle/developer/articles/":prefix;
      const [v,src,att,files]=await Promise.all([
        apiRequest<any[]>(versionPrefix+id+"/versions").catch(()=>[]),
        apiRequest<any[]>(sourcePrefix+id+"/sources").catch(()=>[]),
        apiRequest<any[]>(attachmentPrefix+id+"/attachments").catch(()=>[]),
        platform?Promise.resolve([]):apiRequest<any[]>("/knowledge-base/lifecycle/managed-files").catch(()=>[]),
      ]);
      setVersions(v);setSources(src);setAttachments(att);setAvailableFiles(files);
    } catch(error) { toast.error(describeApiError(error)); }
  };
  const save = async (event:React.FormEvent) => {
    event.preventDefault();
    setBusy(true);
    try {
      const baseTags=tags.split(",").map(x=>x.trim()).filter(Boolean).filter(x=>!x.startsWith("lang:")&&!x.startsWith("translation-of:")&&!x.toLowerCase().startsWith("role:"));
      const roles=targetRoles.split(",").map(x=>x.trim().toLowerCase().replace(/^role:/,"")).filter(Boolean);
      const articleTags=[...baseTags,...(platform&&visibility==="organization"?roles.map(role=>"role:"+role):[]),"lang:"+articleLanguage,...(translationOf.trim()?["translation-of:"+translationOf.trim()]:[])];
      const body={title,summary,content,category,tags:articleTags,status:platform?"draft":status};
      const target = platform ? base+"/articles"+(editingId?"/"+editingId:"")+("?audience="+encodeURIComponent(visibility)) : base+"/articles"+(editingId?"/"+editingId:"");
      await apiRequest(target,{method:editingId?"PATCH":"POST",body});
      toast.success(editingId?"Knowledge article updated":"Knowledge article saved");
      setEditingId(null);setTitle("");setSummary("");setContent("");setTags("");setTargetRoles("");setStatus("draft");setArticleLanguage("en");setTranslationOf("");
      await refresh();
    } catch(error) { toast.error(describeApiError(error)); }
    finally { setBusy(false); }
  };
  const editArticle = (item:Article) => {
    setEditingId(item.id);setTitle(item.title);setSummary(item.summary||"");
    setContent(item.content||"");setCategory(item.category||"general");
    setTags((item.tags||[]).filter(tag=>!tag.startsWith("lang:")&&!tag.startsWith("translation-of:")&&!tag.toLowerCase().startsWith("role:")).join(", "));setTargetRoles((item.tags||[]).filter(tag=>tag.toLowerCase().startsWith("role:")).map(tag=>tag.slice(5)).join(", "));setArticleLanguage((item.tags||[]).includes("lang:sw")?"sw":"en");setTranslationOf(((item.tags||[]).find(tag=>tag.startsWith("translation-of:"))||"").replace("translation-of:",""));setStatus(item.status==="pending_review"?"pending_review":"draft");
    setVisibility(item.audience==="platform_public"?"platform_public":item.audience==="developer"?"developer":item.audience==="organization"?"organization":"platform_internal");
    setSelected(null);
    window.scrollTo({top:document.body.scrollHeight,behavior:"smooth"});
  };
  const archive = async (id:number) => {
    if(!window.confirm("Archive this knowledge article? It will no longer appear in search."))return;
    setBusy(true);
    try { await apiRequest(base+"/articles/"+id,{method:"DELETE"});toast.success("Article archived");await refresh(); }
    catch(error) { toast.error(describeApiError(error)); }
    finally { setBusy(false); }
  };
  const publishableArticles = articles.filter(item=>["draft","pending_review","rejected"].includes(item.status));
  const publishSelected = async () => {
    if(!selectedIds.length) return;
    setBusy(true);
    try {
      const result=await apiRequest<any>("/knowledge-base/lifecycle/platform/articles/bulk-approve",{method:"POST",body:{article_ids:selectedIds,note:"Bulk approved by Root Superadmin"}});
      toast.success(result.published_count+" documentation articles approved and published");
      setSelectedIds([]);
      await refresh();
    } catch(error) { toast.error(describeApiError(error)); }
    finally { setBusy(false); }
  };
  const askAssistant = async () => {
    if(!assistantQuestion.trim()) return;
    setAssistantBusy(true);
    try {
      const endpoint=platform?"/knowledge-base/platform/assistant":"/knowledge-base/assistant";
      const answer=await apiRequest<any>(endpoint,{method:"POST",body:{question:assistantQuestion,language:assistantLanguage,limit:8}});
      setAssistantAnswer(answer);
    } catch(error) { toast.error(describeApiError(error)); }
    finally { setAssistantBusy(false); }
  };
  const visibleResults = useMemo(()=>results,[results]);
  useEffect(()=>{void refresh();},[audience]);

  return <div className="space-y-5">
    <section className="rounded-xl border bg-card p-5">
      <div><h2 className="text-lg font-semibold">OneCore Knowledge Assistant</h2>
        <p className="mt-1 text-sm text-muted-foreground">Answers are grounded only in published documentation you are allowed to read. Each supported answer includes article citations; unsupported questions are declined.</p></div>
      <div className="mt-3 flex flex-col gap-2 sm:flex-row">
        <input value={assistantQuestion} onChange={e=>setAssistantQuestion(e.target.value)} onKeyDown={e=>{if(e.key==="Enter")void askAssistant();}} placeholder="Ask about an approved OneCore guide or procedure…" className="h-11 min-w-0 flex-1 rounded-md border bg-background px-3"/>
        <select value={assistantLanguage} onChange={e=>setAssistantLanguage(e.target.value as "en"|"sw")} className="h-11 rounded-md border bg-background px-3 text-sm"><option value="en">English</option><option value="sw">Kiswahili</option></select>
        <Button disabled={assistantBusy||!assistantQuestion.trim()} onClick={()=>void askAssistant()}>{assistantBusy?"Checking guides…":"Ask assistant"}</Button>
      </div>
      {assistantAnswer&&<div className="mt-4 rounded-lg border bg-muted/20 p-4">
        <p className="whitespace-pre-wrap text-sm leading-6">{assistantAnswer.answer}</p>
        <p className="mt-2 text-xs text-muted-foreground">{assistantAnswer.abstained?"No approved source was sufficient.":"Based on approved articles only."}</p>
        {assistantAnswer.citations?.length>0&&<div className="mt-3 flex flex-wrap gap-2">{assistantAnswer.citations.map((source:any)=><button key={source.article_id} type="button" onClick={()=>void openArticle(source.article_id)} className="rounded-md border px-2 py-1 text-xs text-primary hover:bg-muted">{source.title} · #{source.article_id}</button>)}</div>}
      </div>}
    </section>
    {knowledgeStatus&&<section className="grid gap-3 rounded-xl border bg-card p-4 sm:grid-cols-3">
      <div><p className="text-xs text-muted-foreground">Repository index</p><p className="font-semibold">{knowledgeStatus.repository_index?.available?(knowledgeStatus.repository_index?.stale?"Stale — refresh required":"Available — fresh"):"Not generated"}</p></div>
      <div><p className="text-xs text-muted-foreground">Last indexed</p><p className="text-sm font-medium">{knowledgeStatus.repository_index?.last_indexed_at?new Date(knowledgeStatus.repository_index.last_indexed_at).toLocaleString():"Not available"}</p></div>
      <div><p className="text-xs text-muted-foreground">Published articles / stale over 90 days</p><p className="font-semibold">{knowledgeStatus.published_articles??0} / {knowledgeStatus.stale_articles_over_90_days??0}</p></div>
    </section>}
    <section className="rounded-xl border bg-card p-5">
      <div><h2 className="text-lg font-semibold">{platform?"OneCore platform knowledge base":"Organisation knowledge base"}</h2>
        <p className="mt-1 text-sm text-muted-foreground">{platform?"Govern internal administration guidance and approved public help articles. Internal articles are Root Superadmin-only.":"Search approved OneCore guides and your organisation's private procedures. Other organisations' private articles are never included."}</p></div>
      <div className="mt-4 flex flex-col gap-2 sm:flex-row">
        <input value={query} onChange={e=>setQuery(e.target.value)} onKeyDown={e=>{if(e.key==="Enter")void search();}} placeholder="Search by word, phrase or question…" className="h-11 min-w-0 flex-1 rounded-md border bg-background px-3"/>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={aiAssist} onChange={e=>setAiAssist(e.target.checked)}/> AI rank results</label>
        <Button disabled={busy||!query.trim()} onClick={()=>void search()}>{busy?"Searching…":"Search"}</Button>
      </div>
      <p className="mt-2 text-xs text-muted-foreground">AI may reorder only articles already authorized for your account. You select the result to open it; AI cannot publish or modify articles.</p>
      {mode&&<p className="mt-3 text-xs text-muted-foreground">Search mode: {mode}. {reason}</p>}
      <div className="mt-3 grid gap-2">
        {visibleResults.map(item=><button key={item.id} type="button" onClick={()=>void openArticle(item.id)} className="rounded-lg border p-3 text-left hover:bg-muted/40">
          <span className="flex flex-wrap items-center justify-between gap-2"><strong className="text-sm">{item.title}</strong><span className="text-xs text-muted-foreground">{item.category} · {item.audience==="platform_public"?"OneCore public":item.audience==="platform_internal"?"Internal":item.audience==="developer"?"Developer":"Organisation"}</span></span>
          <span className="mt-1 block text-sm text-muted-foreground">{item.summary}</span>
          <span className="mt-1 block text-xs text-muted-foreground">{(item.tags||[]).join(" · ")}</span>
        </button>)}
        {moduleResults.map((item:any,i)=><article key={"module-"+i} className="rounded-lg border border-dashed p-3">
          <p className="text-sm font-semibold">{item.title||item.module||"OneCore module or workflow"}</p>
          <p className="mt-1 whitespace-pre-wrap text-sm text-muted-foreground">{item.content||item.snippet||item.summary||""}</p>
          <p className="mt-2 text-xs text-primary">{item.citation||item.source_path||"Repository knowledge index"}</p>
        </article>)}
        {mode&&visibleResults.length===0&&moduleResults.length===0&&<p className="text-sm text-muted-foreground">No matching articles, modules or workflows were found.</p>}
      </div>
      {selected&&<article className="mt-4 rounded-xl border bg-muted/20 p-4">
        <div className="flex items-start justify-between gap-3"><div><h3 className="font-semibold">{selected.title}</h3><p className="text-xs text-muted-foreground">{selected.category} · {selected.status}</p></div><Button size="sm" variant="outline" onClick={()=>setSelected(null)}>Close</Button></div>
        {selected.summary&&<p className="mt-3 text-sm font-medium">{selected.summary}</p>}
        <div className="mt-3 whitespace-pre-wrap text-sm leading-6">{selected.content}</div>
        {relatedArticles.length>0&&<section className="mt-5 border-t pt-4"><h4 className="text-sm font-semibold">Related approved articles</h4><div className="mt-2 grid gap-2 sm:grid-cols-2">{relatedArticles.map(item=><button key={item.id} type="button" onClick={()=>void openArticle(item.id)} className="rounded-lg border p-3 text-left hover:bg-muted/40"><span className="block text-sm font-medium">{item.title}</span><span className="mt-1 block text-xs text-muted-foreground">{item.category} · {item.summary}</span></button>)}</div></section>}
        <div className="mt-4 flex flex-wrap gap-2">
          {!platform&&selected.status==="draft"&&<Button size="sm" onClick={async()=>{try{await apiRequest("/knowledge-base/lifecycle/articles/"+selected.id+"/submit",{method:"POST",body:{note:"Submitted from Knowledge Base workspace"}});toast.success("Article submitted for review");await openArticle(selected.id);await refresh();}catch(e){toast.error(describeApiError(e));}}}>Submit for approval</Button>}{platform&&["draft","pending_review","rejected"].includes(selected.status)&&<Button size="sm" onClick={async()=>{try{await apiRequest("/knowledge-base/lifecycle/platform/articles/"+selected.id+"/publish",{method:"POST",body:{note:"Published directly by Root Superadmin"}});toast.success("Article approved and published");await openArticle(selected.id);await refresh();}catch(e){toast.error(describeApiError(e));}}}>Approve &amp; publish</Button>}
          {!platform&&selected.status==="pending_review"&&<><Button size="sm" onClick={async()=>{try{await apiRequest("/knowledge-base/lifecycle/articles/"+selected.id+"/approve",{method:"POST",body:{note:"Approved by organisation administrator"}});toast.success("Article approved");await openArticle(selected.id);await refresh();}catch(e){toast.error(describeApiError(e));}}}>Approve</Button><Button size="sm" variant="outline" onClick={async()=>{try{await apiRequest("/knowledge-base/lifecycle/articles/"+selected.id+"/reject",{method:"POST",body:{note:"Changes required before publication"}});toast.success("Article returned for changes");await openArticle(selected.id);await refresh();}catch(e){toast.error(describeApiError(e));}}}>Reject</Button></>}
          {platform&&selected.category==="ai-correction"&&selected.status==="draft"&&<Button size="sm" onClick={async()=>{try{await apiRequest("/knowledge-base/platform/corrections/"+selected.id+"/approve",{method:"POST"});toast.success("Evidence-backed correction approved");await openArticle(selected.id);await refresh();}catch(e){toast.error(describeApiError(e));}}}>Approve correction (second reviewer)</Button>}
        </div>
        <div className="mt-5 grid gap-4 md:grid-cols-2">
          <section className="space-y-2"><h4 className="text-sm font-semibold">Source citations</h4>
            {sources.map(x=><div key={x.id} className="rounded-md border p-2 text-xs">{/^https?:\/\//i.test(x.source_reference||"")?<a className="text-primary underline" href={x.source_reference} target="_blank" rel="noreferrer">{x.label}</a>:<span className="font-medium">{x.label}</span>}<p>{x.excerpt}</p><p className="break-all text-muted-foreground">{x.source_reference}</p></div>)}
            <input value={sourceLabel} onChange={e=>setSourceLabel(e.target.value)} placeholder="Source label" className="h-9 w-full rounded-md border bg-background px-2 text-sm"/>
            <input value={sourceReference} onChange={e=>setSourceReference(e.target.value)} placeholder="HTTPS URL or source reference" className="h-9 w-full rounded-md border bg-background px-2 text-sm"/>
            <Button size="sm" variant="outline" disabled={!sourceLabel.trim()||!sourceReference.trim()} onClick={async()=>{try{await apiRequest("/knowledge-base/lifecycle/"+(platform?"platform/":"")+"articles/"+selected.id+"/sources",{method:"POST",body:{label:sourceLabel,source_reference:sourceReference,source_type:"url",excerpt:""}});setSourceLabel("");setSourceReference("");await openArticle(selected.id);}catch(e){toast.error(describeApiError(e));}}}>Add citation</Button>
          </section>
          <section className="space-y-2"><h4 className="text-sm font-semibold">Document attachments</h4>
            {attachments.map(x=><div key={x.id} className="flex flex-wrap items-center justify-between gap-2 rounded-md border p-2 text-xs"><span>{x.filename} · {x.scan_status} · {x.byte_size} bytes</span>{platform&&<Button size="sm" variant="outline" onClick={async()=>{const tab=window.open("about:blank","_blank");try{const result=await apiRequest<any>("/knowledge-base/lifecycle/platform/articles/"+selected.id+"/attachments/"+x.id+"/download");if(tab)tab.location.href=result.url;else window.location.href=result.url;}catch(e){tab?.close();toast.error(describeApiError(e));}}}>Download</Button>}{!platform&&x.managed_file_id&&<Button size="sm" variant="outline" onClick={async()=>{const tab=window.open("about:blank","_blank");try{const result=await apiRequest<any>("/files/"+x.managed_file_id+"/download");if(tab)tab.location.href=result.url;else window.location.href=result.url;}catch(e){tab?.close();toast.error(describeApiError(e));}}}>Download</Button>}
            {!platform&&selected.audience==="organization"&&selected.organization_id===null&&<Button size="sm" variant="outline" onClick={async()=>{const tab=window.open("about:blank","_blank");try{const result=await apiRequest<any>("/knowledge-base/lifecycle/organization/articles/"+selected.id+"/attachments/"+x.id+"/download");if(tab)tab.location.href=result.url;else window.location.href=result.url;}catch(e){tab?.close();toast.error(describeApiError(e));}}}>View / download</Button>}{!platform&&selected.audience==="developer"&&<Button size="sm" variant="outline" onClick={async()=>{const tab=window.open("about:blank","_blank");try{const result=await apiRequest<any>("/knowledge-base/lifecycle/developer/articles/"+selected.id+"/attachments/"+x.id+"/download");if(tab)tab.location.href=result.url;else window.location.href=result.url;}catch(e){tab?.close();toast.error(describeApiError(e));}}}>Download</Button>}</div>)}
            {!platform&&<><select value={managedFileId} onChange={e=>setManagedFileId(e.target.value)} className="h-9 w-full rounded-md border bg-background px-2 text-sm"><option value="">Select a clean managed document…</option>{availableFiles.map(file=><option key={file.id} value={String(file.id)}>{file.name} · {file.size_bytes} bytes</option>)}</select>
            <Button size="sm" variant="outline" disabled={!/^\d+$/.test(managedFileId)} onClick={async()=>{try{await apiRequest("/knowledge-base/lifecycle/articles/"+selected.id+"/attachments",{method:"POST",body:{managed_file_id:Number(managedFileId)}});setManagedFileId("");await openArticle(selected.id);}catch(e){toast.error(describeApiError(e));}}}>Link existing clean file</Button>
            <p className="text-xs text-muted-foreground">Only clean, malware-scanned managed documents belonging to this organisation are selectable. Files remain in the secure document service.</p></>}
            {platform&&<><input type="file" accept=".pdf,.txt,.md,.csv,.docx,.xlsx,.pptx,.png,.jpg,.jpeg,.webp,.mp4,.webm" onChange={e=>setPlatformAttachmentFile(e.target.files?.[0]||null)} className="block w-full text-xs"/>
            <Button size="sm" variant="outline" disabled={!platformAttachmentFile||busy} onClick={async()=>{if(!platformAttachmentFile)return;setBusy(true);try{await apiUpload("/knowledge-base/lifecycle/platform/articles/"+selected.id+"/attachments",platformAttachmentFile);setPlatformAttachmentFile(null);toast.success("Scanned platform document attached");await openArticle(selected.id);}catch(e){toast.error(describeApiError(e));}finally{setBusy(false);}}}>Upload scanned document</Button>
            <p className="text-xs text-muted-foreground">PDF, TXT, Markdown, CSV, DOCX, XLSX, PPTX, PNG, JPEG, WebP, MP4 and WebM up to 20 MB. Upload requires configured private object storage and malware scanning.</p></>}
          </section>
        </div>
        {!platform&&selected.audience==="organization"&&selected.status==="published"&&<section className="mt-4 space-y-2"><h4 className="text-sm font-semibold">Was this article helpful?</h4>
          <div className="flex flex-wrap gap-2"><select value={feedbackRating} onChange={e=>setFeedbackRating(e.target.value)} className="h-9 rounded-md border bg-background px-2 text-sm"><option value="5">5 — Very helpful</option><option value="4">4 — Helpful</option><option value="3">3 — Neutral</option><option value="2">2 — Not helpful</option><option value="1">1 — Incorrect</option></select>
          <input value={feedbackComment} onChange={e=>setFeedbackComment(e.target.value)} placeholder="Feedback" className="h-9 min-w-0 flex-1 rounded-md border bg-background px-2 text-sm"/>
          <input value={feedbackEvidence} onChange={e=>setFeedbackEvidence(e.target.value)} placeholder="Evidence reference (optional)" className="h-9 min-w-0 flex-1 rounded-md border bg-background px-2 text-sm"/>
          <Button size="sm" variant="outline" onClick={async()=>{try{await apiRequest("/knowledge-base/lifecycle/articles/"+selected.id+"/feedback",{method:"POST",body:{rating:Number(feedbackRating),comment:feedbackComment,evidence_reference:feedbackEvidence}});setFeedbackComment("");setFeedbackEvidence("");toast.success("Feedback submitted for review");}catch(e){toast.error(describeApiError(e));}}}>Send feedback</Button></div>
        </section>}
        <section className="mt-4"><h4 className="text-sm font-semibold">Version history</h4>
          {versions.map(x=><div key={x.id} className="mt-2 rounded-md border p-2 text-xs">Version {x.version} · {new Date(x.created_at).toLocaleString()} · {x.change_note}</div>)}
          {!versions.length&&<p className="text-xs text-muted-foreground">No saved versions yet.</p>}
        </section>
      </article>}
    </section>
    {platform&&<section className="rounded-xl border bg-card p-5"><h3 className="font-semibold">Reader feedback and correction evidence</h3>
      <p className="mt-1 text-xs text-muted-foreground">Review organisation feedback and evidence. Use verified evidence to create a separate correction candidate for maker/checker approval.</p>
      <div className="mt-3 space-y-2">{feedbackQueue.map(item=><div key={item.id} className="rounded-lg border p-3">
        <div className="flex flex-wrap items-center justify-between gap-2"><strong className="text-sm">{item.article_title}</strong><span className="text-xs">{item.rating}/5 · {item.status} · Org #{item.organization_id}</span></div>
        <p className="mt-1 text-sm">{item.comment||"No comment supplied"}</p>{item.evidence_reference&&<p className="mt-1 break-all text-xs text-primary">{item.evidence_reference}</p>}
        <div className="mt-2 flex flex-wrap gap-2"><Button size="sm" variant="outline" onClick={async()=>{try{await apiRequest("/knowledge-base/lifecycle/platform/feedback/"+item.id,{method:"PATCH",body:{status:"triaged",note:"Reviewed by Root Superadmin"}});await refresh();}catch(e){toast.error(describeApiError(e));}}}>Mark triaged</Button>{item.evidence_reference&&<Button size="sm" onClick={async()=>{try{const created=await apiRequest<any>("/knowledge-base/lifecycle/platform/feedback/"+item.id+"/correction",{method:"POST",body:{note:"Candidate generated from reader evidence; independent review required"}});toast.success("Correction draft #"+created.id+" created; a different Root Superadmin must approve it");await refresh();}catch(e){toast.error(describeApiError(e));}}}>Create correction draft</Button>}<Button size="sm" onClick={async()=>{try{await apiRequest("/knowledge-base/lifecycle/platform/feedback/"+item.id,{method:"PATCH",body:{status:"resolved",note:"Correction review completed"}});await refresh();}catch(e){toast.error(describeApiError(e));}}}>Resolve</Button></div>
      </div>)}{!feedbackQueue.length&&<p className="text-sm text-muted-foreground">No reader feedback has been submitted.</p>}</div>
    </section>}
    {(platform||knowledgeStatus?.can_manage)&&<section className="rounded-xl border bg-card p-5">
      <div className="flex flex-wrap items-center justify-between gap-2"><div><h3 className="font-semibold">Article management</h3><p className="text-xs text-muted-foreground">Review and publish documentation individually or in batches.</p></div><div className="flex flex-wrap gap-2"><Button size="sm" variant="outline" onClick={()=>void refresh()}>Load articles</Button>{platform&&<><Button size="sm" variant="outline" disabled={!publishableArticles.length} onClick={()=>setSelectedIds(selectedIds.length===publishableArticles.length?[]:publishableArticles.map(x=>x.id))}>{selectedIds.length===publishableArticles.length&&publishableArticles.length?"Clear selection":"Select all"}</Button><Button size="sm" disabled={busy||!selectedIds.length} onClick={()=>void publishSelected()}>Approve &amp; publish selected ({selectedIds.length})</Button></>}</div></div>
      <form className="mt-4 space-y-2" onSubmit={save}>
        <div className="grid gap-2 sm:grid-cols-2"><input required minLength={3} maxLength={180} value={title} onChange={e=>setTitle(e.target.value)} placeholder="Article title" className="h-10 rounded-md border bg-background px-3"/><select value={category} onChange={e=>setCategory(e.target.value)} className="h-10 rounded-md border bg-background px-3">
          {["finance","hr","payroll","inventory","pos","school","healthcare","sacco","procurement","property","hotel","restaurant","services","billing","payments","developer","security","support","general"].map(x=><option key={x} value={x}>{x.toUpperCase()}</option>)}
        </select></div>
        <input value={summary} onChange={e=>setSummary(e.target.value)} placeholder="Short summary" className="h-10 w-full rounded-md border bg-background px-3"/>
        <input value={tags} onChange={e=>setTags(e.target.value)} placeholder="Search tags, comma separated" className="h-10 w-full rounded-md border bg-background px-3"/>{platform&&visibility==="organization"&&<div className="space-y-1"><label className="text-sm font-medium">Visible to organization roles</label><input value={targetRoles} onChange={e=>setTargetRoles(e.target.value)} placeholder="e.g. employer, hr_manager, payroll_officer" className="h-10 w-full rounded-md border bg-background px-3"/><p className="text-xs text-muted-foreground">Enter exact membership roles, separated by commas. Leave blank to share with all active members. Use all to target every role.</p></div>}
        <div className="flex flex-wrap items-center justify-between gap-2"><label className="text-sm font-medium">Article content</label><Button type="button" size="sm" variant="outline" onClick={()=>setContent(current=>current.trim()?current+"\n\n"+tutorialTemplate:tutorialTemplate)}>Insert step-by-step tutorial structure</Button></div>
        <textarea required minLength={30} maxLength={50000} rows={5} value={content} onChange={e=>setContent(e.target.value)} placeholder="Write verified guidance, procedures, FAQs or instructions…" className="w-full rounded-md border bg-background p-3"/>
        <div className="grid gap-2 sm:grid-cols-2"><select value={articleLanguage} onChange={e=>setArticleLanguage(e.target.value as "en"|"sw")} className="h-10 rounded-md border bg-background px-3"><option value="en">English article</option><option value="sw">Kiswahili article</option></select><input value={translationOf} onChange={e=>setTranslationOf(e.target.value)} placeholder="Translation of article ID (optional)" className="h-10 rounded-md border bg-background px-3"/></div>
        <div className="flex flex-wrap items-center gap-3"><select value={status} onChange={e=>setStatus(e.target.value)} className="h-10 rounded-md border bg-background px-3"><option value="draft">Save as draft</option>{!platform&&<option value="pending_review">Submit for approval</option>}</select>
          {platform&&<select value={visibility} onChange={e=>setVisibility(e.target.value)} className="h-10 rounded-md border bg-background px-3"><option value="platform_internal">Internal — Root Superadmin</option><option value="platform_public">Public — all users</option><option value="organization">Organization — shared manual</option><option value="developer">Developer — developer role only</option></select>}
          <Button type="submit" disabled={busy||title.trim().length<3||content.trim().length<30}>{editingId?"Update article":"Save article"}</Button>{editingId&&<Button type="button" variant="outline" onClick={()=>{setEditingId(null);setTitle("");setSummary("");setContent("");setTags("");}}>Cancel edit</Button>}
        </div>
      </form>
      <div className="mt-4 space-y-2">{articles.map(item=><div key={item.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border p-3"><div className="flex min-w-0 items-center gap-3">{platform&&["draft","pending_review","rejected"].includes(item.status)&&<input aria-label={"Select "+item.title} type="checkbox" checked={selectedIds.includes(item.id)} onChange={e=>setSelectedIds(old=>e.target.checked?[...old,item.id]:old.filter(id=>id!==item.id))}/>}<div><p className="text-sm font-medium">{item.title}</p><p className="text-xs text-muted-foreground">{item.status} · {item.category} · {item.audience}</p></div></div><div className="flex gap-2"><Button size="sm" variant="outline" disabled={busy} onClick={()=>void openArticle(item.id)}>{item.status==="pending_review"?"Review":"Open"}</Button><Button size="sm" variant="outline" disabled={busy||item.status==="pending_review"||(!platform&&item.organization_id===null)||(platform&&item.audience==="organization"&&item.organization_id!==null)} onClick={()=>editArticle(item)}>Edit</Button><Button size="sm" variant="outline" disabled={busy} onClick={()=>void archive(item.id)}>Archive</Button></div></div>)}</div>
    </section>}
  </div>;
}
