import { createFileRoute, Link, Outlet, useRouterState } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { Handshake, Plug, Users } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section } from "@/components/site/blocks";
import { api, describeApiError, isApiConfigured, type PublicPortalRecord } from "@/lib/api";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/partners")({
  head: () =>
    pageHead({
      title: "Partners",
      description: "Partner with OneCore on delivery, integrations and referrals.",
      path: "/partners",
    }),
  component: Partners,
});

const types = [
  {
    icon: Handshake,
    t: "Delivery partners",
    b: "Agencies and consultancies that bring OneCore infrastructure, security or integrations to their clients.",
  },
  {
    icon: Plug,
    t: "Integration partners",
    b: "Financial institutions and platforms that want reliable connections into the businesses we serve.",
  },
  {
    icon: Users,
    t: "Referral partners",
    b: "Advisors and accountants who introduce clients that need payments, compliance or systems work.",
  },
];

function Partners() {
  const pathname = useRouterState({ select: (state) => state.location.pathname });
  const configured = isApiConfigured();
  const opportunities = useQuery({
    queryKey: ["public-partner-opportunities"],
    queryFn: ({ signal }) => api.listPublicPortalContent("partners", "opportunity", signal),
    enabled: configured && pathname === "/partners",
    staleTime: 60_000,
    retry: 1,
  });
  if (pathname !== "/partners") return <Outlet />;
  return (
    <SiteLayout>
      <PageHero
        eyebrow="Partners"
        title="Grow with OneCore."
        intro="We work with organisations that share our standards for quality and security."
      />
      <Section eyebrow="Partner opportunities" title="Current opportunities">
        {!configured ? (
          <p className="rounded-xl border bg-card p-5 text-sm text-muted-foreground">
            Published partner opportunities will appear here when the OneCore API is configured. No
            example opportunities are shown.
          </p>
        ) : opportunities.isPending ? (
          <div className="grid gap-4 md:grid-cols-2">
            {[1, 2].map((n) => (
              <div key={n} className="h-28 animate-pulse rounded-xl bg-muted/40" />
            ))}
          </div>
        ) : opportunities.isError ? (
          <p role="alert" className="rounded-xl border p-5 text-sm text-muted-foreground">
            {describeApiError(opportunities.error)}
          </p>
        ) : opportunities.data?.length ? (
          <div className="grid gap-4 md:grid-cols-2">
            {opportunities.data.map((item: PublicPortalRecord) => (
              <article key={item.id} className="rounded-xl border bg-card p-5">
                <h2 className="font-semibold">
                  {String(item.payload.title ?? "Partner opportunity")}
                </h2>
                {item.payload.description && (
                  <p className="mt-2 whitespace-pre-wrap text-sm leading-6 text-muted-foreground">
                    {String(item.payload.description)}
                  </p>
                )}
              </article>
            ))}
          </div>
        ) : (
          <p className="rounded-xl border bg-card p-5 text-sm text-muted-foreground">
            There are no published partner opportunities at the moment. You can still contact our
            team to discuss a partnership.
          </p>
        )}
      </Section>
      <Section eyebrow="Ways to work together" title="Partnership models">
        <div className="grid gap-5 md:grid-cols-3">
          {types.map((t) => (
            <div key={t.t} className="rounded-xl border bg-card p-6">
              <t.icon className="size-6 text-primary" />
              <h2 className="mt-4 text-lg font-semibold">{t.t}</h2>
              <p className="mt-2 text-sm text-muted-foreground">{t.b}</p>
            </div>
          ))}
        </div>
        <div className="mt-10 flex flex-wrap gap-3">
          <Button asChild>
            <Link to="/partners/register">Apply to become a partner</Link>
          </Button>
          <Button variant="outline" asChild>
            <Link to="/partners/login">Partner sign in</Link>
          </Button>
          <Button variant="ghost" asChild>
            <Link to="/support">Contact partnerships</Link>
          </Button>
        </div>
      </Section>
    </SiteLayout>
  );
}
