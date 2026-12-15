import { createFileRoute, Link, Outlet, useRouterState } from "@tanstack/react-router";
import { Handshake, Plug, Users } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section } from "@/components/site/blocks";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/partners/")({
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
  if (pathname !== "/partners" && pathname !== "/partners/") return <Outlet />;
  return (
    <SiteLayout>
      <PageHero
        eyebrow="Partners"
        title="Grow with OneCore."
        intro="We work with organisations that share our standards for quality and security."
      />
      <Section>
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
