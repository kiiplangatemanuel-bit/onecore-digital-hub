import { useQuery } from "@tanstack/react-query";
import { createFileRoute, Link } from "@tanstack/react-router";
import { publicApiRequest, isApiConfigured, getApiBaseUrl } from "@/lib/api";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section } from "@/components/site/blocks";
import { pageHead } from "@/lib/site";

type Article = {
  id: number;
  title: string;
  slug: string;
  summary: string;
  body: string;
  image_url?: string | null;
  published_at?: string | null;
};
export const Route = createFileRoute("/news")({
  head: () =>
    pageHead({
      title: "News and insights",
      description: "OneCore enterprise technology insights, industry perspectives, company news and product updates.",
      path: "/news",
    }),
  component: NewsPage,
});
function NewsPage() {
  const query = useQuery({
    queryKey: ["public-site-news"],
    queryFn: () => publicApiRequest<Article[]>("/public-site/news"),
    enabled: isApiConfigured(),
    staleTime: 0,
    refetchInterval: 3000,
    refetchOnWindowFocus: true,
    retry: 1,
  });
  return (
    <SiteLayout>
      <PageHero
        eyebrow="News & insights"
        title="Perspectives on enterprise technology and digital transformation."
        intro="Explore practical thinking on enterprise software, industry systems, cybersecurity, cloud, data, integrations and the technology decisions shaping modern organisations."
      />
      <Section>
        {query.isPending ? (
          <p className="text-sm text-muted-foreground">Loading published articles…</p>
        ) : query.isError ? (
          <p role="alert" className="text-sm text-destructive">
            Articles could not be loaded. Please try again later.
          </p>
        ) : query.data?.length ? (
          <div className="grid gap-5 md:grid-cols-2 lg:grid-cols-3">
            {query.data.map((item) => (
              <article key={item.id} className="overflow-hidden rounded-xl border bg-card">
                {item.image_url && (
                  <img
                    src={
                      item.image_url.startsWith("/api/v1/") && getApiBaseUrl()
                        ? getApiBaseUrl() + item.image_url
                        : item.image_url
                    }
                    alt=""
                    loading="lazy"
                    className="h-44 w-full object-cover"
                  />
                )}
                <div className="p-5">
                  <h2 className="text-lg font-semibold">{item.title}</h2>
                  {item.summary && (
                    <p className="mt-2 text-sm text-muted-foreground">{item.summary}</p>
                  )}
                  <Link
                    to="/news/$slug"
                    params={{ slug: item.slug }}
                    className="mt-4 inline-flex text-sm font-semibold text-primary hover:underline"
                  >
                    Read article
                  </Link>
                </div>
              </article>
            ))}
          </div>
        ) : (
          <p className="rounded-xl border p-5 text-sm text-muted-foreground">
            No articles have been published yet.
          </p>
        )}
      </Section>
    </SiteLayout>
  );
}
