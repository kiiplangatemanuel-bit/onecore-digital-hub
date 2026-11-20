import { createFileRoute, Link } from "@tanstack/react-router";
import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { BookOpen, Building2, Smartphone, Receipt, Server, ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section } from "@/components/site/blocks";
import { apiRequest, describeApiError, isApiConfigured } from "@/lib/api";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/docs")({
  head: () =>
    pageHead({
      title: "Documentation",
      description: "OneCore guides for getting started, workspace administration, M-Pesa payments, KRA eTIMS and SHA integrations, infrastructure and security.",
      path: "/docs",
    }),
  component: Docs,
});

type PublicKnowledgeArticle = { id: number; title: string; summary: string; content: string; category: string; updated_at?: string | null; media?: Array<{id:number;filename:string;content_type:string;url:string}>; related?: Array<{id:number;title:string;summary:string;category:string}> };

const areas = [
  { icon: BookOpen, t: "Getting started", topics: ["Creating your organisation", "Inviting your team", "Requesting services"] },
  { icon: Building2, t: "Workspace & accounts", topics: ["Roles and permissions", "Billing and invoices", "Support tickets"] },
  { icon: Smartphone, t: "Payments & M-Pesa", topics: ["Payment collection", "Callbacks and confirmations", "Reconciliation"] },
  { icon: Receipt, t: "Statutory integrations", topics: ["KRA eTIMS invoicing", "SHA integration", "Payroll deductions and remittances"] },
  { icon: Server, t: "Infrastructure", topics: ["Deployments", "Environments", "Backups and recovery"] },
  { icon: ShieldCheck, t: "Security", topics: ["Access control", "Multi-factor authentication", "Reporting a vulnerability"] },
];

