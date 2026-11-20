import { createFileRoute, Link } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { BookOpen, Code2, MessagesSquare } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section } from "@/components/site/blocks";
import { api, apiRequest, describeApiError, isApiConfigured, type PublicPortalRecord } from "@/lib/api";
import { pageHead, type StaticPath } from "@/lib/site";

export const Route = createFileRoute("/community")({
  head: () => pageHead({ title: "Community", description: "The OneCore community of clients, developers and partners.", path: "/community" }),
  component: Community,
});

function Community() {
  const configured = isApiConfigured();
  const websiteContent = useQuery({ queryKey: ["public-site-community"], queryFn: () => apiRequest<Array<{id:number;title:string;summary:string;body:string}>>("/public-site/community"), enabled: configured, staleTime: 60_000, retry: 1 });
  const announcements = useQuery({ queryKey: ["public-community-announcements"], queryFn: ({ signal }) => api.listPublicPortalContent("community", "announcement", signal), enabled: configured, staleTime: 60_000, retry: 1 });
  const items: { icon: typeof Code2; t: string; b: string; to: StaticPath; cta: string }[] = [
    { icon: Code2, t: "Developers", b: "Integration conventions and API resources.", to: "/developers", cta: "Developer hub" },
    { icon: BookOpen, t: "Learn", b: "Guides on payments, compliance and infrastructure.", to: "/docs", cta: "Documentation" },
    { icon: MessagesSquare, t: "Meet us", b: "Briefings and workshops with the OneCore team.", to: "/events", cta: "Events" },
  ];
  return (
    <SiteLayout>
      <PageHero eyebrow="Community" title="Builders helping builders." intro="Resources and conversations for the people who run and integrate with OneCore systems." />
      <Section eyebrow="Community updates" title="Latest announcements">
        {!configured ? <p className="rounded-xl border bg-card p-5 text-sm text-muted-foreground">Community announcements will appear here when the OneCore API is configured.</p> :
          announcements.isPending ? <div className="h-24 animate-pulse rounded-xl bg-muted/40"/> :
          announcements.isError ? <p role="alert" className="rounded-xl border p-5 text-sm text-muted-foreground">{describeApiError(announcements.error)}</p> :
          announcements.data?.length ? <div className="space-y-3">{announcements.data.map((item: PublicPortalRecord)=><article key={item.id} className="rounded-xl border bg-card p-5"><h2 className="font-semibold">{String(item.payload.title ?? "Community announcement")}</h2><p className="mt-2 whitespace-pre-wrap text-sm leading-6 text-muted-foreground">{String(item.payload.body ?? "")}</p><p className="mt-3 text-xs text-muted-foreground">Updated {new Date(item.updated_at).toLocaleDateString()}</p></article>)}</div> :
          <p className="rounded-xl border bg-card p-5 text-sm text-muted-foreground">No community announcements have been published yet.</p>}
      </Section>
      {websiteContent.data?.length ? <Section eyebrow="From OneCore" title="Community highlights"><div className="space-y-3">{websiteContent.data.map(item=><article key={item.id} className="rounded-xl border bg-card p-5"><h2 className="font-semibold">{item.title}</h2>{item.summary&&<p className="mt-2 text-sm text-muted-foreground">{item.summary}</p>}<p className="mt-2 whitespace-pre-wrap text-sm leading-6">{item.body}</p></article>)}</div></Section> : null}
      <Section eyebrow="Explore" title="Connect, learn and build">
        <div className="grid gap-5 md:grid-cols-3">
          {items.map((i) => (
            <div key={i.t} className="flex flex-col rounded-xl border bg-card p-6">
              <i.icon className="size-6 text-primary" />
              <h2 className="mt-4 text-lg font-semibold">{i.t}</h2>
              <p className="mt-2 flex-1 text-sm text-muted-foreground">{i.b}</p>
              <Button variant="outline" className="mt-6 self-start" asChild><Link to={i.to}>{i.cta}</Link></Button>
            </div>
          ))}
        </div>
      </Section>
    </SiteLayout>
  );
}
