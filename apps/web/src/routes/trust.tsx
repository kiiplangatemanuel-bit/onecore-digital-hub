import { createFileRoute, Link } from "@tanstack/react-router";
import { Lock, KeyRound, ScrollText, Building, Eye, Bug } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";\nimport { PublicSiteContentSlot } from "@/components/site/PublicSiteContentSlot";
import { PageHero, Section } from "@/components/site/blocks";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/trust")({
  head: () => pageHead({ title: "Trust and security", description: "OneCore security principles for enterprise software, customer data, access governance, system operations and responsible vulnerability reporting.", path: "/trust" }),
  component: Trust,
});

const pillars = [
  { icon: KeyRound, t: "Access control", b: "Design access around job responsibilities and enforce permissions at the appropriate application and service boundaries." },
  { icon: Building, t: "Tenant isolation", b: "Multi-organisation systems are designed to keep customer records scoped to the correct organisation and authorised roles." },
  { icon: Lock, t: "Encryption", b: "Use encrypted connections for public-facing services and secure transport between supported system components." },
  { icon: ScrollText, t: "Audit trails", b: "Where supported by the application, important administrative and operational actions are recorded for review and accountability." },
  { icon: Eye, t: "Least privilege", b: "Staff and systems get only the access they need, for as long as they need it." },
  { icon: Bug, t: "Responsible disclosure", b: "We welcome reports of vulnerabilities and investigate every one." },
];

function Trust() {
  return (
    <SiteLayout>
      <PageHero eyebrow="Trust, security & resilience" title="Responsible technology starts with trust." intro="Security, privacy and operational resilience are essential to enterprise technology. OneCore considers access, data handling, system boundaries, monitoring and recovery as part of solution discovery and delivery." />
      <Section eyebrow="Our approach" title="Security principles" intro="Controls are selected and confirmed for each product, deployment and customer environment. Specific certifications or service guarantees are only represented where independently verified and contractually agreed.">
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {pillars.map((p) => (
            <div key={p.t} className="rounded-xl border bg-card p-6">
              <p.icon className="size-5 text-primary" />
              <h3 className="mt-4 font-semibold">{p.t}</h3>
              <p className="mt-2 text-sm text-muted-foreground">{p.b}</p>
            </div>
          ))}
        </div>
      </Section>
      <Section eyebrow="Report a vulnerability" title="Found a security issue?" className="pt-0" intro="Send details through the support centre using the Security report topic. Please don't publicly disclose the issue until we've had a chance to fix it.">
        <div className="flex flex-wrap gap-3">
          <Button asChild><Link to="/support">Report an issue</Link></Button>
          <Button variant="outline" asChild><Link to="/status">System status</Link></Button>
        </div>
      </Section>
    </SiteLayout>
  );
}
