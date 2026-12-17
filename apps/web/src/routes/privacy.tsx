import { createFileRoute } from "@tanstack/react-router";
import { PublicLegalDocumentPage } from "@/components/site/PublicLegalDocumentPage";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/privacy")({
  head: () =>
    pageHead({
      title: "Privacy Policy",
      description: "Official OneCore Privacy Policy.",
      path: "/privacy",
    }),
  component: PrivacyPage,
});

function PrivacyPage() {
  return <PublicLegalDocumentPage slug="privacy" />;
}
