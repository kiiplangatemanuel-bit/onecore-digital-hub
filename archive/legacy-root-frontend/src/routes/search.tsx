import { useMemo, useState, type FormEvent } from "react";
import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { useQueries } from "@tanstack/react-query";
import { Search as SearchIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { SiteLayout } from "@/components/site/SiteLayout";
import { Section } from "@/components/site/blocks";
import { pageHead, searchSite } from "@/lib/site";
import { publicApiRequest, isApiConfigured } from "@/lib/api";

type ContentItem = {
  id: number;
  section: string;
  title: string;
  slug: string;
  summary: string;
  body: string;
};
type SearchResult = { title: string; description: string; href: string; source: string };
const SEARCH_SECTIONS = ["news", "faqs", "products", "solutions", "pages"];

export const Route = createFileRoute("/search")({
  validateSearch: (s: Record<string, unknown>): { q?: string } => {
    const q = s["q"];
    return typeof q === "string" && q ? { q: q.slice(0, 200) } : {};
  },
  head: () =>
    pageHead({
      title: "Search",
      description: "Search OneCore products, solutions, articles and FAQs.",
      path: "/search",
      noindex: true,
    }),
  component: SearchPage,
});

function SearchPage() {
  const { q = "" } = Route.useSearch();
  const navigate = useNavigate({ from: "/search" });
  const [value, setValue] = useState(q);
  const queries = useQueries({
    queries: SEARCH_SECTIONS.map((section) => ({
      queryKey: ["public-site-search", section],
      queryFn: () => publicApiRequest<ContentItem[]>("/public-site/" + section),
      enabled: !!q && isApiConfigured(),
      staleTime: 60_000,
      retry: 1,
    })),
  });
  const results = useMemo(() => {
    const needle = q.trim().toLowerCase();
    if (!needle) return [] as SearchResult[];
    const staticResults = searchSite(q).map((item) => ({
      title: item.title,
      description: item.description,
      href: item.slug ? "/products/" + item.slug : String(item.to),
      source: "OneCore",
    }));
    const publicItems = queries.flatMap((query) => query.data ?? []);
    const cmsResults = publicItems
      .filter((item) =>
        [item.title, item.summary, item.body].some((value) =>
          String(value ?? "")
            .toLowerCase()
            .includes(needle),
        ),
      )
      .map((item) => ({
        title: item.title,
        description: item.summary || item.body.slice(0, 180),
        href:
          item.section === "news"
            ? "/news/" + item.slug
            : item.section === "products"
              ? "/products/" + item.slug
              : item.section === "solutions"
                ? "/solutions"
                : item.section === "faqs"
                  ? "/faqs"
                  : "#",
        source:
          item.section === "news" ? "Article" : item.section === "faqs" ? "FAQ" : item.section,
      }));
    const seen = new Set<string>();
    return [...staticResults, ...cmsResults].filter((item) => {
      const key = item.href + "|" + item.title.toLowerCase();
      if (seen.has(key)) return false;
      seen.add(key);
      return true;
    });
  }, [q, queries]);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    navigate({ search: value.trim() ? { q: value.trim() } : {} });
  };
  const loading = !!q && queries.some((query) => query.isPending);
  return (
    <SiteLayout>
      <Section className="max-w-3xl">
        <h1 className="text-3xl font-semibold md:text-4xl">Search OneCore</h1>
        <p className="mt-2 text-sm text-muted-foreground">
          Search public pages, products, solutions, articles and frequently asked questions.
        </p>
        <form onSubmit={submit} role="search" className="mt-6 flex gap-2">
          <div className="relative flex-1">
            <SearchIcon className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input
              autoFocus
              value={value}
              onChange={(event) => setValue(event.target.value)}
              placeholder="Search OneCore…"
              aria-label="Search"
              className="h-11 pl-9"
            />
          </div>
          <Button type="submit" size="lg">
            Search
          </Button>
        </form>
        <div className="mt-8">
          {!q ? (
            <p className="text-sm text-muted-foreground">
              Enter a search term to explore the OneCore website.
            </p>
          ) : loading ? (
            <p className="text-sm text-muted-foreground">Searching published website content…</p>
          ) : !results.length ? (
            <p className="text-sm text-muted-foreground">
              No results for “{q}”. Try another phrase or{" "}
              <Link to="/support" className="text-primary hover:underline">
                contact our team
              </Link>
              .
            </p>
          ) : (
            <>
              <p className="text-sm text-muted-foreground">
                {results.length} result{results.length === 1 ? "" : "s"} for “{q}”
              </p>
              <ul className="mt-4 divide-y rounded-xl border bg-card">
                {results.map((result, index) => (
                  <li key={result.href + "-" + result.title + "-" + index}>
                    <a href={result.href} className="block p-4 hover:bg-muted/50">
                      <span className="text-xs font-semibold uppercase tracking-wide text-primary">
                        {result.source}
                      </span>
                      <p className="mt-1 font-medium">{result.title}</p>
                      <p className="mt-1 text-sm text-muted-foreground">{result.description}</p>
                    </a>
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
      </Section>
    </SiteLayout>
  );
}
