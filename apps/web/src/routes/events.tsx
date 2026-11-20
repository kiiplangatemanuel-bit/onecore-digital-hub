import { createFileRoute, Link } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { CalendarDays, MapPin, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { EmptyNotice, PageHero, Section } from "@/components/site/blocks";
import { api, apiRequest, describeApiError, isApiConfigured, type PublicPortalRecord } from "@/lib/api";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/events")({
  head: () => pageHead({ title: "Events", description: "Briefings, workshops and launches from OneCore Technologies.", path: "/events" }),
  component: Events,
});

const field = (record: PublicPortalRecord, key: string) => record.payload[key] == null ? "" : String(record.payload[key]);

function Events() {
  const configured = isApiConfigured();
  const websiteContent = useQuery({ queryKey: ["public-site-events"], queryFn: () => apiRequest<Array<{id:number;title:string;summary:string;body:string}>>("/public-site/events"), enabled: configured, staleTime: 60_000, retry: 1 });
  const events = useQuery({
    queryKey: ["public-events"],
    queryFn: ({ signal }) => api.listPublicPortalContent("events", "event", signal),
    enabled: configured,
    staleTime: 60_000,
    retry: 1,
  });
  return (
    <SiteLayout>
      <PageHero eyebrow="Events" title="Briefings, workshops and launches." intro="Practical sessions on payments, compliance, security and running systems in production. Published events are loaded directly from OneCore." />
      <Section eyebrow="What's coming up" title="Upcoming events">
        {!configured ? <EmptyNotice title="Event listings are not connected" body="The events feed will appear when the OneCore API is configured. No sample events are shown." /> :
          events.isPending ? <div className="grid gap-4 md:grid-cols-2">{[1,2].map(n=><div key={n} className="h-36 animate-pulse rounded-xl border bg-muted/40"/>)}</div> :
          events.isError ? <EmptyNotice title="Events are temporarily unavailable" body={describeApiError(events.error)} action={<Button variant="outline" onClick={()=>events.refetch()}><RefreshCw className="mr-2 size-4"/>Try again</Button>} /> :
          events.data?.length ? <div className="grid gap-5 md:grid-cols-2">{events.data.map((event: PublicPortalRecord)=>{
            const title=field(event,"title") || "OneCore event";
            const description=field(event,"description") || field(event,"summary");
            const starts=field(event,"starts_at");
            const location=field(event,"location") || field(event,"venue");
            const date=starts ? new Date(starts) : null;
            return <article key={event.id} className="flex h-full flex-col rounded-xl border bg-card p-6 shadow-elevated">
              <div className="flex items-center gap-2 text-sm text-primary"><CalendarDays className="size-4"/>{date && !Number.isNaN(date.getTime()) ? date.toLocaleString(undefined,{dateStyle:"medium",timeStyle:"short"}) : "Date to be announced"}</div>
              <h2 className="mt-4 text-xl font-semibold">{title}</h2>
              {location && <p className="mt-2 flex items-center gap-2 text-sm text-muted-foreground"><MapPin className="size-4"/>{location}</p>}
              {description && <p className="mt-4 flex-1 whitespace-pre-wrap text-sm leading-6 text-muted-foreground">{description}</p>}
              <p className="mt-5 border-t pt-3 text-xs text-muted-foreground">Published {new Date(event.updated_at).toLocaleDateString()}</p>
            </article>;
          })}</div> :
          <EmptyNotice title="No upcoming events are scheduled" body="New sessions will be listed here when the OneCore team publishes them. Want a private briefing for your team? Ask us." action={<Button asChild><Link to="/support">Request a briefing</Link></Button>} />}
      </Section>
      {websiteContent.data?.length ? <Section eyebrow="News & updates" title="Event announcements"><div className="space-y-3">{websiteContent.data.map(item=><article key={item.id} className="rounded-xl border bg-card p-5"><h2 className="font-semibold">{item.title}</h2>{item.summary&&<p className="mt-2 text-sm text-muted-foreground">{item.summary}</p>}<p className="mt-2 whitespace-pre-wrap text-sm">{item.body}</p></article>)}</div></Section> : null}
    </SiteLayout>
  );
}
