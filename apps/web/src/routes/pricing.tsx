import { createFileRoute, Link } from "@tanstack/react-router";
import { Check } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from "@/components/ui/accordion";
import { SiteLayout } from "@/components/site/SiteLayout";\nimport { PublicSiteContentSlot } from "@/components/site/PublicSiteContentSlot";
import { PageHero, Section } from "@/components/site/blocks";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/pricing")({
  head: () =>
    pageHead({
      title: "Enterprise pricing and engagement models",
      description: "Engagement models for enterprise software, custom development, ICT consultancy, infrastructure, integrations and managed services. Every proposal is scoped to requirements.",
      path: "/pricing",
    }),
  component: Pricing,
});

const models = [
  { name: "Managed technology", billing: "Monthly / retainer", for: "Cloud operations, infrastructure, security, maintenance and support", items: ["Agreed service scope and response targets", "Monitoring, maintenance and backups where included", "Regular service reporting", "Support scaled to your environment"] },
  { name: "Software & digital projects", billing: "Milestone-based", for: "Enterprise systems, websites, mobile apps, data platforms and security reviews", items: ["Discovery and written scope", "Agreed milestones and acceptance criteria", "Testing, handover and documentation", "Optional maintenance agreement"], featured: true },
  { name: "Consulting & integration", billing: "Assessment + delivery", for: "ICT advisory, system integration, data migration and business process automation", items: ["Requirements and technical assessment", "Integration and migration plan", "Testing and reconciliation approach", "Knowledge transfer and change support"] },
  { name: "Enterprise programme", billing: "Custom agreement", for: "Organisations combining multiple products, departments, locations or services", items: ["Phased programme and governance", "Configured modules and integrations", "Agreed security and service terms", "Implementation and ongoing support options"] },
];

const faqs = [
  { q: "Why don't you list prices?", a: "Costs depend on transaction volumes, infrastructure size and integration complexity. We quote every engagement to scope so you only pay for what you need." },
  { q: "How quickly do I get a quote?", a: "Send your requirements through the enquiry form. We will review the scope, arrange a discovery discussion where needed and prepare a proposal." },
  { q: "Can I combine models?", a: "Yes. Many clients pair a project (for example a mobile app) with managed hosting and an integration agreement." },
  { q: "Where will I see invoices?", a: "Where customer billing is enabled for your organisation, authorised users can view invoices and payment records through the relevant client workspace." },
];

function Pricing() {
  return (
    <SiteLayout>
      <PageHero eyebrow="Pricing" title="A clear commercial model for the work you need." intro="OneCore scopes each engagement around your organisation, users, operating requirements, integrations and service levels. You receive a written proposal that explains deliverables, assumptions, milestones and costs before work begins." />
      <Section>
        <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-4">
          {models.map((m) => (
            <article key={m.name} className={`flex flex-col rounded-xl border bg-card p-6 ${m.featured ? "border-primary shadow-glow" : "shadow-elevated"}`}>
              <p className="eyebrow text-primary">{m.billing}</p>
              <h2 className="mt-3 text-xl font-semibold">{m.name}</h2>
              <p className="mt-2 text-sm text-muted-foreground">{m.for}</p>
              <p className="mt-6 font-display text-2xl font-semibold">Quoted to scope</p>
              <ul className="mt-6 flex-1 space-y-2.5">
                {m.items.map((i) => (<li key={i} className="flex gap-2 text-sm"><Check className="mt-0.5 size-4 shrink-0 text-primary" />{i}</li>))}
              </ul>
              <Button variant={m.featured ? "hero" : "outline"} className="mt-8" asChild><Link to="/support">Request a quote</Link></Button>
            </article>
          ))}
        </div>
      </Section>
      <Section eyebrow="What shapes a proposal" title="A price based on the real scope." intro="The proposal may account for the number of users and locations, required modules, data migration, integrations, hosting, security controls, training, support coverage and delivery timeline." className="pt-0">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {["Organisation size and user volumes", "Required products and workflows", "Existing systems and integrations", "Data migration and reporting", "Hosting, security and availability needs", "Training, support and service levels"].map((item) => <div key={item} className="rounded-lg border bg-card p-4 text-sm">{item}</div>)}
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
