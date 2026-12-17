import fs from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { companyNav, primaryNav } from "@/lib/site";

describe("site navigation boundaries", () => {
  it("keeps private workspace and administration paths out of public navigation", () => {
    const allPaths = [...primaryNav, ...companyNav].map((item) => item.to);
    for (const route of allPaths) {
      expect(route).not.toMatch(/^\/(app|admin|superadmin|account|files)/);
    }
  });

  it("disallows private routes in robots.txt", () => {
    const robots = fs.readFileSync(path.resolve(__dirname, "../../public/robots.txt"), "utf-8");
    expect(robots).toContain("Disallow: /app/");
    expect(robots).toContain("Disallow: /admin/");
    expect(robots).toContain("Disallow: /superadmin/");
  });
});
