import { useQuery } from "@tanstack/react-query";
import { Download, FileText } from "lucide-react";
import { SiteLayout } from "@/components/site/SiteLayout";
import { Section, PageHero } from "@/components/site/blocks";
import { publicApiRequest, getApiBaseUrl } from "@/lib/api";
import { describeApiError } from "@/lib/api";

type PublicLegalDocument = {
  title: string;
  slug: string;
  summary: string;
  body: string;
  version: number;
  effective_at?: string | null;
  published_at?: string | null;
};

export function PublicLegalDocumentPage({ slug }: { slug: string }) {
  const query = useQuery({
    queryKey: ["public-legal-document", slug],
    queryFn: () =>
      publicApiRequest<PublicLegalDocument>(`/legal-documents/${encodeURIComponent(slug)}`),
    retry: false,
    staleTime: 60_000,
  });
  return (
    <SiteLayout>
      <Section>
        {query.isPending ? (
          <div className="rounded-xl border p-8 text-sm text-muted-foreground">
            Loading the current OneCore legal document…
          </div>
        ) : query.isError ? (
          <div role="alert" className="rounded-xl border p-8">
            <div className="flex items-center gap-2 font-semibold">
              <FileText className="size-5" /> Legal document unavailable
            </div>
            <p className="mt-2 text-sm text-muted-foreground">
              {describeApiError(query.error)} The document may not yet have been approved and
              published.
            </p>
          </div>
        ) : query.data ? (
          <>
            <PageHero
              eyebrow="OneCore · Legal & Compliance"
              title={query.data.title}
              intro={query.data.summary || "Official OneCore platform policy."}
            />
            <div className="mx-auto mb-4 flex max-w-4xl justify-end">
              <a
                href={`${getApiBaseUrl()}/api/v1/legal-documents/${encodeURIComponent(slug)}/pdf`}
                className="inline-flex min-h-11 items-center gap-2 rounded-md bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground hover:bg-primary/90"
                download
              >
                <Download className="size-4" /> Download PDF
              </a>
            </div>
            <article className="mx-auto max-w-4xl rounded-xl border bg-card p-5 shadow-sm sm:p-8">
              <div className="mb-5 flex flex-wrap items-center justify-between gap-2 border-b pb-4 text-xs text-muted-foreground">
                <span>Version {query.data.version}</span>
                <span>
                  Published{" "}
                  {query.data.published_at
                    ? new Date(query.data.published_at).toLocaleDateString()
                    : "—"}
                </span>
              </div>
              <pre className="whitespace-pre-wrap break-words font-sans text-sm leading-7">
                {query.data.body}
              </pre>
            </article>
          </>
        ) : null}
      </Section>
    </SiteLayout>
  );
}
