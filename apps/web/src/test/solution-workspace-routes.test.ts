import { describe, expect, it } from "vitest";
import { modules } from "@/routes/app.$module";
import { Route as workflowsRoute } from "@/routes/app.workflows";

describe("integrated solution workspace routes", () => {
  it("connects every solution capability to an operational workspace page", () => {
    const capabilities = [
      "finance", "billing", "hr", "inventory", "procurement", "crm", "pos",
      "school", "hospital", "pharmacy", "laboratory", "property", "hotel",
      "restaurant", "sacco", "industry", "developer", "documents", "reports",
    ];
    for (const key of capabilities) {
      const config = modules[key];
      expect(config, `Missing workspace module route: ${key}`).toBeDefined();
      if (!config) throw new Error(`Missing workspace module route: ${key}`);
      expect(config.resources.length, `No API-backed resources configured for ${key}`).toBeGreaterThan(0);
      for (const item of config.resources) {
        expect(item.endpoint, `Missing API endpoint for ${key}/${item.id}`).toBeTruthy();
      }
    }
    expect(workflowsRoute).toBeDefined();
  });
});
