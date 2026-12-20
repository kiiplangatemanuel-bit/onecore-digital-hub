import { createFileRoute } from "@tanstack/react-router";
import { Layers3 } from "lucide-react";
import { SiteLayout } from "@/components/site/SiteLayout";\nimport { PublicSiteContentSlot } from "@/components/site/PublicSiteContentSlot";
import { CtaBand, PageHero, Section } from "@/components/site/blocks";
import { offerings, pageHead } from "@/lib/site";

export const Route = createFileRoute("/about")({
  head: () =>
    pageHead({
      title: "About OneCore",
      description: "OneCore Solutions Ltd is an enterprise technology company delivering business software, industry platforms, ICT consultancy and digital transformation services.",
      path: "/about",
    }),
  component: About,
});

const values = [
  { t: "Accountable", b: "One team owns the outcome — from design through to operating it in production." },
  { t: "Secure by default", b: "Access control, audit trails and data protection are part of every build, not an add-on." },
  { t: "Built for local realities", b: "M-Pesa, KRA, SHA and real-world connectivity are first-class concerns in our designs." },
  { t: "Plain-spoken", b: "Clear scopes, honest timelines and documentation you can actually use." },
];

function About() {
  return (
    <SiteLayout>
      <PageHero eyebrow="About us" title="An enterprise technology partner for organisations moving forward." intro="OneCore helps institutions, businesses and public organisations modernise the way they work. We combine enterprise software, sector-specific platforms, custom application development and professional ICT services—from discovery and architecture through implementation, integration and ongoing support." />
      <Section eyebrow="Our capabilities" title="Software, solutions and services under one roof." intro="We bring together the technology disciplines required to design, connect and support modern organisational systems. Product scope and delivery are tailored to each engagement.">
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
          {offerings.map((o) => (
            <div key={o.slug} className="rounded-xl border bg-card p-5">
              <Layers3 className="size-5 text-primary" />
              <p className="mt-3 font-semibold">{o.name}</p>
            </div>
          ))}
        </div>
      </Section>
      <Section eyebrow="Who we serve" title="Technology shaped around the needs of each sector." intro="Our portfolio spans education, financial services, healthcare, government, agriculture, manufacturing, logistics, property and enterprise operations." className="pt-0">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {["Universities, colleges and schools", "SACCOs and financial institutions", "Hospitals, clinics and laboratories", "County and public institutions", "Agribusiness and dairy cooperatives", "Manufacturers and distributors", "Transport and logistics operators", "Growing businesses and corporates"].map((sector) => (
            <div key={sector} className="rounded-lg border bg-card p-4 text-sm font-medium">{sector}</div>
          ))}
        </div>
      </Section>
      <Section eyebrow="Our approach" title="From business challenge to supported technology." intro="We start with your operating context, then shape a solution that fits your people, systems, controls and growth plans." className="pt-0">
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[
            ["Discover", "Understand goals, users, processes, data and existing technology."],
            ["Architect", "Define scope, integrations, security, delivery stages and success measures."],
            ["Implement", "Configure or build, migrate data, test workflows and prepare users."],
            ["Support", "Provide handover, maintenance, training and continuous improvement."],
          ].map(([title, detail]) => (
            <article key={title} className="rounded-xl border bg-card p-5">
              <h3 className="font-semibold">{title}</h3>
              <p className="mt-2 text-sm text-muted-foreground">{detail}</p>
            </article>
          ))}
        </div>
      </Section>
      <Section eyebrow="Principles" title="How we work" className="pt-0">
        <div className="grid gap-8 md:grid-cols-2">
          {values.map((v) => (
            <div key={v.t} className="border-l-2 border-primary pl-5">
              <h3 className="text-lg font-semibold">{v.t}</h3>
              <p className="mt-2 text-muted-foreground">{v.b}</p>
            </div>
          ))}
        </div>
      </Section>
      <PublicSiteContentSlot sections={["pages"]} slug="about" />\n      <CtaBand title="Bring us your technology challenge." body="Tell us about your organisation, the systems you need and the outcomes you want to achieve. We will help define a practical next step." />
    </SiteLayout>
  );
}
