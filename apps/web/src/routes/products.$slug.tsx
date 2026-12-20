import { useState, type FormEvent } from "react";
import { createFileRoute, Link, notFound } from "@tanstack/react-router";
import { useMutation } from "@tanstack/react-query";
import { ArrowUpRight, Check } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PublicSiteContentSlot } from "@/components/site/PublicSiteContentSlot";
import { EmptyNotice, PageHero, Section } from "@/components/site/blocks";
import { api, describeApiError, publicApiRequest, type PublicProduct } from "@/lib/api";
import { pageHead } from "@/lib/site";

function safeDestination(value?: string) {
  if (!value) return "";
  if (value.startsWith("/") && !value.startsWith("//")) return value;
  try {
    const url = new URL(value);
    return url.protocol === "https:" ? url.toString() : "";
  } catch {
    return "";
  }
}

export const Route = createFileRoute("/products/$slug")({
  loader: async ({ params }) => {
    const products = await publicApiRequest<PublicProduct[]>("/catalog/products");
    const product = products.find((item) => item.slug === params.slug);
    if (!product) throw notFound();
    return { product };
  },
  head: ({ params, loaderData }) => {
    const product = loaderData?.product;
    if (!product) {
      return {
        meta: [
          { title: "Product not found — OneCore Solutions Ltd" },
          { name: "robots", content: "noindex" },
        ],
      };
    }
    return pageHead({
      title: product.name,
      description: product.description,
      path: `/products/${params.slug}`,
    });
  },
  component: Product,
});

function Product() {
  const { product } = Route.useLoaderData();
  const destination = safeDestination(product.url);
  const features = product.features ?? [];

  return (
    <SiteLayout>
      <PageHero
        eyebrow={`${product.category || "OneCore product"} · Version ${product.version || "current"}`}
        title={product.name}
        intro={product.description}
      >
        <div className="flex flex-wrap gap-3">
          {destination && (
            <Button variant="hero" size="lg" asChild>
              <a
                href={destination}
                target={destination.startsWith("https://") ? "_blank" : undefined}
                rel={destination.startsWith("https://") ? "noreferrer" : undefined}
              >
                Open product <ArrowUpRight className="ml-2 size-4" />
              </a>
            </Button>
          )}
          <Button variant="outline" size="lg" asChild>
            <Link to="/request-quotation">Request a quotation</Link>
          </Button>
        </div>
      </PageHero>

      {features.length > 0 ? (
        <Section eyebrow="Published capabilities" title="Included capabilities">
          <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {features.map((feature) => (
              <li key={feature} className="flex items-start gap-3 rounded-lg border bg-card p-5">
                <Check className="mt-0.5 size-4 shrink-0 text-primary" />
                <span>{feature}</span>
              </li>
            ))}
          </ul>
        </Section>
      ) : (
        <Section eyebrow="Product information" title="Product details">
          <EmptyNotice
            title="Additional capabilities are being prepared"
            description="Contact OneCore to confirm the currently available modules, integrations and deployment options for this published product."
          />
        </Section>
      )}

      <PublicSiteContentSlot sections={["products"]} slug={product.slug} />
      <ProductEnquiry productName={product.name} />
    </SiteLayout>
  );
}

function ProductEnquiry({ productName }: { productName: string }) {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [organization, setOrganization] = useState("");
  const [message, setMessage] = useState("");
  const mutation = useMutation({
    mutationFn: () =>
      api.createSupportRequest({
        name,
        email,
        phone,
        topic: "Product enquiry and quotation: " + productName,
        message: "Organisation: " + organization + "\\nProduct: " + productName + "\\n\\n" + message,
        module_key: "crm",
      }),
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    mutation.mutate();
  };
  return (
    <Section
      className="max-w-3xl"
      eyebrow="Product enquiry"
      title={`Request a consultation about ${productName}`}
    >
      <form
        id="product-enquiry"
        onSubmit={submit}
        className="grid gap-3 rounded-xl border bg-card p-5 sm:grid-cols-2"
      >
        {mutation.isSuccess ? (
          <div role="status" className="sm:col-span-2">
            <p className="font-semibold">Your enquiry has been received.</p>
            <p className="mt-2 text-sm text-muted-foreground">
              Reference: {mutation.data.ticket_number}. Check your email for any verification step
              required to follow up.
            </p>
          </div>
        ) : (
          <>
            {mutation.isError && (
              <p role="alert" className="text-sm text-destructive sm:col-span-2">
                {describeApiError(mutation.error)}
              </p>
            )}
            <label className="text-sm">
              Your name
              <input
                required
                minLength={2}
                value={name}
                onChange={(event) => setName(event.target.value)}
                className="mt-1 h-10 w-full rounded-md border bg-background px-3"
              />
            </label>
            <label className="text-sm">
              Work email
              <input
                required
                type="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                className="mt-1 h-10 w-full rounded-md border bg-background px-3"
              />
            </label>
            <label className="text-sm">
              Phone
              <input
                value={phone}
                onChange={(event) => setPhone(event.target.value)}
                className="mt-1 h-10 w-full rounded-md border bg-background px-3"
              />
            </label>
            <label className="text-sm">
              Organisation
              <input
                value={organization}
                onChange={(event) => setOrganization(event.target.value)}
                className="mt-1 h-10 w-full rounded-md border bg-background px-3"
              />
            </label>
            <label className="text-sm sm:col-span-2">
              What do you need?
              <textarea
                required
                minLength={10}
                maxLength={4000}
                rows={4}
                value={message}
                onChange={(event) => setMessage(event.target.value)}
                placeholder="Describe your requirements, expected users, branches or integrations."
                className="mt-1 w-full rounded-md border bg-background p-3"
              />
            </label>
            <Button type="submit" className="sm:col-span-2" disabled={mutation.isPending}>
              {mutation.isPending ? "Submitting enquiry…" : "Submit product enquiry"}
            </Button>
            <p className="text-xs text-muted-foreground sm:col-span-2">
              This creates a verified public support/enquiry ticket in OneCore's existing service
              queue. It does not create a CRM quote or commit you to a purchase.
            </p>
          </>
        )}
      </form>
    </Section>
  );
}
