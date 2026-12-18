import { useEffect } from "react";
import { Link } from "@tanstack/react-router";
import { ArrowRight, Building2, Layers, ShieldCheck, Workflow } from "lucide-react";
import heroImage from "@/assets/hero-infrastructure.jpg";
import { Button } from "@/components/ui/button";
import { CtaBand, Section } from "@/components/site/blocks";
import { PublicSiteContentSlot } from "@/components/site/PublicSiteContentSlot";
import { SiteLayout } from "@/components/site/SiteLayout";
import { TestimonialsSection } from "@/components/site/TestimonialsSection";
import { WebsiteReviewsSection } from "@/components/site/WebsiteReviewsSection";
import { offerings, pageHead } from "@/lib/site";

const pillars = [
  {
    icon: Layers,
    title: "One connected platform",
    body: "Finance, inventory, POS, HR & payroll, SACCO, education and healthcare operate on one shared ledger and data model.",
  },
  {
    icon: ShieldCheck,
    title: "Role & branch governance",
    body: "Every user signs in once and sees only the organizations, branches, modules and approvals allowed by their role.",
  },
  {
    icon: Workflow,
    title: "Cross-module automation",
    body: "POS sales, goods receipts, payroll runs, school fees and loan repayments post directly to accounting with immutable audit trails.",
  },
  {
    icon: Building2,
    title: "Multi-tenant & white-label ready",
    body: "Canonical onecore.co.ke delivery with verified customer-owned domains, centralized security and KRA eTIMS/M-Pesa readiness.",
  },
];

export function HomePage() {
  useEffect(() => {
    const head = pageHead(
      "OneCore — One Platform. Every Organization. Anywhere.",
      "Connected business, industry, finance, operations and governance software on one unified platform.",
      "/",
    );
    document.title = head.title;
  }, []);

  return (
    <SiteLayout>
      <section className="surface-ink relative overflow-hidden border-b border-ink-border">
        <img
          src={heroImage}
          alt=""
          width={1600}
          height={1104}
          className="pointer-events-none absolute inset-0 h-full w-full object-cover opacity-25"
        />
        <div className="grid-lines pointer-events-none absolute inset-0 opacity-35 [mask-image:linear-gradient(to_bottom,black,transparent)]" />
        <div className="container-page relative py-16 md:py-24 lg:py-28">
          <p className="eyebrow animate-rise text-primary">OneCore Digital Hub</p>
          <h1 className="animate-rise mt-4 max-w-4xl text-4xl font-semibold leading-[1.06] tracking-tight md:text-5xl lg:text-6xl">
            One platform. Every organization. Anywhere.
          </h1>
          <p className="animate-rise mt-6 max-w-2xl text-base text-ink-muted md:text-lg">
            Enterprise software, ERP, website engineering and ICT solutions built for schools,
            universities, businesses, corporate organizations and public and private institutions —
            unified on one identity, authorization model and live API.
          </p>
          <div className="animate-rise mt-8 flex flex-wrap gap-3">
            <Button variant="hero" size="lg" asChild>
              <Link to="/support">
                Talk to our team <ArrowRight />
              </Link>
            </Button>
            <Button variant="ink" size="lg" asChild>
              <Link to="/products">Explore products</Link>
            </Button>
            <Button variant="ink" size="lg" asChild>
              <Link to="/solutions">View solutions</Link>
            </Button>
          </div>
        </div>
      </section>

      <Section
        eyebrow="Platform architecture"
        title="Built as one cohesive ecosystem"
        intro="No fragmented portals or duplicate identities. Modules compose cleanly around your organization, branches and regulatory workflows."
      >
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
          {pillars.map((pillar) => {
            const Icon = pillar.icon;
            return (
              <article key={pillar.title} className="rounded-xl border bg-card p-6 shadow-elevated">
                <span className="inline-flex rounded-lg bg-primary/10 p-2.5 text-primary">
                  <Icon className="size-5" />
                </span>
                <h3 className="mt-4 font-semibold">{pillar.title}</h3>
                <p className="mt-2 text-sm leading-6 text-muted-foreground">{pillar.body}</p>
              </article>
            );
          })}
        </div>
      </Section>

      <Section
        eyebrow="Product domains"
        title="Core & industry modules"
        intro="Enable the functional domains your organization needs today and expand without migrating platforms."
        className="border-t"
      >
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {offerings.map((item) => (
            <article
              key={item.slug}
              className="flex flex-col rounded-xl border bg-card p-6 shadow-elevated"
            >
              <p className="eyebrow text-primary">{item.category}</p>
              <h3 className="mt-2 text-xl font-semibold">{item.name}</h3>
              <p className="mt-2 flex-1 text-sm leading-6 text-muted-foreground">{item.summary}</p>
              <div className="mt-5">
                <Button variant="outline" size="sm" asChild>
                  <Link to="/products/$slug" params={{ slug: item.slug }}>
                    Learn more <ArrowRight />
                  </Link>
                </Button>
              </div>
            </article>
          ))}
        </div>
      </Section>

      <PublicSiteContentSlot sections={["homepage", "awards"]} />

      <TestimonialsSection />

      <WebsiteReviewsSection />

      <CtaBand
        title="Ready to unify your organization?"
        body="Register an organization workspace or speak with our team about industry deployments and integrations."
      />
    </SiteLayout>
  );
}
