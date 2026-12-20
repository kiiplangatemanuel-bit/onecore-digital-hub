import { createFileRoute, Link } from "@tanstack/react-router";
import { useEffect, useState } from "react";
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
  ChevronLeft,
  ChevronRight,
  Sparkles,
  GraduationCap as GraduationCapIcon,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PublicSiteContentSlot } from "@/components/site/PublicSiteContentSlot";
import { TestimonialsSection } from "@/components/site/TestimonialsSection";
import { WebsiteReviewsSection } from "@/components/site/WebsiteReviewsSection";
import { CtaBand, Section } from "@/components/site/blocks";
import { getOffering, offerings, pageHead } from "@/lib/site";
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

const heroSlides = [
  {
    eyebrow: "OneCore Solutions Ltd · Enterprise technology partner",
    title: "Technology that moves organisations forward.",
    accent: "forward.",
    body: "Connect your people, processes and information with enterprise software, industry platforms and dependable ICT services built around the way you work.",
    primary: "Request a consultation",
    secondary: "Explore our solutions",
    imagePosition: "center",
  },
  {
    eyebrow: "Connected platforms · Clearer operations",
    title: "Bring your organisation into one connected workspace.",
    accent: "connected workspace.",
    body: "Unify finance, people, projects, customer service, approvals and reporting with systems designed to work together.",
    primary: "Explore OneCore platforms",
    secondary: "See how we work",
    imagePosition: "right",
  },
  {
    eyebrow: "Industry systems · Built around your work",
    title: "Digital solutions shaped around your industry.",
    accent: "your industry.",
    body: "From universities and SACCOs to healthcare, government, agriculture and enterprise, make complex operations simpler and more visible.",
    primary: "Explore industry solutions",
    secondary: "Talk to our team",
    imagePosition: "left",
  },
];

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

type ManagedHomepageItem = {
  id: number; title: string; slug: string; summary: string; body: string;
  image_url?: string | null; content_type?: "section" | "hero_slide" | "product";
  eyebrow?: string; accent_text?: string; primary_cta_label?: string; primary_cta_url?: string;
  secondary_cta_label?: string; secondary_cta_url?: string; sort_order?: number;
};

