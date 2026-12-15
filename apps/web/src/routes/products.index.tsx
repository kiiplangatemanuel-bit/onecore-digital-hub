import { createFileRoute, Link } from "@tanstack/react-router";
import { ArrowRight, Check } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PublicSiteContentSlot } from "@/components/site/PublicSiteContentSlot";
import { CtaBand, PageHero, Section } from "@/components/site/blocks";
import { offerings, pageHead } from "@/lib/site";

export const Route = createFileRoute("/products/")({
  head: () =>
    pageHead({
      title: "Products and services",
      description:
        "Integrated OneCore business systems for finance, people, inventory, sales, education, healthcare, hospitality, financial institutions and platform intelligence.",
      path: "/products",
    }),
  component: Products,
});

function Products() {
  return (
    <SiteLayout>
      <PageHero
        eyebrow="Products"
        title="Products built as integrated business systems."
        intro="Choose the solution categories your organisation needs. Every category shares OneCore identity, data, finance, workflows, permissions and reporting rather than operating as a disconnected application."
      />
      <Section>
        <div className="space-y-6">
          {offerings.map((o) => (
            <article
              key={o.slug}
              className="grid gap-8 rounded-xl border bg-card p-6 shadow-elevated md:grid-cols-[1fr_1.2fr] md:p-10"
            >
              <div>
                <o.icon className="size-7 text-primary" />
                <h2 className="mt-4 text-2xl font-semibold">{o.name}</h2>
                <p className="mt-3 text-muted-foreground">{o.summary}</p>
                <Button variant="outline" className="mt-6" asChild>
                  <Link to="/products/$slug" params={{ slug: o.slug }}>
                    View details <ArrowRight />
                  </Link>
                </Button>
              </div>
              <ul className="grid content-start gap-2.5 sm:grid-cols-2">
                {o.capabilities.map((c) => (
                  <li key={c} className="flex items-start gap-2 text-sm">
                    <Check className="mt-0.5 size-4 shrink-0 text-primary" />
                    {c}
                  </li>
                ))}
              </ul>
            </article>
          ))}
        </div>
      </Section>
      <PublicSiteContentSlot sections={["products"]} />
      <CtaBand
        title="One organisation. Connected operations."
        body="Your enabled solution categories share the same customer, employee, supplier, document, finance and audit foundations."
      />
    </SiteLayout>
  );
}
