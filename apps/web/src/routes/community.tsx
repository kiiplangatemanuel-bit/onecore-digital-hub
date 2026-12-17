import { createFileRoute, Link } from "@tanstack/react-router";
import { BookOpen, Code2, MessagesSquare } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section } from "@/components/site/blocks";
import { pageHead, type StaticPath } from "@/lib/site";

export const Route = createFileRoute("/community")({
  head: () =>
    pageHead({
      title: "Community",
      description: "The OneCore community of clients, developers and partners.",
      path: "/community",
    }),
  component: Community,
});

function Community() {
  const items: { icon: typeof Code2; t: string; b: string; to: StaticPath; cta: string }[] = [
    {
      icon: Code2,
      t: "Developers",
      b: "Integration conventions and API resources.",
      to: "/developers",
      cta: "Developer hub",
    },
    {
      icon: BookOpen,
      t: "Learn",
      b: "Guides on payments, compliance and infrastructure.",
      to: "/docs",
      cta: "Documentation",
    },
    {
      icon: MessagesSquare,
      t: "Meet us",
      b: "Briefings and workshops with the OneCore team.",
      to: "/events",
      cta: "Events",
    },
  ];
  return (
    <SiteLayout>
      <PageHero
        eyebrow="Community"
        title="Builders helping builders."
        intro="Resources and conversations for the people who run and integrate with OneCore systems."
      />
      <Section>
        <div className="grid gap-5 md:grid-cols-3">
          {items.map((i) => (
            <div key={i.t} className="flex flex-col rounded-xl border bg-card p-6">
              <i.icon className="size-6 text-primary" />
              <h2 className="mt-4 text-lg font-semibold">{i.t}</h2>
              <p className="mt-2 flex-1 text-sm text-muted-foreground">{i.b}</p>
              <Button variant="outline" className="mt-6 self-start" asChild>
                <Link to={i.to}>{i.cta}</Link>
              </Button>
            </div>
          ))}
        </div>
      </Section>
    </SiteLayout>
  );
}
