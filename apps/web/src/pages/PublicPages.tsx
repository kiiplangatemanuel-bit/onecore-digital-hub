import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Link, useParams } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  Building2,
  Check,
  FileText,
  Layers,
  Lock,
  Search as SearchIcon,
  ShieldCheck,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { SiteLayout } from "@/components/site/SiteLayout";
import {
  ApiPendingNotice,
  CtaBand,
  EmptyNotice,
  PageHero,
  Section,
} from "@/components/site/blocks";
import { PublicCatalogueState } from "@/components/site/PublicCatalogueState";
import { PublicSiteContentSlot } from "@/components/site/PublicSiteContentSlot";
import { TestimonialsSection } from "@/components/site/TestimonialsSection";
import { WebsiteReviewsSection } from "@/components/site/WebsiteReviewsSection";
import { PublicLegalDocumentPage } from "@/components/site/PublicLegalDocumentPage";
import { PublicAiLauncher } from "@/components/site/PublicAiLauncher";
import { PublicContactDetails } from "@/components/site/PublicContactDetails";
import {
  describeApiError,
  getApiBaseUrl,
  isApiConfigured,
  publicApiRequest,
  type PublicProduct,
} from "@/lib/api";
import { companyNav, getOffering, offerings, pageHead, primaryNav } from "@/lib/site";
import heroFallback from "@/assets/hero-infrastructure.jpg";

export function HomePage() {
  useEffect(() => {
    pageHead(
      "OneCore — One Platform. Every Organization. Anywhere.",
      "Connected business, industry, finance, operations and governance software on one unified platform.",
      "/",
    );
  }, []);

  const configured = isApiConfigured();
  const heroMeta = useQuery({
    queryKey: ["public-homepage-image-meta"],
    queryFn: () =>
      publicApiRequest<{ published?: boolean; url?: string | null }>(
        "/public/homepage-image/metadata",
      ),
    enabled: configured,
    retry: false,
  });

  const heroSrc =
    heroMeta.data?.url && getApiBaseUrl() ? `${getApiBaseUrl()}${heroMeta.data.url}` : heroFallback;

  return (
    <SiteLayout>
      <section className="surface-ink relative overflow-hidden border-b border-ink-border">
        <div className="grid-lines pointer-events-none absolute inset-0 opacity-40 [mask-image:linear-gradient(to_bottom,black,transparent)]" />
        <div className="container-page relative grid items-center gap-10 py-14 md:py-20 lg:grid-cols-[1.15fr_0.85fr]">
          <div>
            <p className="eyebrow animate-rise text-primary">OneCore Digital Hub</p>
            <h1 className="animate-rise mt-4 text-4xl font-semibold leading-[1.08] tracking-tight md:text-5xl lg:text-6xl">
              One platform. Every organization. Anywhere.
            </h1>
            <p className="animate-rise mt-5 max-w-2xl text-base text-ink-muted md:text-lg">
              Connected finance, commerce, HR &amp; payroll, SACCO, education, healthcare and
              governance operations — served through one unified identity and ledger.
            </p>
            <div className="animate-rise mt-8 flex flex-wrap gap-3">
              <Button variant="hero" size="lg" asChild>
                <Link to="/support">
                  Talk to our team <ArrowRight />
                </Link>
              </Button>
              <Button variant="ink" size="lg" asChild>
                <Link to="/products">Explore products</Link>
              </Button>
              <Button variant="ink" size="lg" asChild>
                <Link to="/solutions">View solutions</Link>
              </Button>
            </div>
          </div>
          <div className="relative overflow-hidden rounded-2xl border border-ink-border bg-ink-raised shadow-2xl">
            <img
              src={heroSrc}
              alt="OneCore platform infrastructure"
              className="aspect-[16/11] w-full object-cover opacity-90"
            />
          </div>
        </div>
      </section>

      <Section
        eyebrow="Unified modules"
        title="One shared core across every operational domain"
        intro="Enable the modules your organization is entitled to — finance, sales, inventory, people and industry workflows stay connected from day one."
      >
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {offerings.map((item) => (
            <article
              key={item.slug}
              className="flex flex-col justify-between rounded-xl border bg-card p-6 shadow-elevated"
            >
              <div>
                <p className="eyebrow text-primary">{item.category}</p>
                <h3 className="mt-2 text-xl font-semibold">{item.name}</h3>
                <p className="mt-3 text-sm leading-6 text-muted-foreground">{item.summary}</p>
              </div>
              <div className="mt-6">
                <Button variant="outline" asChild>
                  <Link to="/products/$slug" params={{ slug: item.slug }}>
                    Explore {item.name} <ArrowRight />
                  </Link>
                </Button>
              </div>
            </article>
          ))}
        </div>
      </Section>

      <PublicSiteContentSlot sections={["homepage", "news"]} />
      <TestimonialsSection />
      <WebsiteReviewsSection />

      <CtaBand
        title="Ready to unify your organization on OneCore?"
        body="Provision your organization workspace, configure branches and enable only the modules your teams need."
      />
      <PublicAiLauncher />
    </SiteLayout>
  );
}

