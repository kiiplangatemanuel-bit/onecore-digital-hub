import { createFileRoute } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { SiteLayout } from "@/components/site/SiteLayout";
import { EmptyNotice, PageHero, Section } from "@/components/site/blocks";
import { api, describeApiError, isApiConfigured, type PlatformStatus } from "@/lib/api";
import { pageHead } from "@/lib/site";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/status")({
  head: () => pageHead({ title: "System status", description: "Live availability of OneCore platform services.", path: "/status" }),
  component: Status,
});

const label: Record<PlatformStatus["overall"], string> = {
  operational: "Operational",
  degraded: "Degraded performance",
  outage: "Service disruption",
  maintenance: "Under maintenance",
};
const dot: Record<PlatformStatus["overall"], string> = {
  operational: "bg-success",
  degraded: "bg-warning",
  outage: "bg-destructive",
  maintenance: "bg-muted-foreground",
};

function Status() {
  const configured = isApiConfigured();
  const q = useQuery({
    queryKey: ["platform-status"],
    queryFn: ({ signal }) => api.status(signal),
    enabled: configured,
    retry: 1,
    refetchInterval: 60_000,
  });

  return (
    <SiteLayout>
      <PageHero eyebrow="System status" title="Platform availability." intro="Live API and database readiness checks, refreshed every minute. Historical incidents and uptime reporting are not yet connected." />
      <Section>
        {!configured ? (
          <EmptyNotice title="Live status feed not connected" body="The status page will show API and database readiness once the OneCore API URL is configured. No status is shown until then." />
        ) : q.isPending ? (
          <div className="space-y-3"><Skeleton className="h-20 w-full" /><Skeleton className="h-14 w-full" /><Skeleton className="h-14 w-full" /></div>
        ) : q.isError ? (
          <EmptyNotice title="We couldn't load the status feed" body={describeApiError(q.error)} action={<Button variant="outline" onClick={() => q.refetch()}><RefreshCw /> Try again</Button>} />
        ) : (
          <div className="space-y-4">
            <div className="flex items-center gap-3 rounded-xl border bg-card p-6 shadow-elevated">
              <span className={cn("size-3 rounded-full", dot[q.data.overall])} />
              <p className="text-lg font-semibold">{label[q.data.overall]}</p>
              <p className="ml-auto text-xs text-muted-foreground">Updated {new Date(q.data.updatedAt).toLocaleString()}</p>
            </div>
            {q.data.components.length === 0 ? (
              <p className="text-sm text-muted-foreground">No components reported.</p>
            ) : (
              <ul className="divide-y rounded-xl border bg-card">
                {q.data.components.map((c) => (
                  <li key={c.name} className="flex items-center justify-between p-4 text-sm">
                    <span>{c.name}</span>
                    <span className="flex items-center gap-2 text-muted-foreground"><span className={cn("size-2 rounded-full", dot[c.status])} />{label[c.status]}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </Section>
    </SiteLayout>
  );
}
