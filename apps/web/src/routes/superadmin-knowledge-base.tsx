import { createFileRoute } from "@tanstack/react-router";
import { SiteLayout } from "@/components/site/SiteLayout";
import { Section, PageHero } from "@/components/site/blocks";
import { KnowledgeBasePanel } from "@/components/knowledge/KnowledgeBasePanel";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/superadmin-knowledge-base")({
  ssr: false,
  head: () =>
    pageHead({
      title: "Platform Knowledge Base",
      description: "Manage OneCore platform knowledge, sources, reviews and freshness.",
      path: "/superadmin-knowledge-base",
      noindex: true,
    }),
  component: PlatformKnowledgeBase,
});

function PlatformKnowledgeBase() {
  return (
    <SiteLayout>
      <Section>
        <PageHero
          eyebrow="Superadmin workspace"
          title="Platform Knowledge Base"
          intro="Manage approved public guidance, developer knowledge and internal OneCore operating procedures."
        />
        <KnowledgeBasePanel audience="platform" />
        <p className="mt-4 text-xs text-muted-foreground">
          Platform management endpoints require a verified Root Superadmin session. Internal
          knowledge is never exposed to organisation users.
        </p>
      </Section>
    </SiteLayout>
  );
}
