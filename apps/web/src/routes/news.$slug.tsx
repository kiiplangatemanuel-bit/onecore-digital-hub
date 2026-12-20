import { useEffect } from "react";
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
  seo_title?: string;
  seo_description?: string;
  published_at?: string | null;
};
export const Route = createFileRoute("/news/$slug")({
  head: ({ params }) =>
    pageHead({
      title: params.slug.replaceAll("-", " "),
      description: "OneCore news and insights.",
      path: "/news/" + params.slug,
    }),
  component: ArticlePage,
});
function ArticlePage() {
  const { slug } = Route.useParams();
  const query = useQuery({
    queryKey: ["public-site-news", slug],
    queryFn: () =>
      publicApiRequest<Article[]>("/public-site/news?slug=" + encodeURIComponent(slug)),
    enabled: isApiConfigured(),
    staleTime: 0,
    refetchInterval: 3000,
    refetchOnWindowFocus: true,
    retry: 1,
  });
  const item = query.data?.[0];
  useEffect(() => {
    if (!item) return;
    const previous = document.title;
    const meta = document.querySelector('meta[name="description"]') as HTMLMetaElement | null;
    const previousDescription = meta?.content ?? null;
    if (item.seo_title) document.title = item.seo_title;
    if (item.seo_description && meta) meta.content = item.seo_description;
    return () => {
      document.title = previous;
      if (meta && previousDescription !== null) meta.content = previousDescription;
    };
  }, [item]);
  return (
    <SiteLayout>
      <Section className="max-w-4xl">
        <Link to="/news" className="text-sm font-medium text-primary hover:underline">
          ← All articles
        </Link>
        {query.isPending ? (
          <p className="mt-6 text-sm text-muted-foreground">Loading article…</p>
        ) : query.isError ? (
          <p role="alert" className="mt-6 text-sm text-destructive">
            This article could not be loaded.
          </p>
        ) : !item ? (
          <p className="mt-6 rounded-xl border p-5 text-sm text-muted-foreground">
            This article is unavailable or has not been published.
          </p>
        ) : (
          <article className="mt-6">
            <p className="eyebrow text-primary">OneCore insights</p>
            <h1 className="mt-3 text-3xl font-semibold md:text-5xl">{item.title}</h1>
            {item.summary && <p className="mt-4 text-lg text-muted-foreground">{item.summary}</p>}
            {item.image_url && (
              <img
                src={
                  item.image_url.startsWith("/api/v1/") && getApiBaseUrl()
                    ? getApiBaseUrl() + item.image_url
                    : item.image_url
                }
                alt=""
                className="mt-8 max-h-[28rem] w-full rounded-xl object-cover"
              />
            )}
            <div className="mt-8 whitespace-pre-wrap text-base leading-8">{item.body}</div>
          </article>
        )}
      </Section>
    </SiteLayout>
  );
}
