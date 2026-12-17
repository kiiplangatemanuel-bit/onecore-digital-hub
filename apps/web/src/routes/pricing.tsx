import { createFileRoute, Link } from "@tanstack/react-router";
import { Check } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@/components/ui/accordion";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section } from "@/components/site/blocks";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/pricing")({
  head: () =>
    pageHead({
      title: "Pricing and plans",
      description:
        "How OneCore prices managed infrastructure, project delivery, integrations and enterprise agreements. Every engagement is quoted to scope.",
      path: "/pricing",
    }),
  component: Pricing,
});

const models = [
  {
    name: "Managed services",
    billing: "Monthly",
    for: "Hosting, infrastructure operations and ongoing security",
    items: [
      "Defined service levels",
      "Monitoring and backups",
      "Monthly reporting",
      "Scales with usage",
    ],
  },
  {
    name: "Project delivery",
    billing: "Fixed scope",
    for: "Mobile apps, data platforms and security assessments",
    items: [
      "Agreed scope and milestones",
      "Staged payments",
      "Handover documentation",
      "Optional support retainer",
    ],
    featured: true,
  },
  {
    name: "Integrations",
    billing: "Setup + usage",
    for: "M-Pesa, banks, KRA eTIMS, SHA and payroll remittances",
    items: [
      "One-off integration setup",
      "Usage or volume based fees",
      "Reconciliation included",
      "Change management",
    ],
  },
  {
    name: "Enterprise",
    billing: "Custom agreement",
    for: "Organisations combining several services",
    items: [
      "Single contract and invoice",
      "Named account team",
      "Custom security terms",
      "Priority support",
    ],
  },
];

const faqs = [
  {
    q: "Why don't you list prices?",
    a: "Costs depend on transaction volumes, infrastructure size and integration complexity. We quote every engagement to scope so you only pay for what you need.",
  },
  {
    q: "How quickly do I get a quote?",
    a: "Send your requirements through Get Started or the support centre and our team will follow up to scope the work.",
  },
  {
    q: "Can I combine models?",
    a: "Yes. Many clients pair a project (for example a mobile app) with managed hosting and an integration agreement.",
  },
  {
    q: "Where will I see invoices?",
    a: "Registered customers view subscriptions, invoices and payments in the OneCore workspace.",
  },
];

function Pricing() {
  return (
    <SiteLayout>
      <PageHero
        eyebrow="Pricing"
        title="Priced to your scope — never a surprise."
        intro="Choose the engagement model that fits. Every proposal states exactly what's included and what it costs."
      />
      <Section>
        <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-4">
          {models.map((m) => (
            <article
              key={m.name}
              className={`flex flex-col rounded-xl border bg-card p-6 ${m.featured ? "border-primary shadow-glow" : "shadow-elevated"}`}
            >
              <p className="eyebrow text-primary">{m.billing}</p>
              <h2 className="mt-3 text-xl font-semibold">{m.name}</h2>
              <p className="mt-2 text-sm text-muted-foreground">{m.for}</p>
              <p className="mt-6 font-display text-2xl font-semibold">Quoted to scope</p>
              <ul className="mt-6 flex-1 space-y-2.5">
                {m.items.map((i) => (
                  <li key={i} className="flex gap-2 text-sm">
                    <Check className="mt-0.5 size-4 shrink-0 text-primary" />
                    {i}
                  </li>
                ))}
              </ul>
              <Button variant={m.featured ? "hero" : "outline"} className="mt-8" asChild>
                <Link to="/register">Request a quote</Link>
              </Button>
            </article>
          ))}
        </div>
      </Section>
      <Section eyebrow="Questions" title="Pricing FAQ" className="pt-0">
        <Accordion type="single" collapsible className="max-w-3xl">
          {faqs.map((f) => (
            <AccordionItem key={f.q} value={f.q}>
              <AccordionTrigger className="text-left text-base">{f.q}</AccordionTrigger>
              <AccordionContent className="text-muted-foreground">{f.a}</AccordionContent>
            </AccordionItem>
          ))}
        </Accordion>
      </Section>
    </SiteLayout>
  );
}
