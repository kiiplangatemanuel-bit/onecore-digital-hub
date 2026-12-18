import { createFileRoute, Link } from "@tanstack/react-router";
import {
  ArrowRight,
  AppWindow,
  Cloud,
  Code2,
  Database,
  GraduationCap,
  Network,
  ShieldCheck,
  Smartphone,
  Wrench,
  Workflow,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { CtaBand, PageHero, Section } from "@/components/site/blocks";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/services")({
  head: () =>
    pageHead({
      title: "Technology services",
      description:
        "Custom software, web and mobile development, ICT consultancy, cloud infrastructure, cybersecurity, system integration, data analytics and managed support from OneCore Solutions Ltd.",
      path: "/services",
    }),
  component: Services,
});

const serviceGroups = [
  {
    title: "Software & digital product development",
    intro: "Design and build the digital tools your organisation needs to serve customers and run operations.",
    items: [
      { title: "Custom software development", detail: "Web applications, enterprise portals, workflow systems and tailored business software.", icon: Code2, product: "platform-intelligence" },
      { title: "Website & e-commerce development", detail: "Corporate websites, content-managed sites, online stores and customer-facing portals.", icon: AppWindow, product: "platform-intelligence" },
      { title: "Mobile application development", detail: "Android, iOS and cross-platform apps connected to secure APIs, payments and business systems.", icon: Smartphone, product: "mobile" },
    ],
  },
  {
    title: "Enterprise IT & infrastructure",
    intro: "Build a dependable technology foundation with clear ownership, visibility and support.",
    items: [
      { title: "Cloud, hosting & DevOps", detail: "Cloud architecture, application deployment, managed hosting, monitoring, backups and recovery planning.", icon: Cloud, product: "infrastructure" },
      { title: "System integration & APIs", detail: "Connect business applications, M-Pesa, banks, accounting, statutory platforms and external services.", icon: Network, product: "fintech" },
      { title: "ICT infrastructure & networking", detail: "Infrastructure planning, server and network configuration, deployment and technical support.", icon: Wrench, product: "infrastructure" },
      { title: "Managed IT support & maintenance", detail: "Ongoing application maintenance, user support, system monitoring, technical documentation and service improvement.", icon: Wrench, product: "infrastructure" },
    ],
  },
  {
    title: "Security, data & transformation",
    intro: "Improve resilience and turn disconnected information into secure, useful business insight.",
    items: [
      { title: "Cybersecurity services", detail: "Security reviews, access governance, hardening, vulnerability remediation and security awareness.", icon: ShieldCheck, product: "security" },
      { title: "Data engineering & business intelligence", detail: "Database design, data migration, reporting pipelines, executive dashboards and analytics.", icon: Database, product: "data" },
      { title: "ICT consultancy & digital transformation", detail: "Technology assessments, solution architecture, process digitisation, implementation planning and change support.", icon: GraduationCap, product: "corporate-management" },
      { title: "Business process automation", detail: "Map and streamline approvals, document routing, task hand-offs and repeatable business workflows.", icon: Workflow, product: "platform-intelligence" },
    ],
  },
];

function Services() {
  return (
    <SiteLayout>
      <PageHero
        eyebrow="Professional technology services"
        title="From technology strategy to dependable day-to-day operations."
        intro="OneCore brings software engineering, ICT consultancy, infrastructure, security and data expertise together. Engage us for a complete digital transformation programme or a focused specialist service."
      >
        <div className="mt-7 flex flex-wrap gap-3">
          <Button variant="hero" asChild>
            <Link to="/support">Discuss your project <ArrowRight /></Link>
          </Button>
          <Button variant="outline" asChild>
            <Link to="/solutions">Explore industry solutions</Link>
          </Button>
        </div>
      </PageHero>

      {serviceGroups.map((group) => (
        <Section key={group.title} eyebrow="OneCore services" title={group.title} intro={group.intro}>
          <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
            {group.items.map((item) => {
              const Icon = item.icon;
              return (
                <article key={item.title} className="flex flex-col rounded-xl border bg-card p-6 shadow-elevated">
                  <span className="inline-flex size-11 items-center justify-center rounded-lg bg-primary/10 text-primary">
                    <Icon className="size-5" />
                  </span>
                  <h3 className="mt-5 text-lg font-semibold">{item.title}</h3>
                  <p className="mt-3 flex-1 text-sm leading-6 text-muted-foreground">{item.detail}</p>
                  <div className="mt-6 flex flex-wrap gap-3">
                    <Link to="/products/$slug" params={{ slug: item.product }} className="inline-flex items-center gap-1 text-sm font-medium text-primary hover:underline">
                      Related platform <ArrowRight className="size-4" />
                    </Link>
                    <Link to="/support" className="text-sm font-medium text-muted-foreground hover:text-foreground">
                      Enquire
                    </Link>
                  </div>
                </article>
              );
            })}
          </div>
        </Section>
      ))}

      <Section eyebrow="How we work" title="A clear delivery process, with accountability at every stage.">
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[
            ["01", "Discover", "Understand your goals, users, current systems and constraints."],
            ["02", "Design", "Agree the solution architecture, scope, security and delivery plan."],
            ["03", "Deliver", "Build, configure, integrate, test and prepare your teams."],
            ["04", "Support", "Monitor, maintain, train and improve the solution over time."],
          ].map(([number, title, detail]) => (
            <article key={number} className="rounded-xl border bg-card p-5">
              <p className="font-mono text-xs text-primary">{number}</p>
              <h3 className="mt-3 font-semibold">{title}</h3>
              <p className="mt-2 text-sm leading-6 text-muted-foreground">{detail}</p>
            </article>
          ))}
        </div>
      </Section>

      <CtaBand
        title="Have a technology challenge to solve?"
        body="Tell us what you are trying to improve. We will help define the right scope, delivery approach and support model."
      />
    </SiteLayout>
  );
}
