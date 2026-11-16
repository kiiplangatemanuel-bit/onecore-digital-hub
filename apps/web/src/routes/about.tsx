import { createFileRoute } from "@tanstack/react-router";
import { SiteLayout } from "@/components/site/SiteLayout";
import { CtaBand, PageHero, Section } from "@/components/site/blocks";
import { offerings, pageHead } from "@/lib/site";

export const Route = createFileRoute("/about")({
  head: () =>
    pageHead({
      title: "About OneCore",
      description: "OneCore Technologies Ltd is a Kenyan technology company delivering infrastructure, security, mobile, data and financial integration services.",
      path: "/about",
    }),
  component: About,
});

const values = [
  { t: "Accountable", b: "One team owns the outcome — from design through to operating it in production." },
  { t: "Secure by default", b: "Access control, audit trails and data protection are part of every build, not an add-on." },
  { t: "Built for local realities", b: "M-Pesa, KRA, SHA and real-world connectivity are first-class concerns in our designs." },
  { t: "Plain-spoken", b: "Clear scopes, honest timelines and documentation you can actually use." },
];

function About() {
  return (
    <SiteLayout>
      <PageHero eyebrow="About OneCore" title="Technology that businesses can depend on." intro="OneCore Technologies Ltd brings infrastructure, security, mobile development, data and financial integrations together under one roof — so our clients deal with one partner instead of five." />
      <Section eyebrow="Our focus" title="Technology that connects the whole operation" intro="We work across the infrastructure, applications, data and financial systems that organisations rely on every day. The goal is not technology for its own sake; it is a secure, maintainable system that supports real work.">
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
          {offerings.map((o) => (
            <div key={o.slug} className="rounded-xl border bg-card p-5">
              <o.icon className="size-5 text-primary" />
              <p className="mt-3 font-semibold">{o.name}</p>
            </div>
          ))}
        </div>
      </Section>
      <Section eyebrow="Principles" title="How we work" className="pt-0">
        <div className="grid gap-8 md:grid-cols-2">
          {values.map((v) => (
            <div key={v.t} className="border-l-2 border-primary pl-5">
              <h3 className="text-lg font-semibold">{v.t}</h3>
              <p className="mt-2 text-muted-foreground">{v.b}</p>
            </div>
          ))}
        </div>
      </Section>
      <CtaBand title="Work with OneCore." body="Tell us about your systems and where you want them to be." />
    </SiteLayout>
  );
}
