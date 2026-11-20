import { createFileRoute, Link } from "@tanstack/react-router";
import { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiRequest, getApiBaseUrl } from "@/lib/api";
import { ArrowRight, ArrowUpRight, Check, ShieldCheck, Cloud, Landmark, Zap, Headset, GraduationCap, HeartPulse, Users, Pill, FlaskConical, House, BedDouble, Utensils, Settings } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { CtaBand, Section } from "@/components/site/blocks";
import { getOffering, offerings, pageHead } from "@/lib/site";
// Pexels free-to-use hero photograph (RDNE Stock project, photo 7491551).
const hero = "https://images.pexels.com/photos/7491551/pexels-photo-7491551.jpeg?auto=compress&cs=tinysrgb&w=1600";

export const Route = createFileRoute("/")({
  head: () =>
    pageHead({
      title: "OneCore Technologies — Infrastructure, security, mobile, data and fintech",
      description:
        "OneCore Technologies Ltd builds and runs the systems Kenyan businesses depend on: hosting, security, mobile apps, data and M-Pesa, KRA eTIMS and SHA integrations.",
      path: "/",
    }),
  component: Home,
});

const steps = [
  { n: "01", t: "Understand your business", b: "We map your operations, systems, risks and goals before recommending a solution." },
  { n: "02", t: "Design the right solution", b: "Architecture, integrations, security controls and delivery milestones agreed up front." },
  { n: "03", t: "Build and connect", b: "Applications, payments, workflows and data systems delivered in practical stages." },
  { n: "04", t: "Support and improve", b: "We monitor, maintain and improve what we deliver — one accountable technology partner." },
];

type PublicTenantWebsite = {
  brand: { name: string; tagline: string; logo_url: string; favicon_url?: string; primary_color: string; accent_color: string; font_family: string; contact_email: string; contact_phone: string; address: string; about: string; social_links: Record<string, string>; seo_title: string; seo_description: string };
  pages: Array<{ id: number; slug: string; title: string; summary: string; body: string; page_type: string; published: boolean; sort_order: number }>;
  footer_attribution?: string;
};

