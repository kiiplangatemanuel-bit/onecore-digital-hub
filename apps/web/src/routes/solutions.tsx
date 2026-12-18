import { createFileRoute, Link } from "@tanstack/react-router";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PublicSiteContentSlot } from "@/components/site/PublicSiteContentSlot";
import { CtaBand, PageHero, Section } from "@/components/site/blocks";
import { getOffering, pageHead, solutions } from "@/lib/site";

export const Route = createFileRoute("/solutions")({
  head: () =>
    pageHead({
      title: "Business solutions",
      description:
        "Enterprise software and industry solutions for education, finance, healthcare, government, agriculture, manufacturing, logistics, property and business operations.",
      path: "/solutions",
    }),
  component: Solutions,
});

function Solutions() {
  return (
    <SiteLayout>
      <PageHero
        eyebrow="Solutions"
        title="Purpose-built technology for the industries we serve."
        intro="From universities and hospitals to SACCOs, manufacturers, county agencies and growing businesses, OneCore connects sector workflows with finance, people, documents, integrations and decision-ready reporting."
      />
      <Section eyebrow="Industry portfolio" title="Solutions for complex operations." intro="Start with the workflows that matter in your sector, then configure the supporting capabilities around your organisation.">
        <div className="grid gap-5 md:grid-cols-2 lg:grid-cols-3">
          {solutions.map((s) => (
            <article
              key={s.title}
              className="flex flex-col rounded-xl border bg-card p-6 shadow-elevated"
            >
              <p className="eyebrow text-muted-foreground">{s.audience}</p>
              <h2 className="mt-3 text-xl font-semibold">{s.title}</h2>
              <p className="mt-3 flex-1 text-sm text-muted-foreground">{s.body}</p>
              <div className="mt-6 flex flex-wrap gap-2">
                {s.uses.map((u) => {
                  const o = getOffering(u)!;
                  return (
                    <Link
                      key={u}
                      to="/products/$slug"
                      params={{ slug: u }}
                      className="rounded-full border px-3 py-1 text-xs font-medium hover:border-primary hover:text-primary"
                    >
                      {o.name}
                    </Link>
                  );
                })}
              </div>
            </article>
          ))}
        </div>
      </Section>
      <PublicSiteContentSlot sections={["solutions"]} />
      <CtaBand
        title="Need a solution for a specialist industry or workflow?"
        body="Tell us about your operating model, regulatory context and systems. We can assess the requirements and propose a tailored approach."
      />
    </SiteLayout>
  );
}
