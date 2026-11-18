import { createFileRoute, Link } from "@tanstack/react-router";
import { SiteLayout } from "@/components/site/SiteLayout";
import { CtaBand, PageHero, Section } from "@/components/site/blocks";
import { getOffering, pageHead, solutions } from "@/lib/site";

export const Route = createFileRoute("/solutions")({
  head: () =>
    pageHead({
      title: "Business solutions",
      description: "Payment reconciliation, KRA and SHA compliance, mobile apps, reliable hosting, security and reporting — solutions from OneCore.",
      path: "/solutions",
    }),
  component: Solutions,
});

function Solutions() {
  return (
    <SiteLayout>
      <PageHero eyebrow="Solutions" title="Start from the problem, not the product." intro="Common challenges we solve, and the services that come together to solve them." />
      <Section eyebrow="Business outcomes" title="Start with the outcome you need" intro="Each solution combines the relevant OneCore capabilities around a practical business challenge. Select a capability to explore the service behind it.">
        <div className="grid gap-5 md:grid-cols-2 lg:grid-cols-3">
          {solutions.map((s) => (
            <article key={s.title} className="flex flex-col rounded-xl border bg-card p-6 shadow-elevated">
              <p className="eyebrow text-muted-foreground">{s.audience}</p>
              <h2 className="mt-3 text-xl font-semibold">{s.title}</h2>
              <p className="mt-3 flex-1 text-sm text-muted-foreground">{s.body}</p>
              <div className="mt-6 flex flex-wrap gap-2">
                {s.uses.map((u) => {
                  const o = getOffering(u)!;
                  return (
                    <Link key={u} to="/products/$slug" params={{ slug: u }} className="rounded-full border px-3 py-1 text-xs font-medium hover:border-primary hover:text-primary">
                      {o.name}
                    </Link>
                  );
                })}
              </div>
            </article>
          ))}
        </div>
      </Section>
      <CtaBand title="Don't see your situation?" body="Describe it to us — most of our work starts with a problem that doesn't fit a template." />
    </SiteLayout>
  );
}
