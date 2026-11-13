import { useState, type FormEvent } from "react";
import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { Search as SearchIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { SiteLayout } from "@/components/site/SiteLayout";
import { Section } from "@/components/site/blocks";
import { pageHead, searchSite, type StaticPath } from "@/lib/site";

export const Route = createFileRoute("/search")({
  validateSearch: (s: Record<string, unknown>): { q?: string } => {
    const q = s["q"];
    return typeof q === "string" && q ? { q: q.slice(0, 200) } : {};
  },
  head: () => pageHead({ title: "Search", description: "Search the OneCore website.", path: "/search", noindex: true }),
  component: SearchPage,
});

function SearchPage() {
  const { q = "" } = Route.useSearch();
  const navigate = useNavigate({ from: "/search" });
  const [value, setValue] = useState(q);
  const results = searchSite(q);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    navigate({ search: value.trim() ? { q: value.trim() } : {} });
  };

  return (
    <SiteLayout>
      <Section className="max-w-3xl">
        <h1 className="text-3xl font-semibold md:text-4xl">Search OneCore</h1>
        <form onSubmit={submit} role="search" className="mt-6 flex gap-2">
          <div className="relative flex-1">
            <SearchIcon className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input autoFocus value={value} onChange={(e) => setValue(e.target.value)} placeholder="Try “M-Pesa”, “eTIMS” or “hosting”" aria-label="Search" className="h-11 pl-9" />
          </div>
          <Button type="submit" size="lg">Search</Button>
        </form>
        <div className="mt-8">
          {!q ? (
            <p className="text-sm text-muted-foreground">Search services, pages and help topics.</p>
          ) : results.length === 0 ? (
            <p className="text-sm text-muted-foreground">No results for “{q}”. Try a different word, or <Link to="/support" className="text-primary hover:underline">ask our team</Link>.</p>
          ) : (
            <>
              <p className="text-sm text-muted-foreground">{results.length} result{results.length === 1 ? "" : "s"} for “{q}”</p>
              <ul className="mt-4 divide-y rounded-xl border bg-card">
                {results.map((r) => (
                  <li key={r.to}>
                    {r.slug ? (
                      <Link to="/products/$slug" params={{ slug: r.slug }} className="block p-4 hover:bg-muted/50">
                        <ResultBody title={r.title} description={r.description} path={r.to} />
                      </Link>
                    ) : (
                      <Link to={r.to as StaticPath} className="block p-4 hover:bg-muted/50">
                        <ResultBody title={r.title} description={r.description} path={r.to} />
                      </Link>
                    )}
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

function ResultBody({ title, description, path }: { title: string; description: string; path: string }) {
  return (
    <>
      <p className="font-medium">{title}</p>
      <p className="text-sm text-muted-foreground">{description}</p>
      <p className="mt-1 font-mono text-xs text-muted-foreground">onecore.co.ke{path}</p>
    </>
  );
}
