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

  it("keeps the CEO dashboard out of retired workspace routes and avoids duplicate document actions", () => {
    const ceoDashboard = fs.readFileSync(path.resolve(__dirname, "../routes/ceo.tsx"), "utf-8");
    expect(ceoDashboard).not.toContain('to="/app/workflows"');
    expect(ceoDashboard.match(/>Download signed PDF<\/button>/g)).toHaveLength(1);
    expect(ceoDashboard.match(/>Download signed file<\/button>/g)).toHaveLength(1);
    expect(ceoDashboard).toContain("replace(/\\b\\w/g");
  });
});
