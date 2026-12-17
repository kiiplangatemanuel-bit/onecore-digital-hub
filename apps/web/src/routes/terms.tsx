import { createFileRoute } from "@tanstack/react-router";
import { PublicLegalDocumentPage } from "@/components/site/PublicLegalDocumentPage";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/terms")({
  head: () =>
    pageHead({
      title: "Terms & Conditions",
      description: "Official OneCore Terms & Conditions.",
      path: "/terms",
    }),
  component: TermsPage,
});

function TermsPage() {
  return <PublicLegalDocumentPage slug="terms" />;
}
