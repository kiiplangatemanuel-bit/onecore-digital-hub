import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { routeTarget } from "../components/site/PublicSiteContentSlot";

describe("public website CMS route coverage", () => {
  it.each([
    ["/", "homepage", undefined],
    ["/about", "pages", "about"],
    ["/pricing", "pages", "pricing"],
    ["/products", "pages", "products"],
    ["/products/onecore-payments", "pages", "onecore-payments"],
    ["/solutions", "pages", "solutions"],
    ["/solutions/healthcare", "pages", "healthcare"],
    ["/community", "community", undefined],
    ["/events", "events", undefined],
    ["/careers", "careers", undefined],
    ["/docs", "docs", undefined],
    ["/developers", "developers", undefined],
    ["/partners", "partners", undefined],
    ["/trust", "trust", undefined],
    ["/status", "status", undefined],
    ["/support", "pages", "support"],
    ["/search", "pages", "search"],
  ])("maps %s to its governed content section", (path, section, slug) => {
    expect(routeTarget(path)).toEqual(slug ? { section, slug } : { section });
  });

  it.each([
    "index.tsx",
    "about.tsx",
    "pricing.tsx",
    "products.index.tsx",
    "products.$slug.tsx",
    "solutions.tsx",
    "community.tsx",
    "events.tsx",
    "careers.tsx",
    "docs.tsx",
    "developers.tsx",
    "partners.tsx",
    "trust.tsx",
    "status.tsx",
    "support.tsx",
    "search.tsx",
  ])("retains route-level SEO metadata for %s", (file) => {
    const source = readFileSync(new URL("../routes/" + file, import.meta.url), "utf8");
    expect(source).toContain("head:");
    expect(source).toContain("pageHead(");
  });
});
