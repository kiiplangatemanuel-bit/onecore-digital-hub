import { useMemo, useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { ArrowRight, Search } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PublicSiteContentSlot } from "@/components/site/PublicSiteContentSlot";
import { CtaBand, PageHero, Section } from "@/components/site/blocks";
import { offerings, pageHead } from "@/lib/site";

export const Route = createFileRoute("/products/")({
  head: () =>
    pageHead({
      title: "Products and industry solutions",
      description:
        "Explore OneCore integrated products for universities, healthcare, SACCOs, enterprises, finance, workforce, supply chain, customer operations, cloud, security, mobile and analytics.",
      path: "/products",
    }),
  component: Products,
});

const catalogueGroups = [
  {
    title: "Industry solutions",
    intro: "Purpose-built operating workflows for institutions and sector-specific teams.",
    slugs: [
      "education-management",
      "healthcare-management",
      "financial-institutions",
      "hospitality-property",
      "corporate-management",
    ],
  },
  {
    title: "Business operations",
    intro: "Connected systems for the processes every growing organisation runs.",
    slugs: [
      "finance-accounting",
      "people-workforce",
      "inventory-supply-chain",
      "sales-customer-operations",
      "fintech",
    ],
  },
  {
    title: "Technology services",
    intro:
      "The infrastructure, engineering and intelligence that support reliable digital operations.",
    slugs: ["infrastructure", "security", "mobile", "data", "platform-intelligence"],
  },
];

function Products() {
  const [search, setSearch] = useState("");
  const query = search.trim().toLowerCase();
  const matches = useMemo(
    () =>
      offerings.filter((offering) =>
        [offering.name, offering.short, offering.summary, ...offering.capabilities]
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
        title="One connected portfolio. Solutions for the work you do."
        intro="Explore industry systems, business applications and technology services. Each solution shares the same secure identity, finance, workflow, document and reporting foundation."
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
            <Link to="/solutions">
              Browse by business need <ArrowRight />
            </Link>
          </Button>
        </div>
      </PageHero>

      {query ? (
        <Section
          eyebrow="Catalogue search"
          title={matches.length ? `${matches.length} matching solutions` : "No matching solutions"}
        >
          {matches.length ? (
            <OfferingGrid items={matches} />
          ) : (
            <p className="text-sm text-muted-foreground">
              Try another industry, product name or capability.
            </p>
          )}
        </Section>
      ) : (
        catalogueGroups.map((group) => {
          const items = offerings.filter((offering) => group.slugs.includes(offering.slug));
          return (
            <Section
              key={group.title}
              eyebrow="OneCore portfolio"
              title={group.title}
              intro={group.intro}
            >
              <OfferingGrid items={items} />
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

function OfferingGrid({ items }: { items: typeof offerings }) {
  return (
    <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
      {items.map((offering) => (
        <article
          key={offering.slug}
          className="flex flex-col rounded-xl border bg-card p-6 shadow-elevated"
        >
          <offering.icon className="size-7 text-primary" />
          <h3 className="mt-4 text-xl font-semibold">{offering.name}</h3>
          <p className="mt-2 text-sm text-muted-foreground">{offering.short}</p>
          <p className="mt-4 flex-1 text-sm leading-6">{offering.summary}</p>
          <ul className="mt-5 space-y-2 border-t pt-4">
            {offering.capabilities.slice(0, 4).map((capability) => (
              <li key={capability} className="text-xs text-muted-foreground">
                • {capability}
              </li>
            ))}
          </ul>
          <Button variant="outline" className="mt-6 w-full" asChild>
            <Link to="/products/$slug" params={{ slug: offering.slug }}>
              View solution <ArrowRight />
            </Link>
          </Button>
        </article>
      ))}
    </div>
  );
}
