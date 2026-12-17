import { useMemo, useState } from "react";
import { Link, useParams } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Check, Search, ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { SiteLayout } from "@/components/site/SiteLayout";
import { ApiPendingNotice, CtaBand, PageHero, Section } from "@/components/site/blocks";
import { PublicCatalogueState } from "@/components/site/PublicCatalogueState";
import { PublicSiteContentSlot } from "@/components/site/PublicSiteContentSlot";
import { TestimonialsSection } from "@/components/site/TestimonialsSection";
import { WebsiteReviewsSection } from "@/components/site/WebsiteReviewsSection";
import { PublicAiLauncher } from "@/components/site/PublicAiLauncher";
import { PublicLegalDocumentPage } from "@/components/site/PublicLegalDocumentPage";
import { api, isApiConfigured } from "@/lib/api";
import { getOffering, offerings, pageHead, publicSearchEntries } from "@/lib/site";
import heroInfrastructure from "@/assets/hero-infrastructure.jpg";

export function HomePage() {
  pageHead(
    "OneCore — One Platform. Every Organization. Anywhere.",
    "Connected business, industry, finance, operations and governance software on one unified platform.",
    "/",
  );
  return (
    <SiteLayout>
      <section className="surface-ink relative overflow-hidden border-b border-ink-border">
        <div className="grid-lines pointer-events-none absolute inset-0 opacity-35" />
        <div className="container-page relative grid items-center gap-10 py-14 md:py-20 lg:grid-cols-12 lg:py-24">
          <div className="lg:col-span-7">
            <p className="eyebrow text-primary">OneCore Digital Hub</p>
            <h1 className="mt-4 text-4xl font-semibold leading-[1.06] tracking-tight sm:text-5xl lg:text-6xl">
              One Platform. Every Organization. Anywhere.
            </h1>
            <p className="mt-5 max-w-2xl text-base leading-relaxed text-ink-muted md:text-lg">
              Connected finance, commerce, HR &amp; payroll, SACCO, education, healthcare,
              governance and APIs — operated from one unified, multi-tenant architecture.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Button variant="hero" size="lg" asChild>
                <Link to="/register">
                  Get Started <ArrowRight />
                </Link>
              </Button>
              <Button variant="ink" size="lg" asChild>
                <Link to="/products">Explore Products</Link>
              </Button>
              <Button variant="ink" size="lg" asChild>
                <Link to="/login">Customer login</Link>
              </Button>
            </div>
          </div>
          <div className="lg:col-span-5">
            <div className="overflow-hidden rounded-2xl border border-ink-border bg-ink-raised shadow-2xl">
              <img
                src={heroInfrastructure}
                alt="OneCore unified enterprise infrastructure"
                width={1600}
                height={1104}
                className="aspect-[4/3] w-full object-cover"
              />
            </div>
          </div>
        </div>
      </section>

      <Section
        eyebrow="Unified ecosystem"
        title="Modular domains that share one ledger and identity"
        intro="Organizations enable only the modules matching their subscription and roles — with every operation flowing into accounting, audit and analytics."
      >
        <div className="grid gap-5 md:grid-cols-2 lg:grid-cols-3">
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
                <Button variant="outline" size="sm" asChild>
                  <Link to="/products/$slug" params={{ slug: item.slug }}>
                    Learn more <ArrowRight />
                  </Link>
                </Button>
              </div>
            </article>
          ))}
        </div>
      </Section>

      <PublicSiteContentSlot sections={["homepage", "awards"]} />
      <TestimonialsSection />
      <WebsiteReviewsSection />
      <CtaBand
        title="Operate every branch and workflow from one core"
        body="Provision your organization, enforce branch-level permissions and connect M-Pesa, banks and statutory filings."
      />
      <PublicAiLauncher />
    </SiteLayout>
  );
}