type PublicTenantWebsite = {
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
  const education = getOffering("education-management")!;
  const [activeHero, setActiveHero] = useState(0);
  const hostname = typeof window === "undefined" ? "" : window.location.hostname.toLowerCase();
  const staffHost = hostname.startsWith("staff.");
  const platformHost = isPlatformHostname(hostname);
  const homepageContent = useQuery({
    queryKey: ["public-site-content", "homepage"],
    queryFn: () => publicApiRequest<ManagedHomepageItem[]>("/public-site/homepage"),
    enabled: platformHost && isApiConfigured(),
    retry: false,
    staleTime: 0,
    refetchInterval: 3000,
    refetchOnWindowFocus: true,
  });
  const managedHeroSlides = (homepageContent.data ?? [])
    .filter((item) => item.content_type === "hero_slide")
    .sort((a, b) => (a.sort_order ?? 100) - (b.sort_order ?? 100))
    .map((item) => ({
      eyebrow: item.eyebrow || "OneCore Solutions Ltd",
      title: item.title,
      accent: item.accent_text || "",
      body: item.body || item.summary,
      primary: item.primary_cta_label || "Explore",
      primary_url: item.primary_cta_url || "/products",
      secondary: item.secondary_cta_label || "Get in touch",
      secondary_url: item.secondary_cta_url || "/support",
      image_url: item.image_url || null,
      imagePosition: "center",
    }));
  const slides = managedHeroSlides.length ? managedHeroSlides : heroSlides;
  useEffect(() => {
    if (activeHero >= slides.length) setActiveHero(0);
    const timer = window.setInterval(() => setActiveHero((current) => (current + 1) % Math.max(1, slides.length)), 7000);
    return () => window.clearInterval(timer);
  }, [activeHero, slides.length]);
  const currentHero = slides[Math.min(activeHero, Math.max(0, slides.length - 1))] ?? heroSlides[0];
  const heroImageUrl = "image_url" in currentHero && currentHero.image_url
    ? (currentHero.image_url.startsWith("/api/v1/") && getApiBaseUrl() ? getApiBaseUrl() + currentHero.image_url : currentHero.image_url)
    : null;
  const homepageImage = useQuery({
    queryKey: ["public-homepage-image-meta"],
    queryFn: () => publicApiRequest<{ published?: boolean; url?: string | null }>("/public/homepage-image/metadata"),
    enabled: platformHost && isApiConfigured(),
    retry: false,
    staleTime: 0,
    refetchInterval: 3000,
    refetchOnWindowFocus: true,
  });
  const publicAppearance = useQuery({
    queryKey: ["public-site-appearance"],
    queryFn: () => publicApiRequest<{
      section_backgrounds?: Record<string, string>;
      section_background_settings?: Record<string, { position?: string; fit?: "cover" | "contain" | "fill"; overlay?: number; scale?: number }>;
    }>("/public-site/appearance"),
    enabled: platformHost && isApiConfigured(),
    retry: false,
    staleTime: 0,
    refetchInterval: 3000,
    refetchOnWindowFocus: true,
  });
  const managedHeroPath = publicAppearance.data?.section_backgrounds?.hero;
  const homepageBackground = managedHeroPath && getApiBaseUrl()
    ? getApiBaseUrl() + managedHeroPath
    : homepageImage.data?.url && getApiBaseUrl()
      ? getApiBaseUrl() + homepageImage.data.url
      : hero;
  const heroAppearance = publicAppearance.data?.section_background_settings?.hero ?? {};
  const heroPosition = heroAppearance.position ?? currentHero.imagePosition;
  const heroFit = heroAppearance.fit ?? "cover";
  const heroScale = Math.min(200, Math.max(50, heroAppearance.scale ?? 100));
  const heroOverlay = Math.min(90, Math.max(0, heroAppearance.overlay ?? 0));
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
            © {new Date().getFullYear()} {brand.name}. All rights reserved.
          </div>
        </footer>
      </main>
    );
  }

  return (
    <SiteLayout>
      <div data-onecore-public-homepage="true">
      <div className="border-b border-white/10 bg-[var(--header-background)] text-white">
        <div className="container-page flex min-h-10 flex-wrap items-center justify-between gap-2 py-2 text-xs">
          <span className="font-semibold tracking-wide text-white/90">OneCore Solutions Ltd <span className="font-normal text-white/60">· Enterprise software and ICT services</span></span>
          <div className="flex items-center gap-4"><Link to="/trust" className="text-white/70 transition hover:text-white">Trust & Security</Link><Link to="/support" className="font-semibold text-orange-300 transition hover:text-white">Talk to our team <ArrowUpRight className="inline size-3.5" /></Link></div>
        </div>
      </div>
      <section className="home-hero relative isolate overflow-hidden bg-primary text-primary-foreground" data-onecore-public-homepage="true" aria-roledescription="carousel" aria-label="OneCore featured solutions">
        <div className="absolute inset-0 home-hero-overlay" />
        <div className="container-page relative z-10 grid min-h-[34rem] items-center gap-10 py-12 md:min-h-[39rem] md:py-16 lg:grid-cols-[1.02fr_.98fr] lg:gap-8">
          <div className="relative z-20 max-w-3xl" key={activeHero}>
            <p className="eyebrow animate-rise text-sky-300">{currentHero.eyebrow}</p>
            <h1 className="animate-rise mt-5 text-4xl font-bold leading-[1.06] tracking-tight md:text-5xl lg:text-[4.15rem]">
              {currentHero.accent && currentHero.title.includes(currentHero.accent) ? currentHero.title.replace(currentHero.accent, "") : currentHero.title}<span className="text-[var(--accent)]">{currentHero.accent && currentHero.title.includes(currentHero.accent) ? currentHero.accent : ""}</span>
            </h1>
            <p className="animate-rise mt-6 max-w-2xl text-base leading-7 text-blue-50/90 md:text-lg md:leading-8">{currentHero.body}</p>
            <div className="animate-rise mt-8 flex flex-wrap gap-3">
              <Button variant="hero" size="lg" asChild><a href={"primary_url" in currentHero ? currentHero.primary_url : (activeHero===1?"/products":activeHero===2?"/solutions":"/services")}>{currentHero.primary} <ArrowRight /></a></Button>
              <Button variant="ink" size="lg" asChild><a href={"secondary_url" in currentHero ? currentHero.secondary_url : "/support"}>{currentHero.secondary} <ArrowUpRight /></a></Button>
            </div>
            <div className="mt-9 flex flex-wrap gap-x-6 gap-y-2 border-t border-white/20 pt-5 text-xs font-semibold uppercase tracking-[.12em] text-white/65">
              <span>Enterprise software</span><span>Industry solutions</span><span>ICT services</span>
            </div>
            <div className="mt-7 flex items-center gap-3">
              <button type="button" aria-label="Previous featured slide" onClick={()=>setActiveHero((activeHero+slides.length-1)%slides.length)} className="inline-flex size-10 items-center justify-center rounded-full border border-white/35 transition hover:bg-white/10 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-300"><ChevronLeft className="size-4"/></button>
              {slides.map((slide,index)=><button key={slide.title} type="button" aria-label={"Show slide "+(index+1)} aria-pressed={activeHero===index} onClick={()=>setActiveHero(index)} className={"h-2 rounded-full transition-all "+(activeHero===index?"w-9 bg-sky-300":"w-2 bg-white/45 hover:bg-white/80")}/>)}
              <button type="button" aria-label="Next featured slide" onClick={()=>setActiveHero((activeHero+1)%slides.length)} className="inline-flex size-10 items-center justify-center rounded-full border border-white/35 transition hover:bg-white/10 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-300"><ChevronRight className="size-4"/></button>
            </div>
          </div>
          <div className="relative min-w-0">
            <div className="absolute -inset-5 rounded-[2rem] bg-sky-400/15 blur-2xl" />
            <div className="relative overflow-hidden rounded-[1.75rem] border border-white/20 bg-white/10 p-2 shadow-2xl backdrop-blur-sm">
              <img src={heroImageUrl || homepageBackground} alt={currentHero.title || "OneCore technology and digital services"} width={1600} height={1104} className="aspect-[5/4] w-full rounded-[1.25rem] object-cover md:aspect-[4/3]" style={{objectPosition:heroPosition,objectFit:heroFit,transform:`scale(${heroScale/100})`}} />
              <div className="absolute inset-x-2 bottom-2 rounded-b-[1.2rem] bg-gradient-to-t from-[#061d3d]/95 via-[#061d3d]/65 to-transparent px-5 pb-5 pt-16 md:px-7 md:pb-7">
                <p className="text-xs font-semibold uppercase tracking-[.18em] text-[var(--accent)]">OneCore ecosystem</p>
                <p className="mt-2 text-xl font-semibold text-white md:text-2xl">{currentHero.primary}</p>
                <p className="mt-1 max-w-md text-sm leading-6 text-white/80">{currentHero.body}</p>
              </div>
            </div>
            <div className="absolute -bottom-5 -left-4 hidden items-center gap-3 rounded-2xl border border-white/15 bg-[var(--header-background)]/95 px-4 py-3 shadow-xl sm:flex">
              <span className="grid size-10 place-items-center rounded-xl bg-sky-300/15 text-sky-200"><ShieldCheck className="size-5"/></span>
              <span><span className="block text-sm font-semibold text-white">Built around your work</span><span className="block text-xs text-blue-100/70">Connected. Governed. Scalable.</span></span>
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
          ].map(([title,body]) => <article key={title} className="rounded-2xl border bg-card p-6 shadow-sm transition duration-300 hover:-translate-y-1 hover:shadow-lg"><h3 className="text-lg font-semibold">{title}</h3><p className="mt-3 text-sm leading-7 text-muted-foreground">{body}</p></article>)}
        </div>
      </Section>

      <section className="bg-[var(--header-background)] py-8 text-white">
        <div className="container-page grid gap-5 sm:grid-cols-2 lg:grid-cols-5">
          {[
            [Sparkles,"Innovation driven","Practical technology shaped around real work."],
            [ShieldCheck,"Secure & reliable","Governance and access controls built in."],
            [Building2,"Customer focused","Solutions designed around each organisation."],
            [Workflow,"Connected operations","People, processes and information together."],
            [ArrowUpRight,"Long-term partner","Support from strategy through delivery."],
          ].map(([Icon,title,body])=>{const I=Icon as typeof Sparkles;return <div key={title as string} className="flex items-start gap-3 rounded-xl border border-white/10 bg-white/5 p-4 transition hover:bg-white/10"><I className="mt-0.5 size-5 shrink-0 text-sky-300"/><div><h3 className="text-sm font-semibold">{title as string}</h3><p className="mt-1 text-xs leading-5 text-blue-100/70">{body as string}</p></div></div>;})}
        </div>
      </section>

      <Section eyebrow="Solutions by industry" title="Solutions for the sectors that keep our economy moving." intro="From education and healthcare to finance, government and enterprise, we shape technology around the realities of each industry.">
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {sectors.slice(0,9).map((sector) => { const Icon=sector.icon; return <Link key={sector.slug} to="/products/$slug" params={{slug:sector.slug}} className="group rounded-2xl border bg-card p-6 shadow-sm transition duration-300 hover:-translate-y-1 hover:shadow-lg md:p-7"><span className="inline-flex rounded-lg bg-primary/10 p-2.5 text-primary"><Icon className="size-5"/></span><h3 className="mt-5 text-lg font-semibold">{sector.title}</h3><p className="mt-2 min-h-16 text-sm leading-6 text-muted-foreground">{sector.detail}</p><span className="mt-5 inline-flex items-center gap-2 text-sm font-medium text-primary">Explore solution <ArrowUpRight className="size-4"/></span></Link>; })}
        </div>
        <div className="mt-7"><Button variant="outline" asChild><Link to="/solutions">View all industry solutions <ArrowRight /></Link></Button></div>
      </Section>

      <section className="border-y bg-secondary/50">
        <div className="container-page grid gap-10 py-16 md:py-20 lg:grid-cols-[.95fr_1.05fr] lg:items-center">
          <div>
            <p className="eyebrow text-primary">Featured platform · University Management System</p>
            <h2 className="mt-3 text-3xl font-semibold md:text-4xl">One connected view of the student and institutional journey.</h2>
            <p className="mt-4 leading-7 text-muted-foreground">{education.summary}</p>
            <ul className="mt-6 grid gap-3 sm:grid-cols-2">{education.capabilities.slice(0,6).map(item=><li key={item} className="flex items-start gap-2 text-sm"><Check className="mt-0.5 size-4 shrink-0 text-primary"/><span>{item}</span></li>)}</ul>
            <Button className="mt-7" asChild><Link to="/products/$slug" params={{slug:"education-management"}}>Explore education management <ArrowRight/></Link></Button>
          </div>
          <div className="relative overflow-hidden rounded-2xl border bg-[#142536] p-6 text-white shadow-elevated md:p-8">
            <div className="absolute -right-16 -top-16 size-64 rounded-full border border-white/10"/>
            <div className="absolute -right-5 -top-5 size-44 rounded-full border border-orange-300/20"/>
            <div className="relative">
              <div className="flex items-center justify-between gap-3"><span className="text-xs font-semibold uppercase tracking-[.18em] text-orange-300">University operations</span><GraduationCapIcon className="size-7 text-orange-300"/></div>
              <div className="mt-7 grid grid-cols-2 gap-3">
                {["Admissions & registry","Student portal","Lecturer workspace","Finance & fees","Examinations","Executive reporting"].map((item,index)=><div key={item} className="rounded-xl border border-white/10 bg-white/5 p-4"><span className="font-mono text-xs text-orange-300">0{index+1}</span><p className="mt-2 text-sm font-semibold">{item}</p></div>)}
              </div>
              <p className="mt-6 text-sm leading-6 text-white/65">Role-based access connects students, lecturers, registry, finance and institutional leadership through governed workflows.</p>
            </div>
          </div>
        </div>
      </section>

      <Section eyebrow="Explore OneCore platforms" title="Purpose-built systems. Connected capabilities." intro="Start with the platform that fits your organisation, then connect the capabilities your teams need as you grow.">
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {offerings.filter(item=>["corporate-management","financial-institutions","healthcare-management","agriculture-dairy","hospitality-property","fleet-management"].includes(item.slug)).map((item)=>{const Icon=item.icon;return <Link key={item.slug} to="/products/$slug" params={{slug:item.slug}} className="group rounded-xl border bg-card p-6 transition hover:-translate-y-1 hover:shadow-elevated"><span className="inline-flex rounded-xl bg-primary/10 p-3 text-primary"><Icon className="size-5"/></span><h3 className="mt-5 text-lg font-semibold">{item.name}</h3><p className="mt-2 text-sm leading-6 text-muted-foreground">{item.short}</p><span className="mt-5 inline-flex items-center gap-2 text-sm font-semibold text-primary">Explore platform <ArrowUpRight className="size-4 transition-transform group-hover:translate-x-1 group-hover:-translate-y-1"/></span></Link>;})}
        </div>
        <div className="mt-7"><Button variant="outline" asChild><Link to="/products">View all products and platforms <ArrowRight/></Link></Button></div>
      </Section>

      <Section eyebrow="Technology services" title="Expertise from strategy through delivery." intro="Whether you need a complete digital platform or specialist technical expertise, our services are designed to work together and support your long-term goals.">
        <div className="grid gap-px overflow-hidden rounded-xl border bg-border sm:grid-cols-2 lg:grid-cols-3">
          {coreServices.map((service)=>{const Icon=service.icon;return <Link key={service.title} to="/services" className="group rounded-2xl border bg-card p-6 shadow-sm transition duration-300 hover:-translate-y-1 hover:shadow-lg"><span className="inline-flex rounded-lg bg-primary/10 p-2.5 text-primary"><Icon className="size-5"/></span><h3 className="mt-5 text-lg font-semibold">{service.title}</h3><p className="mt-2 min-h-16 text-sm leading-6 text-muted-foreground">{service.detail}</p><span className="mt-5 inline-flex items-center gap-2 text-sm font-medium text-primary">Learn more <ArrowUpRight className="size-4"/></span></Link>;})}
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
      </div>
    </SiteLayout>
  );
}
