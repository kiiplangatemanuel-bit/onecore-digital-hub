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
      <section className="home-hero surface-ink relative isolate flex min-h-[40rem] items-center overflow-hidden text-white md:min-h-[46rem]">
        <img src={homepageBackground} alt="" aria-hidden="true" width={1600} height={1104} className="pointer-events-none absolute inset-0 h-full w-full object-cover object-center opacity-45" />
        <div className="absolute inset-0 bg-gradient-to-r from-slate-950 via-slate-950/85 to-slate-900/45" />
        <div className="container-page relative z-10 grid w-full gap-12 py-20 lg:grid-cols-[1.15fr_.85fr] lg:items-center lg:py-28">
          <div className="max-w-3xl">
            <p className="eyebrow animate-rise text-primary">OneCore Solutions Ltd · Technology that moves business forward</p>
            <h1 className="animate-rise mt-6 text-4xl font-semibold leading-[1.06] md:text-6xl lg:text-7xl">Practical technology. <span className="text-primary">Meaningful progress.</span></h1>
            <p className="animate-rise mt-7 max-w-2xl text-base leading-8 text-white/85 md:text-lg">We design, build and deliver digital solutions that help businesses, institutions and public organisations work smarter, serve people better and grow with confidence.</p>
            <div className="animate-rise mt-9 flex flex-wrap gap-3">
              <Button variant="hero" size="lg" asChild><Link to="/support">Request a quote <ArrowRight /></Link></Button>
              <Button variant="ink" size="lg" asChild><Link to="/solutions">Explore our solutions</Link></Button>
            </div>
            <div className="mt-12 flex flex-wrap gap-x-8 gap-y-3 border-t border-white/20 pt-6 text-sm text-white/75">
              <span>Enterprise software</span><span>Digital transformation</span><span>ICT consultancy</span><span>Systems integration</span>
            </div>
          </div>
          <div className="hidden lg:block">
            <div className="rounded-2xl border border-white/15 bg-white/10 p-7 shadow-2xl backdrop-blur-md">
              <p className="text-sm font-semibold uppercase tracking-[.18em] text-primary">What we deliver</p>
              <div className="mt-6 space-y-5">
                {[
                  ["01","Understand your goals","We begin with your organisation, challenges and desired outcomes."],
                  ["02","Design the right solution","A clear approach shaped around your processes and priorities."],
                  ["03","Build for lasting value","Secure, scalable technology with a focus on real-world use."]
                ].map(([n,title,detail]) => <div key={n} className="flex gap-4 border-b border-white/15 pb-5 last:border-0 last:pb-0"><span className="font-mono text-sm text-primary">{n}</span><div><h2 className="font-semibold">{title}</h2><p className="mt-1 text-sm leading-6 text-white/70">{detail}</p></div></div>)}
              </div>
            </div>
          </div>
        </div>
      </section>

      <Section eyebrow="Who we are" title="Technology built around your ambitions." intro="OneCore Solutions Ltd is a technology partner delivering software, digital platforms and ICT services for organisations across Kenya and beyond. We bring people, processes and technology together to solve practical business challenges.">
        <div className="grid gap-5 md:grid-cols-3">
          {[
            ["Our mission","Bridge the gap between technology and the real needs of organisations through useful, dependable digital solutions."],
            ["Our vision","Be a trusted technology partner helping organisations across Africa achieve lasting progress through innovation."],
            ["Our values","Craftsmanship, excellence, integrity and collaboration guide how we design, deliver and support every solution."]
          ].map(([title,body]) => <article key={title} className="rounded-xl border bg-card p-6"><h3 className="text-lg font-semibold">{title}</h3><p className="mt-3 text-sm leading-7 text-muted-foreground">{body}</p></article>)}
        </div>
      </Section>

      <Section eyebrow="Solutions by industry" title="Solutions for the sectors that keep our economy moving." intro="From education and healthcare to finance, government and enterprise, we shape technology around the realities of each industry.">
        <div className="grid gap-px overflow-hidden rounded-xl border bg-border sm:grid-cols-2 lg:grid-cols-3">
          {sectors.slice(0,9).map((sector) => { const Icon=sector.icon; return <Link key={sector.slug} to="/products/$slug" params={{slug:sector.slug}} className="group bg-card p-6 transition hover:bg-accent/40 md:p-7"><span className="inline-flex rounded-lg bg-primary/10 p-2.5 text-primary"><Icon className="size-5"/></span><h3 className="mt-5 text-lg font-semibold">{sector.title}</h3><p className="mt-2 min-h-16 text-sm leading-6 text-muted-foreground">{sector.detail}</p><span className="mt-5 inline-flex items-center gap-2 text-sm font-medium text-primary">Explore solution <ArrowUpRight className="size-4"/></span></Link>; })}
        </div>
        <div className="mt-7"><Button variant="outline" asChild><Link to="/solutions">View all industry solutions <ArrowRight /></Link></Button></div>
      </Section>

      <section className="border-y bg-secondary/50">
        <div className="container-page grid gap-10 py-16 md:py-20 lg:grid-cols-[.9fr_1.1fr] lg:items-center">
          <div><p className="eyebrow text-primary">Our solutions</p><h2 className="mt-3 text-3xl font-semibold md:text-4xl">Digital platforms that make complex work simpler.</h2><p className="mt-4 text-muted-foreground">Explore purpose-built systems that connect information, simplify processes and give organisations a clearer view of their operations.</p><Button className="mt-7" asChild><Link to="/products">Explore our products <ArrowRight/></Link></Button></div>
          <div className="grid gap-3 sm:grid-cols-2">
            {[
              ["Enterprise management","Connect finance, procurement, people, projects and business operations."],
              ["Education systems","Support academic journeys, institutional information and student services."],
              ["Financial solutions","Enable member services, lending, payments and financial visibility."],
              ["Industry platforms","Digitise sector-specific processes for agriculture, property, logistics and more."]
            ].map(([title,detail])=><article key={title} className="rounded-xl border bg-card p-5"><h3 className="font-semibold">{title}</h3><p className="mt-2 text-sm leading-6 text-muted-foreground">{detail}</p></article>)}
          </div>
        </div>
      </section>

      <Section eyebrow="Technology services" title="Expertise from strategy through delivery." intro="Whether you need a complete digital platform or specialist technical expertise, our services are designed to work together and support your long-term goals.">
        <div className="grid gap-px overflow-hidden rounded-xl border bg-border sm:grid-cols-2 lg:grid-cols-3">
          {coreServices.map((service)=>{const Icon=service.icon;return <Link key={service.title} to="/services" className="group bg-card p-6 transition hover:bg-accent/40"><span className="inline-flex rounded-lg bg-primary/10 p-2.5 text-primary"><Icon className="size-5"/></span><h3 className="mt-5 text-lg font-semibold">{service.title}</h3><p className="mt-2 min-h-16 text-sm leading-6 text-muted-foreground">{service.detail}</p><span className="mt-5 inline-flex items-center gap-2 text-sm font-medium text-primary">Learn more <ArrowUpRight className="size-4"/></span></Link>;})}
        </div>
      </Section>

      <section className="border-y bg-secondary/50">
        <div className="container-page grid gap-10 py-16 md:py-20 lg:grid-cols-2 lg:items-center">
          <div><p className="eyebrow text-primary">Connected financial technology</p><h2 className="mt-3 text-3xl font-semibold md:text-4xl">Make every transaction count.</h2><p className="mt-4 text-muted-foreground">{fintech.summary}</p><Button className="mt-7" asChild><Link to="/products/$slug" params={{slug:"fintech"}}>Explore payment solutions <ArrowRight/></Link></Button></div>
          <ul className="grid gap-3 sm:grid-cols-2">{fintech.capabilities.slice(0,6).map((item)=><li key={item} className="flex items-start gap-3 rounded-lg border bg-card p-4 text-sm"><Check className="mt-0.5 size-4 shrink-0 text-primary"/>{item}</li>)}</ul>
        </div>
      </section>

      <Section eyebrow="How we work" title="A clear path from idea to impact." intro="Every engagement starts with listening, a shared understanding of success and a delivery plan that keeps your priorities in focus.">
        <ol className="grid gap-6 md:grid-cols-2 lg:grid-cols-4">{steps.map((step)=><li key={step.n} className="border-t-2 border-foreground pt-5"><span className="font-mono text-sm text-primary">{step.n}</span><h3 className="mt-2 text-lg font-semibold">{step.t}</h3><p className="mt-2 text-sm leading-6 text-muted-foreground">{step.b}</p></li>)}</ol>
      </Section>

      <TestimonialsSection />
      <WebsiteReviewsSection />
      <PublicSiteContentSlot sections={["homepage","awards"]}/>
      <CtaBand title="Let's build something that moves your organisation forward." body="Tell us what you want to achieve. Our team will help you explore the right solution, understand the next steps and request a tailored quotation."/>
    </SiteLayout>
  );
}
}
