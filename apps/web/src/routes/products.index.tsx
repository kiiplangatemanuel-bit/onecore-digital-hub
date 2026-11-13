import { createFileRoute, Link } from "@tanstack/react-router";
import { ArrowRight, Check } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { CtaBand, PageHero, Section } from "@/components/site/blocks";
import { offerings, pageHead } from "@/lib/site";

export const Route = createFileRoute("/products/")({
  head: () =>
    pageHead({
      title: "Products and services",
      description: "Cloud and infrastructure, security, mobile applications, data and analytics, and financial technology integrations from OneCore.",
      path: "/products",
    }),
  component: Products,
});

function Products() {
  return (
    <SiteLayout>
      <PageHero eyebrow="Products" title="Services built to work together." intro="Pick one discipline or combine several. Every service shares the same engineering, security and support standards." />
      <Section>
        <div className="space-y-6">
          {offerings.map((o) => (
            <article key={o.slug} className="grid gap-8 rounded-xl border bg-card p-6 shadow-elevated md:grid-cols-[1fr_1.2fr] md:p-10">
              <div>
                <o.icon className="size-7 text-primary" />
                <h2 className="mt-4 text-2xl font-semibold">{o.name}</h2>
                <p className="mt-3 text-muted-foreground">{o.summary}</p>
                <Button variant="outline" className="mt-6" asChild>
                  <Link to="/products/$slug" params={{ slug: o.slug }}>View details <ArrowRight /></Link>
                </Button>
              </div>
              <ul className="grid content-start gap-2.5 sm:grid-cols-2">
                {o.capabilities.map((c) => (
                  <li key={c} className="flex items-start gap-2 text-sm"><Check className="mt-0.5 size-4 shrink-0 text-primary" />{c}</li>
                ))}
              </ul>
            </article>
          ))}
        </div>
      </Section>
      <CtaBand title="Need more than one service?" body="Most clients combine infrastructure, security and integrations under one agreement." />
    </SiteLayout>
  );
}
