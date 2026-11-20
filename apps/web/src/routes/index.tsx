import { createFileRoute, Link } from "@tanstack/react-router";
import { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiRequest } from "@/lib/api";
import { ArrowRight, ArrowUpRight, Check, ShieldCheck, Cloud, Smartphone, BarChart3, Landmark, Server, Sparkles } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { CtaBand, Section } from "@/components/site/blocks";
import { getOffering, offerings, pageHead } from "@/lib/site";
import hero from "@/assets/hero-infrastructure.jpg";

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
      <section className="relative isolate overflow-hidden bg-slate-50">
        <div className="absolute inset-0 -z-10 bg-[radial-gradient(circle_at_12%_15%,rgba(35,110,220,0.10),transparent_36%),linear-gradient(115deg,#f8fbff_0%,#ffffff_58%,#eef4fb_100%)]" />
        <div className="container-page grid min-h-[620px] items-center gap-12 py-14 md:py-20 lg:grid-cols-[1.03fr_.97fr]">
          <div className="relative z-10">
            <div className="inline-flex items-center gap-2 rounded-full border border-blue-200 bg-white/80 px-4 py-2 text-xs font-semibold text-blue-800 shadow-sm">
              <Sparkles className="size-3.5" /> Technology that moves business forward
            </div>
            <p className="eyebrow mt-8 text-primary">OneCore Technologies Ltd · Kenya</p>
            <h1 className="mt-4 max-w-2xl text-4xl font-bold leading-[1.04] tracking-tight text-slate-950 md:text-6xl xl:text-7xl">
              One platform. <span className="text-primary">Every part</span> of your business connected.
            </h1>
            <p className="mt-6 max-w-xl text-base leading-7 text-slate-600 md:text-lg">
              Run your operations with connected finance, people, inventory, payments and industry workflows — supported by secure infrastructure and integrations.
            </p>
            <div className="mt-9 flex flex-wrap gap-3">
              <Button size="lg" asChild><Link to="/register">Get Started <ArrowRight /></Link></Button>
              <Button variant="outline" size="lg" asChild><Link to="/solutions">Explore solutions <ArrowUpRight /></Link></Button>
            </div>
            <div className="mt-10 flex flex-wrap items-center gap-x-6 gap-y-3 text-sm text-slate-600">
              <span className="inline-flex items-center gap-2"><ShieldCheck className="size-4 text-primary"/> Secure access controls</span>
              <span className="inline-flex items-center gap-2"><Check className="size-4 text-primary"/> Connected workflows</span>
              <span className="inline-flex items-center gap-2"><Cloud className="size-4 text-primary"/> Cloud-ready platform</span>
            </div>
          </div>
          <div className="relative mx-auto w-full max-w-2xl">
            <div className="absolute -inset-5 rounded-[2rem] bg-blue-200/40 blur-2xl" />
            <div className="relative overflow-hidden rounded-3xl border border-white bg-slate-900 shadow-2xl">
              <img src={hero} alt="Modern digital infrastructure and connected technology systems" width={1600} height={1104} className="h-[340px] w-full object-cover sm:h-[430px] lg:h-[500px]"/>
              <div className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-slate-950 via-slate-950/75 to-transparent p-6 pt-24 text-white sm:p-8 sm:pt-28">
                <p className="text-xs font-semibold uppercase tracking-[.2em] text-blue-200">OneCore Digital Hub</p>
                <p className="mt-2 max-w-md text-2xl font-semibold leading-tight sm:text-3xl">Your business operations, working together.</p>
              </div>
              <div className="absolute left-4 top-4 rounded-xl border border-white/20 bg-slate-950/70 px-4 py-3 text-white backdrop-blur sm:left-6 sm:top-6">
                <p className="text-[10px] uppercase tracking-wider text-blue-200">Connected platform</p><p className="mt-1 text-sm font-semibold">OneCore ecosystem</p>
              </div>
            </div>
            <div className="relative -mt-5 ml-auto mr-3 flex max-w-[90%] flex-wrap items-center gap-3 rounded-2xl border bg-white p-4 shadow-xl sm:mr-7">
              <span className="grid size-10 place-items-center rounded-xl bg-blue-50 text-primary"><ShieldCheck className="size-5"/></span>
              <div className="min-w-0 flex-1"><p className="text-sm font-semibold text-slate-900">Built for secure operations</p><p className="text-xs text-slate-500">Roles, approvals and audit-ready workflows</p></div>
            </div>
          </div>
        </div>
      </section>

      <section className="border-y bg-white">
        <div className="container-page grid gap-6 py-8 sm:grid-cols-2 lg:grid-cols-4">
          {[
            {icon:Server,title:"Infrastructure",body:"Hosting, deployment and operations"},
            {icon:ShieldCheck,title:"Security",body:"Access, protection and governance"},
            {icon:Smartphone,title:"Digital products",body:"Web and mobile experiences"},
            {icon:Landmark,title:"Financial integrations",body:"Payments, tax and reconciliation"},
          ].map(item=><div key={item.title} className="flex items-center gap-3"><span className="grid size-11 shrink-0 place-items-center rounded-xl bg-blue-50 text-primary"><item.icon className="size-5"/></span><div><p className="text-sm font-semibold text-slate-900">{item.title}</p><p className="text-xs text-slate-500">{item.body}</p></div></div>)}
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
