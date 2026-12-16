import { QueryClient } from "@tanstack/react-query";
import { createRouter, rootRouteId } from "@tanstack/react-router";
import { describe, expect, it } from "vitest";
import { routeTree } from "@/routeTree.gen";
import { companyNav, offerings, primaryNav, searchIndex, searchSite } from "@/lib/site";

const router = createRouter({ routeTree, context: { queryClient: new QueryClient() } });
const resolves = (path: string) => router.matchRoutes(path).at(-1)?.routeId !== rootRouteId;

describe("public navigation", () => {
  it("header has the required items in order", () => {
    expect(primaryNav.map((n) => n.label)).toEqual([
      "Home",
      "Products",
      "Solutions",
      "Pricing",
      "Developers",
      "Documentation",
      "Support",
    ]);
    expect(companyNav.map((n) => n.label)).toEqual([
      "About us",
      "Partners",
      "Careers",
      "Community",
      "Events",
      "Trust and Security",
      "System Status",
    ]);
  });

  it("every public link points to an existing internal page", () => {
    for (const link of [...primaryNav, ...companyNav, ...searchIndex]) {
      expect(link.to.startsWith("/"), link.to).toBe(true);
      expect(resolves(link.to), link.to).toBe(true);
    }
    for (const o of offerings) expect(resolves(`/products/${o.slug}`)).toBe(true);
  });

  it("never exposes the administration area publicly", () => {
    const all = [...primaryNav, ...companyNav, ...searchIndex];
    for (const l of all) expect(l.to.toLowerCase()).not.toContain("superadmin");
    expect(searchSite("superadmin")).toEqual([]);
    expect(all.some((item) => item.to.toLowerCase().includes("/admin"))).toBe(false);
    expect(
      searchSite("admin login").every((item) => !item.to.toLowerCase().includes("/admin")),
    ).toBe(true);
    expect(searchSite("admin login").every((r) => !r.to.includes("superadmin"))).toBe(true);
  });
});

describe("site search", () => {
  it("indexes the higher-education, healthcare and financial-cooperative catalogue", () => {
    expect(searchSite("university semester programme lecturer")[0]?.to).toBe(
      "/products/education-management",
    );
    expect(searchSite("patient consent clinical encounters")[0]?.to).toBe(
      "/products/healthcare-management",
    );
    expect(searchSite("SACCO member KYC savings loan")[0]?.to).toBe(
      "/products/financial-institutions",
    );
    expect(offerings.find((item) => item.slug === "education-management")?.capabilities).toContain(
      "Examination registration, eligibility, assessment marking, moderation and results publication",
    );
    expect(offerings.find((item) => item.slug === "healthcare-management")?.capabilities).toContain(
      "Patient-level privacy, consent and access governance",
    );
  });

  it("finds the fintech service for M-Pesa spelled with or without the hyphen", () => {
    expect(searchSite("mpesa")[0]?.to).toBe("/products/fintech");
    expect(searchSite("M-Pesa")[0]?.to).toBe("/products/fintech");
    expect(searchSite("etims").map((r) => r.to)).toContain("/products/fintech");
  });
});

describe("university workspace", () => {
  it("resolves the shared Education Management workspace route", () => {
    expect(resolves("/app/school")).toBe(true);
  });
});
