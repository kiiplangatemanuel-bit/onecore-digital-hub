import { useState, type FormEvent } from "react";
import { createFileRoute, Link, notFound } from "@tanstack/react-router";
import { useMutation } from "@tanstack/react-query";
import { Check } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PublicSiteContentSlot } from "@/components/site/PublicSiteContentSlot";
import { CtaBand, PageHero, Section } from "@/components/site/blocks";
import { getOffering, pageHead } from "@/lib/site";
import { api, describeApiError } from "@/lib/api";

export const Route = createFileRoute("/products/$slug")({
  loader: ({ params }) => {
    const offering = getOffering(params.slug);
    if (!offering) throw notFound();
    return { slug: offering.slug };
  },
  head: ({ params, loaderData }) => {
    const o = loaderData ? getOffering(loaderData.slug) : undefined;
    if (!o)
      return {
        meta: [
          { title: "Service not found — OneCore Technologies" },
          { name: "robots", content: "noindex" },
        ],
      };
    return pageHead({
      title: o.name,
      description: `${o.short}. ${o.summary}`,
      path: `/products/${params.slug}`,
    });
  },
  component: Product,
});

function Product() {
  const { slug } = Route.useLoaderData();
  const o = getOffering(slug)!;
  return (
    <SiteLayout>
      <PageHero eyebrow={o.short} title={o.name} intro={o.summary}>
        <div className="flex flex-wrap gap-3">
          <Button variant="hero" size="lg" asChild>
            <Link to="/support">Request a consultation</Link>
          </Button>
          <Button variant="ink" size="lg" asChild>
            <a href="#product-enquiry">Request a quote</a>
          </Button>
          <Button variant="outline" size="lg" asChild>
            <Link to="/support">Support</Link>
          </Button>
        </div>
      </PageHero>
      {slug === "education-suite" && (
        <Section eyebrow="Release transparency" title="Education is undergoing completion and acceptance validation">
          <p className="max-w-3xl text-sm leading-6 text-muted-foreground">
            OneCore Education is the first industry product in the release programme. Institution-specific production readiness is confirmed only after the required academic workflows, finance controls, security and tenant-isolation checks, provisioning, backup and restore, and end-to-end acceptance tests have passed.
          </p>
        </Section>
      )}
      <Section eyebrow="Capabilities" title="What's included">
        <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {o.highlights.map((c) => (
            <li key={c} className="flex items-start gap-3 rounded-lg border bg-card p-5">
              <Check className="mt-0.5 size-4 shrink-0 text-primary" />
              <span>{c}</span>
            </li>
          ))}
        </ul>
      </Section>
      <ProductEnquiry productName={o.name} />
      <PublicSiteContentSlot sections={["products"]} slug={slug} />
      <CtaBand
        title={`Talk to us about ${o.name.toLowerCase()}.`}
        body="Share your requirements and we'll respond with a scoped proposal."
      />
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
        message: "Organisation: " + organization + "\nProduct: " + productName + "\n\n" + message,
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
      title="Request a product consultation or quotation"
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
