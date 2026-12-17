import { useState, type FormEvent } from "react";
import { Link, useParams } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Check, Code2, FileText, Globe2, Layers, ShieldCheck } from "lucide-react";
import hero from "@/assets/hero-infrastructure.jpg";
import { Button } from "@/components/ui/button";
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
import { PublicAiLauncher } from "@/components/site/PublicAiLauncher";
import { PublicLegalDocumentPage } from "@/components/site/PublicLegalDocumentPage";
import { Field, TextareaField } from "@/components/site/Field";
import { api, describeApiError, isApiConfigured, publicApiRequest } from "@/lib/api";
import { companyNav, getOffering, offerings, primaryNav } from "@/lib/site";
import { toast } from "sonner";

export function HomePage() {
  return (
    <SiteLayout>
      <section className="surface-ink relative overflow-hidden border-b border-ink-border">
        <div className="grid-lines pointer-events-none absolute inset-0 opacity-35" />
        <div className="container-page relative grid items-center gap-10 py-14 md:py-20 lg:grid-cols-[1.1fr_0.9fr]">
          <div>
            <p className="eyebrow animate-rise text-primary">OneCore Digital Hub</p>
            <h1 className="animate-rise mt-4 text-4xl font-semibold leading-[1.08] tracking-tight md:text-5xl lg:text-6xl">
              One Platform. Every Organization. Anywhere.
            </h1>
            <p className="animate-rise mt-5 max-w-2xl text-base text-ink-muted md:text-lg">
              Connected business, industry, finance, operations and governance software on one
              unified identity, permission and accounting foundation.
            </p>
            <div className="animate-rise mt-8 flex flex-wrap gap-3">
              <Button variant="hero" size="lg" asChild>
                <Link to="/register">
                  Get Started <ArrowRight />
                </Link>
              </Button>
              <Button variant="ink" size="lg" asChild>
                <Link to="/products">Explore products</Link>
              </Button>
            </div>
          </div>
          <div className="relative overflow-hidden rounded-2xl border border-ink-border bg-ink-raised shadow-2xl">
            <img
              src={hero}
              alt="OneCore connected enterprise infrastructure"
              width={1600}
              height={1104}
              className="h-72 w-full object-cover opacity-90 sm:h-80 lg:h-96"
            />
          </div>
        </div>
      </section>

      <Section
        eyebrow="Platform systems"
        title="One cohesive ecosystem, role-driven for every team"
        intro="Enable only the capabilities your organization needs. Every module shares one identity, organization, branch, document and ledger model."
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
              <div className="mt-5">
                <Button variant="outline" size="sm" asChild>
                  <Link to="/products/$slug" params={{ slug: item.slug }}>
                    Explore <ArrowRight />
                  </Link>
                </Button>
              </div>
            </article>
          ))}
        </div>
      </Section>

      <PublicSiteContentSlot sections={["homepage", "testimonials", "awards"]} />

      <Section
        eyebrow="Architecture"
        title="Built for multi-tenant isolation and regulated workflows"
      >
        <div className="grid gap-5 md:grid-cols-3">
          <article className="rounded-xl border bg-card p-6">
            <ShieldCheck className="size-6 text-primary" />
            <h3 className="mt-4 font-semibold">Tenant & branch isolation</h3>
            <p className="mt-2 text-sm text-muted-foreground">
              Server-enforced RBAC, MFA, organization boundaries and immutable audit trails across
              every operation.
            </p>
          </article>
          <article className="rounded-xl border bg-card p-6">
            <Layers className="size-6 text-primary" />
            <h3 className="mt-4 font-semibold">Cross-module workflows</h3>
            <p className="mt-2 text-sm text-muted-foreground">
              POS sales, procurement receipts, payroll runs, school fees and clinical billing flow
              directly into accounting.
            </p>
          </article>
          <article className="rounded-xl border bg-card p-6">
            <Globe2 className="size-6 text-primary" />
            <h3 className="mt-4 font-semibold">Verified custom domains</h3>
            <p className="mt-2 text-sm text-muted-foreground">
              Organizations can attach verified custom hostnames while keeping one shared security
              and API backbone.
            </p>
          </article>
        </div>
      </Section>

      <CtaBand
        title="Ready to unify your organization on OneCore?"
        body="Create your organization account or speak with our team about tailored deployment and integrations."
      />
      <PublicAiLauncher />
    </SiteLayout>
  );
}