export function ProductsPage() {
  useEffect(() => {
    pageHead(
      "Products",
      "Explore published OneCore modules across finance, commerce, HR, SACCO, education and healthcare.",
      "/products",
    );
  }, []);

  const configured = isApiConfigured();
  const query = useQuery({
    queryKey: ["public-products"],
    queryFn: () => publicApiRequest<PublicProduct[]>("/catalog/products"),
    enabled: configured,
    retry: false,
  });

  return (
    <SiteLayout>
      <PageHero
        eyebrow="Product catalogue"
        title="Modular capabilities on one shared core"
        intro="Every OneCore module shares one identity, permission model, audit ledger and accounting engine."
      />
      <Section
        eyebrow="Published catalogue"
        title="Live platform products"
        intro="Listings below reflect products approved for public publication by the OneCore platform team."
      >
        <PublicCatalogueState
          configured={configured}
          loading={query.isPending && configured}
          error={query.isError ? query.error : null}
          products={query.data}
          onRetry={() => void query.refetch()}
        />
      </Section>
      <Section
        eyebrow="Core suites"
        title="Industry & operational suites"
        intro="Explore functional domain documentation and cross-module workflows."
        className="border-t"
      >
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {offerings.map((item) => (
            <article key={item.slug} className="rounded-xl border bg-card p-6 shadow-elevated">
              <p className="eyebrow text-primary">{item.category}</p>
              <h3 className="mt-2 text-lg font-semibold">{item.name}</h3>
              <p className="mt-2 text-sm text-muted-foreground">{item.summary}</p>
              <div className="mt-5">
                <Button variant="outline" size="sm" asChild>
                  <Link to="/products/$slug" params={{ slug: item.slug }}>
                    View capabilities <ArrowRight />
                  </Link>
                </Button>
              </div>
            </article>
          ))}
        </div>
      </Section>
    </SiteLayout>
  );
}

