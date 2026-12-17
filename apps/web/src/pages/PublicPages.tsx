import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Link, useParams } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Check, Search, ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Field, TextareaField } from "@/components/site/Field";
import { ApiPendingNotice, EmptyNotice, PageHero, Section } from "@/components/site/blocks";
import { PublicAiLauncher } from "@/components/site/PublicAiLauncher";
import { PublicCatalogueState } from "@/components/site/PublicCatalogueState";
import { PublicLegalDocumentPage } from "@/components/site/PublicLegalDocumentPage";
import { PublicSiteContentSlot } from "@/components/site/PublicSiteContentSlot";
import { SiteLayout } from "@/components/site/SiteLayout";
import { api, describeApiError, isApiConfigured, publicApiRequest } from "@/lib/api";
import { getOffering, offerings, pageHead, publicSearchEntries } from "@/lib/site";

export function ProductsPage() {
  useEffect(() => {
    pageHead("Products & Modules — OneCore", "Published OneCore product catalogue.", "/products");
  }, []);
  const configured = isApiConfigured();
  const query = useQuery({
    queryKey: ["public-catalog-products"],
    queryFn: api.catalogProducts,
    enabled: configured,
    retry: false,
  });

  return (
    <SiteLayout>
      <PageHero
        eyebrow="OneCore Catalogue"
        title="Products & Functional Domains"
        intro="Every product runs on one shared identity, role permission matrix and general ledger."
      />
      <Section eyebrow="Published listings" title="Live Product Catalogue">
        <PublicCatalogueState
          configured={configured}
          loading={query.isPending}
          error={query.error}
          products={query.data}
          onRetry={() => void query.refetch()}
        />
      </Section>
      <Section eyebrow="Domain Suites" title="Core OneCore Suites" className="border-t">
        <div className="grid gap-5 md:grid-cols-2 lg:grid-cols-3">
          {offerings.map((item) => (
            <article key={item.slug} className="rounded-xl border bg-card p-6 shadow-elevated">
              <p className="eyebrow text-primary">{item.category}</p>
              <h3 className="mt-2 text-lg font-semibold">{item.name}</h3>
              <p className="mt-2 text-sm text-muted-foreground">{item.description}</p>
              <Button variant="link" className="mt-4 px-0" asChild>
                <Link to="/products/$slug" params={{ slug: item.slug }}>
                  View suite details <ArrowRight />
                </Link>
              </Button>
            </article>
          ))}
        </div>
      </Section>
      <PublicAiLauncher />
    </SiteLayout>
  );
}

