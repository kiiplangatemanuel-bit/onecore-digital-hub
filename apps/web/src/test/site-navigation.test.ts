import fs from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { companyNav, offerings, primaryNav } from "@/lib/site";

describe("site navigation", () => {
  it("keeps private workspace and administration paths out of public navigation", () => {
    const publicPaths = [
      ...primaryNav.map((item) => item.to),
      ...companyNav.map((item) => item.to),
      ...offerings.map((item) => `/products/${item.slug}`),
    ];
    for (const routePath of publicPaths) {
      expect(routePath).not.toMatch(/^\/(app|admin|superadmin)(\/|$)/);
    }
  });

  it("removes /developers and /status from public navigation and sitemap.xml", () => {
    const publicPaths = [
      ...primaryNav.map((item) => item.to),
      ...companyNav.map((item) => item.to),
    ];
    expect(publicPaths).not.toContain("/developers");
    expect(publicPaths).not.toContain("/status");

    const sitemapPath = path.resolve(process.cwd(), "public/sitemap.xml");
    const sitemap = fs.readFileSync(sitemapPath, "utf-8");
    expect(sitemap).not.toContain("/developers");
    expect(sitemap).not.toContain("/status");
    expect(sitemap).not.toContain("/admin");
    expect(sitemap).not.toContain("/app");
  });
});
