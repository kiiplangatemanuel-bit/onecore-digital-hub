import { Link } from "@tanstack/react-router";
import { ArrowRight, Check, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { EmptyNotice } from "@/components/site/blocks";
import { describeApiError, type PublicProduct } from "@/lib/api";
import { getOffering } from "@/lib/site";

type Props = {
  configured: boolean;
  loading: boolean;
  error: unknown;
  products: PublicProduct[] | undefined;
  onRetry: () => void;
};

export function PublicCatalogueState({ configured, loading, error, products, onRetry }: Props) {
  if (!configured)
    return (
      <EmptyNotice
        title="Catalogue is not connected"
        body="Configure the OneCore API to load the current published product catalogue. We do not substitute private or sample product records."
      />
    );
  if (loading)
    return (
      <div
        className="grid gap-5 sm:grid-cols-2 xl:grid-cols-3"
        aria-label="Loading products"
        aria-busy="true"
      >
        {[1, 2, 3].map((item) => (
          <div key={item} className="animate-pulse rounded-xl border bg-card p-6">
            <div className="h-5 w-2/3 rounded bg-muted" />
            <div className="mt-4 h-3 w-full rounded bg-muted" />
            <div className="mt-2 h-3 w-4/5 rounded bg-muted" />
            <div className="mt-8 h-20 rounded bg-muted" />
          </div>
        ))}
      </div>
    );
  if (error)
    return (
      <EmptyNotice
        title="We couldn't load the product catalogue"
        body={describeApiError(error)}
        action={
          <Button variant="outline" onClick={onRetry}>
            <RefreshCw className="mr-2 size-4" />
            Try again
          </Button>
        }
      />
    );
  if (!products?.length)
    return (
      <EmptyNotice
        title="No products are published yet"
        body="The product catalogue is connected, but no active products have been explicitly approved for public listing. Check back after the platform team publishes its first listing."
      />
    );
  return (
    <div className="grid gap-5 sm:grid-cols-2 xl:grid-cols-3">
      {products.map((product) => {
        const knownOffering = getOffering(product.slug);
        return (
          <article
            key={product.slug}
            className="flex min-w-0 flex-col rounded-xl border bg-card p-6 shadow-elevated"
          >
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <p className="eyebrow text-primary">{product.category}</p>
                <h2 className="mt-2 break-words text-xl font-semibold">{product.name}</h2>
              </div>
              <span className="shrink-0 rounded-full border px-2.5 py-1 text-xs text-muted-foreground">
                v{product.version}
              </span>
            </div>
            <p className="mt-4 flex-1 whitespace-pre-wrap text-sm leading-6 text-muted-foreground">
              {product.description}
            </p>
            {product.features.length > 0 && (
              <ul className="mt-5 space-y-2 border-t pt-4">
                {product.features.map((feature, index) => (
                  <li key={index} className="flex items-start gap-2 text-sm">
                    <Check className="mt-0.5 size-4 shrink-0 text-primary" />
                    {feature}
                  </li>
                ))}
              </ul>
            )}
            <div className="mt-6 flex flex-wrap gap-2">
              {knownOffering ? (
                <Button asChild>
                  <Link to="/products/$slug" params={{ slug: product.slug }}>
                    Explore product <ArrowRight />
                  </Link>
                </Button>
              ) : (
                <Button asChild>
                  <Link to="/support">
                    Ask about this product <ArrowRight />
                  </Link>
                </Button>
              )}
              {product.url.startsWith("/") && (
                <Button variant="outline" asChild>
                  <a href={product.url}>More details</a>
                </Button>
              )}
            </div>
          </article>
        );
      })}
    </div>
  );
}
