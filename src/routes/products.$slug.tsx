import { createFileRoute, Link, notFound } from "@tanstack/react-router";
import { ArrowRight, Check } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PublicSiteContentSlot } from "@/components/site/PublicSiteContentSlot";
import { CtaBand, PageHero, Section } from "@/components/site/blocks";
import { getOffering, pageHead, solutions } from "@/lib/site";

export const Route = createFileRoute("/products/$slug")({
  loader: ({ params }) => {
    const offering = getOffering(params.slug);
    if (!offering) throw notFound();
    return { slug: offering.slug };
  },
  head: ({ params, loaderData }) => {
    const o = loaderData ? getOffering(loaderData.slug) : undefined;
    if (!o) return { meta: [{ title: "Service not found — OneCore Technologies" }, { name: "robots", content: "noindex" }] };
    return pageHead({ title: o.name, description: `${o.short}. ${o.summary}`, path: `/products/${params.slug}` });
  },
  component: Product,
});

function Product() {
  const { slug } = Route.useLoaderData();
  const o = getOffering(slug)!;
  const related = solutions.filter((s) => s.uses.includes(o.slug));
  return (
    <SiteLayout>
      <PageHero eyebrow={o.short} title={o.name} intro={o.summary}>
        <div className="flex flex-wrap gap-3">
          <Button variant="hero" size="lg" asChild><Link to="/register">Get Started</Link></Button>
          <Button variant="ink" size="lg" asChild><Link to="/support">Ask a question</Link></Button>
        </div>
      </PageHero>
      <Section eyebrow="Capabilities" title="What's included">
        <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {o.capabilities.map((c) => (
            <li key={c} className="flex items-start gap-3 rounded-lg border bg-card p-5"><Check className="mt-0.5 size-4 shrink-0 text-primary" /><span>{c}</span></li>
          ))}
        </ul>
      </Section>
      <section className="border-y bg-secondary/50">
        <div className="container-page grid gap-6 py-14 md:grid-cols-3">
          {o.outcomes.map((x) => (
            <div key={x}><p className="eyebrow text-primary">Outcome</p><p className="mt-2 font-display text-xl font-semibold">{x}</p></div>
          ))}
        </div>
      </section>
      {related.length > 0 && (
        <Section eyebrow="Used in" title="Related solutions">
          <div className="grid gap-4 md:grid-cols-2">
            {related.map((s) => (
              <div key={s.title} className="rounded-xl border bg-card p-6">
                <h3 className="text-lg font-semibold">{s.title}</h3>
                <p className="mt-2 text-sm text-muted-foreground">{s.body}</p>
              </div>
            ))}
          </div>
          <Button variant="link" className="mt-4 px-0" asChild><Link to="/solutions">All solutions <ArrowRight /></Link></Button>
        </Section>
      )}
      <PublicSiteContentSlot sections={["products"]} slug={slug} />
      <CtaBand title={`Talk to us about ${o.name.toLowerCase()}.`} body="Share your requirements and we'll respond with a scoped proposal." />
    </SiteLayout>
  );
}
