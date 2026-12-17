import { useEffect, useState, type FormEvent } from "react";
import { Link } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Check, Search } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Field, TextareaField } from "@/components/site/Field";
import { PublicCatalogueState } from "@/components/site/PublicCatalogueState";
import { PublicLegalDocumentPage } from "@/components/site/PublicLegalDocumentPage";
import { PublicSiteContentSlot } from "@/components/site/PublicSiteContentSlot";
import { SiteLayout } from "@/components/site/SiteLayout";
import {
  ApiPendingNotice,
  CtaBand,
  EmptyNotice,
  PageHero,
  Section,
} from "@/components/site/blocks";
import { describeApiError, isApiConfigured, publicApiRequest, type PublicProduct } from "@/lib/api";
import { getOffering, offerings, pageHead, primaryNav, companyNav } from "@/lib/site";

function usePageTitle(title: string, description: string, path: string) {
  useEffect(() => {
    document.title = pageHead(title, description, path).title;
  }, [title, description, path]);
}

export function ProductsPage() {
  usePageTitle(
    "Products",
    "Explore OneCore platform products across finance, retail, HR, SACCO, education and healthcare.",
    "/products",
  );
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
        eyebrow="OneCore · Products"
        title="Connected software across every department"
        intro="All modules run on one shared identity, tenant isolation and accounting foundation."
      />
      <Section eyebrow="Published catalogue" title="Live product catalogue">
        <PublicCatalogueState
          configured={configured}
          loading={configured && query.isPending}
          error={query.error}
          products={query.data}
          onRetry={() => void query.refetch()}
        />
      </Section>
      <Section eyebrow="Platform domains" title="Core product areas" className="border-t">
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {offerings.map((item) => (
            <article key={item.slug} className="rounded-xl border bg-card p-6 shadow-elevated">
              <p className="eyebrow text-primary">{item.category}</p>
              <h3 className="mt-2 text-lg font-semibold">{item.name}</h3>
              <p className="mt-2 text-sm text-muted-foreground">{item.description}</p>
              <ul className="mt-4 space-y-1.5 border-t pt-4">
                {item.capabilities.map((cap) => (
                  <li key={cap} className="flex items-start gap-2 text-sm">
                    <Check className="mt-0.5 size-4 shrink-0 text-primary" />
                    {cap}
                  </li>
                ))}
              </ul>
              <div className="mt-5">
                <Button variant="outline" size="sm" asChild>
                  <Link to="/products/$slug" params={{ slug: item.slug }}>
                    Details <ArrowRight />
                  </Link>
                </Button>
              </div>
            </article>
          ))}
        </div>
      </Section>
      <CtaBand
        title="Need a tailored module bundle?"
        body="Select only the solution categories your teams require and scale cleanly."
      />
    </SiteLayout>
  );
}

export function ProductDetailPage({ slug }: { slug: string }) {
  const offering = getOffering(slug);
  usePageTitle(
    offering?.name ?? "Product",
    offering?.summary ?? "OneCore product capability overview.",
    `/products/${slug}`,
  );

  if (!offering) {
    return (
      <SiteLayout>
        <Section>
          <EmptyNotice
            title="Product not found"
            body="The requested product slug is not part of the current public directory."
            action={
              <Button asChild>
                <Link to="/products">Browse products</Link>
              </Button>
            }
          />
        </Section>
      </SiteLayout>
    );
  }

  return (
    <SiteLayout>
      <PageHero eyebrow={offering.category} title={offering.name} intro={offering.summary} />
      <Section title="Capabilities & workflows">
        <div className="grid gap-6 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
          <div className="rounded-xl border bg-card p-6 shadow-elevated">
            <p className="text-sm leading-7 text-muted-foreground">{offering.description}</p>
            <ul className="mt-6 space-y-3 border-t pt-6">
              {offering.capabilities.map((cap) => (
                <li key={cap} className="flex items-start gap-2.5 text-sm">
                  <Check className="mt-0.5 size-4 shrink-0 text-primary" />
                  <span>{cap}</span>
                </li>
              ))}
            </ul>
          </div>
          <aside className="space-y-4 rounded-xl border bg-card p-6 shadow-elevated">
            <h3 className="font-semibold">Get started with {offering.name}</h3>
            <p className="text-sm text-muted-foreground">
              Available inside your unified OneCore workspace with role-based permissions and audit
              trails.
            </p>
            <div className="flex flex-col gap-2">
              <Button asChild>
                <Link to="/register">Create organization</Link>
              </Button>
              <Button variant="outline" asChild>
                <Link to="/pricing">View pricing</Link>
              </Button>
            </div>
          </aside>
        </div>
      </Section>
    </SiteLayout>
  );
}

type SolutionRow = {
  key: string;
  name: string;
  description: string;
  workflow?: string;
  availability?: string;
  publication_readiness?: string;
};

