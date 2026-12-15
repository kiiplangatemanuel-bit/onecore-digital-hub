import { useQuery } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { publicApiRequest, isApiConfigured } from "@/lib/api";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section } from "@/components/site/blocks";
import { pageHead } from "@/lib/site";

type FAQ = {
  id: number;
  title: string;
  slug: string;
  summary: string;
  body: string;
  sort_order?: number;
};
export const Route = createFileRoute("/faqs")({
  head: () =>
    pageHead({
      title: "Frequently asked questions",
      description: "Answers to common questions about OneCore products, solutions and services.",
      path: "/faqs",
    }),
  component: FAQs,
});
function FAQs() {
  const query = useQuery({
    queryKey: ["public-site-faqs"],
    queryFn: () => publicApiRequest<FAQ[]>("/public-site/faqs"),
    enabled: isApiConfigured(),
    staleTime: 30_000,
    retry: 1,
  });
  return (
    <SiteLayout>
      <PageHero
        eyebrow="Help centre"
        title="Frequently asked questions."
        intro="Find answers about OneCore, our integrated solution categories, onboarding and subscriptions."
      />
      <Section className="max-w-4xl">
        {query.isPending ? (
          <p className="text-sm text-muted-foreground">Loading FAQs…</p>
        ) : query.isError ? (
          <p role="alert" className="text-sm text-destructive">
            FAQs could not be loaded. Please try again later.
          </p>
        ) : query.data?.length ? (
          <div className="space-y-3">
            {query.data.map((item) => (
              <details key={item.id} className="group rounded-xl border bg-card p-5">
                <summary className="cursor-pointer list-none font-semibold marker:hidden">
                  {item.title}
                  <span className="float-right text-primary group-open:rotate-45">+</span>
                </summary>
                {item.summary && (
                  <p className="mt-3 text-sm font-medium text-muted-foreground">{item.summary}</p>
                )}
                <div className="mt-3 whitespace-pre-wrap text-sm leading-7">{item.body}</div>
              </details>
            ))}
          </div>
        ) : (
          <p className="rounded-xl border p-5 text-sm text-muted-foreground">
            FAQs are being prepared. Contact{" "}
            <a className="text-primary underline" href="/support">
              OneCore support
            </a>{" "}
            if you need help.
          </p>
        )}
      </Section>
    </SiteLayout>
  );
}