function Home() {
  const fintech = getOffering("fintech")!;
  const hostname = typeof window === "undefined" ? "" : window.location.hostname.toLowerCase();
  const platformHost = !hostname || hostname === "onecore.co.ke" || hostname === "www.onecore.co.ke" ||
    hostname === "onecore-digital-hub.vercel.app" || hostname.endsWith(".vercel.app") ||
    hostname === "localhost" || hostname === "127.0.0.1";
  const homepageImage = useQuery({
    queryKey: ["public-homepage-hero-image"],
    queryFn: () => apiRequest<{ url?: string | null }>("/public/homepage-image/metadata"),
    retry: false,
    staleTime: 0,
    refetchInterval: 15_000,
    refetchIntervalInBackground: true,
  });
  const publishedHero = homepageImage.data?.url && getApiBaseUrl()
    ? getApiBaseUrl() + homepageImage.data.url
    : hero;
  const tenantWebsite = useQuery({
    queryKey: ["public-tenant-website", hostname],
    queryFn: () => apiRequest<PublicTenantWebsite>("/website/public?host=" + encodeURIComponent(hostname)),
    enabled: !platformHost,
    retry: false,
  });
  useEffect(() => {
    if (!platformHost && tenantWebsite.data?.brand) {
      document.title = tenantWebsite.data.brand.seo_title || tenantWebsite.data.brand.name;
      let description = document.querySelector('meta[name="description"]');
      if (!description) {
        description = document.createElement("meta");
        description.setAttribute("name", "description");
        document.head.appendChild(description);
      }
      description.setAttribute("content", tenantWebsite.data.brand.seo_description || tenantWebsite.data.brand.tagline || "");
      const faviconUrl = tenantWebsite.data.brand.favicon_url || "";
      if (/^https?:\/\//i.test(faviconUrl)) {
        let icon = document.querySelector('link[rel="icon"]') as HTMLLinkElement | null;
        if (!icon) { icon = document.createElement("link"); icon.rel = "icon"; document.head.appendChild(icon); }
        icon.href = faviconUrl;
      }
    }
  }, [platformHost, tenantWebsite.data]);
  if (!platformHost) {
    if (tenantWebsite.isPending) return <main className="min-h-screen grid place-items-center p-8 text-sm text-muted-foreground">Loading website…</main>;
    if (tenantWebsite.isError || !tenantWebsite.data) return <main className="min-h-screen grid place-items-center p-8"><div className="max-w-lg text-center"><h1 className="text-2xl font-semibold">Website unavailable</h1><p className="mt-3 text-sm text-muted-foreground">This domain is not connected to an active published website.</p></div></main>;
    const { brand, pages } = tenantWebsite.data;
    const requestedSlug = new URLSearchParams(window.location.search).get("page");
    const selectedPage = pages.find(page => page.slug === requestedSlug);
    const safeLogo = /^https?:\/\//i.test(brand.logo_url) ? brand.logo_url : "";
    const socials = Object.entries(brand.social_links || {}).filter(([, url]) => /^https?:\/\//i.test(url));
    return <main className="min-h-screen bg-white text-slate-900" style={{ fontFamily: brand.font_family === "system" ? "inherit" : brand.font_family }}>
      <header className="border-b" style={{ borderColor: brand.primary_color + "33" }}>
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-5 py-5">
          <a href="/" className="flex items-center gap-3 font-semibold text-xl" style={{ color: brand.primary_color }}>
            {safeLogo ? <img src={safeLogo} alt={brand.name} className="max-h-12 max-w-40 object-contain"/> : null}<span>{brand.name}</span>
          </a>
          <nav aria-label="Website navigation" className="flex flex-wrap gap-4 text-sm">
            <a href="/">Home</a>{pages.map(page => <a key={page.id} href={"/?page=" + encodeURIComponent(page.slug)}>{page.title}</a>)}<a href="/login" className="font-semibold" style={{color:brand.primary_color}}>Staff sign in</a>
          </nav>
        </div>
      </header>
      <section className="mx-auto max-w-6xl px-5 py-16 md:py-24">
        <p className="text-xs font-semibold uppercase tracking-[.2em]" style={{ color: brand.accent_color }}>{brand.name}</p>
        <h1 className="mt-4 max-w-4xl text-4xl font-bold leading-tight md:text-6xl" style={{ color: brand.primary_color }}>{selectedPage?.title || brand.name}</h1>
        <p className="mt-5 max-w-3xl text-lg text-slate-600">{selectedPage?.summary || brand.tagline}</p>
        <div className="mt-10 max-w-3xl whitespace-pre-wrap leading-8 text-slate-700">{selectedPage?.body || brand.about || "Welcome. Our website is being prepared."}</div>
        {!selectedPage && pages.filter(page => page.page_type !== "home").length > 0 ? <div className="mt-14 grid gap-5 md:grid-cols-2">{pages.filter(page => page.page_type !== "home").map(page => <a key={page.id} href={"/?page=" + encodeURIComponent(page.slug)} className="rounded-xl border p-6 transition hover:shadow-md" style={{ borderColor: brand.primary_color + "33" }}><h2 className="text-xl font-semibold" style={{ color: brand.primary_color }}>{page.title}</h2><p className="mt-2 text-sm text-slate-600">{page.summary}</p></a>)}</div> : null}
      </section>
      <footer className="mt-10 border-t bg-slate-50"><div className="mx-auto flex max-w-6xl flex-wrap justify-between gap-6 px-5 py-8 text-sm text-slate-600">
        <div><p className="font-semibold text-slate-900">{brand.name}</p>{brand.address ? <p className="mt-1">{brand.address}</p> : null}</div>
        <div className="flex flex-col gap-2">{brand.contact_email ? <a href={"mailto:" + brand.contact_email}>{brand.contact_email}</a> : null}{brand.contact_phone ? <a href={"tel:" + brand.contact_phone}>{brand.contact_phone}</a> : null}{socials.map(([name, url]) => <a key={name} href={url} target="_blank" rel="noreferrer">{name}</a>)}</div>
        <p className="w-full border-t pt-4 text-xs" style={{borderColor:brand.primary_color+"22"}}>{tenantWebsite.data.footer_attribution||"Powered by OneCore Technologies Ltd"}</p></div></footer>
    </main>;
  }

  return (
    <SiteLayout>
      <section className="relative isolate overflow-hidden bg-[#f4f8ff]">
        <div className="absolute inset-0 -z-10 bg-[linear-gradient(110deg,#f8fbff_0%,#edf4ff_58%,#dceaff_100%)]" />
        <div className="container-page grid min-h-[390px] items-center gap-5 py-9 md:min-h-[440px] md:grid-cols-[1.02fr_.98fr] md:py-12">
          <div className="relative z-10 max-w-3xl">
            <h1 className="text-4xl font-bold leading-[1.08] tracking-tight text-[#071b53] md:text-5xl xl:text-6xl">
              Powering Your Business<br/>with <span className="text-[#1262e9]">Smart Digital Solutions</span>
            </h1>
            <p className="mt-5 max-w-xl text-base leading-7 text-slate-700 md:text-lg">
              OneCore brings together powerful business modules, seamless integrations and intelligent tools to help you work smarter, boost productivity and grow your business.
            </p>
            <div className="mt-7 flex flex-wrap gap-3">
              <Button size="lg" asChild><Link to="/register"><Zap className="mr-1 size-4"/> Get Started <ArrowRight/></Link></Button>
              <Button variant="outline" size="lg" asChild><Link to="/solutions"><span className="mr-1">▶</span> Watch Demo</Link></Button>
            </div>
          </div>
          <div className="relative min-w-0 self-stretch">
            <div className="absolute inset-y-0 right-[-8vw] w-[115%] rounded-l-[48%] bg-gradient-to-br from-blue-100 via-white to-blue-500/30"/>
            <div className="relative flex h-full min-h-[280px] items-center justify-center overflow-hidden md:min-h-[400px]">
              <img src={publishedHero} alt="Businesswoman in a blue blazer working on a laptop in a modern office" width={1600} height={1104} className="h-full max-h-[420px] w-full rounded-2xl object-cover shadow-xl"/>
              <div className="absolute right-2 top-8 rounded-xl border border-white/80 bg-white/90 px-4 py-3 shadow-lg backdrop-blur sm:right-4">
                <p className="text-xs font-bold text-[#071b53]">Reliable <span className="px-1 text-blue-600">•</span> Secure <span className="px-1 text-blue-600">•</span> Scalable</p>
                <div className="mt-2 flex items-center justify-around gap-5 text-blue-600"><ShieldCheck className="size-7"/><Cloud className="size-7"/><Landmark className="size-7"/></div>
              </div>
            </div>
          </div>
        </div>
      </section>

      <section className="relative z-10 -mt-1 bg-[#f7f9fd]">
        <div className="container-page grid gap-3 py-4 sm:grid-cols-2 lg:grid-cols-4">
          {[
            {icon:Zap,title:"All-in-One Platform",body:"Manage multiple business functions from one platform.",tone:"bg-blue-600"},
            {icon:ShieldCheck,title:"Enterprise-Grade Security",body:"Your data is always protected with advanced security.",tone:"bg-violet-600"},
            {icon:Cloud,title:"Cloud Ready",body:"Access your business anytime, anywhere.",tone:"bg-emerald-600"},
            {icon:Headset,title:"Dedicated Support",body:"Get expert help when you need it.",tone:"bg-orange-500"},
          ].map(item=><div key={item.title} className="flex min-h-[94px] items-center gap-4 rounded-xl border border-slate-100 bg-white p-4 shadow-[0_4px_18px_rgba(15,45,90,.08)]">
            <span className={`grid size-14 shrink-0 place-items-center rounded-full text-white ${item.tone}`}><item.icon className="size-7"/></span>
            <div><h2 className="text-sm font-bold text-[#071b53] md:text-base">{item.title}</h2><p className="mt-1 text-xs leading-4 text-slate-600">{item.body}</p></div>
          </div>)}
        </div>
      </section>

      <section className="bg-[#f7f9fd] pb-10 pt-3">
        <div className="container-page">
          <div className="mb-5 text-center">
            <h2 className="text-2xl font-bold tracking-tight text-[#071b53] md:text-3xl">Solutions for Every Industry</h2>
            <p className="mt-1 text-sm text-slate-600 md:text-base">Tailored solutions to meet the unique needs of your industry.</p>
          </div>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-9">
            {[
              {name:"Education",icon:GraduationCap,tone:"bg-blue-100 text-blue-700"},
              {name:"Healthcare",icon:HeartPulse,tone:"bg-blue-100 text-blue-700"},
              {name:"SACCO",icon:Users,tone:"bg-emerald-100 text-emerald-700"},
              {name:"Pharmacy",icon:Pill,tone:"bg-orange-100 text-orange-700"},
              {name:"Laboratory",icon:FlaskConical,tone:"bg-blue-100 text-blue-700"},
              {name:"Property",icon:House,tone:"bg-emerald-100 text-emerald-700"},
              {name:"Hotel",icon:BedDouble,tone:"bg-violet-100 text-violet-700"},
              {name:"Restaurant",icon:Utensils,tone:"bg-orange-100 text-orange-700"},
              {name:"Services",icon:Settings,tone:"bg-blue-100 text-blue-700"},
            ].map(item=><Link key={item.name} to="/solutions" className={`flex min-h-[82px] flex-col items-center justify-center gap-2 rounded-xl px-2 py-3 text-center transition hover:-translate-y-0.5 hover:shadow-md ${item.tone}`}>
              <item.icon className="size-7"/><span className="text-xs font-semibold text-[#071b53]">{item.name}</span>
            </Link>)}
          </div>
        </div>
      </section>

      <Section eyebrow="One connected platform" title="The tools your teams need. Connected in one place." intro="Bring core business operations into a secure workspace, with modules and permissions configured for your organisation.">
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {offerings.map((o) => (
            <Link key={o.slug} to="/products/$slug" params={{ slug: o.slug }} className="group rounded-2xl border bg-card p-6 transition-all hover:-translate-y-1 hover:border-primary/40 hover:shadow-lg">
              <span className="grid size-12 place-items-center rounded-xl bg-primary/10 text-primary"><o.icon className="size-6"/></span>
              <h3 className="mt-5 text-lg font-semibold">{o.name}</h3>
              <p className="mt-2 min-h-12 text-sm leading-6 text-muted-foreground">{o.short}</p>
              <span className="mt-5 inline-flex items-center gap-2 text-sm font-semibold text-primary">Explore service <ArrowUpRight className="size-4 transition-transform group-hover:translate-x-1 group-hover:-translate-y-1"/></span>
            </Link>
          ))}
          <Link to="/solutions" className="flex min-h-52 flex-col justify-between rounded-2xl bg-slate-950 p-6 text-white transition hover:bg-slate-900">
            <p className="text-xs font-semibold uppercase tracking-[.18em] text-blue-200">Business solutions</p>
            <div><p className="text-2xl font-semibold">Solve real operational challenges.</p><span className="mt-4 inline-flex items-center gap-2 text-sm font-semibold text-blue-200">Browse solutions <ArrowRight className="size-4"/></span></div>
          </Link>
        </div>
      </Section>

      <section className="border-y bg-slate-50">
        <div className="container-page grid gap-12 py-16 md:py-24 lg:grid-cols-2">
          <div>
            <p className="eyebrow text-primary">Payments and financial operations</p>
            <h2 className="mt-3 text-3xl font-semibold tracking-tight text-slate-950 md:text-4xl">Collect, reconcile and report with confidence.</h2>
            <p className="mt-4 max-w-lg text-muted-foreground">{fintech.summary}</p>
            <Button className="mt-8" asChild><Link to="/products/$slug" params={{ slug: "fintech" }}>Explore financial integrations <ArrowRight /></Link></Button>
          </div>
          <ul className="grid gap-3 sm:grid-cols-2">
            {fintech.capabilities.map((c) => <li key={c} className="flex items-start gap-3 rounded-xl border bg-white p-4 text-sm shadow-sm"><Check className="mt-0.5 size-4 shrink-0 text-primary"/>{c}</li>)}
          </ul>
        </div>
      </section>

      <Section eyebrow="Designed around your industry" title="Flexible workflows for the way your organisation works." intro="OneCore supports a broad range of operational environments, with role-based access, approvals and connected reporting.">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {[
            ["Retail and distribution","POS, stock, purchasing and payments"],
            ["Education","Admissions, students, fees and school operations"],
            ["Healthcare","Hospital, pharmacy and laboratory workflows"],
            ["SACCO and finance","Member accounts, transactions and reconciliation"],
            ["Property and hospitality","Tenants, facilities, hotel and restaurant operations"],
            ["Professional services","Customers, projects, billing and team operations"],
          ].map(([name,description])=><div key={name} className="rounded-xl border bg-card p-5"><h3 className="font-semibold">{name}</h3><p className="mt-2 text-sm text-muted-foreground">{description}</p></div>)}
        </div>
        <div className="mt-7"><Button variant="outline" asChild><Link to="/solutions">View all solutions <ArrowRight/></Link></Button></div>
      </Section>

      <section className="border-y bg-white">
        <div className="container-page grid gap-12 py-16 md:py-24 lg:grid-cols-2">
          <div><p className="eyebrow text-primary">How we work</p><h2 className="mt-3 text-3xl font-semibold md:text-4xl">From first conversation to reliable operations.</h2><p className="mt-4 max-w-lg text-muted-foreground">A clear, collaborative delivery process keeps your teams informed from planning through launch and ongoing support.</p></div>
          <ol className="grid gap-6 sm:grid-cols-2">{steps.map(s=><li key={s.n} className="border-t-2 border-slate-900 pt-4"><span className="font-mono text-sm text-primary">{s.n}</span><h3 className="mt-2 font-semibold">{s.t}</h3><p className="mt-2 text-sm leading-6 text-muted-foreground">{s.b}</p></li>)}</ol>
        </div>
      </section>

      <Section eyebrow="Resources and support" title="Everything you need to get moving." intro="Explore the OneCore platform, integrate your systems and find help when your team needs it.">
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[
            {to:"/pricing",title:"Pricing",body:"Understand engagement options and request a quote."},
            {to:"/developers",title:"Developers",body:"Explore APIs, integrations and developer resources."},
            {to:"/docs",title:"Documentation",body:"Read platform guides and practical references."},
            {to:"/support",title:"Support centre",body:"Get assistance and follow up on support requests."},
          ].map(item=><Link key={item.to} to={item.to} className="rounded-xl border p-5 transition hover:border-primary/40 hover:shadow-md"><h3 className="font-semibold">{item.title}</h3><p className="mt-2 text-sm text-muted-foreground">{item.body}</p><span className="mt-4 inline-flex items-center gap-2 text-sm font-semibold text-primary">Learn more <ArrowRight className="size-4"/></span></Link>)}
        </div>
      </Section>

      <Section eyebrow="Your OneCore account" title="Your organisation. Your people. One workspace." intro="Customers manage services, billing, subscriptions, team access, support tickets and reports from a single secure OneCore workspace.">
        <div className="flex flex-wrap gap-3"><Button variant="outline" asChild><Link to="/login">Customer login</Link></Button><Button asChild><Link to="/register">Create an account <ArrowRight/></Link></Button><Button variant="ghost" asChild><Link to="/trust">Trust and security <ShieldCheck/></Link></Button></div>
      </Section>

      <CtaBand title="Ready to connect your business with OneCore?" body="Tell us what you need to improve, integrate or build. We'll help you define a clear next step." />
    </SiteLayout>
  );
}
