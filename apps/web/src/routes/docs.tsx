import { createFileRoute, Link } from "@tanstack/react-router";
import { BookOpen, Building2, Smartphone, Receipt, Server, ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section } from "@/components/site/blocks";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/docs")({
  head: () =>
    pageHead({
      title: "Documentation",
      description:
        "OneCore guides for getting started, workspace administration, M-Pesa payments, KRA eTIMS and SHA integrations, infrastructure and security.",
      path: "/docs",
    }),
  component: Docs,
});

const areas = [
  {
    icon: BookOpen,
    t: "Getting started",
    topics: ["Creating your organisation", "Inviting your team", "Requesting services"],
  },
  {
    icon: Building2,
    t: "Workspace & accounts",
    topics: ["Roles and permissions", "Billing and invoices", "Support tickets"],
  },
  {
    icon: Smartphone,
    t: "Payments & M-Pesa",
    topics: ["Payment collection", "Callbacks and confirmations", "Reconciliation"],
  },
  {
    icon: Receipt,
    t: "Statutory integrations",
    topics: ["KRA eTIMS invoicing", "SHA integration", "Payroll deductions and remittances"],
  },
  {
    icon: Server,
    t: "Infrastructure",
    topics: ["Deployments", "Environments", "Backups and recovery"],
  },
  {
    icon: ShieldCheck,
    t: "Security",
    topics: ["Access control", "Multi-factor authentication", "Reporting a vulnerability"],
  },
];

function Docs() {
  return (
    <SiteLayout>
      <PageHero
        eyebrow="Documentation"
        title="Guides and references."
        intro="Documentation is organised by area. Guides are being published progressively — if you need one that isn't online yet, our team will send it to you."
      />
      <Section>
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {areas.map((a) => (
            <div key={a.t} className="rounded-xl border bg-card p-6">
              <a.icon className="size-5 text-primary" />
              <h2 className="mt-4 text-lg font-semibold">{a.t}</h2>
              <ul className="mt-3 space-y-1.5 text-sm text-muted-foreground">
                {a.topics.map((t) => (
                  <li key={t}>{t}</li>
                ))}
              </ul>
            </div>
          ))}
        </div>
        <div className="mt-10 rounded-xl border bg-secondary/60 p-6 md:flex md:items-center md:justify-between">
          <p className="font-medium">Need a guide or the API reference for your integration?</p>
          <div className="mt-4 flex gap-3 md:mt-0">
            <Button variant="outline" asChild>
              <Link to="/developers">Developer overview</Link>
            </Button>
            <Button asChild>
              <Link to="/support">Request a guide</Link>
            </Button>
          </div>
        </div>
      </Section>
    </SiteLayout>
  );
}
