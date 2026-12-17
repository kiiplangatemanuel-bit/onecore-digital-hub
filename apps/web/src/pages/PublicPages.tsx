import { useEffect, useState, type FormEvent } from "react";
import { Link, useParams } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  Check,
  Lock,
  Search as SearchIcon,
  Server,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { SiteLayout } from "@/components/site/SiteLayout";
import {
  ApiPendingNotice,
  CtaBand,
  EmptyNotice,
  PageHero,
  Section,
} from "@/components/site/blocks";
import { Field, TextareaField } from "@/components/site/Field";
import { PublicAiLauncher } from "@/components/site/PublicAiLauncher";
import { PublicCatalogueState } from "@/components/site/PublicCatalogueState";
import { PublicLegalDocumentPage } from "@/components/site/PublicLegalDocumentPage";
import { PublicSiteContentSlot } from "@/components/site/PublicSiteContentSlot";
import { Button } from "@/components/ui/button";
import {
  describeApiError,
  getApiBaseUrl,
  isApiConfigured,
  publicApiRequest,
  type PublicProduct,
} from "@/lib/api";
import { getOffering, offerings, pageHead } from "@/lib/site";
import heroImg from "@/assets/hero-infrastructure.jpg";

function usePageMeta(title: string, description: string, path: string) {
  useEffect(() => {
    const meta = pageHead({ title, description, path });
    document.title = meta.title;
    const desc = document.querySelector('meta[name="description"]');
    if (desc) desc.setAttribute("content", meta.description);
  }, [title, description, path]);
}

