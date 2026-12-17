import { QueryClient } from "@tanstack/react-query";
import { createRouter, rootRouteId } from "@tanstack/react-router";
import { describe, expect, it } from "vitest";
import { routeTree } from "@/routeTree.gen";
import { primaryNav, companyNav, searchIndex } from "@/lib/site";

const router = createRouter({ routeTree, context: { queryClient: new QueryClient() } });
const resolves = (path: string) => router.matchRoutes(path).at(-1)?.routeId !== rootRouteId;

describe("private workspace routes", () => {
  it("registers the customer workspace and its module routes", () => {
    for (const path of [
      "/admin/login",
      "/app",
      "/app/crm",
      "/app/billing",
      "/app/finance",
      "/app/hr",
      "/app/inventory",
      "/app/procurement",
      "/app/pos",
      "/app/documents",
      "/app/developer",
      "/app/customer-admin",
      "/app/platform-admin",
      "/app/reports",
      "/app/support",
      "/app/ai",
      "/app/school",
      "/app/hospital",
      "/app/pharmacy",
      "/app/laboratory",
      "/app/sacco",
      "/app/property",
      "/app/hotel",
      "/app/restaurant",
      "/app/industry",
      "/app/workflows",
    ]) {
      expect(resolves(path), path).toBe(true);
    }
  });

  it("registers Superadmin without exposing it in public navigation or search", () => {
    expect(resolves("/admin")).toBe(true);
    expect(resolves("/admin/login")).toBe(true);
    expect(resolves("/superadmin")).toBe(true);
    const publicLinks = [...primaryNav, ...companyNav, ...searchIndex];
    expect(publicLinks.some((item) => item.to.toLowerCase().includes("superadmin"))).toBe(false);
    expect(publicLinks.some((item) => item.to.toLowerCase().includes("/admin"))).toBe(false);
  });
});
