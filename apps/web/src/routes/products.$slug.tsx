import { useState, type FormEvent } from "react";
import { createFileRoute, Link, notFound } from "@tanstack/react-router";
import { useMutation, useQuery } from "@tanstack/react-query";
import { ArrowRight, Check } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { CtaBand, PageHero, Section } from "@/components/site/blocks";
import { getOffering, pageHead, solutions } from "@/lib/site";
import { api, describeApiError, getApiBaseUrl, publicApiRequest, isApiConfigured } from "@/lib/api";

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

type ManagedProduct = {
  id: number; title: string; slug: string; summary: string; body: string;
  image_url?: string | null; eyebrow?: string; primary_cta_label?: string;
  primary_cta_url?: string; secondary_cta_label?: string; secondary_cta_url?: string;
  content_type?: string;
};

function Product() {
  const { slug } = Route.useLoaderData();
  const o = getOffering(slug)!;
  const managedQuery = useQuery({
    queryKey: ["public-site-content", "products", slug],
    queryFn: () => publicApiRequest<ManagedProduct[]>("/public-site/products?slug=" + encodeURIComponent(slug)),
    enabled: isApiConfigured(),
    staleTime: 0,
    refetchInterval: 3000,
    refetchOnWindowFocus: true,
    retry: 1,
  });
  const managed = managedQuery.data?.find((item) => item.content_type === "product" || item.slug === slug);
  const displayName = managed?.title || o.name;
  const displaySummary = managed?.summary || o.summary;
  const displayEyebrow = managed?.eyebrow || o.short;
  const related = solutions.filter((s) => s.uses.includes(o.slug));
  return (
    <SiteLayout>
      <PageHero eyebrow={displayEyebrow} title={displayName} intro={displaySummary}>
        <div className="flex flex-wrap gap-3">
          <Button variant="hero" size="lg" asChild>
            <a href={managed?.primary_cta_url || "/support"}>{managed?.primary_cta_label || "Request a consultation"}</a>
          </Button>
          <Button variant="ink" size="lg" asChild>
            <a href="#product-enquiry">Request a quote</a>
          </Button>
          <Button variant="outline" size="lg" asChild>
            <a href={managed?.secondary_cta_url || "/support"}>{managed?.secondary_cta_label || "Support"}</a>
          </Button>
        </div>
      </PageHero>
      {managed?.image_url ? (
        <div className="container-page py-6">
          <img src={managed.image_url.startsWith("/api/v1/") && getApiBaseUrl() ? getApiBaseUrl() + managed.image_url : managed.image_url}
            alt={displayName} loading="lazy" className="max-h-[28rem] w-full rounded-2xl border object-cover" />
        </div>
      ) : null}
      {managed?.body ? (
        <Section eyebrow="Product overview" title={displayName}>
          <p className="max-w-4xl whitespace-pre-wrap text-sm leading-7 text-muted-foreground">{managed.body}</p>
        </Section>
      ) : null}
      <Section eyebrow="Capabilities" title="What's included">
        <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {o.capabilities.map((c) => (
            <li key={c} className="flex items-start gap-3 rounded-lg border bg-card p-5">
              <Check className="mt-0.5 size-4 shrink-0 text-primary" />
              <span>{c}</span>
            </li>
          ))}
        </ul>
      </Section>
      <section className="border-y bg-secondary/50">
        <div className="container-page grid gap-6 py-14 md:grid-cols-3">
          {o.outcomes.map((x) => (
            <div key={x}>
              <p className="eyebrow text-primary">Outcome</p>
              <p className="mt-2 font-display text-xl font-semibold">{x}</p>
            </div>
          ))}
        </div>
      </section>
      <Section eyebrow="Implementation" title="Configured for your organisation, not forced into a template." intro="The exact modules, workflows, integrations and deployment model are confirmed during discovery. OneCore agrees the scope and acceptance criteria with your team before implementation begins.">
        <div className="grid gap-4 md:grid-cols-3">
          {[
            ["Discover & design", "Map your users, processes, data, existing systems, controls and success measures."],
            ["Configure & integrate", "Agree the required capabilities, branding, data migration, interfaces and rollout plan."],
            ["Launch & support", "Test the agreed workflows, prepare users, hand over documentation and define ongoing support."],
          ].map(([title, detail]) => (
            <article key={title} className="rounded-xl border bg-card p-5">
              <h3 className="font-semibold">{title}</h3>
              <p className="mt-2 text-sm leading-6 text-muted-foreground">{detail}</p>
            </article>
          ))}
        </div>
      </Section>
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
          <Button variant="link" className="mt-4 px-0" asChild>
            <Link to="/solutions">
              All solutions <ArrowRight />
            </Link>
          </Button>
        </Section>
      )}
      <ProductEnquiry productName={displayName} />
      <CtaBand
        title={managed?.primary_cta_label || `Talk to us about ${displayName.toLowerCase()}.`}
        body={managed?.body || "Share your requirements and we'll respond with a scoped proposal."}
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
