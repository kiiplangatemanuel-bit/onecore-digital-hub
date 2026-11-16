import { createFileRoute, Link } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Check, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { CtaBand, EmptyNotice, PageHero, Section } from "@/components/site/blocks";
import { api, describeApiError, isApiConfigured, type PublicProduct } from "@/lib/api";
import { getOffering, pageHead } from "@/lib/site";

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
        {!configured ? (
          <EmptyNotice title="Catalogue is not connected" body="Configure the OneCore API to load the current published product catalogue. We do not substitute private or sample product records." />
        ) : catalogue.isPending ? (
          <div className="grid gap-5 sm:grid-cols-2 xl:grid-cols-3" aria-label="Loading products" aria-busy="true">
            {[1, 2, 3].map((item) => <div key={item} className="animate-pulse rounded-xl border bg-card p-6"><div className="h-5 w-2/3 rounded bg-muted" /><div className="mt-4 h-3 w-full rounded bg-muted" /><div className="mt-2 h-3 w-4/5 rounded bg-muted" /><div className="mt-8 h-20 rounded bg-muted" /></div>)}
          </div>
        ) : catalogue.isError ? (
          <EmptyNotice title="We couldn't load the product catalogue" body={describeApiError(catalogue.error)} action={<Button variant="outline" onClick={() => catalogue.refetch()}><RefreshCw className="mr-2 size-4" />Try again</Button>} />
        ) : catalogue.data?.length ? (
          <div className="grid gap-5 sm:grid-cols-2 xl:grid-cols-3">
            {catalogue.data.map((product: PublicProduct) => {
              const knownOffering = getOffering(product.slug);
              return (
                <article key={product.slug} className="flex min-w-0 flex-col rounded-xl border bg-card p-6 shadow-elevated">
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0"><p className="eyebrow text-primary">{product.category}</p><h2 className="mt-2 break-words text-xl font-semibold">{product.name}</h2></div>
                    <span className="shrink-0 rounded-full border px-2.5 py-1 text-xs text-muted-foreground">v{product.version}</span>
                  </div>
                  <p className="mt-4 flex-1 whitespace-pre-wrap text-sm leading-6 text-muted-foreground">{product.description}</p>
                  {product.features.length > 0 && <ul className="mt-5 space-y-2 border-t pt-4">{product.features.map((feature, index) => <li key={index} className="flex items-start gap-2 text-sm"><Check className="mt-0.5 size-4 shrink-0 text-primary" />{feature}</li>)}</ul>}
                  <div className="mt-6 flex flex-wrap gap-2">
                    {knownOffering ? <Button asChild><Link to="/products/$slug" params={{ slug: product.slug }}>Explore product <ArrowRight /></Link></Button> : <Button asChild><Link to="/support">Ask about this product <ArrowRight /></Link></Button>}
                    {product.url.startsWith("/") && <Button variant="outline" asChild><a href={product.url}>More details</a></Button>}
                  </div>
                </article>
              );
            })}
          </div>
        ) : (
          <EmptyNotice title="No products are published yet" body="The product catalogue is connected, but no active products have been explicitly approved for public listing. Check back after the platform team publishes its first listing." />
        )}
      </Section>
      <Section eyebrow="Built to work together" title="A joined-up approach">
        <p className="max-w-3xl text-sm leading-7 text-muted-foreground">OneCore brings infrastructure, security, applications, data and financial integrations together. Public catalogue entries show approved product information; customer-specific plans, licences and entitlements remain private inside the authenticated workspace.</p>
        <div className="mt-6 flex flex-wrap gap-3"><Button asChild><Link to="/solutions">Explore solutions</Link></Button><Button variant="outline" asChild><Link to="/pricing">View engagement models</Link></Button></div>
      </Section>
      <CtaBand title="Need help choosing?" body="Tell us what you are trying to achieve and we will help scope the right combination of services." />
    </SiteLayout>
  );
}
