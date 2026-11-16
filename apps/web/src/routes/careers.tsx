import { createFileRoute, Link } from "@tanstack/react-router";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { EmptyNotice, PageHero, Section } from "@/components/site/blocks";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/careers")({
  head: () => pageHead({ title: "Careers", description: "Build infrastructure, security, mobile, data and fintech systems at OneCore Technologies.", path: "/careers" }),
  component: Careers,
});

const teams = ["Platform & infrastructure", "Security", "Mobile engineering", "Data & analytics", "Financial integrations", "Client success"];

function Careers() {
  return (
    <SiteLayout>
      <PageHero eyebrow="Careers" title="Do the most important work of your career." intro="We build systems that move money, protect data and keep businesses running." />
      <Section eyebrow="Teams" title="Where you could work">
        <div className="flex flex-wrap gap-2">
          {teams.map((t) => <span key={t} className="rounded-full border bg-card px-4 py-2 text-sm">{t}</span>)}
        </div>
      </Section>
      <Section eyebrow="Open roles" title="Current openings" className="pt-0">
        <EmptyNotice
          title="No roles are advertised right now"
          body="We still want to hear from exceptional people. Introduce yourself through the support centre and choose the Careers topic."
          action={<Button asChild><Link to="/support">Introduce yourself</Link></Button>}
        />
      </Section>
      <Section eyebrow="Applicant access" title="Already have an account?"><p className="text-sm text-muted-foreground">Create an applicant account or sign in to manage your applications.</p><div className="mt-4 flex flex-wrap gap-3"><Button asChild><a href="/careers/register">Create applicant account</a></Button><Button asChild variant="outline"><a href="/careers/login">Applicant sign in</a></Button></div></Section>
    </SiteLayout>
  );
}
