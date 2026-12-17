import { createFileRoute, Link } from "@tanstack/react-router";
import { Lock, KeyRound, ScrollText, Building, Eye, Bug } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section } from "@/components/site/blocks";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/trust")({
  head: () =>
    pageHead({
      title: "Trust and security",
      description:
        "How OneCore protects customer systems and data: access control, encryption, audit logging, tenant isolation and vulnerability reporting.",
      path: "/trust",
    }),
  component: Trust,
});

const pillars = [
  {
    icon: KeyRound,
    t: "Access control",
    b: "Role-based permissions enforced on the server, with multi-factor authentication for privileged accounts.",
  },
  {
    icon: Building,
    t: "Tenant isolation",
    b: "Each organisation's data is separated and only reachable by its authorised users.",
  },
  { icon: Lock, t: "Encryption", b: "Traffic to onecore.co.ke is encrypted in transit." },
  {
    icon: ScrollText,
    t: "Audit trails",
    b: "Privileged actions are recorded so changes can always be traced.",
  },
  {
    icon: Eye,
    t: "Least privilege",
    b: "Staff and systems get only the access they need, for as long as they need it.",
  },
  {
    icon: Bug,
    t: "Responsible disclosure",
    b: "We welcome reports of vulnerabilities and investigate every one.",
  },
];

function Trust() {
  return (
    <SiteLayout>
      <PageHero
        eyebrow="Trust and security"
        title="Your systems and data, protected."
        intro="Security is designed into how OneCore builds and operates every service."
      />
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
      <Section
        eyebrow="Report a vulnerability"
        title="Found a security issue?"
        className="pt-0"
        intro="Send details through the support centre using the Security report topic. Please don't publicly disclose the issue until we've had a chance to fix it."
      >
        <div className="flex flex-wrap gap-3">
          <Button asChild>
            <Link to="/support">Report an issue</Link>
          </Button>
          <Button variant="outline" asChild>
            <Link to="/status">System status</Link>
          </Button>
        </div>
      </Section>
    </SiteLayout>
  );
}
