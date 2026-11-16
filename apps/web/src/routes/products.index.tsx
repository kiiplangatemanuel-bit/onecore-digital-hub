import { createFileRoute, Link } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { CtaBand, PageHero, Section } from "@/components/site/blocks";
import { api, isApiConfigured } from "@/lib/api";
import { pageHead } from "@/lib/site";
import { PublicCatalogueState } from "@/components/site/PublicCatalogueState";

export const Route = createFileRoute("/products/")({
  head: () => pageHead({
    title: "Products and services",
    description: "Explore OneCore products published for public discovery, with clear capabilities and service information.",
    path: "/products",
  }),
  component: Products,
});

function Products() {
  const configured = isApiConfigured();
  const catalogue = useQuery({
    queryKey: ["public-product-catalogue"],
    queryFn: ({ signal }) => api.listPublicProducts(signal),
    enabled: configured,
    staleTime: 60_000,
    retry: 1,
  });

  return (
    <SiteLayout>
      <PageHero eyebrow="Products" title="A connected catalogue for the work that matters." intro="Explore OneCore products made available for public discovery. Each listing is published by our platform team and contains only approved public information." />
      <Section eyebrow="Public catalogue" title="Published products">
        <PublicCatalogueState configured={configured} loading={catalogue.isPending} error={catalogue.error} products={catalogue.data} onRetry={() => catalogue.refetch()} />
      </Section>
      <Section eyebrow="Built to work together" title="A joined-up approach">
        <p className="max-w-3xl text-sm leading-7 text-muted-foreground">OneCore brings infrastructure, security, applications, data and financial integrations together. Public catalogue entries show approved product information; customer-specific plans, licences and entitlements remain private inside the authenticated workspace.</p>
        <div className="mt-6 flex flex-wrap gap-3"><Button asChild><Link to="/solutions">Explore solutions</Link></Button><Button variant="outline" asChild><Link to="/pricing">View engagement models</Link></Button></div>
      </Section>
      <CtaBand title="Need help choosing?" body="Tell us what you are trying to achieve and we will help scope the right combination of services." />
    </SiteLayout>
  );
}