export function ProductsPage() {
  pageHead("Products & Modules — OneCore", "Published OneCore product catalogue.", "/products");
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
  const { slug } = useParams({ strict: false }) as { slug: string };
  const offering = getOffering(slug ?? "");
  pageHead(
    offering ? `${offering.name} — OneCore` : "Product Details — OneCore",
    offering?.summary,
    `/products/${slug}`,
  );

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
  pageHead("Solutions — OneCore", "Industry and cross-department solutions.", "/solutions");
  return (
    <SiteLayout>
      <PageHero
        eyebrow="Industry & Enterprise Solutions"
        title="Built for Regulated & Multi-Branch Organizations"
        intro="Schools, universities, SACCOs, hospitals, retail groups and corporate teams operate on one shared platform."
      />
      <Section>
        <div className="grid gap-5 md:grid-cols-2">
          {offerings.map((item) => (
            <article key={item.slug} className="rounded-xl border bg-card p-6 shadow-elevated">
              <p className="eyebrow text-primary">{item.category}</p>
              <h2 className="mt-2 text-xl font-semibold">{item.name}</h2>
              <p className="mt-2 text-sm text-muted-foreground">{item.description}</p>
              <Button variant="outline" size="sm" className="mt-4" asChild>
                <Link to="/products/$slug" params={{ slug: item.slug }}>
                  Explore {item.name} <ArrowRight />
                </Link>
              </Button>
            </article>
          ))}
        </div>
      </Section>
      <PublicSiteContentSlot sections={["solutions"]} />
      <CtaBand
        title="Ready to unify your operations?"
        body="Create an organization account or contact our implementation team."
      />
    </SiteLayout>
  );
}

export function PricingPage() {
  pageHead("Pricing — OneCore", "Transparent organization licensing and modules.", "/pricing");
  const configured = isApiConfigured();
  return (
    <SiteLayout>
      <PageHero
        eyebrow="Licensing & Subscriptions"
        title="Pay Only for the Capabilities Your Organization Uses"
        intro="Commercial packages and module entitlements are governed centrally through OneCore."
      />
      <Section>
        {!configured ? (
          <ApiPendingNotice feature="Live commercial pricing plans" />
        ) : (
          <PublicSiteContentSlot sections={["products", "pages"]} />
        )}
      </Section>
      <CtaBand
        title="Need a tailored enterprise or multi-campus quote?"
        body="Reach out to OneCore Support or register your organization to configure modules."
      />
    </SiteLayout>
  );
}

export function DocsPage() {
  pageHead("Documentation — OneCore", "Platform architecture, APIs and module guides.", "/docs");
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
  pageHead("Search — OneCore", "Search OneCore public pages and suites.", "/search");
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

export function SupportPage() {
  pageHead("Support Centre — OneCore", "Get help from OneCore Support.", "/support");
  return (
    <SiteLayout>
      <PageHero
        eyebrow="Customer Support"
        title="OneCore Support Centre"
        intro="Track incidents, raise support requests or sign in to view your organization's SLA tickets."
      />
      <Section>
        <div className="space-y-6">
          {!isApiConfigured() && <ApiPendingNotice feature="Support ticket submission" />}
          <div className="grid gap-5 md:grid-cols-2">
            <div className="rounded-xl border bg-card p-6">
              <h2 className="text-lg font-semibold">Existing Customers</h2>
              <p className="mt-2 text-sm text-muted-foreground">
                Sign in to your OneCore workspace to submit organization-scoped tickets and attach
                scanned files.
              </p>
              <Button className="mt-4" asChild>
                <Link to="/login">Customer login</Link>
              </Button>
            </div>
            <div className="rounded-xl border bg-card p-6">
              <h2 className="text-lg font-semibold">Implementation &amp; Onboarding</h2>
              <p className="mt-2 text-sm text-muted-foreground">
                Setting up a new school, hospital, SACCO or multi-branch business? Register your
                organization to begin guided onboarding.
              </p>
              <Button variant="outline" className="mt-4" asChild>
                <Link to="/register">Register organization</Link>
              </Button>
            </div>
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
  pageHead(`${title} — OneCore`, intro, path);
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

export function LegalDocumentRoutePage() {
  const { slug } = useParams({ strict: false }) as { slug: string };
  return <PublicLegalDocumentPage slug={slug ?? "terms"} />;
}

export function NotFoundPage() {
  pageHead(
    "Page Not Found (404) — OneCore",
    "The requested page is unavailable or has been removed.",
    typeof window !== "undefined" ? window.location.pathname : "/404",
  );
  return (
    <SiteLayout>
      <Section
        eyebrow="404 — Not Found"
        title="This page is unavailable"
        intro="The route you requested does not exist or has been removed from OneCore's public website."
      >
        <div className="flex flex-wrap gap-3">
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
      </Section>
    </SiteLayout>
  );
}