export function ProductsPage() {
  const configured = isApiConfigured();
  const query = useQuery({
    queryKey: ["public-products"],
    queryFn: api.publicProducts,
    enabled: configured,
    retry: false,
  });

  return (
    <SiteLayout>
      <PageHero
        eyebrow="Product Catalogue"
        title="Published OneCore products"
        intro="Browse the live published product catalogue from the OneCore API."
      />
      <Section>
        <PublicCatalogueState
          configured={configured}
          loading={configured && query.isPending}
          error={query.error}
          products={query.data}
          onRetry={() => void query.refetch()}
        />
      </Section>
    </SiteLayout>
  );
}

export function ProductDetailPage() {
  const { slug } = useParams({ strict: false }) as { slug?: string };
  const offering = slug ? getOffering(slug) : undefined;

  return (
    <SiteLayout>
      <PageHero
        eyebrow={offering?.category ?? "Product"}
        title={offering?.name ?? "Product details"}
        intro={
          offering?.description ??
          "Explore how this OneCore capability integrates across finance, operations and governance."
        }
      />
      <Section>
        {offering ? (
          <div className="grid gap-6 lg:grid-cols-[1.2fr_0.8fr]">
            <article className="rounded-xl border bg-card p-6 shadow-elevated">
              <h2 className="text-xl font-semibold">Core capabilities</h2>
              <ul className="mt-4 space-y-3">
                {offering.capabilities.map((cap) => (
                  <li key={cap} className="flex items-start gap-2.5 text-sm">
                    <Check className="mt-0.5 size-4 shrink-0 text-primary" />
                    <span>{cap}</span>
                  </li>
                ))}
              </ul>
            </article>
            <aside className="rounded-xl border bg-card p-6 shadow-elevated">
              <h3 className="font-semibold">Get started</h3>
              <p className="mt-2 text-sm text-muted-foreground">
                Provision your organization or request a tailored walkthrough with our solutions
                team.
              </p>
              <div className="mt-5 flex flex-wrap gap-2">
                <Button asChild>
                  <Link to="/register">Register organization</Link>
                </Button>
                <Button variant="outline" asChild>
                  <Link to="/support">Contact support</Link>
                </Button>
              </div>
            </aside>
          </div>
        ) : (
          <EmptyNotice
            title="Product overview not found"
            body="Select a published product from the OneCore catalogue."
            action={
              <Button asChild>
                <Link to="/products">View all products</Link>
              </Button>
            }
          />
        )}
      </Section>
    </SiteLayout>
  );
}

