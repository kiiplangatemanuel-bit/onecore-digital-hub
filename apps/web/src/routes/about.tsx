import { createFileRoute } from "@tanstack/react-router";
import { SiteLayout } from "@/components/site/SiteLayout";
import { CtaBand, PageHero, Section } from "@/components/site/blocks";
import { publicOfferings, pageHead } from "@/lib/site";

export const Route = createFileRoute("/about")({
  head: () =>
    pageHead({
      title: "About OneCore",
      description: "OneCore Solutions Ltd is a Kenyan enterprise software implementation company focused on OneCore Education, institutional transformation, integrations and managed technology services.",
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
      <PageHero eyebrow="About us" title="An implementation partner for institutions that depend on their systems." intro="OneCore Solutions Ltd helps schools, colleges and universities modernise academic and administrative operations through software implementation, systems integration, training and ongoing support. Education is our first industry product and our current delivery priority." />
      <Section eyebrow="Our delivery capabilities" title="One accountable partner from discovery to ongoing support">
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
          {publicOfferings.map((o) => (
            <div key={o.slug} className="rounded-xl border bg-card p-5">
              <p className="eyebrow text-primary">{o.category}</p>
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
