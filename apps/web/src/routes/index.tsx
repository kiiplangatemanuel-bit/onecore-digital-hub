import { createFileRoute, Link } from "@tanstack/react-router";
import { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiRequest, getAccessToken, getApiBaseUrl, isApiConfigured, publicApiRequest } from "@/lib/api";
import {
  ArrowRight,
  ArrowUpRight,
  BarChart3,
  Building2,
  Check,
  GraduationCap,
  HeartPulse,
  Landmark,
  Server,
  ShieldCheck,
  Smartphone,
  Truck,
  Workflow,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PublicSiteContentSlot } from "@/components/site/PublicSiteContentSlot";
import { HomepageCarousel } from "@/components/site/HomepageCarousel";
import { TestimonialsSection } from "@/components/site/TestimonialsSection";
import { WebsiteReviewsSection } from "@/components/site/WebsiteReviewsSection";
import { CtaBand, Section } from "@/components/site/blocks";
import { getOffering, pageHead } from "@/lib/site";
import { applyTenantBrand, isPlatformHostname } from "@/lib/tenant-branding";
import hero from "@/assets/hero-infrastructure.jpg";

export const Route = createFileRoute("/")({
  head: () =>
    pageHead({
      title:
        "OneCore Solutions Ltd — Enterprise technology, software and ICT services",
      description:
        "OneCore delivers enterprise software, industry management systems, custom applications, ICT consultancy, cloud infrastructure, cybersecurity and data services.",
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

const sectors = [
  {
    title: "Education",
    detail: "Admissions, student records, programmes, examinations, academic operations and fee management.",
    slug: "education-management",
    icon: GraduationCap,
  },
  {
    title: "Corporate & enterprise",
    detail: "Finance, HR, procurement, CRM, projects, contracts, approvals and executive reporting.",
    slug: "corporate-management",
    icon: Building2,
  },
  {
    title: "Property & hospitality",
    detail: "Leases, rent, reservations, rooms, housekeeping, restaurant operations and guest settlement.",
    slug: "hospitality-property",
    icon: Workflow,
  },
  {
    title: "Government & public sector",
    detail: "County revenue, licensing, citizen services, digital records and accountable public service delivery.",
    slug: "platform-intelligence",
    icon: ShieldCheck,
  },
  {
    title: "Healthcare",
    detail: "Hospital, clinic, pharmacy and laboratory workflows, patient administration and billing.",
    slug: "healthcare-management",
    icon: HeartPulse,
  },
  {
    title: "Financial cooperatives",
    detail: "SACCO, microfinance, savings, lending, member services and financial reporting.",
    slug: "financial-institutions",
    icon: Landmark,
  },
  {
    title: "Agriculture & dairy",
    detail: "Farm production, farmer accounts, milk collection, cooperative operations and payments.",
    slug: "agriculture-dairy",
    icon: Workflow,
  },
  {
    title: "Manufacturing & logistics",
    detail: "Production planning, inventory, fleet, dispatch and supply chain management.",
    slug: "manufacturing-management",
    icon: Server,
  },
  {
    title: "Libraries & knowledge services",
    detail: "Catalogues, circulation, digital resources, memberships and learning collections.",
    slug: "library-management",
    icon: GraduationCap,
  },
  {
    title: "Fleet & transport",
    detail: "Vehicles, drivers, dispatch, maintenance, fuel and fleet cost controls.",
    slug: "fleet-management",
    icon: Truck,
  },
];

const coreServices = [
  {
    title: "Custom software development",
    detail: "Web applications, mobile apps and enterprise portals tailored to your workflows.",
    slug: "platform-intelligence",
    icon: Smartphone,
  },
  {
    title: "Cloud & infrastructure",
    detail: "Managed hosting, deployment, monitoring, backups and recovery planning.",
    slug: "infrastructure",
    icon: Server,
  },
  {
    title: "Cybersecurity",
    detail: "Security assessments, access controls, infrastructure hardening and remediation.",
    slug: "security",
    icon: ShieldCheck,
  },
  {
    title: "Data & analytics",
    detail: "Database design, reporting pipelines and dashboards that support decisions.",
    slug: "data",
    icon: BarChart3,
  },
  {
    title: "Payments & integrations",
    detail: "M-Pesa, banks, accounting, tax, payroll and statutory system integrations.",
    slug: "fintech",
    icon: Landmark,
  },
  {
    title: "Managed operations",
    detail: "Reliable implementation, maintenance, monitoring and ongoing improvement.",
    slug: "corporate-management",
    icon: Workflow,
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
    animation_style: "none" | "fade" | "rise" | "slide" | "float";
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
    animation_style: "none" | "fade" | "rise" | "slide" | "float";
  }>;
};

function Home() {
  const fintech = getOffering("fintech")!;
  const hostname = typeof window === "undefined" ? "" : window.location.hostname.toLowerCase();
  const staffHost = hostname.startsWith("staff.");
  const platformHost = isPlatformHostname(hostname);
  const homepageImage = useQuery({
    queryKey: ["public-homepage-image-meta"],
    queryFn: () => publicApiRequest<{ published?: boolean; url?: string | null }>("/public/homepage-image/metadata"),
    enabled: platformHost && isApiConfigured(),
    retry: false,
    staleTime: 5 * 60 * 1000,
  });
  const homepageBackground = homepageImage.data?.url && getApiBaseUrl()
    ? getApiBaseUrl() + homepageImage.data.url
    : hero;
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
        <section
          className={
            "mx-auto max-w-6xl px-5 py-16 md:py-24 " +
            ("public-animation-" + (selectedPage?.animation_style || brand.animation_style || "none"))
          }
        >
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
            © {new Date().getFullYear()} {brand.name}. All rights reserved. · Powered by OneCore Solutions Ltd
          </div>
        </footer>
      </main>
    );
  }

  return (
    <SiteLayout>
      <HomepageCarousel />
      <section className="home-hero surface-ink relative isolate flex min-h-[38rem] items-center justify-center overflow-hidden text-center md:min-h-[44rem]">
        <img
          src={homepageBackground}
          alt=""
          aria-hidden="true"
          width={1600}
          height={1104}
          className="pointer-events-none absolute inset-0 z-0 h-full w-full object-cover object-center opacity-70"
        />
        <div className="pointer-events-none absolute inset-0 z-10 bg-slate-950/70" />
        <div className="container-page relative z-20 flex w-full justify-center py-16 md:py-24">
          <div className="w-full max-w-5xl rounded-2xl border border-white/15 bg-slate-950/70 px-5 py-10 shadow-2xl backdrop-blur-sm md:px-12 md:py-14">
          <p className="eyebrow animate-rise text-primary">
            OneCore Solutions Ltd · Enterprise technology, software & ICT services
          </p>
          <h1 className="animate-rise mx-auto mt-5 max-w-4xl text-4xl font-semibold leading-[1.05] md:text-6xl lg:text-7xl">
            Technology solutions for organisations building what comes next.
          </h1>
          <p className="animate-rise mx-auto mt-6 max-w-3xl text-base text-white/90 md:text-lg">
            We deliver enterprise software, industry-specific management systems, custom web and mobile applications, cloud infrastructure, cybersecurity, data intelligence and ICT consultancy. From strategy and implementation to support, OneCore is your technology partner.
          </p>
          <div className="animate-rise mt-9 flex flex-wrap justify-center gap-3">
            <Button variant="hero" size="lg" asChild>
              <Link to="/support">
                Book a consultation <ArrowRight />
              </Link>
            </Button>
            <Button variant="ink" size="lg" asChild>
              <Link to="/solutions">Explore our solutions</Link>
            </Button>
          </div>
          <div className="animate-rise mx-auto mt-14 grid max-w-3xl grid-cols-2 gap-px overflow-hidden rounded-xl border border-white/20 bg-white/20 text-left sm:grid-cols-4">
            {[
              ["Education", "Schools, colleges & universities"],
              ["Financial services", "SACCOs, lenders & insurers"],
              ["Healthcare", "Hospitals, clinics & pharmacies"],
              ["Enterprise & public sector", "Business and government operations"],
            ].map(([title, detail]) => (
              <div key={title} className="bg-slate-950/85 px-4 py-4">
                <p className="text-sm font-semibold text-ink-foreground">{title}</p>
                <p className="mt-1 text-xs leading-5 text-ink-muted">{detail}</p>
              </div>
            ))}
          </div>
          </div>
        </div>
      </section>

      <Section
        eyebrow="Solutions by industry"
        title="Technology built around the work your sector does."
        intro="Explore our enterprise applications and sector solutions. Start with the capabilities you need, then connect finance, people, reporting and integrations as your organisation grows."
      >
        <div className="grid gap-px overflow-hidden rounded-xl border bg-border sm:grid-cols-2 lg:grid-cols-3">
          {sectors.map((sector) => {
            const Icon = sector.icon;
            return (
              <Link
                key={sector.slug}
                to="/products/$slug"
                params={{ slug: sector.slug }}
                className="group bg-card p-6 transition hover:bg-accent/40 md:p-7"
              >
                <span className="inline-flex rounded-lg bg-primary/10 p-2.5 text-primary">
                  <Icon className="size-5" />
                </span>
                <h3 className="mt-5 text-lg font-semibold">{sector.title}</h3>
                <p className="mt-2 min-h-16 text-sm leading-6 text-muted-foreground">
                  {sector.detail}
                </p>
                <span className="mt-5 inline-flex items-center gap-2 text-sm font-medium text-primary">
                  Explore solution
                  <ArrowUpRight className="size-4 transition-transform group-hover:-translate-y-0.5 group-hover:translate-x-0.5" />
                </span>
              </Link>
            );
          })}
        </div>
      </Section>

      <section className="border-y bg-secondary/50">
        <div className="container-page grid gap-10 py-16 md:py-20 lg:grid-cols-[1.1fr_1fr] lg:items-center">
          <div>
            <p className="eyebrow text-primary">About OneCore</p>
            <h2 className="mt-3 text-3xl font-semibold md:text-4xl">
              One technology partner, from strategy to support.
            </h2>
            <p className="mt-4 max-w-2xl text-muted-foreground">
              OneCore bridges modern technology and real organisational needs. We combine software
              engineering, infrastructure, security, integrations and managed operations so clients
              do not have to manage disconnected vendors or platforms.
            </p>
          </div>
          <div className="grid gap-3 sm:grid-cols-3">
            {[
              ["01", "Craftsmanship", "Built for reliability and maintainability."],
              ["02", "Excellence", "Practical delivery with clear accountability."],
              ["03", "Partnership", "We work closely from planning to operations."],
            ].map(([number, title, detail]) => (
              <article key={title} className="rounded-xl border bg-card p-5">
                <span className="font-mono text-xs text-primary">{number}</span>
                <h3 className="mt-3 font-semibold">{title}</h3>
                <p className="mt-2 text-sm leading-6 text-muted-foreground">{detail}</p>
              </article>
            ))}
          </div>
        </div>
      </section>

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
        eyebrow="Our services"
        title="End-to-end technology services for modern organisations."
        intro="Engage OneCore for a complete implementation or one specialist capability. Every service is designed to integrate with your systems, people and operational goals."
      >
        <div className="grid gap-px overflow-hidden rounded-xl border bg-border sm:grid-cols-2 lg:grid-cols-3">
          {coreServices.map((service) => {
            const Icon = service.icon;
            return (
              <Link
                key={service.slug}
                to="/services"
                className="group flex flex-col bg-card p-7 transition-colors hover:bg-accent/40"
              >
                <span className="inline-flex rounded-lg bg-primary/10 p-2.5 text-primary">
                  <Icon className="size-5" />
                </span>
                <h3 className="mt-5 text-lg font-semibold">{service.title}</h3>
                <p className="mt-2 flex-1 text-sm leading-6 text-muted-foreground">
                  {service.detail}
                </p>
                <span className="mt-6 inline-flex items-center gap-1 text-sm font-medium">
                  Learn more
                  <ArrowUpRight className="size-4 transition-transform group-hover:-translate-y-0.5 group-hover:translate-x-0.5" />
                </span>
              </Link>
            );
          })}
        </div>
        <div className="mt-7">
          <Button variant="outline" asChild><Link to="/services">Explore all technology services <ArrowRight /></Link></Button>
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
            <Button className="mt-6 w-full" asChild><Link to="/support">Request a consultation <ArrowRight /></Link></Button>
          </div>
        </div>
      </section>

      <Section
        eyebrow="Who we serve"
        title="Purpose-built for institutions and teams."
        intro="Choose a secure platform around your organisation’s structure, staff roles and operating requirements."
      >
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {[
            ["Universities", "Admissions, academics, finance and student services"],
            ["Schools & colleges", "Learner records, classes, assessments and guardians"],
            ["Companies", "CRM, finance, HR, inventory and operations"],
            ["Corporates", "Governance, projects, contracts and reporting"],
            ["SACCOs & lenders", "Membership, savings, credit and reconciliation"],
            ["Public institutions", "Digital services, records and controlled workflows"],
          ].map(([title, detail]) => (
            <article key={title} className="rounded-xl border bg-card p-5">
              <h3 className="font-semibold">{title}</h3>
              <p className="mt-2 text-sm leading-6 text-muted-foreground">{detail}</p>
            </article>
          ))}
        </div>
      </Section>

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
            <Link to="/support">Contact our team</Link>
          </Button>
          <Button asChild>
            <Link to="/request-quotation">Request a project quotation <ArrowRight /></Link>
          </Button>
          <Button variant="ghost" asChild>
            <Link to="/trust">
              How we protect your data <ArrowRight />
            </Link>
          </Button>
        </div>
      </Section>

      <TestimonialsSection />
      <WebsiteReviewsSection />
      <PublicSiteContentSlot sections={["homepage", "awards"]} />
      <CtaBand
        title="Let's design the operating system your organisation needs."
        body="Start with your industry, workflows and goals. We’ll map the requirements, agree the delivery stages and build around measurable outcomes."
      />
    </SiteLayout>
  );
}
