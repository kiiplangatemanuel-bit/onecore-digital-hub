import { createFileRoute, Link, Outlet, useRouterState } from "@tanstack/react-router";
import { KeyRound, Webhook, Braces, GitBranch, ShieldCheck, Gauge } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section } from "@/components/site/blocks";
import { pageHead, SITE_URL } from "@/lib/site";

export const Route = createFileRoute("/developers/")({
  head: () =>
    pageHead({
      title: "Developers",
      description:
        "Integrate with OneCore: API conventions, authentication, webhooks and how to request API access.",
      path: "/developers",
    }),
  component: Developers,
});

const principles = [
  {
    icon: Braces,
    t: "JSON over HTTPS",
    b: "Resource-oriented endpoints that accept and return JSON.",
  },
  {
    icon: GitBranch,
    t: "Versioned",
    b: "Every endpoint lives under a version prefix so integrations don't break.",
  },
  {
    icon: KeyRound,
    t: "Credentialed access",
    b: "Credentials are issued per organisation and scoped to what you need.",
  },
  {
    icon: Webhook,
    t: "Event callbacks",
    b: "Payment and status events delivered to your systems as they happen.",
  },
  {
    icon: ShieldCheck,
    t: "Tenant isolation",
    b: "Your organisation's data is only ever reachable with your credentials.",
  },
  { icon: Gauge, t: "Rate limited", b: "Fair-use limits protect every customer's performance." },
];

function Developers() {
  const pathname = useRouterState({ select: (state) => state.location.pathname });
  if (pathname !== "/developers" && pathname !== "/developers/") return <Outlet />;
  return (
    <SiteLayout>
      <PageHero
        eyebrow="Developers"
        title="Build on OneCore."
        intro="Connect your applications to OneCore payments, statutory integrations and platform services through one versioned API."
      >
        <div className="max-w-xl rounded-lg border border-ink-border bg-ink-raised/70 p-4 font-mono text-sm">
          <span className="text-ink-muted">Base URL</span>
          <p className="mt-1 break-all text-ink-foreground">{SITE_URL}/api/v1/</p>
        </div>
      </PageHero>
      <Section eyebrow="Conventions" title="How the API works">
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {principles.map((p) => (
            <div key={p.t} className="rounded-xl border bg-card p-6">
              <p.icon className="size-5 text-primary" />
              <h3 className="mt-4 font-semibold">{p.t}</h3>
              <p className="mt-2 text-sm text-muted-foreground">{p.b}</p>
            </div>
          ))}
        </div>
      </Section>
      <Section eyebrow="Access" title="Getting credentials" className="pt-0">
        <ol className="max-w-2xl space-y-4">
          {[
            "Create a developer account for your organization.",
            "Verify your email and request the Developer API module.",
            "After approval, sign in to manage scoped API credentials and webhooks.",
          ].map((s, i) => (
            <li key={s} className="flex gap-4">
              <span className="font-mono text-primary">0{i + 1}</span>
              <span>{s}</span>
            </li>
          ))}
        </ol>
        <div className="mt-8 flex flex-wrap gap-3">
          <Button asChild>
            <a href="/developers/register">Create developer account</a>
          </Button>
          <Button variant="outline" asChild>
            <a href="/developers/login">Developer sign in</a>
          </Button>
          <Button variant="ghost" asChild>
            <a href="/developers/portal">Developer console</a>
          </Button>
          <Button variant="ghost" asChild>
            <Link to="/docs">Read the documentation</Link>
          </Button>
        </div>
      </Section>
    </SiteLayout>
  );
}
