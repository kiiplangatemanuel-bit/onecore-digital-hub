import { useMemo, useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { ArrowRight, Search } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PublicSiteContentSlot } from "@/components/site/PublicSiteContentSlot";
import { PublicCatalogueState } from "@/components/site/PublicCatalogueState";
import { CtaBand, PageHero, Section } from "@/components/site/blocks";
import { isApiConfigured, publicApiRequest, type PublicProduct } from "@/lib/api";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/products/")({
  head: () =>
    pageHead({
      title: "Enterprise software products",
      description:
        "Explore OneCore products explicitly approved for public listing in the live platform catalogue.",
      path: "/products",
    }),
  component: Products,
});

function Products() {
  const [search, setSearch] = useState("");
  const configured = isApiConfigured();
  const products = useQuery({
    queryKey: ["public-products"],
    queryFn: () => publicApiRequest<PublicProduct[]>("/catalog/products"),
    enabled: configured,
    retry: false,
    staleTime: 30_000,
  });
  const query = search.trim().toLowerCase();
  const visibleProducts = useMemo(
    () =>
      (products.data ?? []).filter((product) =>
        [product.name, product.description, product.category, ...product.features]
          .join(" ")
          .toLowerCase()
          .includes(query),
      ),
    [products.data, query],
  );

  return (
    <SiteLayout>
      <PageHero
        eyebrow="Published product catalogue"
        title="Enterprise software built around your operations."
        intro="Browse the products that OneCore has explicitly approved for public listing. Product names, descriptions, capabilities, versions and destinations are loaded from the authoritative platform catalogue."
      >
        <div className="mt-7 flex max-w-2xl flex-col gap-3 sm:flex-row">
          <label className="flex min-h-12 flex-1 items-center gap-3 rounded-lg border bg-card px-4">
            <Search className="size-4 shrink-0 text-muted-foreground" />
            <span className="sr-only">Search published products</span>
            <input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search published products and capabilities…"
              className="h-11 min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-muted-foreground"
            />
          </label>
          <Button variant="outline" asChild>
            <Link to="/services">Explore professional services <ArrowRight /></Link>
          </Button>
        </div>
      </PageHero>

      <Section
        eyebrow="Authoritative catalogue"
        title="Available OneCore products"
        intro="Only active products explicitly approved for public publication appear here."
      >
        <PublicCatalogueState
          configured={configured}
          loading={products.isPending && configured}
          error={products.isError ? products.error : null}
          products={visibleProducts}
          onRetry={() => void products.refetch()}
        />
      </Section>

      <PublicSiteContentSlot sections={["products", "services"]} />
      <CtaBand
        title="Need a solution configured around your organisation?"
        body="Tell us your sector, teams and workflows. We will map the requirements, agree the rollout and provision the modules and domain settings your organisation needs."
      />
    </SiteLayout>
  );
}
