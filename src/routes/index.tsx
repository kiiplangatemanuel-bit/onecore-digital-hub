import { createFileRoute, Link } from "@tanstack/react-router";
import { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiRequest, getAccessToken } from "@/lib/api";
import { ArrowRight, ArrowUpRight, Check } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PublicSiteContentSlot } from "@/components/site/PublicSiteContentSlot";
import { CtaBand, Section } from "@/components/site/blocks";
import { getOffering, offerings, pageHead } from "@/lib/site";
import { applyTenantBrand, isPlatformHostname } from "@/lib/tenant-branding";
import hero from "@/assets/hero-infrastructure.jpg";

export const Route = createFileRoute("/")({
  head: () =>
    pageHead({
      title:
        "OneCore Solutions Ltd — Business systems, industry solutions and digital transformation",
      description:
        "OneCore designs, implements and operates integrated business systems for universities, healthcare providers, SACCOs, enterprises and growing organisations.",
      path: "/",
    }),
  component: Home,
});

const steps = [
  { n: "01", t: "Assess", b: "We map your systems, risks and goals before proposing anything." },
  { n: "02", t: "Design", b: "Architecture, integrations and security controls agreed up front." },
  {
    n: "03",
    t: "Build & integrate",
    b: "Applications, payments and data pipelines delivered in stages.",
  },
  {
    n: "04",
    t: "Operate",
    b: "We monitor, maintain and improve what we ship — one team, accountable.",
  },
];

type PublicTenantWebsite = {
  footer_attribution: string;
  brand: {
    name: string;
    tagline: string;
    logo_url: string;
    favicon_url?: string;
    primary_color: string;
    accent_color: string;
    font_family: string;
    contact_email: string;
    contact_phone: string;
    address: string;
    about: string;
    social_links: Record<string, string>;
    seo_title: string;
    seo_description: string;
  };
  pages: Array<{
    id: number;
    slug: string;
    title: string;
    summary: string;
    body: string;
    page_type: string;
    published: boolean;
    sort_order: number;
  }>;
};

