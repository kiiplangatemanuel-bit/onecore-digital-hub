import { readFileSync } from "node:fs";
import path from "node:path";
import { createElement } from "react";
import { render, screen, waitFor } from "@testing-library/react";
import { RouterProvider, createMemoryHistory, createRouter } from "@tanstack/react-router";
import { describe, expect, it } from "vitest";
import { companyNav, primaryNav, publicSearchEntries } from "@/lib/site";
import { routeTree } from "@/router";

const FORBIDDEN_PUBLIC_PREFIXES = [
  "/app",
  "/admin",
  "/superadmin",
  "/auth",
  "/files",
  "/developers",
  "/status",
];

describe("site navigation boundaries", () => {
  it("never exposes private workspace, admin, or removed routes in site.ts", () => {
    const allPaths = [
      ...primaryNav.map((item) => item.to),
      ...companyNav.map((item) => item.to),
      ...publicSearchEntries.map((item) => item.to),
    ];

    for (const routePath of allPaths) {
      for (const prefix of FORBIDDEN_PUBLIC_PREFIXES) {
        expect(routePath === prefix || routePath.startsWith(`${prefix}/`)).toBe(false);
      }
    }
  });

  it("disallows private routes in robots.txt and omits private and removed routes from sitemap.xml", () => {
    const robots = readFileSync(path.resolve(__dirname, "../../public/robots.txt"), "utf-8");
    expect(robots).toContain("Disallow: /app/");
    expect(robots).toContain("Disallow: /admin/");
    expect(robots).toContain("Disallow: /superadmin/");

    const sitemap = readFileSync(path.resolve(__dirname, "../../public/sitemap.xml"), "utf-8");
    expect(sitemap).not.toContain("/app");
    expect(sitemap).not.toContain("/admin");
    expect(sitemap).not.toContain("/superadmin");
    expect(sitemap).not.toContain("/developers");
    expect(sitemap).not.toContain("/status");
  });

  it("excludes developers and status CMS sections and routes from router and admin CMS panel", () => {
    const routerSrc = readFileSync(path.resolve(__dirname, "../router.tsx"), "utf-8");
    expect(routerSrc).not.toContain('"/developers"');
    expect(routerSrc).not.toContain('"/developers/login"');
    expect(routerSrc).not.toContain('"/status"');

    const cmsPanelSrc = readFileSync(
      path.resolve(__dirname, "../components/superadmin/PublicWebsitePanel.tsx"),
      "utf-8",
    );
    expect(cmsPanelSrc).not.toContain('"developers"');
    expect(cmsPanelSrc).not.toContain('"status"');
  });

  it.each(["/developers", "/developers/login", "/status"])(
    "renders 404 NotFoundPage without redirecting for removed route %s",
    async (removedPath) => {
      const memoryHistory = createMemoryHistory({ initialEntries: [removedPath] });
      const testRouter = createRouter({ routeTree, history: memoryHistory });
      await testRouter.load();
      render(createElement(RouterProvider, { router: testRouter }));

      await waitFor(() => {
        expect(screen.getByText("This page is unavailable")).toBeInTheDocument();
      });
      expect(testRouter.state.location.pathname).toBe(removedPath);
    },
  );
});