export function SolutionsPage() {
  const configured = isApiConfigured();
  const query = useQuery({
    queryKey: ["public-solutions"],
    queryFn: api.publicSolutions,
    enabled: configured,
    retry: false,
  });

  return (
    <SiteLayout>
      <PageHero
        eyebrow="Industry Solutions"
        title="Integrated solutions for every sector"
        intro="Purpose-built workflows for retail, schools, healthcare, SACCOs, hospitality, property and services."
      />
      <Section>
        {!configured ? (
          <ApiPendingNotice feature="Live solution catalogue" />
        ) : query.isPending ? (
          <p className="text-sm text-muted-foreground">Loading published solutions…</p>
        ) : query.isError ? (
          <EmptyNotice
            title="Could not load solution catalogue"
            body={describeApiError(query.error)}
          />
        ) : (
          <div className="grid gap-5 md:grid-cols-2 lg:grid-cols-3">
            {(query.data ?? []).map((item, idx) => (
              <article key={String(item.key ?? idx)} className="rounded-xl border bg-card p-6">
                <h3 className="text-lg font-semibold">{String(item.name ?? "Solution")}</h3>
                <p className="mt-2 text-sm text-muted-foreground">
                  {String(item.description ?? "")}
                </p>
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
  const configured = isApiConfigured();
  const plansQuery = useQuery({
    queryKey: ["public-registration-plans"],
    queryFn: () => publicApiRequest<Record<string, unknown>>("/auth/registration-plans"),
    enabled: configured,
    retry: false,
  });

  return (
    <SiteLayout>
      <PageHero
        eyebrow="Pricing & Licensing"
        title="Transparent plans published by OneCore"
        intro="Starter, custom solution and enterprise packages billed in KES or agreed enterprise currency."
      />
      <Section>
        {!configured ? (
          <EmptyNotice
            title="Pricing catalogue is not connected"
            body="Connect VITE_ONECORE_API_URL to fetch live subscription plans and module pricing from the OneCore billing engine."
          />
        ) : plansQuery.isPending ? (
          <p className="text-sm text-muted-foreground">Loading current subscription plans…</p>
        ) : plansQuery.isError ? (
          <EmptyNotice title="Pricing unavailable" body={describeApiError(plansQuery.error)} />
        ) : (
          <pre className="overflow-x-auto rounded-xl border bg-card p-6 text-xs">
            {JSON.stringify(plansQuery.data, null, 2)}
          </pre>
        )}
      </Section>
    </SiteLayout>
  );
}

export function DevelopersPage() {
  return (
    <SiteLayout>
      <PageHero
        eyebrow="OneCore Connect"
        title="Developer portal & API ecosystem"
        intro="Scoped API keys, signed webhooks, sandbox verification and statutory connectors."
      />
      <Section>
        <div className="grid gap-6 md:grid-cols-2">
          <article className="rounded-xl border bg-card p-6">
            <Code2 className="size-6 text-primary" />
            <h2 className="mt-4 text-xl font-semibold">REST APIs & Webhooks</h2>
            <p className="mt-2 text-sm text-muted-foreground">
              Authenticate with scoped organization API credentials under <code>/api/v1/*</code> and
              receive HMAC-signed webhook deliveries with retry tracking.
            </p>
            <div className="mt-5 flex gap-2">
              <Button asChild>
                <Link to="/docs">Read documentation</Link>
              </Button>
              <Button variant="outline" asChild>
                <Link to="/login">Sign in to manage keys</Link>
              </Button>
            </div>
          </article>
          <article className="rounded-xl border bg-card p-6">
            <FileText className="size-6 text-primary" />
            <h2 className="mt-4 text-xl font-semibold">External Integrations</h2>
            <p className="mt-2 text-sm text-muted-foreground">
              Governed adapters for M-Pesa Daraja, KRA eTIMS, SHA, bank statement feeds, SMS, email
              and WhatsApp Cloud.
            </p>
          </article>
        </div>
      </Section>
    </SiteLayout>
  );
}

export function DocsPage() {
  return (
    <SiteLayout>
      <PageHero
        eyebrow="Documentation Centre"
        title="Platform guides & integration references"
        intro="Architecture, security, onboarding and API guides for organizations and developers."
      />
      <Section>
        <PublicSiteContentSlot sections={["docs", "faqs"]} />
        <div className="grid gap-4 md:grid-cols-3">
          {offerings.map((item) => (
            <article key={item.slug} className="rounded-xl border bg-card p-5">
              <h3 className="font-semibold">{item.name}</h3>
              <p className="mt-2 text-sm text-muted-foreground">{item.summary}</p>
            </article>
          ))}
        </div>
      </Section>
    </SiteLayout>
  );
}

export function SupportPage() {
  const configured = isApiConfigured();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [subject, setSubject] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (!configured) return;
    setBusy(true);
    try {
      await publicApiRequest("/support/public/tickets", {
        method: "POST",
        body: {
          contact_name: name.trim(),
          contact_email: email.trim(),
          subject: subject.trim(),
          description: message.trim(),
          category: "general",
        },
      });
      toast.success("Support ticket submitted. Check your email for verification.");
      setName("");
      setEmail("");
      setSubject("");
      setMessage("");
    } catch (error) {
      toast.error(describeApiError(error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <SiteLayout>
      <PageHero
        eyebrow="Support Centre"
        title="How can we help your organization?"
        intro="Submit a support request or verify an existing case."
      />
      <Section>
        <div className="mx-auto max-w-2xl space-y-6">
          {!configured && <ApiPendingNotice feature="Public support submission" />}
          <form onSubmit={onSubmit} className="space-y-4 rounded-xl border bg-card p-6">
            <Field
              id="support-name"
              label="Full name"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
            <Field
              id="support-email"
              label="Email address"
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
              label="Details"
              rows={5}
              required
              value={message}
              onChange={(e) => setMessage(e.target.value)}
            />
            <Button type="submit" disabled={!configured || busy}>
              {busy ? "Submitting…" : "Submit ticket"}
            </Button>
          </form>
        </div>
      </Section>
    </SiteLayout>
  );
}

export function StatusPage() {
  const configured = isApiConfigured();
  const statusQuery = useQuery({
    queryKey: ["public-system-status"],
    queryFn: () => publicApiRequest<Record<string, unknown>>("/public-site/status"),
    enabled: configured,
    retry: false,
  });

  return (
    <SiteLayout>
      <PageHero
        eyebrow="System Status"
        title="Platform operational status"
        intro="Live service availability, scheduled maintenance and incident notices."
      />
      <Section>
        {!configured ? (
          <EmptyNotice
            title="Status feed is not connected"
            body="Configure VITE_ONECORE_API_URL to display live service health and maintenance updates."
          />
        ) : statusQuery.isPending ? (
          <p className="text-sm text-muted-foreground">Checking service status…</p>
        ) : statusQuery.isError ? (
          <EmptyNotice title="Status feed unavailable" body={describeApiError(statusQuery.error)} />
        ) : (
          <pre className="overflow-x-auto rounded-xl border bg-card p-6 text-xs">
            {JSON.stringify(statusQuery.data, null, 2)}
          </pre>
        )}
      </Section>
    </SiteLayout>
  );
}

export function SimpleInfoPage({
  eyebrow,
  title,
  intro,
  sections,
}: {
  eyebrow: string;
  title: string;
  intro: string;
  sections: string[];
}) {
  return (
    <SiteLayout>
      <PageHero eyebrow={eyebrow} title={title} intro={intro} />
      <PublicSiteContentSlot sections={sections} />
      <Section>
        <EmptyNotice
          title={`${title} directory`}
          body="Published announcements and updates appear here once connected to the OneCore CMS."
        />
      </Section>
    </SiteLayout>
  );
}

export function SearchPage() {
  const [q, setQ] = useState("");
  const term = q.trim().toLowerCase();
  const items = [
    ...offerings.map((o) => ({ title: o.name, detail: o.summary, to: `/products/${o.slug}` })),
    ...primaryNav.map((n) => ({ title: n.label, detail: "Platform section", to: n.to })),
    ...companyNav.map((n) => ({ title: n.label, detail: n.description ?? "", to: n.to })),
  ].filter(
    (item) =>
      !term || item.title.toLowerCase().includes(term) || item.detail.toLowerCase().includes(term),
  );

  return (
    <SiteLayout>
      <PageHero
        eyebrow="Search"
        title="Search OneCore"
        intro="Find products, documentation, solutions and company resources."
      />
      <Section>
        <div className="mx-auto max-w-3xl space-y-6">
          <Field
            id="site-search"
            label="Search public resources"
            placeholder="Type a product, solution or topic…"
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
          <div className="grid gap-3">
            {items.map((item) => (
              <a
                key={item.to + item.title}
                href={item.to}
                className="rounded-xl border bg-card p-4 transition hover:border-primary"
              >
                <p className="font-semibold">{item.title}</p>
                <p className="mt-1 text-sm text-muted-foreground">{item.detail}</p>
              </a>
            ))}
          </div>
        </div>
      </Section>
    </SiteLayout>
  );
}

export function LegalRoutePage({ fixedSlug }: { fixedSlug?: string }) {
  const { slug } = useParams({ strict: false }) as { slug?: string };
  return <PublicLegalDocumentPage slug={fixedSlug ?? slug ?? "terms"} />;
}
