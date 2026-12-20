import { useEffect } from "react";
import { useQueries } from "@tanstack/react-query";
import { publicApiRequest, getApiBaseUrl, isApiConfigured } from "@/lib/api";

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
  content_type?: "section" | "hero_slide" | "product";
  eyebrow?: string;
  primary_cta_label?: string;
  primary_cta_url?: string;
};

export type PublicSiteRouteTarget = { section: string; slug?: string };

export function routeTarget(pathname: string): PublicSiteRouteTarget {
  const path = pathname.split("?")[0].split("#")[0].replace(/\/+$/, "") || "/";
  if (path === "/") return { section: "homepage" };
  const [first, second] = path.slice(1).split("/");
  if (
    first === "about" ||
    first === "pricing" ||
    first === "products" ||
    first === "solutions" ||
    first === "support" ||
    first === "search"
  ) {
    return { section: "pages", slug: second || first };
  }
  return { section: first };
}

export function PublicSiteContentSlot({ sections, slug }: { sections: string[]; slug?: string }) {
  const queries = useQueries({
    queries: sections.map((section) => ({
      queryKey: ["public-site-content", section, slug],
      queryFn: () =>
        publicApiRequest<PublicContent[]>(
          `/public-site/${encodeURIComponent(section)}${slug ? "?slug=" + encodeURIComponent(slug) : ""}`,
        ),
      enabled: isApiConfigured(),
      staleTime: 0,
      refetchInterval: 3000,
      refetchOnWindowFocus: true,
      retry: 1,
    })),
  });
  const groups = sections.map((section, index) => ({
    section,
    items: (queries[index]?.data ?? []).filter((item) => item.content_type !== "hero_slide"),
  }));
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
                    {item.primary_cta_label && item.primary_cta_url ? (
                      <a href={item.primary_cta_url} className="mt-5 inline-flex min-h-11 items-center rounded-md bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground hover:opacity-90">
                        {item.primary_cta_label}
                      </a>
                    ) : null}
                  </article>
                ))}
              </div>
            </section>
          ),
      )}
    </div>
  );
}