function Home() {
  const fintech = getOffering("fintech")!;
  const hostname = typeof window === "undefined" ? "" : window.location.hostname.toLowerCase();
  const staffHost = hostname.startsWith("staff.");
  const platformHost = isPlatformHostname(hostname);
  const tenantWebsite = useQuery({
    queryKey: ["public-tenant-website", hostname],
    queryFn: () =>
      apiRequest<PublicTenantWebsite>("/website/public?host=" + encodeURIComponent(hostname)),
    enabled: !platformHost && !staffHost,
    retry: false,
  });
  useEffect(() => {
    if (staffHost) window.location.replace(getAccessToken() ? "/app" : "/login");
  }, [staffHost]);
  useEffect(() => {
    if (!platformHost && tenantWebsite.data?.brand) {
      return applyTenantBrand(tenantWebsite.data.brand);
    }
  }, [platformHost, tenantWebsite.data?.brand]);
  useEffect(() => {
    if (!platformHost && tenantWebsite.data?.brand) {
      document.title = tenantWebsite.data.brand.seo_title || tenantWebsite.data.brand.name;
      let description = document.querySelector('meta[name="description"]');
      if (!description) {
        description = document.createElement("meta");
        description.setAttribute("name", "description");
        document.head.appendChild(description);
      }
      description.setAttribute(
        "content",
        tenantWebsite.data.brand.seo_description || tenantWebsite.data.brand.tagline || "",
      );
    }
  }, [platformHost, tenantWebsite.data]);
  if (staffHost) {
    return <main className="grid min-h-screen place-items-center p-8 text-sm text-muted-foreground">Opening your organisation workspace…</main>;
  }

  if (!platformHost) {
    if (tenantWebsite.isPending)
      return (
        <main className="min-h-screen grid place-items-center p-8 text-sm text-muted-foreground">
          Loading website…
        </main>
      );
    if (tenantWebsite.isError || !tenantWebsite.data)
      return (
        <main className="min-h-screen grid place-items-center p-8">
          <div className="max-w-lg text-center">
            <h1 className="text-2xl font-semibold">Website unavailable</h1>
            <p className="mt-3 text-sm text-muted-foreground">
              This domain is not connected to an active published website.
            </p>
          </div>
        </main>
      );
    const { brand, pages } = tenantWebsite.data;
    const requestedSlug = new URLSearchParams(window.location.search).get("page");
    const selectedPage = pages.find((page) => page.slug === requestedSlug);
    const safeLogo = /^https?:\/\//i.test(brand.logo_url) ? brand.logo_url : "";
    const socials = Object.entries(brand.social_links || {}).filter(([, url]) =>
      /^https?:\/\//i.test(url),
    );
    return (
      <main
        className="min-h-screen bg-white text-slate-900"
        style={{ fontFamily: brand.font_family === "system" ? "inherit" : brand.font_family }}
      >
        <header className="border-b" style={{ borderColor: brand.primary_color + "33" }}>
          <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-5 py-5">
            <a
              href="/"
              className="flex items-center gap-3 font-semibold text-xl"
              style={{ color: brand.primary_color }}
            >
              {safeLogo ? (
                <img src={safeLogo} alt={brand.name} className="max-h-12 max-w-40 object-contain" />
              ) : null}
              <span>{brand.name}</span>
            </a>
            <nav aria-label="Website navigation" className="flex flex-wrap gap-4 text-sm">
              <a href="/">Home</a>
              {pages.map((page) => (
                <a key={page.id} href={"/?page=" + encodeURIComponent(page.slug)}>
                  {page.title}
                </a>
              ))}
            </nav>
          </div>
        </header>
        <section className="mx-auto max-w-6xl px-5 py-16 md:py-24">
          <p
            className="text-xs font-semibold uppercase tracking-[.2em]"
            style={{ color: brand.accent_color }}
          >
            {brand.name}
          </p>
          <h1
            className="mt-4 max-w-4xl text-4xl font-bold leading-tight md:text-6xl"
            style={{ color: brand.primary_color }}
          >
            {selectedPage?.title || brand.name}
          </h1>
          <p className="mt-5 max-w-3xl text-lg text-slate-600">
            {selectedPage?.summary || brand.tagline}
          </p>
          <div className="mt-10 max-w-3xl whitespace-pre-wrap leading-8 text-slate-700">
            {selectedPage?.body || brand.about || "Welcome. Our website is being prepared."}
          </div>
          {!selectedPage && pages.filter((page) => page.page_type !== "home").length > 0 ? (
            <div className="mt-14 grid gap-5 md:grid-cols-2">
              {pages
                .filter((page) => page.page_type !== "home")
                .map((page) => (
                  <a
                    key={page.id}
                    href={"/?page=" + encodeURIComponent(page.slug)}
                    className="rounded-xl border p-6 transition hover:shadow-md"
                    style={{ borderColor: brand.primary_color + "33" }}
                  >
                    <h2 className="text-xl font-semibold" style={{ color: brand.primary_color }}>
                      {page.title}
                    </h2>
                    <p className="mt-2 text-sm text-slate-600">{page.summary}</p>
                  </a>
                ))}
            </div>
          ) : null}
        </section>
        <footer className="mt-10 border-t bg-slate-50">
          <div className="mx-auto flex max-w-6xl flex-wrap justify-between gap-6 px-5 py-8 text-sm text-slate-600">
            <div>
              <p className="font-semibold text-slate-900">{brand.name}</p>
              {brand.address ? <p className="mt-1">{brand.address}</p> : null}
            </div>
            <div className="flex flex-col gap-2">
              {brand.contact_email ? (
                <a href={"mailto:" + brand.contact_email}>{brand.contact_email}</a>
              ) : null}
              {brand.contact_phone ? (
                <a href={"tel:" + brand.contact_phone}>{brand.contact_phone}</a>
              ) : null}
              {socials.map(([name, url]) => (
                <a key={name} href={url} target="_blank" rel="noreferrer">
                  {name}
                </a>
              ))}
            </div>
          </div>
          <div className="border-t px-5 py-4 text-center text-xs text-slate-500">
            Powered by OneCore
          </div>
        </footer>
      </main>
    );
  }

  return (
    <SiteLayout>
      <section className="surface-ink relative overflow-hidden">
        <img
          src={hero}
          alt=""
          width={1600}
          height={1104}
          className="absolute inset-y-0 right-0 hidden h-full w-3/5 object-cover opacity-80 lg:block"
        />
        <div className="bg-fade-ink absolute inset-0 hidden lg:block" />
        <div className="grid-lines pointer-events-none absolute inset-0 opacity-30 lg:hidden" />
        <div className="container-page relative py-20 md:py-32">
          <p className="eyebrow animate-rise text-primary">OneCore Solutions Ltd · Technology solutions, implementation & support</p>
          <h1 className="animate-rise mt-5 max-w-2xl text-4xl font-semibold leading-[1.05] md:text-6xl lg:text-7xl">
            We design, implement and support the systems your organisation runs on.
          </h1>
          <p className="animate-rise mt-6 max-w-xl text-base text-ink-muted md:text-lg">
            From institutional management systems to business automation, integrations and managed
            infrastructure, we take clients from requirements and system design through
            implementation, training and ongoing support.
          </p>
          <div className="animate-rise mt-9 flex flex-wrap gap-3">
            <Button variant="hero" size="lg" asChild>
              <Link to="/register">
                Talk to our team <ArrowRight />
              </Link>
            </Button>
            <Button variant="ink" size="lg" asChild>
              <Link to="/products">Explore products</Link>
            </Button>
          </div>
          <ul className="animate-rise mt-14 flex flex-wrap gap-x-6 gap-y-2 text-sm text-ink-muted">
            {offerings.map((o) => (
              <li key={o.slug} className="flex items-center gap-2">
                <span className="size-1.5 rounded-full bg-primary" />
                {o.name}
              </li>
            ))}
          </ul>
        </div>
      </section>

      <Section
        eyebrow="Solutions by industry"
        title="Technology built around the work your sector does."
        intro="Start with a sector-specific operating system, then connect finance, people, inventory, reporting and integrations as your organisation grows."
      >
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
          {[
            { title: "Universities & education", detail: "Admissions, student records, programmes, academic operations, examinations and fee management.", slug: "education-management", icon: "🎓" },
            { title: "Healthcare", detail: "Patient administration, clinical workflows, pharmacy, laboratory and billing.", slug: "healthcare-management", icon: "🏥" },
            { title: "SACCOs & microfinance", detail: "Member onboarding, KYC, savings, lending, repayments and statements.", slug: "financial-institutions", icon: "🤝" },
            { title: "Enterprise", detail: "Finance, HR, procurement, CRM, projects, approvals and executive insight.", slug: "corporate-management", icon: "🏢" },
          ].map((sector) => (
            <Link key={sector.slug} to="/products/$slug" params={{ slug: sector.slug }} className="group rounded-xl border bg-card p-6 transition hover:-translate-y-1 hover:border-primary/50 hover:shadow-elevated">
              <span className="text-3xl" aria-hidden="true">{sector.icon}</span>
              <h3 className="mt-4 text-lg font-semibold">{sector.title}</h3>
              <p className="mt-2 min-h-16 text-sm text-muted-foreground">{sector.detail}</p>
              <span className="mt-5 inline-flex items-center gap-2 text-sm font-medium text-primary">Explore solution <ArrowUpRight className="size-4 transition-transform group-hover:-translate-y-0.5 group-hover:translate-x-0.5" /></span>
            </Link>
          ))}
        </div>
      </Section>

      <Section
        eyebrow="Services and delivery"
        title="The expertise to take your project from idea to everyday operation."
        intro="OneCore brings consulting, software engineering and practical implementation together. We help clients select the right approach, configure it for their organisation and keep it working after launch."
      >
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {[
            ["IT consultancy & solution design", "Requirements discovery, process mapping, technical architecture and implementation planning."],
            ["Software design & development", "Web platforms, mobile applications, portals and tailored business systems."],
            ["Systems implementation", "Installation, configuration, data migration, integrations, testing and go-live coordination."],
            ["Training & change management", "Role-based training, administrator handover, user guides and adoption support."],
            ["Hosting & infrastructure", "Managed environments, deployment, monitoring, backups and recovery planning."],
            ["Support & continuous improvement", "Issue resolution, maintenance, security updates, enhancements and service reviews."],
          ].map(([title, detail]) => (
            <article key={title} className="rounded-xl border bg-card p-6 shadow-elevated">
              <h3 className="text-lg font-semibold">{title}</h3>
              <p className="mt-3 text-sm leading-6 text-muted-foreground">{detail}</p>
            </article>
          ))}
        </div>
      </Section>

      <section className="border-y bg-secondary/50">
        <div className="container-page grid gap-10 py-16 md:py-24 lg:grid-cols-[1.1fr_1fr] lg:items-center">
          <div>
            <p className="eyebrow text-primary">Flagship solution · Higher education</p>
            <h2 className="mt-3 text-3xl font-semibold md:text-4xl">A University Management System for the full academic lifecycle.</h2>
            <p className="mt-4 max-w-2xl text-muted-foreground">
              Bring admissions, student records, faculties, departments, programmes, semesters, unit registration, lecturer assignments, attendance, examinations, assessment moderation, results and student finance into one institution-branded system.
            </p>
            <p className="mt-3 max-w-2xl text-sm text-muted-foreground">
              Student services, clearance, transcripts, graduation and institution-specific academic policies are being completed and validated in staged releases before they are represented as production-ready.
            </p>
            <Button className="mt-7" asChild>
              <Link to="/products/$slug" params={{ slug: "education-management" }}>Explore the university solution <ArrowRight /></Link>
            </Button>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            {[
              ["🎓", "Student", "Admissions, registration, academic progress and fee visibility."],
              ["🧑‍🏫", "Lecturer", "Teaching assignments, class lists, attendance and assessment workflows."],
              ["📚", "Registry", "Academic structures, candidate eligibility, moderation and results control."],
              ["💳", "Finance", "Fee structures, student billing, receipts and reconciled payments."],
            ].map(([icon, role, detail]) => (
              <article key={role} className="rounded-xl border bg-card p-5">
                <span className="text-2xl" aria-hidden="true">{icon}</span>
                <h3 className="mt-3 font-semibold">{role} portal</h3>
                <p className="mt-2 text-sm text-muted-foreground">{detail}</p>
              </article>
            ))}
          </div>
        </div>
      </section>

      <Section
        eyebrow="One integrated platform"
        title="Integrated products. Industry-ready solutions. One source of truth."
        intro="Select the business capabilities you need. OneCore connects shared identity, records, approvals, documents, finance, reporting and integrations while respecting each organisation’s roles, branches and entitlements."
      >
        <div className="grid gap-px overflow-hidden rounded-xl border bg-border sm:grid-cols-2 lg:grid-cols-3">
          {offerings.map((o) => (
            <Link
              key={o.slug}
              to="/products/$slug"
              params={{ slug: o.slug }}
              className="group flex flex-col bg-card p-7 transition-colors hover:bg-accent/40"
            >
              <o.icon className="size-6 text-primary" />
              <h3 className="mt-5 text-lg font-semibold">{o.name}</h3>
              <p className="mt-2 flex-1 text-sm text-muted-foreground">{o.short}</p>
              <span className="mt-6 inline-flex items-center gap-1 text-sm font-medium">
                Learn more{" "}
                <ArrowUpRight className="size-4 transition-transform group-hover:-translate-y-0.5 group-hover:translate-x-0.5" />
              </span>
            </Link>
          ))}
          <Link
            to="/solutions"
            className="flex flex-col justify-between bg-secondary p-7 transition-colors hover:bg-accent/40"
          >
            <p className="eyebrow text-muted-foreground">Not sure where to start?</p>
            <p className="mt-4 font-display text-xl font-semibold">
              See solutions by business need
            </p>
            <ArrowRight className="mt-6 size-5 text-primary" />
          </Link>
        </div>
      </Section>

      <section className="border-y bg-secondary/50">
        <div className="container-page grid gap-12 py-16 md:py-24 lg:grid-cols-2">
          <div>
            <p className="eyebrow text-primary">Financial technology</p>
            <h2 className="mt-3 text-3xl font-semibold md:text-4xl">
              Payments collected. Finance reconciled. Operations connected.
            </h2>
            <p className="mt-4 max-w-lg text-muted-foreground">{fintech.summary}</p>
            <Button className="mt-8" asChild>
              <Link to="/products/$slug" params={{ slug: "fintech" }}>
                Explore integrations <ArrowRight />
              </Link>
            </Button>
          </div>
          <ul className="grid gap-3 sm:grid-cols-2">
            {fintech.capabilities.map((c) => (
              <li
                key={c}
                className="flex items-start gap-3 rounded-lg border bg-card p-4 text-sm shadow-elevated"
              >
                <Check className="mt-0.5 size-4 shrink-0 text-primary" />
                {c}
              </li>
            ))}
          </ul>
        </div>
      </section>

      <section className="border-y bg-secondary/50">
        <div className="container-page grid gap-8 py-14 md:grid-cols-[1.2fr_1fr] md:items-center md:py-20">
          <div>
            <p className="eyebrow text-primary">Your brand. Your domain. Your system.</p>
            <h2 className="mt-3 text-3xl font-semibold md:text-4xl">A digital platform that looks and feels like your organisation.</h2>
            <p className="mt-4 max-w-2xl text-muted-foreground">
              Each client can use its own organisation name, logo, colours, login experience and verified domain. Staff, students, members and customers access only the modules and records permitted for their organisation, branch and role.
            </p>
          </div>
          <div className="rounded-xl border bg-card p-6 shadow-elevated">
            <ul className="space-y-3 text-sm">
              {["Guided organisation registration and provisioning", "Tenant-specific logo, colours, website and login branding", "Custom-domain ownership verification and HTTPS activation", "Shared identity with tenant, branch, role and module isolation"].map((item) => <li key={item} className="flex gap-3"><Check className="mt-0.5 size-4 shrink-0 text-primary" />{item}</li>)}
            </ul>
            <Button className="mt-6 w-full" asChild><Link to="/register">Start organisation onboarding <ArrowRight /></Link></Button>
          </div>
        </div>
      </section>

      <Section eyebrow="How we work" title="From first conversation to running in production.">
        <ol className="grid gap-6 md:grid-cols-2 lg:grid-cols-4">
          {steps.map((s) => (
            <li key={s.n} className="border-t-2 border-foreground pt-5">
              <span className="font-mono text-sm text-primary">{s.n}</span>
              <h3 className="mt-2 text-lg font-semibold">{s.t}</h3>
              <p className="mt-2 text-sm text-muted-foreground">{s.b}</p>
            </li>
          ))}
        </ol>
      </Section>

      <Section
        eyebrow="One workspace"
        title="One secure workspace. Configured around your organisation."
        intro="Every client operates through its own organisation identity, role-based workspace and approved modules. Verified customer domains can present the client’s own brand while reusing OneCore’s shared security and service foundations."
      >
        <div className="flex flex-wrap gap-3">
          <Button variant="outline" asChild>
            <Link to="/login">Log in to your workspace</Link>
          </Button>
          <Button variant="ghost" asChild>
            <Link to="/trust">
              How we protect your data <ArrowRight />
            </Link>
          </Button>
        </div>
      </Section>

      <PublicSiteContentSlot sections={["homepage", "testimonials", "awards"]} />
      <CtaBand
        title="Let's design the operating system your organisation needs."
        body="Start with your industry, workflows and goals. We’ll map the requirements, agree the delivery stages and build around measurable outcomes."
      />
    </SiteLayout>
  );
}
