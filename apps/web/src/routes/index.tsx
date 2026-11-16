import { createFileRoute, Link } from "@tanstack/react-router";
import { ArrowRight, ArrowUpRight, Check } from "lucide-react";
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
  { n: "01", t: "Assess", b: "We map your systems, risks and goals before proposing anything." },
  { n: "02", t: "Design", b: "Architecture, integrations and security controls agreed up front." },
  { n: "03", t: "Build & integrate", b: "Applications, payments and data pipelines delivered in stages." },
  { n: "04", t: "Operate", b: "We monitor, maintain and improve what we ship — one team, accountable." },
];

function Home() {
  const fintech = getOffering("fintech")!;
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
          <p className="eyebrow animate-rise text-primary">OneCore Technologies Ltd</p>
          <h1 className="animate-rise mt-5 max-w-2xl text-4xl font-semibold leading-[1.05] md:text-6xl lg:text-7xl">
            One partner for the systems your business runs on.
          </h1>
          <p className="animate-rise mt-6 max-w-xl text-base text-ink-muted md:text-lg">
            Hosting, security, mobile apps, data and financial integrations — designed, built and operated by one accountable team.
          </p>
          <div className="animate-rise mt-9 flex flex-wrap gap-3">
            <Button variant="hero" size="lg" asChild>
              <Link to="/register">Get Started <ArrowRight /></Link>
            </Button>
            <Button variant="ink" size="lg" asChild>
              <Link to="/products">Explore services</Link>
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

      <Section eyebrow="What we deliver" title="Five disciplines. One accountable technology partner." intro="From the first architecture decision to ongoing operations, OneCore brings the people, engineering and integrations together around measurable business needs.">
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
                Learn more <ArrowUpRight className="size-4 transition-transform group-hover:-translate-y-0.5 group-hover:translate-x-0.5" />
              </span>
            </Link>
          ))}
          <Link to="/solutions" className="flex flex-col justify-between bg-secondary p-7 transition-colors hover:bg-accent/40">
            <p className="eyebrow text-muted-foreground">Not sure where to start?</p>
            <p className="mt-4 font-display text-xl font-semibold">See solutions by business need</p>
            <ArrowRight className="mt-6 size-5 text-primary" />
          </Link>
        </div>
      </Section>

      <section className="border-y bg-secondary/50">
        <div className="container-page grid gap-12 py-16 md:py-24 lg:grid-cols-2">
          <div>
            <p className="eyebrow text-primary">Financial technology</p>
            <h2 className="mt-3 text-3xl font-semibold md:text-4xl">Money in, money reconciled, taxes filed.</h2>
            <p className="mt-4 max-w-lg text-muted-foreground">{fintech.summary}</p>
            <Button className="mt-8" asChild>
              <Link to="/products/$slug" params={{ slug: "fintech" }}>Explore integrations <ArrowRight /></Link>
            </Button>
          </div>
          <ul className="grid gap-3 sm:grid-cols-2">
            {fintech.capabilities.map((c) => (
              <li key={c} className="flex items-start gap-3 rounded-lg border bg-card p-4 text-sm shadow-elevated">
                <Check className="mt-0.5 size-4 shrink-0 text-primary" />
                {c}
              </li>
            ))}
          </ul>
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

      <Section eyebrow="One workspace" title="Everything about your account, in one place." intro="Customers manage services, billing, team access, support tickets and reports from a single OneCore workspace on onecore.co.ke.">
        <div className="flex flex-wrap gap-3">
          <Button variant="outline" asChild><Link to="/login">Log in to your workspace</Link></Button>
          <Button variant="ghost" asChild><Link to="/trust">How we protect your data <ArrowRight /></Link></Button>
        </div>
      </Section>

      <CtaBand title="Tell us what you need to build or fix." body="We'll come back with a clear scope, timeline and quote." />
    </SiteLayout>
  );
}
