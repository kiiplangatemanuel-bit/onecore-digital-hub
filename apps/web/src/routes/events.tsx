import { createFileRoute, Link } from "@tanstack/react-router";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { EmptyNotice, PageHero, Section } from "@/components/site/blocks";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/events")({
  head: () =>
    pageHead({
      title: "Events",
      description: "Briefings, workshops and launches from OneCore Technologies.",
      path: "/events",
    }),
  component: Events,
});

function Events() {
  return (
    <SiteLayout>
      <PageHero
        eyebrow="Events"
        title="Briefings, workshops and launches."
        intro="Practical sessions on payments, compliance, security and running systems in production."
      />
      <Section>
        <EmptyNotice
          title="No upcoming events are scheduled"
          body="New sessions will be listed here. Want a private briefing for your team? Ask us."
          action={
            <Button asChild>
              <Link to="/support">Request a briefing</Link>
            </Button>
          }
        />
      </Section>
    </SiteLayout>
  );
}
