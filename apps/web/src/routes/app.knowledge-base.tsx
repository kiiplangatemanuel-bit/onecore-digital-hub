import { createFileRoute, Link } from "@tanstack/react-router";
import { SiteLayout } from "@/components/site/SiteLayout";
import { Section, PageHero } from "@/components/site/blocks";
import { KnowledgeBasePanel } from "@/components/knowledge/KnowledgeBasePanel";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/app/knowledge-base")({
  head: () =>
    pageHead({
      title: "Knowledge Base",
      description: "Search OneCore guides and approved organisation procedures.",
      path: "/app/knowledge-base",
      noindex: true,
    }),
  component: OrganizationKnowledgeBase,
});

function OrganizationKnowledgeBase() {
  return (
    <SiteLayout>
      <Section>
        <PageHero
          eyebrow="Organisation workspace"
          title="Knowledge Base"
          intro="Find verified OneCore instructions, module guides, FAQs and your organisation's approved procedures."
        />
        <KnowledgeBasePanel audience="organization" />
        <p className="mt-4 text-xs text-muted-foreground">
          Private organisation content is protected by your active OneCore membership.
          Platform-internal articles are never shown here.
        </p>
      </Section>
    </SiteLayout>
  );
}
