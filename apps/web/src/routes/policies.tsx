import { useState } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { Download, FileText } from "lucide-react";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section } from "@/components/site/blocks";
import { publicApiRequest, getApiBaseUrl } from "@/lib/api";
import { pageHead } from "@/lib/site";

type PublicLegalDocument = {
  title: string;
  slug: string;
  summary: string;
  body: string;
  version: number;
  effective_at?: string | null;
  published_at?: string | null;
};

export const Route = createFileRoute("/policies")({
  head: () => pageHead({
    title: "Company Terms & Policies",
    description: "Read or download current published OneCore company terms, policies and notices.",
    path: "/policies",
  }),
  component: PublicPoliciesPage,
});

function PublicPoliciesPage() {
  const [selectedSlug, setSelectedSlug] = useState("");
  const documents = useQuery({
    queryKey: ["public-legal-documents"],
    queryFn: () => publicApiRequest<Array<Omit<PublicLegalDocument, "body">>>("/legal-documents"),
    retry: false,
    staleTime: 60_000,
  });
  const selected = useQuery({
    queryKey: ["public-legal-document", selectedSlug],
    queryFn: () => publicApiRequest<PublicLegalDocument>("/legal-documents/" + encodeURIComponent(selectedSlug)),
    enabled: !!selectedSlug,
    retry: false,
    staleTime: 60_000,
  });

  return (
    <SiteLayout>
      <Section>
        <PageHero
          eyebrow="OneCore · Legal & Compliance"
          title="Company terms & policies"
          intro="Read current official OneCore terms, policies and notices here, or download an accessible PDF copy."
        />
        {documents.isPending ? (
          <p className="mx-auto max-w-4xl rounded-xl border p-6 text-sm text-muted-foreground">Loading published company documents…</p>
        ) : documents.isError ? (
          <p role="alert" className="mx-auto max-w-4xl rounded-xl border p-6 text-sm text-muted-foreground">The public policy library is temporarily unavailable. Please try again later.</p>
        ) : (
          <div className="mx-auto grid max-w-5xl gap-6 lg:grid-cols-[minmax(0,0.85fr)_minmax(0,1.4fr)]">
            <nav aria-label="Published company policies" className="space-y-3">
              {documents.data?.length ? documents.data.map((item) => (
                <button
                  key={item.slug}
                  type="button"
                  onClick={() => setSelectedSlug(item.slug)}
                  aria-pressed={selectedSlug === item.slug}
                  className={"flex min-h-16 w-full items-start gap-3 rounded-xl border p-4 text-left transition hover:border-primary " + (selectedSlug === item.slug ? "border-primary bg-primary/5" : "bg-card")}
                >
                  <FileText className="mt-0.5 size-5 shrink-0 text-primary" />
                  <span className="min-w-0">
                    <span className="block font-semibold">{item.title}</span>
                    <span className="mt-1 block text-xs text-muted-foreground">Version {item.version}</span>
                    {item.summary ? <span className="mt-2 block text-sm text-muted-foreground">{item.summary}</span> : null}
                  </span>
                </button>
              )) : <p className="rounded-xl border p-5 text-sm text-muted-foreground">No company policies have been published yet.</p>}
            </nav>
            <section aria-live="polite" className="min-h-64 rounded-xl border bg-card p-5 sm:p-8">
              {!selectedSlug ? (
                <div className="grid min-h-52 place-items-center text-center text-sm text-muted-foreground">Select a published document to read it here without downloading.</div>
              ) : selected.isPending ? (
                <p className="text-sm text-muted-foreground">Loading document…</p>
              ) : selected.isError || !selected.data ? (
                <p role="alert" className="text-sm text-muted-foreground">This document could not be loaded. It may have been withdrawn.</p>
              ) : (
                <>
                  <div className="flex flex-wrap items-start justify-between gap-4 border-b pb-4">
                    <div>
                      <h2 className="text-xl font-bold">{selected.data.title}</h2>
                      <p className="mt-1 text-xs text-muted-foreground">Version {selected.data.version} · Published {selected.data.published_at ? new Date(selected.data.published_at).toLocaleDateString() : "—"}</p>
                    </div>
                    <a
                      href={`${getApiBaseUrl()}/api/v1/legal-documents/${encodeURIComponent(selectedSlug)}/pdf`}
                      download
                      className="inline-flex min-h-11 items-center gap-2 rounded-md bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground hover:bg-primary/90"
                    >
                      <Download className="size-4" /> Download PDF
                    </a>
                  </div>
                  <pre className="mt-6 whitespace-pre-wrap break-words font-sans text-sm leading-7">{selected.data.body}</pre>
                </>
              )}
            </section>
          </div>
        )}
      </Section>
    </SiteLayout>
  );
}