export function ProductDetailPage() {
  const { slug } = useParams({ from: "/products/$slug" });
  const offering = getOffering(slug);

  useEffect(() => {
    pageHead(
      offering ? offering.name : "Product overview",
      offering?.summary ?? "OneCore product capabilities and cross-module architecture.",
      `/products/${slug}`,
    );
  }, [offering, slug]);

  return (
    <SiteLayout>
      <PageHero
        eyebrow={offering?.category ?? "OneCore module"}
        title={offering?.name ?? "Product suite"}
        intro={
          offering?.summary ??
          "Explore how this OneCore capability integrates with shared accounting, identity and approvals."
        }
      >
        <div className="flex flex-wrap gap-3">
          <Button variant="hero" asChild>
            <Link to="/support">
              Request a consultation <ArrowRight />
            </Link>
          </Button>
          <Button variant="ink" asChild>
            <Link to="/products">All products</Link>
          </Button>
        </div>
      </PageHero>
      <Section>
        {offering ? (
          <div className="grid gap-6 md:grid-cols-2">
            <div className="rounded-xl border bg-card p-6 shadow-elevated">
              <h2 className="text-xl font-semibold">Included capabilities</h2>
              <ul className="mt-4 space-y-3">
                {(offering.highlights ?? []).map((item) => (
                  <li key={item} className="flex items-start gap-2.5 text-sm">
                    <Check className="mt-0.5 size-4 shrink-0 text-primary" />
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
            </div>
            <div className="rounded-xl border bg-card p-6 shadow-elevated">
              <h2 className="text-xl font-semibold">Connected governance</h2>
              <p className="mt-3 text-sm leading-6 text-muted-foreground">
                Every action is scoped to your organization and branch, protected by role-based
                permissions and recorded in the immutable OneCore audit trail.
              </p>
              <div className="mt-6 flex flex-wrap gap-3">
                <Button asChild>
                  <Link to="/pricing">View pricing</Link>
                </Button>
                <Button variant="outline" asChild>
                  <Link to="/support">Ask our team</Link>
                </Button>
              </div>
            </div>
          </div>
        ) : (
          <EmptyNotice
            title="Product listing not found"
            body="The requested product slug does not match a local overview card. Check the full product catalogue."
            action={
              <Button asChild>
                <Link to="/products">Browse products</Link>
              </Button>
            }
          />
        )}
      </Section>
      <PublicSiteContentSlot sections={["products"]} slug={slug} />
    </SiteLayout>
  );
}

type SolutionCategory = {
  key: string;
  name: string;
  description: string;
  workflow: string;
  shared_engines: string[];
  availability: string;
  publication_readiness: string;
};

export function SolutionsPage() {
  useEffect(() => {
    pageHead(
      "Solutions",
      "Industry solutions built on OneCore shared engines for enterprises, schools, SACCOs and healthcare.",
      "/solutions",
    );
  }, []);

  const configured = isApiConfigured();
  const query = useQuery({
    queryKey: ["public-solutions"],
    queryFn: () => publicApiRequest<SolutionCategory[]>("/catalog/solutions"),
    enabled: configured,
    retry: false,
  });

  return (
    <SiteLayout>
      <PageHero
        eyebrow="Industry solutions"
        title="Tailored to your sector, powered by one core"
        intro="Configure capabilities for education, cooperative finance, retail, healthcare, hospitality or corporate operations without deploying separate portals."
      />
      <Section>
        {!configured ? (
          <ApiPendingNotice feature="Published BOS solutions catalogue" />
        ) : query.isPending ? (
          <p role="status" className="text-sm text-muted-foreground">
            Loading published solutions…
          </p>
        ) : query.isError ? (
          <EmptyNotice
            title="Solutions catalogue unavailable"
            body={describeApiError(query.error)}
            action={
              <Button variant="outline" onClick={() => void query.refetch()}>
                Retry
              </Button>
            }
          />
        ) : !query.data?.length ? (
          <EmptyNotice
            title="No solutions published yet"
            body="Solution categories appear once configured and approved in the commercial catalogue."
          />
        ) : (
          <div className="grid gap-5 md:grid-cols-2 lg:grid-cols-3">
            {query.data.map((sol) => (
              <article key={sol.key} className="rounded-xl border bg-card p-6 shadow-elevated">
                <div className="flex items-center justify-between gap-2">
                  <span className="eyebrow text-primary">{sol.key}</span>
                  <span className="rounded-full border px-2.5 py-0.5 text-xs text-muted-foreground">
                    {sol.publication_readiness}
                  </span>
                </div>
                <h2 className="mt-3 text-xl font-semibold">{sol.name}</h2>
                <p className="mt-2 text-sm text-muted-foreground">{sol.description}</p>
                {sol.workflow && (
                  <p className="mt-3 text-xs text-muted-foreground">Workflow: {sol.workflow}</p>
                )}
              </article>
            ))}
          </div>
        )}
      </Section>
      <PublicSiteContentSlot sections={["solutions"]} />
    </SiteLayout>
  );
}

type RegistrationOptions = {
  plans?: Array<{
    code?: string;
    name: string;
    description?: string;
    monthly_amount?: string;
    annual_amount?: string;
    currency?: string;
  }>;
  solutions?: Array<{
    key: string;
    name: string;
    available: boolean;
    pricing?: { monthly_amount?: string; annual_amount?: string; currency?: string };
  }>;
};

export function PricingPage() {
  useEffect(() => {
    pageHead(
      "Pricing",
      "Transparent subscription plans and solution category pricing from the OneCore commercial catalogue.",
      "/pricing",
    );
  }, []);

  const configured = isApiConfigured();
  const query = useQuery({
    queryKey: ["public-pricing-options"],
    queryFn: () => publicApiRequest<RegistrationOptions>("/catalog/registration-options"),
    enabled: configured,
    retry: false,
  });

  return (
    <SiteLayout>
      <PageHero
        eyebrow="Commercial catalogue"
        title="Transparent plans aligned to your modules"
        intro="Subscription pricing is published directly from the OneCore commercial catalogue with explicit module entitlements."
      />
      <Section>
        {!configured ? (
          <ApiPendingNotice feature="Live commercial pricing" />
        ) : query.isPending ? (
          <p role="status" className="text-sm text-muted-foreground">
            Loading published plans…
          </p>
        ) : query.isError ? (
          <EmptyNotice
            title="Could not load commercial pricing"
            body={describeApiError(query.error)}
            action={
              <Button variant="outline" onClick={() => void query.refetch()}>
                Retry
              </Button>
            }
          />
        ) : !query.data?.plans?.length ? (
          <EmptyNotice
            title="No commercial plans published yet"
            body="Plans appear here once solution category pricing has been approved for publication."
          />
        ) : (
          <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
            {query.data.plans.map((plan, index) => (
              <article
                key={plan.code || index}
                className="rounded-xl border bg-card p-6 shadow-elevated"
              >
                <h2 className="text-xl font-semibold">{plan.name}</h2>
                {plan.description && (
                  <p className="mt-2 text-sm text-muted-foreground">{plan.description}</p>
                )}
                <div className="mt-6 border-t pt-4">
                  <p className="text-2xl font-bold tabular-nums">
                    {plan.currency || "KES"} {plan.monthly_amount ?? "—"}
                    <span className="text-sm font-normal text-muted-foreground"> / month</span>
                  </p>
                  {plan.annual_amount && (
                    <p className="mt-1 text-xs text-muted-foreground">
                      Annual billing: {plan.currency || "KES"} {plan.annual_amount} / year
                    </p>
                  )}
                </div>
                <div className="mt-6">
                  <Button asChild className="w-full">
                    <Link to="/support">Request a quotation</Link>
                  </Button>
                </div>
              </article>
            ))}
          </div>
        )}
      </Section>
    </SiteLayout>
  );
}

export function DocsPage() {
  useEffect(() => {
    pageHead(
      "Documentation",
      "Architecture, API contracts, security controls and operational guides for OneCore.",
      "/docs",
    );
  }, []);

  return (
    <SiteLayout>
      <PageHero
        eyebrow="Documentation centre"
        title="Guides, architecture & API references"
        intro="Learn how OneCore unifies identity, branch isolation, financial ledgers and external provider integrations."
      />
      <Section>
        <div className="grid gap-5 md:grid-cols-3">
          {[
            {
              icon: Layers,
              title: "Unified Domain Architecture",
              body: "Single frontend, single FastAPI service and tenant-isolated PostgreSQL schemas across every module.",
            },
            {
              icon: ShieldCheck,
              title: "Security & RBAC",
              body: "Server-side permission checks, MFA enforcement, session rotation and immutable audit logs.",
            },
            {
              icon: FileText,
              title: "Cross-Module Ledger",
              body: "POS, payroll, procurement, school fees and SACCO loans post directly into the general ledger.",
            },
          ].map((doc) => {
            const Icon = doc.icon;
            return (
              <article key={doc.title} className="rounded-xl border bg-card p-6 shadow-elevated">
                <Icon className="size-5 text-primary" />
                <h2 className="mt-3 text-lg font-semibold">{doc.title}</h2>
                <p className="mt-2 text-sm text-muted-foreground">{doc.body}</p>
              </article>
            );
          })}
        </div>
      </Section>
      <PublicSiteContentSlot sections={["docs"]} />
    </SiteLayout>
  );
}

export function SearchPage() {
  useEffect(() => {
    pageHead("Search", "Search public OneCore products, solutions and resources.", "/search");
  }, []);

  const [queryText, setQueryText] = useState("");
  const results = useMemo(() => {
    const q = queryText.trim().toLowerCase();
    const productItems = offerings.map((item) => ({
      title: item.name,
      description: item.summary,
      to: `/products/${item.slug}`,
      kind: "Product",
    }));
    const pageItems = [...primaryNav, ...companyNav].map((item) => ({
      title: item.label,
      description: item.description || "OneCore public resource",
      to: item.to,
      kind: "Page",
    }));
    const all = [...productItems, ...pageItems];
    if (!q) return all;
    return all.filter(
      (item) => item.title.toLowerCase().includes(q) || item.description.toLowerCase().includes(q),
    );
  }, [queryText]);

  return (
    <SiteLayout>
      <PageHero
        eyebrow="Public search"
        title="Search OneCore resources"
        intro="Find public product guides, solutions and company pages."
      />
      <Section>
        <div className="max-w-xl">
          <Label htmlFor="public-search-input">Search public pages</Label>
          <div className="relative mt-2">
            <SearchIcon className="absolute left-3 top-3 size-4 text-muted-foreground" />
            <Input
              id="public-search-input"
              value={queryText}
              onChange={(e) => setQueryText(e.target.value)}
              placeholder="Search finance, payroll, SACCO, trust, support…"
              className="pl-9"
            />
          </div>
        </div>
        <div className="mt-8 grid gap-4 md:grid-cols-2">
          {results.map((item) => (
            <article key={item.to + item.title} className="rounded-xl border bg-card p-5">
              <p className="eyebrow text-primary">{item.kind}</p>
              <h2 className="mt-1 text-lg font-semibold">{item.title}</h2>
              <p className="mt-2 text-sm text-muted-foreground">{item.description}</p>
              <a
                href={item.to}
                className="mt-4 inline-flex items-center gap-1 text-sm font-medium text-primary hover:underline"
              >
                Open page <ArrowRight className="size-3.5" />
              </a>
            </article>
          ))}
        </div>
      </Section>
    </SiteLayout>
  );
}

export function SupportPage() {
  useEffect(() => {
    pageHead(
      "Support Centre",
      "Contact the OneCore support engineering team or submit a public inquiry.",
      "/support",
    );
  }, []);

  const configured = isApiConfigured();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [subject, setSubject] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setNotice(null);
    setError(null);
    setBusy(true);
    try {
      const result = await publicApiRequest<{
        ticket_number: string;
        status: string;
        verification_required: boolean;
        verification_delivery_status: string;
      }>("/support/public/tickets", {
        method: "POST",
        body: {
          contact_name: name.trim(),
          contact_email: email.trim().toLowerCase(),
          subject: subject.trim(),
          message: message.trim(),
          category: "general",
        },
      });
      setNotice(
        `Support ticket ${result.ticket_number} was created. Check your email for the verification link before tracking or replying to the ticket.`,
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
        eyebrow="Support centre"
        title="How can our team help?"
        intro="Submit an onboarding, technical or partnership inquiry. Authenticated customers can also manage tickets inside their workspace."
      />
      <Section>
        <div className="mx-auto max-w-2xl rounded-xl border bg-card p-6 shadow-elevated">
          <h2 className="text-xl font-semibold">Contact OneCore Support</h2>
          {!configured ? (
            <div className="mt-6">
              <ApiPendingNotice feature="Public support intake" />
            </div>
          ) : (
            <form onSubmit={(e) => void onSubmit(e)} className="mt-6 space-y-4">
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <Label htmlFor="sup-name">Full name</Label>
                  <Input
                    id="sup-name"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    required
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="sup-email">Work email</Label>
                  <Input
                    id="sup-email"
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    required
                  />
                </div>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="sup-subject">Subject</Label>
                <Input
                  id="sup-subject"
                  value={subject}
                  onChange={(e) => setSubject(e.target.value)}
                  required
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="sup-message">Details</Label>
                <Textarea
                  id="sup-message"
                  rows={4}
                  value={message}
                  onChange={(e) => setMessage(e.target.value)}
                  required
                />
              </div>
              {error && (
                <p role="alert" className="text-sm text-destructive">
                  {error}
                </p>
              )}
              {notice && (
                <p role="status" className="text-sm text-emerald-700 dark:text-emerald-400">
                  {notice}
                </p>
              )}
              <Button type="submit" disabled={busy}>
                {busy ? "Sending…" : "Submit inquiry"}
              </Button>
            </form>
          )}
          <div className="mt-7 border-t pt-5">
            <h3 className="mb-3 text-sm font-semibold">OneCore contact details</h3>
            <PublicContactDetails />
          </div>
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
    pageHead(title, intro, path);
  }, [title, intro, path]);

  return (
    <SiteLayout>
      <PageHero eyebrow={eyebrow} title={title} intro={intro} />
      <Section>
        <div className="grid gap-5 md:grid-cols-3">
          <article className="rounded-xl border bg-card p-6 shadow-elevated">
            <Building2 className="size-5 text-primary" />
            <h2 className="mt-3 text-lg font-semibold">One Accountable Platform</h2>
            <p className="mt-2 text-sm text-muted-foreground">
              Every organization runs on the same hardened infrastructure, identity model and audit
              foundation.
            </p>
          </article>
          <article className="rounded-xl border bg-card p-6 shadow-elevated">
            <Lock className="size-5 text-primary" />
            <h2 className="mt-3 text-lg font-semibold">Tenant &amp; Branch Isolation</h2>
            <p className="mt-2 text-sm text-muted-foreground">
              Row-level security, branch-scoped access and explicit server-side permission checks.
            </p>
          </article>
          <article className="rounded-xl border bg-card p-6 shadow-elevated">
            <ShieldCheck className="size-5 text-primary" />
            <h2 className="mt-3 text-lg font-semibold">Compliance Ready</h2>
            <p className="mt-2 text-sm text-muted-foreground">
              KRA eTIMS, statutory payroll calculations, encrypted PHI and KYC storage built in.
            </p>
          </article>
        </div>
      </Section>
      <PublicSiteContentSlot sections={[sectionKey]} />
    </SiteLayout>
  );
}

export function LegalRoutePage({ defaultSlug }: { defaultSlug?: string }) {
  const params = useParams({ strict: false }) as { slug?: string };
  const slug = defaultSlug || params.slug || "privacy";
  useEffect(() => {
    pageHead(
      `Legal — ${slug}`,
      "Official OneCore legal and compliance documentation.",
      `/legal/${slug}`,
    );
  }, [slug]);
  return <PublicLegalDocumentPage slug={slug} />;
}
