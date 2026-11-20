import { createFileRoute, Link } from "@tanstack/react-router";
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

type PublicKnowledgeArticle = { id: number; title: string; summary: string; content: string; category: string; updated_at?: string | null };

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
  const guides = useQuery({ queryKey: ["public-knowledge-articles"], queryFn: () => apiRequest<PublicKnowledgeArticle[]>("/knowledge-base/public/articles"), enabled: configured, staleTime: 60_000, retry: 1 });
  return (
    <SiteLayout>
      <PageHero eyebrow="Documentation" title="Guides and references." intro="Browse approved OneCore guides and references. New articles appear here only after Superadmin review and publication." />
      <Section eyebrow="Published resources" title="Guides and articles">
        {!configured ? <p className="rounded-xl border bg-card p-5 text-sm text-muted-foreground">The live documentation library will appear when the OneCore API is configured. The topic map below is a guide to available documentation areas, not a list of published articles.</p> :
          guides.isPending ? <div className="grid gap-4 md:grid-cols-2">{[1,2].map(n=><div key={n} className="h-28 animate-pulse rounded-xl bg-muted/40"/>)}</div> :
          guides.isError ? <p role="alert" className="rounded-xl border p-5 text-sm text-muted-foreground">{describeApiError(guides.error)}</p> :
          guides.data?.length ? <div className="grid gap-4 md:grid-cols-2">{guides.data.map((guide: PublicKnowledgeArticle)=><article key={guide.id} className="rounded-xl border bg-card p-5"><h2 className="font-semibold">{String(guide.title ?? "Documentation guide")}</h2>{guide.summary && <p className="mt-2 text-sm text-muted-foreground">{String(guide.summary)}</p>}<div className="mt-3 whitespace-pre-wrap text-sm leading-6 text-muted-foreground">{String(guide.content ?? "")}</div><p className="mt-4 text-xs text-muted-foreground">{guide.category} · Updated {guide.updated_at ? new Date(guide.updated_at).toLocaleDateString() : "Recently"}</p></article>)}</div> :
          <p className="rounded-xl border bg-card p-5 text-sm text-muted-foreground">No public knowledge articles have been published yet. Approved guides will appear here automatically.</p>}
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
