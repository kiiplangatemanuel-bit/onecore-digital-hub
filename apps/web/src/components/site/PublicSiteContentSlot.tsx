import { useEffect } from "react";
import { useQueries } from "@tanstack/react-query";
import { publicApiRequest, getApiBaseUrl, isApiConfigured } from "@/lib/api";

export type PublicContentRouteTarget = { section: string; slug?: string };

const PUBLIC_CONTENT_ROUTE_TARGETS: Record<string, PublicContentRouteTarget> = {
  "/": { section: "homepage" },
  "/about": { section: "pages", slug: "about" },
  "/pricing": { section: "pages", slug: "pricing" },
  "/products": { section: "pages", slug: "products" },
  "/solutions": { section: "pages", slug: "solutions" },
  "/community": { section: "community" },
  "/events": { section: "events" },
  "/careers": { section: "careers" },
  "/docs": { section: "docs" },
  "/developers": { section: "developers" },
  "/partners": { section: "partners" },
  "/trust": { section: "trust" },
  "/status": { section: "status" },
  "/support": { section: "pages", slug: "support" },
  "/search": { section: "pages", slug: "search" },
};

export function routeTarget(path: string): PublicContentRouteTarget {
  const normalized = path.split("?")[0]?.replace(/\\/+$/, "") || "/";
  const direct = PUBLIC_CONTENT_ROUTE_TARGETS[normalized];
  if (direct) return { ...direct };
  const productMatch = normalized.match(/^\\/products\\/([^/]+)$/);
  if (productMatch?.[1]) return { section: "pages", slug: productMatch[1] };
  const solutionMatch = normalized.match(/^\\/solutions\\/([^/]+)$/);
  if (solutionMatch?.[1]) return { section: "pages", slug: solutionMatch[1] };
  return { section: "pages", slug: normalized.replace(/^\\/+|\\/+$/g, "") };
}

type PublicContent = {
  id: number;
  section: string;
  title: string;
  slug: string;
  summary: string;
  body: string;
  image_url?: string | null;
  seo_title?: string;
  seo_description?: string;
  sort_order?: number;
};

export function PublicSiteContentSlot({ sections, slug }: { sections: string[]; slug?: string }) {
  const queries = useQueries({
    queries: sections.map((section) => ({
      queryKey: ["public-site-content", section, slug],
      queryFn: () =>
        publicApiRequest<PublicContent[]>(
          `/public-site/${encodeURIComponent(section)}${slug ? "?slug=" + encodeURIComponent(slug) : ""}`,
        ),
      enabled: isApiConfigured(),
      staleTime: 30_000,
      retry: 1,
    })),
  });
  const groups = sections.map((section, index) => ({ section, items: queries[index]?.data ?? [] }));
  const first = groups.flatMap((group) => group.items)[0];
  useEffect(() => {
    if (!first) return;
    const previousTitle = document.title;
    const description = document.querySelector(
      'meta[name="description"]',
    ) as HTMLMetaElement | null;
    const previousDescription = description?.content ?? null;
    if (first.seo_title) document.title = first.seo_title;
    if (first.seo_description) {
      const meta = description ?? document.createElement("meta");
      meta.name = "description";
      meta.content = first.seo_description;
      if (!description) document.head.appendChild(meta);
    }
    return () => {
      document.title = previousTitle;
      if (description && previousDescription !== null) description.content = previousDescription;
    };
  }, [first]);
  if (!groups.some((group) => group.items.length)) return null;
  return (
    <div className="space-y-10">
      {groups.map(
        (group) =>
          group.items.length > 0 && (
            <section
              key={group.section}
              data-cms-managed="true"
              className="container-page py-8"
              aria-label={group.section}
            >
              <div className="mb-5">
                <p className="eyebrow text-primary">
                  {group.section === "testimonials"
                    ? "Customer stories"
                    : group.section === "awards"
                      ? "Recognition"
                      : group.section === "homepage"
                        ? "From OneCore"
                        : group.section}
                </p>
                <h2 className="mt-2 text-2xl font-semibold capitalize">
                  {group.section === "testimonials"
                    ? "What customers say"
                    : group.section === "awards"
                      ? "Awards and recognition"
                      : group.section === "homepage"
                        ? "Latest updates"
                        : group.section}
                </h2>
              </div>
              <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
                {group.items.map((item) => (
                  <article key={item.id} className="rounded-xl border bg-card p-5 shadow-elevated">
                    {item.image_url && (
                      <img
                        src={
                          item.image_url.startsWith("/api/v1/") && getApiBaseUrl()
                            ? getApiBaseUrl() + item.image_url
                            : item.image_url
                        }
                        alt=""
                        loading="lazy"
                        className="mb-4 max-h-48 w-full rounded-lg object-cover"
                      />
                    )}
                    <h3 className="font-semibold">{item.title}</h3>
                    {item.summary && (
                      <p className="mt-2 text-sm text-muted-foreground">{item.summary}</p>
                    )}
                    <p className="mt-3 whitespace-pre-wrap text-sm leading-6">{item.body}</p>
                  </article>
                ))}
              </div>
            </section>
          ),
      )}
    </div>
  );
}
