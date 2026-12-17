import { useMemo, useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { ArrowRight, Search } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PublicSiteContentSlot } from "@/components/site/PublicSiteContentSlot";
import { CtaBand, PageHero, Section } from "@/components/site/blocks";
import { publicOfferings, pageHead } from "@/lib/site";

export const Route = createFileRoute("/products/")({
  head: () =>
    pageHead({
      title: "OneCore Education and implementation services",
      description:
        "Explore OneCore Education for schools, colleges and universities, supported by finance, workforce, inventory, integration and managed technology services.",
      path: "/products",
    }),
  component: Products,
});

const catalogueGroups = [
  {
    title: "Industry solutions",
    intro: "Purpose-built operating workflows for institutions and sector-specific teams.",
    slugs: ["education-suite"],
  },
  {
    title: "Shared institutional capabilities",
    intro: "Connected operational foundations that support the Education implementation.",
    slugs: ["finance-accounting", "commerce-pos", "hr-payroll"],
  },
  {
    title: "Implementation services",
    intro: "Consultancy, configuration, data preparation, integration, training and managed support are delivered as part of an agreed client engagement.",
    slugs: [],
  },
];

function Products() {
  const [search, setSearch] = useState("");
  const query = search.trim().toLowerCase();
  const matches = useMemo(
    () =>
      publicOfferings.filter((offering) =>
        [offering.name, offering.short, offering.summary, ...offering.highlights]
          .join(" ")
          .toLowerCase()
          .includes(query),
      ),
    [query],
  );

  return (
    <SiteLayout>
      <PageHero
        eyebrow="Products and services"
        title="One flagship education platform. Delivered with expert implementation."
        intro="OneCore is focused on completing Education as its first industry solution. Shared finance, workforce, inventory and technology capabilities support each institution’s implementation."
      >
        <div className="mt-7 flex max-w-2xl flex-col gap-3 sm:flex-row">
          <label className="flex min-h-12 flex-1 items-center gap-3 rounded-lg border bg-card px-4">
            <Search className="size-4 shrink-0 text-muted-foreground" />
            <span className="sr-only">Search products and capabilities</span>
            <input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search products, sectors or capabilities…"
              className="h-11 min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-muted-foreground"
            />
          </label>
          <Button variant="outline" asChild>
            <Link to="/solutions">Browse by business need <ArrowRight /></Link>
          </Button>
        </div>
      </PageHero>

      {query ? (
        <Section eyebrow="Catalogue search" title={matches.length ? `${matches.length} matching solutions` : "No matching solutions"}>
          {matches.length ? <OfferingGrid items={matches} /> : <p className="text-sm text-muted-foreground">Try another industry, product name or capability.</p>}
        </Section>
      ) : (
        catalogueGroups.map((group) => {
          const items = publicOfferings.filter((offering) => group.slugs.includes(offering.slug));
          return (
            <Section key={group.title} eyebrow="OneCore portfolio" title={group.title} intro={group.intro}>
              {items.length ? <OfferingGrid items={items} /> : (
                <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                  {["Discovery & business analysis", "System configuration & deployment", "Data migration & integrations", "Testing & commissioning", "User training & handover", "Managed support & maintenance"].map((item) => (
                    <div key={item} className="rounded-xl border bg-card p-5 text-sm font-medium">{item}</div>
                  ))}
                </div>
              )}
            </Section>
          );
        })
      )}

      <PublicSiteContentSlot sections={["products", "services"]} />
      <CtaBand
        title="Need a solution configured around your organisation?"
        body="Tell us your sector, teams and workflows. We will map the requirements, agree the rollout and provision the modules and domain settings your organisation needs."
      />
    </SiteLayout>
  );
}

function OfferingGrid({ items }: { items: typeof publicOfferings }) {
  return (
    <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
      {items.map((offering) => (
        <article key={offering.slug} className="flex flex-col rounded-xl border bg-card p-6 shadow-elevated">
          <p className="eyebrow text-primary">{offering.category}</p>
          <h3 className="mt-4 text-xl font-semibold">{offering.name}</h3>
          <p className="mt-2 text-sm text-muted-foreground">{offering.short}</p>
          <p className="mt-4 flex-1 text-sm leading-6">{offering.summary}</p>
          <ul className="mt-5 space-y-2 border-t pt-4">
            {offering.highlights.slice(0, 4).map((capability) => (
              <li key={capability} className="text-xs text-muted-foreground">• {capability}</li>
            ))}
          </ul>
          <Button variant="outline" className="mt-6 w-full" asChild>
            <Link to="/products/$slug" params={{ slug: offering.slug }}>View solution <ArrowRight /></Link>
          </Button>
        </article>
      ))}
    </div>
  );
}
