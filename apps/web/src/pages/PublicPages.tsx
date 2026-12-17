import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Link, useParams } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  Building2,
  Check,
  Code2,
  FileText,
  Layers,
  Lock,
  RefreshCw,
  Search as SearchIcon,
  Server,
  ShieldCheck,
} from "lucide-react";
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
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import heroImage from "@/assets/hero-infrastructure.jpg";
import { describeApiError, isApiConfigured, publicApiRequest, type PublicProduct } from "@/lib/api";
import { companyNav, getOffering, offerings, pageHead, primaryNav } from "@/lib/site";
import { toast } from "sonner";

function useDocumentHead({
  title,
  description,
  path,
}: {
  title: string;
  description: string;
  path: string;
}) {
  useEffect(() => {
    const meta = pageHead({ title, description, path });
    document.title = meta.title;
    const desc = document.querySelector('meta[name="description"]') as HTMLMetaElement | null;
    if (desc) desc.content = meta.description;
  }, [title, description, path]);
}

export function HomePage() {
  useDocumentHead({
    title: "One Platform. Every Organization. Anywhere.",
    description:
      "Connected business, industry, finance, operations and governance software on one unified platform.",
    path: "/",
  });
  const configured = isApiConfigured();
  const products = useQuery({
    queryKey: ["public-products"],
    queryFn: () => publicApiRequest<PublicProduct[]>("/catalog/products"),
    enabled: configured,
    retry: false,
    staleTime: 60_000,
  });

  return (
    <SiteLayout>
      <section className="surface-ink relative overflow-hidden border-b border-ink-border">
        <div className="grid-lines pointer-events-none absolute inset-0 opacity-40 [mask-image:linear-gradient(to_bottom,black,transparent)]" />
        <div className="container-page relative grid items-center gap-10 py-14 md:py-20 lg:grid-cols-12">
          <div className="lg:col-span-7">
            <p className="eyebrow animate-rise text-primary">OneCore Digital Hub</p>
            <h1 className="animate-rise mt-4 text-4xl font-semibold leading-[1.06] tracking-tight sm:text-5xl lg:text-6xl">
              One Platform. Every Organization. Anywhere.
            </h1>
            <p className="animate-rise mt-5 max-w-2xl text-base text-ink-muted md:text-lg">
              Connected business, industry, finance, operations and governance software on one
              canonical domain — with shared identity, role-driven workspaces and verifiable audit
              controls.
            </p>
            <div className="animate-rise mt-8 flex flex-wrap gap-3">
              <Button variant="hero" size="lg" asChild>
                <Link to="/register">
                  Get Started <ArrowRight />
                </Link>
              </Button>
              <Button variant="ink" size="lg" asChild>
                <Link to="/solutions">Explore solutions</Link>
              </Button>
            </div>
          </div>
          <div className="lg:col-span-5">
            <div className="relative overflow-hidden rounded-2xl border border-ink-border bg-ink-raised shadow-2xl">
              <img
                src={heroImage}
                alt="OneCore platform infrastructure"
                className="aspect-[4/3] w-full object-cover opacity-85"
              />
              <div className="border-t border-ink-border p-4 text-xs text-ink-muted">
                Shared identity · Multi-tenant RLS isolation · Automated accounting & statutory
                workflows
              </div>
            </div>
          </div>
        </div>
      </section>

      <Section
        eyebrow="Unified ecosystem"
        title="One cohesive operating system for every domain"
        intro="Organizations sign in once and access only the modules entitled by their subscription and authorized by their role and branch."
      >
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {offerings.map((item) => (
            <article
              key={item.slug}
              className="flex flex-col rounded-xl border bg-card p-6 shadow-elevated"
            >
              <p className="eyebrow text-primary">{item.category}</p>
              <h3 className="mt-2 text-lg font-semibold">{item.name}</h3>
              <p className="mt-2 flex-1 text-sm leading-6 text-muted-foreground">{item.summary}</p>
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

      <Section
        eyebrow="Published catalogue"
        title="Live platform products"
        intro="Products below are fetched directly from the OneCore public catalogue API."
      >
        <PublicCatalogueState
          configured={configured}
          loading={products.isPending}
          error={products.error}
          products={products.data}
          onRetry={() => void products.refetch()}
        />
      </Section>

      <PublicSiteContentSlot sections={["homepage", "testimonials", "awards"]} />

      <CtaBand
        title="Ready to unify your organization?"
        body="Provision your tenant workspace with role-based permissions, branch isolation, and integrated finance from day one."
      />
      <PublicAiLauncher />
    </SiteLayout>
  );
}

export function ProductsPage() {
  useDocumentHead({
    title: "Products",
    description: "Published OneCore products and business modules.",
    path: "/products",
  });
  const configured = isApiConfigured();
  const products = useQuery({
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
        title="Modular systems on one shared core"
        intro="Explore active OneCore products published from the live platform catalogue."
      />
      <Section>
        <PublicCatalogueState
          configured={configured}
          loading={products.isPending}
          error={products.error}
          products={products.data}
          onRetry={() => void products.refetch()}
        />
      </Section>
      <Section
        eyebrow="Domain capabilities"
        title="Core OneCore modules"
        intro="Every domain shares one identity, document centre, approval engine and accounting general ledger."
      >
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {offerings.map((item) => (
            <article key={item.slug} className="rounded-xl border bg-card p-6 shadow-elevated">
              <p className="eyebrow text-primary">{item.category}</p>
              <h3 className="mt-2 text-lg font-semibold">{item.name}</h3>
              <p className="mt-2 text-sm text-muted-foreground">{item.description}</p>
              <Button variant="outline" size="sm" className="mt-5" asChild>
                <Link to="/products/$slug" params={{ slug: item.slug }}>
                  View details <ArrowRight />
                </Link>
              </Button>
            </article>
          ))}
        </div>
      </Section>
      <PublicSiteContentSlot sections={["products"]} />
    </SiteLayout>
  );
}

export function ProductDetailPage() {
  const { slug } = useParams({ from: "/products/$slug" });
  const offering = getOffering(slug);
  useDocumentHead({
    title: offering?.name ?? "Product Details",
    description: offering?.summary ?? "OneCore product capability details.",
    path: `/products/${slug}`,
  });

  return (
    <SiteLayout>
      <PageHero
        eyebrow={offering?.category ?? "Product"}
        title={offering?.name ?? slug.replaceAll("-", " ")}
        intro={
          offering?.description ??
          "Explore how this OneCore capability integrates with shared identity, approvals and finance."
        }
      >
        <div className="flex flex-wrap gap-3">
          <Button variant="hero" asChild>
            <Link to="/register">
              Register organization <ArrowRight />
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
                {offering.features.map((feature) => (
                  <li key={feature} className="flex items-start gap-2.5 text-sm">
                    <Check className="mt-0.5 size-4 shrink-0 text-primary" />
                    <span>{feature}</span>
                  </li>
                ))}
              </ul>
            </div>
            <div className="rounded-xl border bg-card p-6 shadow-elevated">
              <h2 className="text-xl font-semibold">Unified architecture</h2>
              <p className="mt-3 text-sm leading-6 text-muted-foreground">
                This module runs inside the same tenant-isolated workspace as CRM, HR, inventory,
                billing and general ledger accounting — no separate logins or brittle data syncs.
              </p>
              <div className="mt-6">
                <Button variant="outline" asChild>
                  <Link to="/support">Request a walkthrough</Link>
                </Button>
              </div>
            </div>
          </div>
        ) : (
          <EmptyNotice
            title="Product overview not found locally"
            body="Check the live product catalogue or contact our support team for information on this module."
            action={
              <Button asChild>
                <Link to="/products">Return to products</Link>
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
};

export function SolutionsPage() {
  useDocumentHead({
    title: "Solutions",
    description: "Integrated OneCore business and industry operating solutions.",
    path: "/solutions",
  });
  const configured = isApiConfigured();
  const solutions = useQuery({
    queryKey: ["public-solutions"],
    queryFn: () => publicApiRequest<SolutionCategory[]>("/catalog/solutions"),
    enabled: configured,
    retry: false,
    staleTime: 60_000,
  });

  return (
    <SiteLayout>
      <PageHero
        eyebrow="Solutions"
        title="Integrated business systems built for real workflows"
        intro="From retail and distribution to schools, hospitals and SACCOs — every industry workflow connects directly to core accounting and governance."
      />
      <Section>
        {!configured ? (
          <EmptyNotice
            title="Solutions catalogue is not connected"
            body="Configure VITE_ONECORE_API_URL to load live solution categories from the OneCore backend."
          />
        ) : solutions.isPending ? (
          <p className="text-sm text-muted-foreground">Loading live solution categories…</p>
        ) : solutions.isError ? (
          <EmptyNotice
            title="Could not load solution categories"
            body={describeApiError(solutions.error)}
            action={
              <Button variant="outline" onClick={() => void solutions.refetch()}>
                <RefreshCw className="mr-2 size-4" /> Retry
              </Button>
            }
          />
        ) : !solutions.data?.length ? (
          <EmptyNotice
            title="No solution categories published yet"
            body="Active solution categories will appear here once published by the platform team."
          />
        ) : (
          <div className="grid gap-5 md:grid-cols-2 lg:grid-cols-3">
            {solutions.data.map((item) => (
              <article key={item.key} className="rounded-xl border bg-card p-6 shadow-elevated">
                <div className="flex items-start justify-between gap-2">
                  <h2 className="text-lg font-semibold">{item.name}</h2>
                  <span className="rounded-full border px-2.5 py-0.5 text-xs capitalize text-muted-foreground">
                    {item.availability.replaceAll("_", " ")}
                  </span>
                </div>
                <p className="mt-3 text-sm text-muted-foreground">{item.description}</p>
                {item.workflow && (
                  <p className="mt-3 text-xs text-muted-foreground">Workflow: {item.workflow}</p>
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
    name?: string;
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
  useDocumentHead({
    title: "Pricing",
    description: "Transparent OneCore subscription plans and solution pricing.",
    path: "/pricing",
  });
  const configured = isApiConfigured();
  const options = useQuery({
    queryKey: ["public-registration-options"],
    queryFn: () => publicApiRequest<RegistrationOptions>("/catalog/registration-options"),
    enabled: configured,
    retry: false,
    staleTime: 60_000,
  });

  return (
    <SiteLayout>
      <PageHero
        eyebrow="Pricing"
        title="Transparent, modular subscription pricing"
        intro="Live pricing and eligible packages are served directly from the OneCore commercial catalogue."
      />
      <Section>
        {!configured ? (
          <EmptyNotice
            title="Pricing catalogue is not connected"
            body="Configure VITE_ONECORE_API_URL to fetch active plans and KES pricing from the OneCore API. Sample prices are never substituted."
          />
        ) : options.isPending ? (
          <p className="text-sm text-muted-foreground">Loading live pricing…</p>
        ) : options.isError ? (
          <EmptyNotice
            title="Could not load pricing"
            body={describeApiError(options.error)}
            action={
              <Button variant="outline" onClick={() => void options.refetch()}>
                <RefreshCw className="mr-2 size-4" /> Retry
              </Button>
            }
          />
        ) : (
          <div className="space-y-8">
            <div className="grid gap-5 md:grid-cols-3">
              {(options.data?.plans ?? []).map((plan, idx) => (
                <article
                  key={plan.code ?? idx}
                  className="flex flex-col rounded-xl border bg-card p-6 shadow-elevated"
                >
                  <h2 className="text-xl font-semibold">{plan.name ?? plan.code ?? "Plan"}</h2>
                  {plan.description && (
                    <p className="mt-2 flex-1 text-sm text-muted-foreground">{plan.description}</p>
                  )}
                  <p className="mt-5 text-2xl font-semibold">
                    {plan.currency ?? "KES"} {plan.monthly_amount ?? "—"}
                    <span className="text-sm font-normal text-muted-foreground"> / month</span>
                  </p>
                  {plan.annual_amount && (
                    <p className="mt-1 text-xs text-muted-foreground">
                      {plan.currency ?? "KES"} {plan.annual_amount} billed annually
                    </p>
                  )}
                  <Button className="mt-6" asChild>
                    <Link to="/register">Select plan</Link>
                  </Button>
                </article>
              ))}
            </div>
            {!(options.data?.plans ?? []).length && (
              <EmptyNotice
                title="No commercial plans published yet"
                body="Contact sales or check back once subscription packages are published."
              />
            )}
          </div>
        )}
      </Section>
    </SiteLayout>
  );
}

export function SearchPage() {
  useDocumentHead({
    title: "Search",
    description: "Search public OneCore products, documentation and pages.",
    path: "/search",
  });
  const [query, setQuery] = useState("");
  const entries = useMemo(() => {
    const publicPages = [
      ...primaryNav.map((item) => ({
        title: item.label,
        description: "Public OneCore section",
        to: item.to as string,
      })),
      ...companyNav.map((item) => ({
        title: item.label,
        description: item.description ?? "",
        to: item.to as string,
      })),
      ...offerings.map((item) => ({
        title: item.name,
        description: item.summary,
        to: `/products/${item.slug}`,
      })),
    ];
    const q = query.trim().toLowerCase();
    if (!q) return publicPages;
    return publicPages.filter(
      (item) => item.title.toLowerCase().includes(q) || item.description.toLowerCase().includes(q),
    );
  }, [query]);

  return (
    <SiteLayout>
      <PageHero
        eyebrow="Search"
        title="Search OneCore"
        intro="Find public product capabilities, documentation, trust resources and support pages."
      />
      <Section>
        <div className="mx-auto max-w-2xl">
          <div className="relative">
            <SearchIcon className="pointer-events-none absolute top-3 left-3 size-4 text-muted-foreground" />
            <Input
              aria-label="Search public pages"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search products, solutions, security, support…"
              className="pl-10"
            />
          </div>
          <div className="mt-6 space-y-3">
            {entries.map((item) => (
              <Link
                key={item.to + item.title}
                to={item.to as "/"}
                className="block rounded-xl border bg-card p-4 transition-colors hover:bg-muted/50"
              >
                <p className="font-semibold">{item.title}</p>
                <p className="mt-1 text-sm text-muted-foreground">{item.description}</p>
              </Link>
            ))}
            {!entries.length && (
              <p className="text-sm text-muted-foreground">No matching public pages found.</p>
            )}
          </div>
        </div>
      </Section>
    </SiteLayout>
  );
}

export function SupportPage() {
  useDocumentHead({
    title: "Support Centre",
    description: "Contact OneCore support or submit a public support request.",
    path: "/support",
  });
  const configured = isApiConfigured();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [subject, setSubject] = useState("");
  const [category, setCategory] = useState("general");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [ticketNumber, setTicketNumber] = useState<string | null>(null);

  async function submitTicket(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    try {
      const result = await publicApiRequest<{ ticket_number?: string }>("/support/public/tickets", {
        method: "POST",
        body: {
          contact_name: name.trim(),
          contact_email: email.trim(),
          subject: subject.trim(),
          category,
          description: message.trim(),
        },
      });
      setTicketNumber(result.ticket_number ?? "Submitted");
      toast.success("Support request submitted");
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
        title="How can we help?"
        intro="Reach OneCore support engineers for onboarding, integration guidance or account assistance."
      />
      <Section>
        <div className="mx-auto max-w-2xl space-y-6">
          {!configured && <ApiPendingNotice feature="Public support ticket submission" />}
          {ticketNumber ? (
            <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/5 p-6">
              <h2 className="text-lg font-semibold">Support request received</h2>
              <p className="mt-2 text-sm text-muted-foreground">
                Reference: <span className="font-mono font-semibold">{ticketNumber}</span>
              </p>
              <Button className="mt-4" variant="outline" onClick={() => setTicketNumber(null)}>
                Submit another request
              </Button>
            </div>
          ) : (
            <form
              onSubmit={submitTicket}
              className="space-y-4 rounded-xl border bg-card p-6 shadow-elevated"
            >
              <h2 className="text-xl font-semibold">Open a support ticket</h2>
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <Label htmlFor="support-name">Full name</Label>
                  <Input
                    id="support-name"
                    required
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="support-email">Work email</Label>
                  <Input
                    id="support-email"
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                  />
                </div>
              </div>
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <Label htmlFor="support-subject">Subject</Label>
                  <Input
                    id="support-subject"
                    required
                    minLength={3}
                    value={subject}
                    onChange={(e) => setSubject(e.target.value)}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="support-category">Category</Label>
                  <select
                    id="support-category"
                    value={category}
                    onChange={(e) => setCategory(e.target.value)}
                    className="h-10 w-full rounded-md border bg-background px-3 text-sm"
                  >
                    <option value="general">General inquiry</option>
                    <option value="technical">Technical support</option>
                    <option value="billing">Billing & subscriptions</option>
                    <option value="integration">Integrations</option>
                    <option value="security">Security</option>
                  </select>
                </div>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="support-message">Details</Label>
                <Textarea
                  id="support-message"
                  required
                  minLength={10}
                  rows={5}
                  value={message}
                  onChange={(e) => setMessage(e.target.value)}
                />
              </div>
              <Button type="submit" disabled={!configured || busy}>
                {busy ? "Submitting…" : "Submit ticket"}
              </Button>
            </form>
          )}
        </div>
      </Section>
    </SiteLayout>
  );
}

export function StatusPage() {
  useDocumentHead({
    title: "System Status",
    description: "OneCore public service status and scheduled maintenance feed.",
    path: "/status",
  });
  const configured = isApiConfigured();
  const statusQuery = useQuery({
    queryKey: ["public-status"],
    queryFn: () =>
      publicApiRequest<{ status?: string; services?: Array<{ name: string; status: string }> }>(
        "/status",
      ),
    enabled: configured,
    retry: false,
  });

  return (
    <SiteLayout>
      <PageHero
        eyebrow="System Status"
        title="Platform operational status"
        intro="Live service availability and scheduled maintenance windows reported by the OneCore API."
      />
      <Section>
        {!configured ? (
          <EmptyNotice
            title="Status feed is not connected"
            body="Configure VITE_ONECORE_API_URL to inspect live OneCore API health and maintenance notices."
          />
        ) : statusQuery.isPending ? (
          <p className="text-sm text-muted-foreground">Checking live status…</p>
        ) : statusQuery.isError ? (
          <EmptyNotice
            title="Unable to reach status endpoint"
            body={describeApiError(statusQuery.error)}
            action={
              <Button variant="outline" onClick={() => void statusQuery.refetch()}>
                <RefreshCw className="mr-2 size-4" /> Retry
              </Button>
            }
          />
        ) : (
          <div className="space-y-4">
            <div className="flex items-center gap-3 rounded-xl border bg-card p-5">
              <Server className="size-5 text-primary" />
              <div>
                <p className="font-semibold">
                  Overall status: {statusQuery.data?.status ?? "Operational"}
                </p>
                <p className="text-xs text-muted-foreground">Reported directly by OneCore API</p>
              </div>
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              {(statusQuery.data?.services ?? []).map((svc) => (
                <div
                  key={svc.name}
                  className="flex items-center justify-between rounded-lg border bg-card p-4"
                >
                  <span className="font-medium">{svc.name}</span>
                  <span className="text-xs capitalize text-muted-foreground">{svc.status}</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </Section>
      <PublicSiteContentSlot sections={["status", "maintenance"]} />
    </SiteLayout>
  );
}

export function DevelopersPage() {
  useDocumentHead({
    title: "Developers",
    description: "OneCore API keys, scoped credentials, webhooks and integration docs.",
    path: "/developers",
  });
  return (
    <SiteLayout>
      <PageHero
        eyebrow="Developers"
        title="Build on the OneCore API"
        intro="Scoped organization API keys, signed webhook deliveries, and modular REST contracts under /api/v1."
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
      <Section>
        <div className="grid gap-5 md:grid-cols-3">
          <article className="rounded-xl border bg-card p-6 shadow-elevated">
            <Code2 className="size-5 text-primary" />
            <h2 className="mt-3 text-lg font-semibold">Scoped API keys</h2>
            <p className="mt-2 text-sm text-muted-foreground">
              Hashed credentials with organization/branch scoping, rotation, and explicit approval
              workflows.
            </p>
          </article>
          <article className="rounded-xl border bg-card p-6 shadow-elevated">
            <Layers className="size-5 text-primary" />
            <h2 className="mt-3 text-lg font-semibold">Signed webhooks</h2>
            <p className="mt-2 text-sm text-muted-foreground">
              Reliable outbound event delivery with signature verification, retry backoff and
              delivery logs.
            </p>
          </article>
          <article className="rounded-xl border bg-card p-6 shadow-elevated">
            <ShieldCheck className="size-5 text-primary" />
            <h2 className="mt-3 text-lg font-semibold">Tenant-enforced boundaries</h2>
            <p className="mt-2 text-sm text-muted-foreground">
              PostgreSQL Row-Level Security and server-side RBAC enforce every API call.
            </p>
          </article>
        </div>
      </Section>
      <PublicSiteContentSlot sections={["developers"]} />
    </SiteLayout>
  );
}

export function DocsPage() {
  useDocumentHead({
    title: "Documentation",
    description: "OneCore platform guides, module references and API documentation.",
    path: "/docs",
  });
  return (
    <SiteLayout>
      <PageHero
        eyebrow="Documentation"
        title="Platform guides & integration references"
        intro="Learn how identity, tenancy, accounting posting, M-Pesa, KRA eTIMS and industry modules work together."
      />
      <Section>
        <div className="grid gap-5 md:grid-cols-2">
          {offerings.map((item) => (
            <article key={item.slug} className="rounded-xl border bg-card p-6 shadow-elevated">
              <div className="flex items-center gap-2 text-primary">
                <FileText className="size-4" />
                <span className="eyebrow">{item.category}</span>
              </div>
              <h2 className="mt-2 text-lg font-semibold">{item.name}</h2>
              <p className="mt-2 text-sm text-muted-foreground">{item.description}</p>
            </article>
          ))}
        </div>
      </Section>
      <PublicSiteContentSlot sections={["docs", "faqs"]} />
    </SiteLayout>
  );
}

export function TrustPage() {
  useDocumentHead({
    title: "Trust & Security",
    description: "OneCore security architecture, tenant isolation, encryption and compliance.",
    path: "/trust",
  });
  return (
    <SiteLayout>
      <PageHero
        eyebrow="Trust & Security"
        title="Enterprise security by architecture"
        intro="PostgreSQL Row-Level Security, mandatory MFA for privileged roles, encrypted PHI/KYC fields and immutable audit logs."
      />
      <Section>
        <div className="grid gap-5 md:grid-cols-3">
          {[
            {
              icon: Lock,
              title: "Strict tenant & branch RLS",
              body: "Every tenant-owned database table enforces forced Row-Level Security bound to verified organization and branch context.",
            },
            {
              icon: ShieldCheck,
              title: "MFA & session governance",
              body: "Privileged roles and MFA-enabled organizations verify TOTP challenges and support revocable user sessions.",
            },
            {
              icon: Building2,
              title: "Immutable audit trail",
              body: "Financial, administrative and security actions append tamper-resistant records with actor and timestamp evidence.",
            },
          ].map((card) => (
            <article key={card.title} className="rounded-xl border bg-card p-6 shadow-elevated">
              <card.icon className="size-5 text-primary" />
              <h2 className="mt-3 text-lg font-semibold">{card.title}</h2>
              <p className="mt-2 text-sm text-muted-foreground">{card.body}</p>
            </article>
          ))}
        </div>
        <div className="mt-8 flex flex-wrap gap-3 text-sm">
          <Link to="/terms" className="underline">
            Terms & Conditions
          </Link>
          <Link to="/privacy" className="underline">
            Privacy Policy
          </Link>
          <Link to="/cookies" className="underline">
            Cookie Policy
          </Link>
          <Link to="/data-processing-agreement" className="underline">
            Data Processing Agreement
          </Link>
        </div>
      </Section>
      <PublicSiteContentSlot sections={["trust"]} />
    </SiteLayout>
  );
}

export function SimpleCmsSectionPage({
  eyebrow,
  title,
  intro,
  section,
  path,
}: {
  eyebrow: string;
  title: string;
  intro: string;
  section: string;
  path: string;
}) {
  useDocumentHead({ title, description: intro, path });
  return (
    <SiteLayout>
      <PageHero eyebrow={eyebrow} title={title} intro={intro} />
      <PublicSiteContentSlot sections={[section]} />
      <CtaBand
        title="Partner or engage with OneCore"
        body="Get in touch with our team to discuss deployments, partnerships or upcoming ecosystem briefings."
      />
    </SiteLayout>
  );
}

export function LegalPage({ slug }: { slug: string }) {
  useDocumentHead({
    title: "Legal & Compliance",
    description: "Official OneCore legal policy document.",
    path: `/${slug}`,
  });
  return <PublicLegalDocumentPage slug={slug} />;
}