export function ProductDetailPage() {
  const { slug } = useParams({ strict: false }) as { slug?: string };
  const offering = getOffering(slug ?? "");
  useEffect(() => {
    pageHead(
      offering ? `${offering.name} — OneCore` : "Product Details — OneCore",
      offering?.summary,
      `/products/${slug ?? ""}`,
    );
  }, [offering, slug]);

  return (
    <SiteLayout>
      <PageHero
        eyebrow={offering?.category ?? "OneCore Product"}
        title={offering?.name ?? "Product Suite"}
        intro={
          offering?.description ??
          "Explore how this OneCore capability integrates with your organization's workspace."
        }
      >
        <div className="flex flex-wrap gap-3">
          <Button variant="hero" asChild>
            <Link to="/register">
              Start with this suite <ArrowRight />
            </Link>
          </Button>
          <Button variant="ink" asChild>
            <Link to="/products">All products</Link>
          </Button>
        </div>
      </PageHero>
      <Section eyebrow="Capabilities" title="Operational Highlights">
        {offering ? (
          <div className="grid gap-6 md:grid-cols-2">
            <div className="rounded-xl border bg-card p-6 shadow-elevated">
              <h2 className="text-lg font-semibold">Included Workflows</h2>
              <ul className="mt-4 space-y-3">
                {offering.highlights.map((item) => (
                  <li key={item} className="flex items-start gap-2.5 text-sm">
                    <Check className="mt-0.5 size-4 shrink-0 text-primary" />
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
            </div>
            <div className="rounded-xl border bg-card p-6 shadow-elevated">
              <h2 className="text-lg font-semibold">Connected Workspace Modules</h2>
              <p className="mt-2 text-sm text-muted-foreground">
                Enabled automatically in your organization workspace based on role and entitlement:
              </p>
              <div className="mt-4 flex flex-wrap gap-2">
                {offering.modules.map((mod) => (
                  <span
                    key={mod}
                    className="rounded-md border bg-muted px-3 py-1 text-xs font-medium uppercase tracking-wide"
                  >
                    {mod}
                  </span>
                ))}
              </div>
            </div>
          </div>
        ) : (
          <ApiPendingNotice feature="Dynamic product specifications" />
        )}
      </Section>
    </SiteLayout>
  );
}

export function SolutionsPage() {
  useEffect(() => {
    pageHead("Solutions — OneCore", "Industry and cross-department solutions.", "/solutions");
  }, []);
  return (
    <SiteLayout>
      <PageHero
        eyebrow="Industry & Enterprise Solutions"
        title="Built for Regulated & Multi-Branch Organizations"
        intro="Schools, universities, SACCOs, hospitals, retail groups and corporate teams operate on one shared platform."
      />
      <Section title="Industry solutions">
        <div className="grid gap-6 md:grid-cols-2">
          {offerings.map((item) => (
            <article key={item.slug} className="rounded-xl border bg-card p-6 shadow-elevated">
              <p className="eyebrow text-primary">{item.category}</p>
              <h2 className="mt-2 text-2xl font-semibold">{item.name}</h2>
              <p className="mt-3 text-sm text-muted-foreground">{item.description}</p>
              <ul className="mt-4 space-y-2 border-t pt-4">
                {item.highlights.map((h) => (
                  <li key={h} className="flex items-start gap-2 text-sm">
                    <Check className="mt-0.5 size-4 shrink-0 text-primary" />
                    <span>{h}</span>
                  </li>
                ))}
              </ul>
            </article>
          ))}
        </div>
      </Section>
      <PublicSiteContentSlot sections={["solutions"]} />
    </SiteLayout>
  );
}

export function PricingPage() {
  const configured = isApiConfigured();
  useEffect(() => {
    pageHead(
      "Pricing — OneCore",
      "Transparent organization plans and module entitlements.",
      "/pricing",
    );
  }, []);

  const catalog = useQuery({
    queryKey: ["public-registration-options"],
    queryFn: () => api.registrationOptions(),
    enabled: configured,
    retry: false,
  });

  const plans = catalog.data?.plans?.length
    ? catalog.data.plans
    : (catalog.data?.legacy_plans ?? []);
  const solutions = catalog.data?.solutions ?? [];

  return (
    <SiteLayout>
      <PageHero
        eyebrow="Licensing & Subscriptions"
        title="Pay Only for the Capabilities Your Organization Uses"
        intro="Commercial packages and module entitlements are governed centrally through OneCore."
      />
      <Section title="Published subscription plans">
        {!configured ? (
          <ApiPendingNotice feature="Live commercial pricing plans" />
        ) : catalog.isPending ? (
          <p role="status" className="text-sm text-muted-foreground">
            Loading published plans…
          </p>
        ) : catalog.isError ? (
          <EmptyNotice
            title="Could not load pricing"
            body={describeApiError(catalog.error)}
            action={
              <Button variant="outline" onClick={() => void catalog.refetch()}>
                Retry
              </Button>
            }
          />
        ) : plans.length === 0 ? (
          <EmptyNotice
            title="No commercial packages published"
            body="No packages are currently published in the live pricing catalogue. Contact our commercial team for an organization quote."
            action={
              <Button asChild>
                <Link to="/support">Request a quote</Link>
              </Button>
            }
          />
        ) : (
          <div className="space-y-10">
            <div className="grid gap-5 md:grid-cols-3">
              {plans.map((plan) => (
                <article
                  key={plan.code}
                  className="flex flex-col justify-between rounded-xl border bg-card p-6 shadow-elevated"
                >
                  <div>
                    <p className="eyebrow text-primary">{plan.code}</p>
                    <h3 className="mt-2 text-xl font-semibold">{plan.name}</h3>
                    {plan.description && (
                      <p className="mt-2 text-sm text-muted-foreground">{plan.description}</p>
                    )}
                    <div className="mt-4 space-y-1 border-t pt-4 text-sm tabular-nums">
                      {plan.monthly_amount !== undefined && (
                        <p>
                          <span className="font-semibold">
                            {plan.currency ?? "KES"} {plan.monthly_amount}
                          </span>{" "}
                          <span className="text-muted-foreground">/ month</span>
                        </p>
                      )}
                      {plan.annual_amount !== undefined && (
                        <p>
                          <span className="font-semibold">
                            {plan.currency ?? "KES"} {plan.annual_amount}
                          </span>{" "}
                          <span className="text-muted-foreground">/ year</span>
                        </p>
                      )}
                    </div>
                  </div>
                  <div className="mt-6">
                    <Button asChild className="w-full">
                      <Link to="/register">
                        Select {plan.name} <ArrowRight />
                      </Link>
                    </Button>
                  </div>
                </article>
              ))}
            </div>

            {solutions.length > 0 && (
              <div>
                <h3 className="text-xl font-semibold">Published solution categories</h3>
                <div className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                  {solutions.map((solution) => (
                    <article key={solution.key} className="rounded-xl border bg-card p-5">
                      <p className="eyebrow text-primary">
                        {solution.available ? "Ready" : "Catalogue pending"}
                      </p>
                      <h4 className="mt-1 font-semibold">{solution.name}</h4>
                      {solution.pricing?.monthly_amount && (
                        <p className="mt-2 text-sm text-muted-foreground tabular-nums">
                          From {solution.pricing.currency ?? "KES"}{" "}
                          {solution.pricing.monthly_amount}/month
                        </p>
                      )}
                    </article>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </Section>
    </SiteLayout>
  );
}

export function DocsPage() {
  useEffect(() => {
    pageHead("Documentation — OneCore", "Platform architecture, APIs and module guides.", "/docs");
  }, []);
  return (
    <SiteLayout>
      <PageHero
        eyebrow="Documentation Centre"
        title="Architecture, Operations & Developer Guides"
        intro="Learn how OneCore unifies identity, tenant isolation, workflows, payments and developer webhooks."
      />
      <Section>
        {!isApiConfigured() ? (
          <ApiPendingNotice feature="Live knowledge base & API documentation" />
        ) : (
          <PublicSiteContentSlot sections={["docs"]} />
        )}
      </Section>
    </SiteLayout>
  );
}

export function SearchPage() {
  useEffect(() => {
    pageHead("Search — OneCore", "Search OneCore public pages and suites.", "/search");
  }, []);
  const [query, setQuery] = useState("");
  const results = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return publicSearchEntries;
    return publicSearchEntries.filter(
      (entry) =>
        entry.title.toLowerCase().includes(q) || entry.description.toLowerCase().includes(q),
    );
  }, [query]);

  return (
    <SiteLayout>
      <PageHero
        eyebrow="Public Search"
        title="Find OneCore Products, Docs & Resources"
        intro="Search public product suites, documentation and company resources."
      />
      <Section>
        <div className="mx-auto max-w-2xl space-y-6">
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-3 size-4 text-muted-foreground" />
            <Input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search products, solutions, security, support…"
              className="pl-10"
              aria-label="Search public OneCore pages"
            />
          </div>
          <div className="space-y-3">
            {results.map((entry) => (
              <Link
                key={entry.to}
                to={entry.to as "/"}
                className="block rounded-xl border bg-card p-4 transition-colors hover:bg-muted/50"
              >
                <p className="font-semibold">{entry.title}</p>
                <p className="mt-1 text-sm text-muted-foreground">{entry.description}</p>
              </Link>
            ))}
          </div>
        </div>
      </Section>
    </SiteLayout>
  );
}

const SUPPORT_CATEGORIES = [
  { key: "general", label: "General enquiry" },
  { key: "billing", label: "Billing & subscriptions" },
  { key: "technical", label: "Technical support" },
  { key: "account", label: "Account & access" },
  { key: "security", label: "Security & compliance" },
  { key: "integration", label: "Integrations & APIs" },
  { key: "other", label: "Other" },
] as const;

export function SupportPage() {
  const configured = isApiConfigured();
  const [contactName, setContactName] = useState("");
  const [contactEmail, setContactEmail] = useState("");
  const [contactPhone, setContactPhone] = useState("");
  const [category, setCategory] = useState<string>("general");
  const [subject, setSubject] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    pageHead("Support Centre — OneCore", "Get help from OneCore Support.", "/support");
  }, []);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setStatus(null);
    setError(null);
    try {
      const created = await publicApiRequest<{
        ticket_number: string;
        status: string;
        verification_required?: boolean;
      }>("/support/public/tickets", {
        method: "POST",
        body: {
          subject: subject.trim(),
          category,
          priority: "normal",
          message: message.trim(),
          contact_name: contactName.trim(),
          contact_email: contactEmail.trim(),
          contact_phone: contactPhone.trim(),
        },
      });
      setStatus(
        `Ticket ${created.ticket_number} submitted. Check your email to verify ownership and track updates.`,
      );
      setSubject("");
      setMessage("");
    } catch (err) {
      setError(describeApiError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <SiteLayout>
      <PageHero
        eyebrow="Customer Support"
        title="OneCore Support Centre"
        intro="Submit an enquiry or raise a public support ticket with OneCore operations."
      />
      <Section>
        <div className="mx-auto max-w-2xl rounded-2xl border bg-card p-6 shadow-elevated sm:p-8">
          {!configured ? (
            <ApiPendingNotice feature="Support ticket submission" />
          ) : (
            <form onSubmit={(e) => void submit(e)} className="space-y-4">
              <div className="grid gap-4 sm:grid-cols-2">
                <Field
                  id="support-name"
                  label="Your name"
                  value={contactName}
                  onChange={(e) => setContactName(e.target.value)}
                  minLength={2}
                  required
                />
                <Field
                  id="support-email"
                  label="Work email"
                  type="email"
                  value={contactEmail}
                  onChange={(e) => setContactEmail(e.target.value)}
                  required
                />
              </div>
              <div className="grid gap-4 sm:grid-cols-2">
                <Field
                  id="support-phone"
                  label="Phone number (optional)"
                  type="tel"
                  value={contactPhone}
                  onChange={(e) => setContactPhone(e.target.value)}
                  maxLength={32}
                />
                <div className="space-y-1.5">
                  <label htmlFor="support-category" className="text-sm font-medium">
                    Category
                  </label>
                  <select
                    id="support-category"
                    className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
                    value={category}
                    onChange={(e) => setCategory(e.target.value)}
                  >
                    {SUPPORT_CATEGORIES.map((item) => (
                      <option key={item.key} value={item.key}>
                        {item.label}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
              <Field
                id="support-subject"
                label="Subject"
                value={subject}
                onChange={(e) => setSubject(e.target.value)}
                minLength={4}
                required
              />
              <TextareaField
                id="support-details"
                label="Details (minimum 10 characters)"
                rows={4}
                value={message}
                onChange={(e) => setMessage(e.target.value)}
                minLength={10}
                required
                placeholder="Describe your question, organization or integration requirement…"
              />
              {error && (
                <p role="alert" className="text-sm text-destructive">
                  {error}
                </p>
              )}
              {status && (
                <p role="status" className="text-sm text-emerald-600">
                  {status}
                </p>
              )}
              <Button type="submit" disabled={busy}>
                {busy ? "Sending…" : "Submit ticket"}
              </Button>
            </form>
          )}
        </div>
      </Section>
    </SiteLayout>
  );
}

export function InfoSectionPage({
  eyebrow,
  title,
  intro,
  sectionKey,
  path,
}: {
  eyebrow: string;
  title: string;
  intro: string;
  sectionKey: string;
  path: string;
}) {
  useEffect(() => {
    pageHead(`${title} — OneCore`, intro, path);
  }, [title, intro, path]);
  return (
    <SiteLayout>
      <PageHero eyebrow={eyebrow} title={title} intro={intro} />
      <Section>
        {!isApiConfigured() ? (
          <ApiPendingNotice feature={title} />
        ) : (
          <PublicSiteContentSlot sections={[sectionKey]} />
        )}
        <div className="mt-8 rounded-xl border bg-card p-6">
          <div className="flex items-center gap-2 font-semibold">
            <ShieldCheck className="size-5 text-primary" />
            <span>Canonical OneCore Platform Governance</span>
          </div>
          <p className="mt-2 text-sm text-muted-foreground">
            All modules, tenant domains and customer organizations operate under OneCore&apos;s
            single shared identity, row-level tenant isolation and immutable audit architecture.
          </p>
        </div>
      </Section>
    </SiteLayout>
  );
}

export function LegalDocumentRoutePage({ slug: fixedSlug }: { slug?: string }) {
  const { slug } = useParams({ strict: false }) as { slug?: string };
  return <PublicLegalDocumentPage slug={fixedSlug ?? slug ?? "terms"} />;
}

export function NotFoundPage() {
  useEffect(() => {
    pageHead(
      "Page Not Found (404) — OneCore",
      "The requested page is unavailable or has been removed.",
      typeof window !== "undefined" ? window.location.pathname : "/404",
    );
  }, []);
  return (
    <SiteLayout>
      <Section eyebrow="404 · Not Found" title="Page not found">
        <div className="space-y-4">
          <p className="text-lg font-medium">This page is unavailable</p>
          <p className="max-w-2xl text-sm text-muted-foreground">
            The route you requested does not exist or has been removed from OneCore&apos;s public
            website.
          </p>
          <div className="flex flex-wrap gap-3 pt-2">
            <Button asChild>
              <Link to="/">Return to OneCore home</Link>
            </Button>
            <Button variant="outline" asChild>
              <Link to="/products">Explore products</Link>
            </Button>
            <Button variant="ghost" asChild>
              <Link to="/search">Search public resources</Link>
            </Button>
          </div>
        </div>
      </Section>
    </SiteLayout>
  );
}
