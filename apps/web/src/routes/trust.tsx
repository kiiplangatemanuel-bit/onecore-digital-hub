import { createFileRoute, Link } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { Lock, KeyRound, ScrollText, Building, Eye, Bug } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section } from "@/components/site/blocks";
import { api, describeApiError, isApiConfigured, type PublicPortalRecord } from "@/lib/api";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/trust")({
  head: () => pageHead({ title: "Trust and security", description: "How OneCore protects customer systems and data: access control, encryption, audit logging, tenant isolation and vulnerability reporting.", path: "/trust" }),
  component: Trust,
});

const pillars = [
  { icon: KeyRound, t: "Access control", b: "Role-based permissions enforced on the server, with multi-factor authentication for privileged accounts." },
  { icon: Building, t: "Tenant isolation", b: "Each organisation's data is separated and only reachable by its authorised users." },
  { icon: Lock, t: "Encryption", b: "Traffic to onecore.co.ke is encrypted in transit." },
  { icon: ScrollText, t: "Audit trails", b: "Privileged actions are recorded so changes can always be traced." },
  { icon: Eye, t: "Least privilege", b: "Staff and systems get only the access they need, for as long as they need it." },
  { icon: Bug, t: "Responsible disclosure", b: "We welcome reports of vulnerabilities and investigate every one." },
];

function Trust() {
  const configured = isApiConfigured();
  const policies = useQuery({ queryKey: ["public-trust-policies"], queryFn: async ({ signal }) => { const [security, compliance] = await Promise.all([api.listPublicPortalContent("trust", "security_policy", signal), api.listPublicPortalContent("trust", "compliance_disclosure", signal)]); return [...security, ...compliance]; }, enabled: configured, staleTime: 60_000, retry: 1 });
  return (
    <SiteLayout>
      <PageHero eyebrow="Trust and security" title="Your systems and data, protected." intro="Security is designed into how OneCore builds and operates every service." />
      <Section eyebrow="Our approach" title="Security principles">
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {pillars.map((p) => (
            <div key={p.t} className="rounded-xl border bg-card p-6">
              <p.icon className="size-5 text-primary" />
              <h3 className="mt-4 font-semibold">{p.t}</h3>
              <p className="mt-2 text-sm text-muted-foreground">{p.b}</p>
            </div>
          ))}
        </div>
      </Section>
      <Section eyebrow="Published policies" title="Security and compliance documents">
        {!configured ? <p className="rounded-xl border bg-card p-5 text-sm text-muted-foreground">Published security policies and compliance disclosures will appear here when the OneCore API is configured.</p> :
          policies.isPending ? <div className="h-24 animate-pulse rounded-xl bg-muted/40"/> :
          policies.isError ? <p role="alert" className="rounded-xl border p-5 text-sm text-muted-foreground">{describeApiError(policies.error)}</p> :
          policies.data?.length ? <div className="space-y-3">{policies.data.map((item: PublicPortalRecord)=><article key={item.id} className="rounded-xl border bg-card p-5"><div className="flex flex-wrap items-center justify-between gap-2"><h2 className="font-semibold">{String(item.payload.title ?? "Trust document")}</h2><span className="rounded-full border px-3 py-1 text-xs">{item.record_type === "security_policy" ? "Security policy" : "Compliance disclosure"}</span></div><p className="mt-3 whitespace-pre-wrap text-sm leading-6 text-muted-foreground">{String(item.payload.body ?? "")}</p><p className="mt-3 text-xs text-muted-foreground">Updated {new Date(item.updated_at).toLocaleDateString()}</p></article>)}</div> :
          <p className="rounded-xl border bg-card p-5 text-sm text-muted-foreground">No public policy documents have been published yet. The security principles above describe our approach.</p>}
      </Section>
      <Section eyebrow="Report a vulnerability" title="Found a security issue?" className="pt-0" intro="Send details through the support centre using the Security report topic. Please don't publicly disclose the issue until we've had a chance to fix it.">
        <div className="flex flex-wrap gap-3">
          <Button asChild><Link to="/support">Report an issue</Link></Button>
          <Button variant="outline" asChild><Link to="/status">System status</Link></Button>
        </div>
      </Section>
    </SiteLayout>
  );
}