export function SolutionsPage() {
  usePageTitle("Solutions", "Industry and functional solution bundles on OneCore.", "/solutions");
  const configured = isApiConfigured();
  const query = useQuery({
    queryKey: ["public-solutions"],
    queryFn: () => publicApiRequest<SolutionRow[]>("/catalog/solutions"),
    enabled: configured,
    retry: false,
  });

  return (
    <SiteLayout>
      <PageHero
        eyebrow="OneCore · Solutions"
        title="Industry solutions powered by shared engines"
        intro="Each solution combines domain workflows with shared accounting, inventory, HR, documents and approvals."
      />
      <Section eyebrow="Solution catalogue" title="Available solution categories">
        {!configured ? (
          <EmptyNotice
            title="Solution catalogue is not connected"
            body="Configure VITE_ONECORE_API_URL to load live commercial solution categories from the OneCore API."
          />
        ) : query.isPending ? (
          <p className="text-sm text-muted-foreground">Loading solutions…</p>
        ) : query.isError ? (
          <EmptyNotice
            title="Could not load solutions"
            body={describeApiError(query.error)}
            action={
              <Button variant="outline" onClick={() => void query.refetch()}>
                Retry
              </Button>
            }
          />
        ) : !query.data?.length ? (
          <EmptyNotice
            title="No solution categories published yet"
            body="The API returned no active solution categories."
          />
        ) : (
          <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {query.data.map((sol) => (
              <article key={sol.key} className="rounded-xl border bg-card p-6 shadow-elevated">
                <p className="eyebrow text-primary">{sol.key}</p>
                <h3 className="mt-2 text-lg font-semibold">{sol.name}</h3>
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

export function PricingPage() {
  usePageTitle("Pricing", "Transparent commercial plans and solution pricing.", "/pricing");
  const configured = isApiConfigured();
  const query = useQuery({
    queryKey: ["public-registration-options"],
    queryFn: () =>
      publicApiRequest<{
        plans?: Array<{
          code?: string;
          name?: string;
          monthly_amount?: string;
          annual_amount?: string;
          currency?: string;
        }>;
      }>("/catalog/registration-options"),
    enabled: configured,
    retry: false,
  });

  return (
    <SiteLayout>
      <PageHero
        eyebrow="OneCore · Pricing"
        title="Transparent plans aligned to your active modules"
        intro="Subscription pricing and category rates are published directly from the OneCore commercial catalogue."
      />
      <Section eyebrow="Commercial catalogue" title="Plans & packages">
        {!configured ? (
          <EmptyNotice
            title="Pricing catalogue is not connected"
            body="Configure VITE_ONECORE_API_URL to fetch live KES plan pricing and module eligibility from the OneCore API."
            action={
              <Button asChild>
                <Link to="/support">Contact sales</Link>
              </Button>
            }
          />
        ) : query.isPending ? (
          <p className="text-sm text-muted-foreground">Loading published pricing…</p>
        ) : query.isError ? (
          <EmptyNotice title="Pricing unavailable" body={describeApiError(query.error)} />
        ) : !query.data?.plans?.length ? (
          <EmptyNotice
            title="No public plans published"
            body="Commercial packages have not been published on this API environment yet."
          />
        ) : (
          <div className="grid gap-5 md:grid-cols-3">
            {query.data.plans.map((plan, index) => (
              <article
                key={plan.code ?? index}
                className="rounded-xl border bg-card p-6 shadow-elevated"
              >
                <p className="eyebrow text-primary">{plan.code ?? "Plan"}</p>
                <h3 className="mt-2 text-xl font-semibold">{plan.name ?? "Subscription Plan"}</h3>
                <p className="mt-4 text-2xl font-bold tabular-nums">
                  {plan.currency ?? "KES"} {plan.monthly_amount ?? "—"}
                  <span className="text-sm font-normal text-muted-foreground"> / month</span>
                </p>
                <div className="mt-6">
                  <Button asChild className="w-full">
                    <Link to="/register">Get Started</Link>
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

export function SupportPage() {
  usePageTitle("Support", "Contact OneCore support or submit an inquiry.", "/support");
  const configured = isApiConfigured();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [subject, setSubject] = useState("");
  const [message, setMessage] = useState("");
  const [status, setStatus] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setStatus(null);
    setBusy(true);
    try {
      await publicApiRequest("/support/public/tickets", {
        method: "POST",
        body: { name, email, subject, message },
      });
      setStatus("Support ticket submitted. Our team will respond via email.");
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
        eyebrow="OneCore · Support Centre"
        title="How can we help?"
        intro="Reach our engineering and customer operations team or browse documentation."
      />
      <Section title="Submit a support request">
        <div className="mx-auto max-w-2xl space-y-6">
          {!configured && <ApiPendingNotice feature="Public support submission" />}
          <form
            onSubmit={(e) => void handleSubmit(e)}
            className="space-y-4 rounded-xl border bg-card p-6 shadow-elevated"
          >
            <Field
              id="support-name"
              label="Full name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
            />
            <Field
              id="support-email"
              label="Work email"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
            <Field
              id="support-subject"
              label="Subject"
              value={subject}
              onChange={(e) => setSubject(e.target.value)}
              required
            />
            <TextareaField
              id="support-message"
              label="Details"
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              required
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
            <Button type="submit" disabled={!configured || busy}>
              {busy ? "Sending…" : "Submit ticket"}
            </Button>
          </form>
        </div>
      </Section>
    </SiteLayout>
  );
}

export function NotFoundPage() {
  usePageTitle(
    "Page not found",
    "The requested page could not be found on OneCore Digital Hub.",
    "/",
  );
  return (
    <SiteLayout>
      <PageHero
        eyebrow="404 · Not Found"
        title="Page not found"
        intro="The address you requested does not match an active public page on OneCore Digital Hub."
      >
        <div className="flex flex-wrap gap-3">
          <Button variant="hero" asChild>
            <Link to="/">Return home</Link>
          </Button>
          <Button variant="ink" asChild>
            <Link to="/products">Explore products</Link>
          </Button>
          <Button variant="ink" asChild>
            <Link to="/support">Contact support</Link>
          </Button>
        </div>
      </PageHero>
    </SiteLayout>
  );
}

export function DocsPage() {
  usePageTitle("Documentation", "OneCore platform guides and API documentation.", "/docs");
  return (
    <SiteLayout>
      <PageHero
        eyebrow="OneCore · Documentation"
        title="Platform & integration documentation"
        intro="Guides covering authentication, multi-branch access, accounting, M-Pesa, KRA eTIMS and webhooks."
      />
      <PublicSiteContentSlot sections={["docs", "faqs"]} />
      <Section title="Core guides">
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {[
            "Identity, MFA & Organization Access",
            "Accounting, Journals & Reconciliation",
            "POS, Procurement & Inventory",
            "HR, Attendance & Statutory Payroll",
            "SACCO Membership, Savings & Loans",
            "Webhooks, Scoped Keys & eTIMS",
          ].map((topic) => (
            <article key={topic} className="rounded-xl border bg-card p-5 shadow-elevated">
              <h3 className="font-semibold">{topic}</h3>
              <p className="mt-2 text-sm text-muted-foreground">
                Published documentation entries sync automatically when connected to the OneCore
                CMS.
              </p>
            </article>
          ))}
        </div>
      </Section>
    </SiteLayout>
  );
}

export function SearchPage() {
  usePageTitle("Search", "Search public OneCore pages, products and documentation.", "/search");
  const [query, setQuery] = useState("");
  const q = query.trim().toLowerCase();
  const matches = [
    ...primaryNav.map((item) => ({ label: item.label, to: item.to, kind: "Platform" })),
    ...companyNav.map((item) => ({ label: item.label, to: item.to, kind: "Company" })),
    ...offerings.map((item) => ({
      label: `${item.name} — ${item.summary}`,
      to: `/products/${item.slug}`,
      kind: item.category,
    })),
  ].filter((entry) => !q || entry.label.toLowerCase().includes(q));

  return (
    <SiteLayout>
      <PageHero
        eyebrow="OneCore · Search"
        title="Search public resources"
        intro="Find public product pages, solutions, documentation and company information."
      />
      <Section>
        <div className="mx-auto max-w-2xl space-y-6">
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-3 size-4 text-muted-foreground" />
            <Input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search products, solutions, support, security…"
              className="pl-9"
              aria-label="Search public pages"
            />
          </div>
          <ul className="divide-y rounded-xl border bg-card">
            {matches.map((item) => (
              <li key={item.to + item.label} className="p-4">
                <Link to={item.to as "/"} className="flex items-center justify-between gap-4">
                  <span className="text-sm font-medium">{item.label}</span>
                  <span className="shrink-0 rounded-full border px-2.5 py-0.5 text-xs text-muted-foreground">
                    {item.kind}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </div>
      </Section>
    </SiteLayout>
  );
}

export function SimpleInfoPage({
  eyebrow,
  title,
  intro,
  path,
  sections,
}: {
  eyebrow: string;
  title: string;
  intro: string;
  path: string;
  sections: string[];
}) {
  usePageTitle(title, intro, path);
  return (
    <SiteLayout>
      <PageHero eyebrow={eyebrow} title={title} intro={intro} />
      <PublicSiteContentSlot sections={sections} />
      <CtaBand
        title="Want to learn more?"
        body="Explore OneCore products or get in touch with our team."
      />
    </SiteLayout>
  );
}

export function LegalRoutePage({ slug }: { slug: string }) {
  usePageTitle("Legal & Compliance", "Official OneCore platform policy.", `/legal/${slug}`);
  return <PublicLegalDocumentPage slug={slug} />;
}