function Docs() {
  const configured = isApiConfigured();
  const [search,setSearch] = useState("");
  const [question,setQuestion] = useState("");
  const [assistantLanguage,setAssistantLanguage] = useState<"en"|"sw">("en");
  const [assistant,setAssistant] = useState<any>(null);
  const [assistantBusy,setAssistantBusy] = useState(false);
  const askAssistant = async () => {
    if(!question.trim()) return;
    setAssistantBusy(true);
    try {
      setAssistant(await apiRequest<any>("/knowledge-base/public/assistant",{method:"POST",body:{question,language:assistantLanguage,limit:8}}));
    } catch(error) { setAssistant({error:describeApiError(error)}); }
    finally { setAssistantBusy(false); }
  };
  const guides = useQuery({
    queryKey: ["public-knowledge-articles"],
    queryFn: async () => {
      const rows=await apiRequest<PublicKnowledgeArticle[]>("/knowledge-base/public/articles");
      return Promise.all(rows.map(async article=>{
        const [attachments,related]=await Promise.all([
          apiRequest<any[]>("/knowledge-base/lifecycle/public/articles/"+article.id+"/attachments").catch(()=>[]),
          apiRequest<any>("/knowledge-base/public/articles/"+article.id+"/related").catch(()=>({results:[]})),
        ]);
        const media=await Promise.all(attachments.map(async item=>{
          const download=await apiRequest<any>("/knowledge-base/lifecycle/public/articles/"+article.id+"/attachments/"+item.id+"/download").catch(()=>null);
          return download?.url?{...item,url:download.url}:null;
        }));
        return {...article,media:media.filter(Boolean) as PublicKnowledgeArticle["media"],related:related.results||[]};
      }));
    },
    enabled: configured, staleTime: 60_000, retry: 1
  });
  const filteredGuides=useMemo(()=> (guides.data||[]).filter(article=>
    [article.title,article.summary,article.content,article.category].join(" ").toLowerCase().includes(search.toLowerCase())
  ),[guides.data,search]);
  return (
    <SiteLayout>
      <PageHero eyebrow="Documentation" title="Guides and references." intro="Browse approved OneCore guides and references. New articles appear here only after Superadmin review and publication." />
      <Section eyebrow="Ask the knowledge assistant" title="Answers from approved public documentation">
        <div className="rounded-xl border bg-card p-5">
          <p className="text-sm text-muted-foreground">The public assistant uses published public articles only. It cannot access organisation manuals, developer-only references or internal Superadmin procedures.</p>
          <div className="mt-3 flex flex-col gap-2 sm:flex-row">
            <input value={question} onChange={e=>setQuestion(e.target.value)} onKeyDown={e=>{if(e.key==="Enter")void askAssistant();}} placeholder="Ask about OneCore services, products or getting started…" className="h-11 min-w-0 flex-1 rounded-md border bg-background px-3"/>
            <select value={assistantLanguage} onChange={e=>setAssistantLanguage(e.target.value as "en"|"sw")} className="h-11 rounded-md border bg-background px-3 text-sm"><option value="en">English</option><option value="sw">Kiswahili</option></select>
            <Button disabled={assistantBusy||!question.trim()||!configured} onClick={()=>void askAssistant()}>{assistantBusy?"Checking guides…":"Ask OneCore"}</Button>
          </div>
          {assistant?.error&&<p role="alert" className="mt-3 text-sm text-destructive">{assistant.error}</p>}
          {assistant?.answer&&<div className="mt-4 rounded-lg border bg-muted/20 p-4"><p className="whitespace-pre-wrap text-sm leading-6">{assistant.answer}</p><p className="mt-2 text-xs text-muted-foreground">{assistant.abstained?"No approved public article was sufficient.":"Based only on approved public articles."}</p>{assistant.citations?.length>0&&<div className="mt-3 flex flex-wrap gap-2">{assistant.citations.map((source:any)=><a key={source.article_id} href={"#article-"+source.article_id} className="rounded-md border px-2 py-1 text-xs text-primary">{source.title} · #{source.article_id}</a>)}</div>}</div>}
        </div>
      </Section>
      <Section eyebrow="Published resources" title="Guides and articles">
        <input value={search} onChange={e=>setSearch(e.target.value)} placeholder="Search published guides…" className="mb-4 h-11 w-full rounded-md border bg-background px-3"/>
        {!configured ? <p className="rounded-xl border bg-card p-5 text-sm text-muted-foreground">The live documentation library will appear when the OneCore API is configured. The topic map below is a guide to available documentation areas, not a list of published articles.</p> :
          guides.isPending ? <div className="grid gap-4 md:grid-cols-2">{[1,2].map(n=><div key={n} className="h-28 animate-pulse rounded-xl bg-muted/40"/>)}</div> :
          guides.isError ? <p role="alert" className="rounded-xl border p-5 text-sm text-muted-foreground">{describeApiError(guides.error)}</p> :
          filteredGuides.length ? <div className="grid gap-4 md:grid-cols-2">{filteredGuides.map((guide: PublicKnowledgeArticle)=><article id={"article-"+guide.id} key={guide.id} className="rounded-xl border bg-card p-5"><h2 className="font-semibold">{String(guide.title ?? "Documentation guide")}</h2>{guide.summary && <p className="mt-2 text-sm text-muted-foreground">{String(guide.summary)}</p>}<div className="mt-3 whitespace-pre-wrap text-sm leading-6 text-muted-foreground">{String(guide.content ?? "")}</div>{guide.media?.length? <div className="mt-4 grid gap-3">{guide.media.map(media=>media.content_type?.startsWith("image/")?<figure key={media.id}><img src={media.url} alt={media.filename} loading="lazy" className="max-h-80 w-full rounded-lg border object-contain"/><figcaption className="mt-1 text-xs text-muted-foreground">{media.filename}</figcaption></figure>:media.content_type?.startsWith("video/")?<div key={media.id}><video controls preload="metadata" className="w-full rounded-lg border"><source src={media.url} type={media.content_type}/></video><p className="mt-1 text-xs text-muted-foreground">{media.filename}</p></div>:<a key={media.id} href={media.url} target="_blank" rel="noreferrer" className="text-sm text-primary underline">{media.filename}</a>)}</div>:null}{guide.related?.length?<div className="mt-4 border-t pt-3"><p className="text-xs font-semibold">Related guides</p><div className="mt-2 flex flex-wrap gap-2">{guide.related.map(item=><a key={item.id} href={"#article-"+item.id} className="text-xs text-primary underline">{item.title}</a>)}</div></div>:null}<p className="mt-4 text-xs text-muted-foreground">{guide.category} · Updated {guide.updated_at ? new Date(guide.updated_at).toLocaleDateString() : "Recently"}</p></article>)}</div> :
          <p className="rounded-xl border bg-card p-5 text-sm text-muted-foreground">{search.trim()?"No published guides match your search.":"No public knowledge articles have been published yet. Approved guides will appear here automatically."}</p>}
      </Section>
      <Section eyebrow="Documentation map" title="Browse by area">
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {areas.map((a) => (
            <div key={a.t} className="rounded-xl border bg-card p-6">
              <a.icon className="size-5 text-primary" />
              <h2 className="mt-4 text-lg font-semibold">{a.t}</h2>
              <ul className="mt-3 space-y-1.5 text-sm text-muted-foreground">
                {a.topics.map((t) => <li key={t}>{t}</li>)}
              </ul>
            </div>
          ))}
        </div>
        <div className="mt-10 rounded-xl border bg-secondary/60 p-6 md:flex md:items-center md:justify-between">
          <p className="font-medium">Need a guide or the API reference for your integration?</p>
          <div className="mt-4 flex gap-3 md:mt-0">
            <Button variant="outline" asChild><Link to="/developers">Developer overview</Link></Button>
            <Button asChild><Link to="/support">Request a guide</Link></Button>
          </div>
        </div>
      </Section>
    </SiteLayout>
  );
}
