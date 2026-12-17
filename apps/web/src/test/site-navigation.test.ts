import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { companyNav, primaryNav } from "@/lib/site";

const PRIVATE_PREFIXES = ["/app", "/admin", "/superadmin", "/files"];

describe("site navigation boundaries", () => {
  it("never exposes private workspace or administration routes in public navigation", () => {
    const allPublicTargets = [...primaryNav, ...companyNav].map((item) => item.to);
    for (const target of allPublicTargets) {
      for (const prefix of PRIVATE_PREFIXES) {
        expect(target.startsWith(prefix)).toBe(false);
      }
    }
  });

  it("disallows private routes in robots.txt", () => {
    const robots = readFileSync(resolve(process.cwd(), "public/robots.txt"), "utf8");
    expect(robots).toContain("Disallow: /app/");
    expect(robots).toContain("Disallow: /admin/");
    expect(robots).toContain("Disallow: /superadmin/");
    expect(robots).toContain("Disallow: /files/");
  });
});
