import { createFileRoute, Link, Outlet, useRouterState } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { KeyRound, Webhook, Braces, GitBranch, ShieldCheck, Gauge } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section } from "@/components/site/blocks";
import { api, describeApiError, getApiBaseUrl, isApiConfigured, type PublicPortalRecord } from "@/lib/api";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/developers")({
  head: () =>
    pageHead({
      title: "Developers",
      description: "Integrate with OneCore: API conventions, authentication, webhooks and how to request API access.",
      path: "/developers",
    }),
  component: Developers,
});

const principles = [
  { icon: Braces, t: "JSON over HTTPS", b: "Resource-oriented endpoints that accept and return JSON." },
  { icon: GitBranch, t: "Versioned", b: "Every endpoint lives under a version prefix so integrations don't break." },
  { icon: KeyRound, t: "Credentialed access", b: "Credentials are issued per organisation and scoped to what you need." },
  { icon: Webhook, t: "Event callbacks", b: "Payment and status events delivered to your systems as they happen." },
  { icon: ShieldCheck, t: "Tenant isolation", b: "Your organisation's data is only ever reachable with your credentials." },
  { icon: Gauge, t: "Rate limited", b: "Fair-use limits protect every customer's performance." },
];

function Developers() {
  const pathname = useRouterState({ select: (state) => state.location.pathname });
  const configured = isApiConfigured();
  const resources = useQuery({ queryKey: ["public-developer-resources"], queryFn: async ({ signal }) => { const [guides, examples] = await Promise.all([api.listPublicPortalContent("developers", "api_guide", signal), api.listPublicPortalContent("developers", "example", signal)]); return { guides, examples }; }, enabled: configured && pathname === "/developers", staleTime: 60_000, retry: 1 });
  if (pathname !== "/developers") return <Outlet />;
  return (
    <SiteLayout>
      <PageHero eyebrow="Developers" title="Build on OneCore." intro="Connect your applications to OneCore payments, statutory integrations and platform services through one versioned API.">
        <div className="max-w-xl rounded-lg border border-ink-border bg-ink-raised/70 p-4 font-mono text-sm">
          <span className="text-ink-muted">Base URL</span>
          <p className="mt-1 break-all text-ink-foreground">{getApiBaseUrl() ? `${getApiBaseUrl()}/api/v1/` : "API endpoint not configured"}</p>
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
      <Section eyebrow="API resources" title="Published guides and examples">
        {!configured ? <p className="rounded-xl border bg-card p-5 text-sm text-muted-foreground">Published API guides and code examples will appear here when the OneCore API is configured.</p> :
          resources.isPending ? <div className="h-24 animate-pulse rounded-xl bg-muted/40"/> :
          resources.isError ? <p role="alert" className="rounded-xl border p-5 text-sm text-muted-foreground">{describeApiError(resources.error)}</p> :
          (resources.data.guides.length + resources.data.examples.length) ? <div className="grid gap-4 lg:grid-cols-2">
            {resources.data.guides.map((item: PublicPortalRecord)=><article key={item.id} className="rounded-xl border bg-card p-5"><h2 className="font-semibold">{String(item.payload.title ?? "API guide")}</h2><div className="mt-3 whitespace-pre-wrap text-sm leading-6 text-muted-foreground">{String(item.payload.body ?? "")}</div></article>)}
            {resources.data.examples.map((item: PublicPortalRecord)=><article key={item.id} className="min-w-0 rounded-xl border bg-card p-5"><h2 className="font-semibold">{String(item.payload.title ?? "Code example")}</h2><p className="mt-1 text-xs text-muted-foreground">{String(item.payload.language ?? "Code")}</p><pre className="mt-3 max-h-96 overflow-auto rounded-lg bg-muted p-4 text-xs leading-5"><code>{String(item.payload.code ?? "")}</code></pre></article>)}
          </div> : <p className="rounded-xl border bg-card p-5 text-sm text-muted-foreground">No public API guides or examples have been published yet. Request the integration reference from our team.</p>}
      </Section>
      <Section eyebrow="Access" title="Getting credentials" className="pt-0">
        <ol className="max-w-2xl space-y-4">
          {["Create an organisation account.", "Tell us which integrations you need (for example M-Pesa or KRA eTIMS).", "We issue credentials and share the API reference for your integration."].map((s, i) => (
            <li key={s} className="flex gap-4"><span className="font-mono text-primary">0{i + 1}</span><span>{s}</span></li>
          ))}
        </ol>
        <div className="mt-8 flex flex-wrap gap-3">
          <Button asChild><a href="/developers/register">Create developer account</a></Button>
          <Button variant="outline" asChild><a href="/developers/login">Developer sign in</a></Button>
          <Button variant="outline" asChild><Link to="/docs">Read the documentation</Link></Button>
        </div>
      </Section>
    </SiteLayout>
  );
}