export function HomePage() {
  usePageMeta(
    "OneCore — One Platform. Every Organization. Anywhere.",
    "Connected business, industry, finance, operations and governance software on one unified platform.",
    "/",
  );
  const configured = isApiConfigured();
  const catalogue = useQuery({
    queryKey: ["public-products"],
    queryFn: () => publicApiRequest<PublicProduct[]>("/catalog/products"),
    enabled: configured,
    retry: false,
    staleTime: 60_000,
  });

  return (
    <SiteLayout>
      <section className="surface-ink relative overflow-hidden border-b border-ink-border">
        <img
          src={heroImg}
          alt=""
          className="pointer-events-none absolute inset-0 h-full w-full object-cover opacity-20"
        />
        <div className="grid-lines pointer-events-none absolute inset-0 opacity-40" />
        <div className="container-page relative py-16 md:py-24 lg:py-28">
          <p className="eyebrow animate-rise text-primary">OneCore Digital Hub</p>
          <h1 className="animate-rise mt-4 max-w-4xl font-display text-4xl font-semibold leading-[1.06] tracking-tight md:text-5xl lg:text-6xl">
            One Platform. Every Organization. Anywhere.
          </h1>
          <p className="animate-rise mt-5 max-w-2xl text-base text-ink-muted md:text-lg">
            Unify finance, CRM, HR & payroll, inventory, procurement, POS and regulated industry
            operations inside one role-driven workspace with shared identity, approvals and audit.
          </p>
          <div className="animate-rise mt-8 flex flex-wrap gap-3">
            <Button variant="hero" size="lg" asChild>
              <Link to="/register">
                Get Started <ArrowRight />
              </Link>
            </Button>
            <Button variant="ink" size="lg" asChild>
              <Link to="/products">Explore Products</Link>
            </Button>
            <Button variant="ink" size="lg" asChild>
              <Link to="/solutions">Industry Solutions</Link>
            </Button>
          </div>
        </div>
      </section>

      <Section
        eyebrow="Platform architecture"
        title="Connected modules on one authoritative core"
        intro="Every department shares one organization graph, branch scope, general ledger, document vault and permission model."
      >
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {offerings.map((item) => (
            <article
              key={item.slug}
              className="flex flex-col rounded-xl border bg-card p-6 shadow-elevated"
            >
              <p className="eyebrow text-primary">{item.category}</p>
              <h3 className="mt-2 text-xl font-semibold">{item.name}</h3>
              <p className="mt-3 flex-1 text-sm leading-6 text-muted-foreground">{item.summary}</p>
              <ul className="mt-4 space-y-1.5 border-t pt-4">
                {item.features.map((feat) => (
                  <li key={feat} className="flex items-start gap-2 text-xs text-muted-foreground">
                    <Check className="mt-0.5 size-3.5 shrink-0 text-primary" />
                    <span>{feat}</span>
                  </li>
                ))}
              </ul>
              <div className="mt-5">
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

      <Section
        eyebrow="Published catalogue"
        title="Live OneCore platform products"
        intro="Loaded directly from the OneCore catalogue service."
      >
        <PublicCatalogueState
          configured={configured}
          loading={catalogue.isPending}
          error={catalogue.error}
          products={catalogue.data}
          onRetry={() => void catalogue.refetch()}
        />
      </Section>

      <PublicSiteContentSlot sections={["homepage", "testimonials", "awards"]} />

      <CtaBand
        title="Bring every team onto one operating system"
        body="Register your organization, configure branches and roles, and enable the modules your team needs."
      />
      <PublicAiLauncher />
    </SiteLayout>
  );
}

export function ProductsPage() {
  usePageMeta(
    "Products",
    "Explore OneCore business, financial, supply chain and industry products.",
    "/products",
  );
  const configured = isApiConfigured();
  const catalogue = useQuery({
    queryKey: ["public-products"],
    queryFn: () => publicApiRequest<PublicProduct[]>("/catalog/products"),
    enabled: configured,
    retry: false,
    staleTime: 60_000,
  });

  return (
    <SiteLayout>
      <PageHero
        eyebrow="Products"
        title="Unified software modules built for real operations"
        intro="Every product connects into the same organization identity, branch permissions, approval engine and accounting ledger."
      />
      <Section title="Published product catalogue">
        <PublicCatalogueState
          configured={configured}
          loading={catalogue.isPending}
          error={catalogue.error}
          products={catalogue.data}
          onRetry={() => void catalogue.refetch()}
        />
      </Section>
      <Section
        eyebrow="Core capabilities"
        title="Platform capabilities by domain"
        intro="Browse OneCore product families."
      >
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {offerings.map((item) => (
            <article key={item.slug} className="rounded-xl border bg-card p-6">
              <p className="eyebrow text-primary">{item.category}</p>
              <h3 className="mt-2 text-lg font-semibold">{item.name}</h3>
              <p className="mt-2 text-sm text-muted-foreground">{item.description}</p>
              <Button variant="link" className="mt-3 px-0" asChild>
                <Link to="/products/$slug" params={{ slug: item.slug }}>
                  View details <ArrowRight />
                </Link>
              </Button>
            </article>
          ))}
        </div>
      </Section>
      <CtaBand
        title="Ready to configure your workspace?"
        body="Start with core operations and activate specialized industry suites as you grow."
      />
    </SiteLayout>
  );
}

export function ProductDetailPage() {
  const { slug } = useParams({ from: "/products/$slug" });
  const offering = getOffering(slug);
  usePageMeta(
    offering?.name || "Product",
    offering?.summary || "OneCore platform product details.",
    `/products/${slug}`,
  );

  return (
    <SiteLayout>
      <PageHero
        eyebrow={offering?.category || "Product"}
        title={offering?.name || slug}
        intro={
          offering?.summary ||
          "Explore how this OneCore module integrates across your organization."
        }
      >
        <div className="flex flex-wrap gap-3">
          <Button variant="hero" asChild>
            <Link to="/register">Get Started</Link>
          </Button>
          <Button variant="ink" asChild>
            <Link to="/pricing">View pricing</Link>
          </Button>
        </div>
      </PageHero>
      <Section>
        {offering ? (
          <div className="grid gap-8 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
            <div className="space-y-4">
              <h2 className="text-2xl font-semibold">Overview</h2>
              <p className="leading-7 text-muted-foreground">{offering.description}</p>
              <h3 className="pt-4 text-lg font-semibold">Key capabilities</h3>
              <ul className="space-y-3">
                {offering.features.map((feat) => (
                  <li key={feat} className="flex items-start gap-2.5 text-sm">
                    <Check className="mt-0.5 size-4 shrink-0 text-primary" />
                    <span>{feat}</span>
                  </li>
                ))}
              </ul>
            </div>
            <aside className="rounded-xl border bg-card p-6">
              <h3 className="font-semibold">Included platform foundation</h3>
              <p className="mt-2 text-sm text-muted-foreground">
                Role-based access control, branch scoping, immutable audit trail, document center
                and approval workflows are built in.
              </p>
              <Button className="mt-5 w-full" asChild>
                <Link to="/support">Request a walkthrough</Link>
              </Button>
            </aside>
          </div>
        ) : (
          <EmptyNotice
            title="Product overview"
            body="Select a published product from the OneCore catalogue or speak with our team for full capability details."
            action={
              <Button asChild>
                <Link to="/products">Browse products</Link>
              </Button>
            }
          />
        )}
      </Section>
    </SiteLayout>
  );
}

export function SolutionsPage() {
  usePageMeta(
    "Solutions",
    "OneCore Business Operating System solutions across industries and organizational teams.",
    "/solutions",
  );
  const configured = isApiConfigured();
  const solutions = useQuery({
    queryKey: ["public-solutions"],
    queryFn: () => publicApiRequest<Record<string, unknown>[]>("/catalog/solutions"),
    enabled: configured,
    retry: false,
  });

  return (
    <SiteLayout>
      <PageHero
        eyebrow="Solutions"
        title="Tailored solutions without fragmented silos"
        intro="Configure role-driven capabilities for retail, services, schools, hospitals, pharmacies, SACCOs, property and hospitality."
      />
      <Section title="Commercial solution categories">
        {!configured ? (
          <EmptyNotice
            title="Solutions catalogue is not connected"
            body="Connect VITE_ONECORE_API_URL to load live commercial solution categories and module ownership."
          />
        ) : solutions.isPending ? (
          <p className="text-sm text-muted-foreground">Loading published solutions…</p>
        ) : solutions.isError ? (
          <EmptyNotice
            title="Could not load solution categories"
            body={describeApiError(solutions.error)}
          />
        ) : !solutions.data?.length ? (
          <EmptyNotice
            title="No public solution categories published yet"
            body="Solution categories will appear here once published in OneCore."
          />
        ) : (
          <div className="grid gap-5 md:grid-cols-2 lg:grid-cols-3">
            {solutions.data.map((item, idx) => (
              <article key={idx} className="rounded-xl border bg-card p-6">
                <h3 className="text-lg font-semibold">
                  {String(item.name || item.category_key || "Solution")}
                </h3>
                {item.description ? (
                  <p className="mt-2 text-sm text-muted-foreground">{String(item.description)}</p>
                ) : null}
              </article>
            ))}
          </div>
        )}
      </Section>
      <PublicSiteContentSlot sections={["solutions"]} />
    </SiteLayout>
  );
}

export function PricingPage() {
  usePageMeta(
    "Pricing",
    "Transparent OneCore subscription plans and commercial packages.",
    "/pricing",
  );
  const configured = isApiConfigured();
  const plans = useQuery({
    queryKey: ["public-pricing-plans"],
    queryFn: () => publicApiRequest<Record<string, unknown>>("/catalog/registration-plans"),
    enabled: configured,
    retry: false,
  });

  return (
    <SiteLayout>
      <PageHero
        eyebrow="Pricing"
        title="Modular pricing built for growing organizations"
        intro="Select the packages and solution categories aligned with your operational footprint."
      />
      <Section title="Published subscription plans">
        {!configured ? (
          <EmptyNotice
            title="Pricing service is not connected"
            body="Configure VITE_ONECORE_API_URL to fetch live approved plans and commercial pricing from the OneCore backend."
          />
        ) : plans.isPending ? (
          <p className="text-sm text-muted-foreground">Loading approved subscription plans…</p>
        ) : plans.isError ? (
          <EmptyNotice title="Pricing unavailable" body={describeApiError(plans.error)} />
        ) : (
          <pre className="overflow-x-auto rounded-xl border bg-card p-5 text-xs">
            {JSON.stringify(plans.data, null, 2)}
          </pre>
        )}
      </Section>
      <CtaBand
        title="Need an enterprise deployment or custom SLA?"
        body="Speak with our commercial engineering team for multi-branch and regulated workloads."
      />
    </SiteLayout>
  );
}

export function SupportPage() {
  usePageMeta("Support", "Contact OneCore support and track public support requests.", "/support");
  const configured = isApiConfigured();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [subject, setSubject] = useState("");
  const [message, setMessage] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [feedback, setFeedback] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setFeedback(null);
    try {
      await publicApiRequest("/support/public/tickets", {
        method: "POST",
        body: { name, email, subject, message },
      });
      setFeedback({
        type: "ok",
        text: "Support request submitted. Check your email to verify and track your ticket.",
      });
      setName("");
      setEmail("");
      setSubject("");
      setMessage("");
    } catch (err) {
      setFeedback({ type: "err", text: describeApiError(err) });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <SiteLayout>
      <PageHero
        eyebrow="Support Centre"
        title="Direct access to OneCore engineering & operations support"
        intro="Submit a ticket, check system health or sign in to view organization-scoped support queues."
      />
      <Section>
        <div className="mx-auto max-w-2xl space-y-6">
          {!configured && <ApiPendingNotice feature="Public support submission" />}
          <form onSubmit={handleSubmit} className="space-y-4 rounded-xl border bg-card p-6">
            <h2 className="text-xl font-semibold">Open a support ticket</h2>
            <Field
              id="support-name"
              label="Full name"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
            <Field
              id="support-email"
              label="Work email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
            <Field
              id="support-subject"
              label="Subject"
              required
              value={subject}
              onChange={(e) => setSubject(e.target.value)}
            />
            <TextareaField
              id="support-message"
              label="How can we help?"
              required
              rows={5}
              value={message}
              onChange={(e) => setMessage(e.target.value)}
            />
            {feedback && (
              <p
                role={feedback.type === "err" ? "alert" : "status"}
                className={
                  feedback.type === "err" ? "text-sm text-destructive" : "text-sm text-emerald-600"
                }
              >
                {feedback.text}
              </p>
            )}
            <Button type="submit" disabled={!configured || submitting}>
              {submitting ? "Submitting…" : "Submit ticket"}
            </Button>
          </form>
        </div>
      </Section>
    </SiteLayout>
  );
}

export function StatusPage() {
  usePageMeta("System Status", "Live OneCore platform service availability and health.", "/status");
  const configured = isApiConfigured();
  const baseUrl = getApiBaseUrl();
  const health = useQuery({
    queryKey: ["public-system-health", baseUrl],
    queryFn: async () => {
      const res = await fetch(`${baseUrl}/ready`);
      if (!res.ok) throw new Error(`API readiness check returned HTTP ${res.status}`);
      return res.json() as Promise<Record<string, unknown>>;
    },
    enabled: configured,
    retry: false,
  });

  return (
    <SiteLayout>
      <PageHero
        eyebrow="System Status"
        title="Platform operational status"
        intro="Real-time readiness and published maintenance notices."
      />
      <Section>
        {!configured ? (
          <EmptyNotice
            title="Status feed not connected"
            body="Configure VITE_ONECORE_API_URL to query live /ready health and maintenance advisories."
          />
        ) : health.isPending ? (
          <p className="text-sm text-muted-foreground">Checking service readiness…</p>
        ) : health.isError ? (
          <EmptyNotice title="Service check failed" body={describeApiError(health.error)} />
        ) : (
          <div className="rounded-xl border bg-card p-6">
            <div className="flex items-center gap-2 text-emerald-600">
              <Server className="size-5" />
              <span className="font-semibold">API Service Ready</span>
            </div>
            <pre className="mt-4 overflow-x-auto text-xs text-muted-foreground">
              {JSON.stringify(health.data, null, 2)}
            </pre>
          </div>
        )}
      </Section>
      <PublicSiteContentSlot sections={["status", "maintenance"]} />
    </SiteLayout>
  );
}

export function DevelopersPage() {
  usePageMeta(
    "Developers",
    "APIs, webhooks, scoped credentials and integration guides for OneCore.",
    "/developers",
  );
  return (
    <SiteLayout>
      <PageHero
        eyebrow="Developers"
        title="Build on the OneCore API & Webhook Ecosystem"
        intro="Scoped API keys, signed webhook delivery, M-Pesa/bank/eTIMS provider adapters and developer documentation."
      >
        <div className="flex flex-wrap gap-3">
          <Button variant="hero" asChild>
            <a href="/developers/login">Developer sign in</a>
          </Button>
          <Button variant="ink" asChild>
            <Link to="/docs">Read documentation</Link>
          </Button>
        </div>
      </PageHero>
      <PublicSiteContentSlot sections={["developers"]} />
    </SiteLayout>
  );
}

export function DocsPage() {
  usePageMeta("Documentation", "OneCore platform guides, API references and runbooks.", "/docs");
  return (
    <SiteLayout>
      <PageHero
        eyebrow="Documentation"
        title="OneCore Documentation Centre"
        intro="Guides for organization setup, role permissions, accounting posting, M-Pesa, KRA eTIMS and developer integrations."
      />
      <PublicSiteContentSlot sections={["docs", "faqs"]} />
      <Section>
        <div className="grid gap-4 md:grid-cols-3">
          <article className="rounded-xl border bg-card p-5">
            <h3 className="font-semibold">Identity & RBAC</h3>
            <p className="mt-2 text-sm text-muted-foreground">
              Multi-organization memberships, branch scoping, custom roles and enforced MFA.
            </p>
          </article>
          <article className="rounded-xl border bg-card p-5">
            <h3 className="font-semibold">Finance & KRA eTIMS</h3>
            <p className="mt-2 text-sm text-muted-foreground">
              Automated sub-ledger journals, bank statement matching and OSCU fiscalization.
            </p>
          </article>
          <article className="rounded-xl border bg-card p-5">
            <h3 className="font-semibold">Webhooks & API Keys</h3>
            <p className="mt-2 text-sm text-muted-foreground">
              Hashed developer credentials, rotation, revocation and HMAC-signed webhook events.
            </p>
          </article>
        </div>
      </Section>
    </SiteLayout>
  );
}

export function CompanyInfoPage({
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
  usePageMeta(title, intro, path);
  return (
    <SiteLayout>
      <PageHero eyebrow={eyebrow} title={title} intro={intro} />
      <PublicSiteContentSlot sections={[sectionKey]} />
      <Section>
        <div className="grid gap-5 md:grid-cols-3">
          <article className="rounded-xl border bg-card p-6">
            <ShieldCheck className="size-5 text-primary" />
            <h3 className="mt-3 font-semibold">Tenant Isolation</h3>
            <p className="mt-2 text-sm text-muted-foreground">
              PostgreSQL row-level security and strict branch scoping across all tenant operations.
            </p>
          </article>
          <article className="rounded-xl border bg-card p-6">
            <Lock className="size-5 text-primary" />
            <h3 className="mt-3 font-semibold">Security & Encryption</h3>
            <p className="mt-2 text-sm text-muted-foreground">
              Enforced MFA for privileged roles, encrypted credentials and immutable audit logs.
            </p>
          </article>
          <article className="rounded-xl border bg-card p-6">
            <Sparkles className="size-5 text-primary" />
            <h3 className="mt-3 font-semibold">Unified Architecture</h3>
            <p className="mt-2 text-sm text-muted-foreground">
              One cohesive identity and API platform serving every industry module cleanly.
            </p>
          </article>
        </div>
      </Section>
      <CtaBand
        title="Partner or build with OneCore"
        body="Connect with our team to discuss deployments, partnerships or career opportunities."
      />
    </SiteLayout>
  );
}

export function SearchPage() {
  usePageMeta("Search", "Search public OneCore products, solutions and documentation.", "/search");
  const [query, setQuery] = useState("");
  const q = query.trim().toLowerCase();
  const matches = q
    ? offerings.filter(
        (o) =>
          o.name.toLowerCase().includes(q) ||
          o.summary.toLowerCase().includes(q) ||
          o.category.toLowerCase().includes(q),
      )
    : offerings;

  return (
    <SiteLayout>
      <PageHero
        eyebrow="Search"
        title="Search OneCore"
        intro="Find products, modules and public platform guides."
      />
      <Section>
        <div className="mx-auto max-w-2xl">
          <div className="relative">
            <SearchIcon className="absolute left-3 top-3 size-4 text-muted-foreground" />
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search products, finance, HR, POS, SACCO..."
              className="h-10 w-full rounded-lg border bg-background pl-10 pr-4 text-sm"
            />
          </div>
          <div className="mt-6 space-y-3">
            {matches.map((item) => (
              <Link
                key={item.slug}
                to="/products/$slug"
                params={{ slug: item.slug }}
                className="block rounded-xl border bg-card p-4 transition-colors hover:bg-muted/40"
              >
                <p className="eyebrow text-primary">{item.category}</p>
                <h3 className="mt-1 font-semibold">{item.name}</h3>
                <p className="mt-1 text-sm text-muted-foreground">{item.summary}</p>
              </Link>
            ))}
          </div>
        </div>
      </Section>
    </SiteLayout>
  );
}

export function LegalDocumentRoutePage() {
  const { slug } = useParams({ from: "/legal/$slug" });
  return <PublicLegalDocumentPage slug={slug} />;
}
