import { describe, expect, it } from "vitest";
import { modules } from "@/routes/app.$module";

describe("industry workspace acceptance configuration", () => {
  const requiredModules = [
    "school",
    "hospital",
    "pharmacy",
    "laboratory",
    "sacco",
    "property",
    "hotel",
    "restaurant",
    "services",
    "industry",
  ];

  it("exposes all ten industry workspaces with operational resources", () => {
    for (const moduleKey of requiredModules) {
      const config = modules[moduleKey];
      expect(config, `missing workspace: ${moduleKey}`).toBeDefined();
      if (!config) throw new Error(`missing workspace: ${moduleKey}`);
      expect(config.title.length).toBeGreaterThan(2);
      expect(config.resources.length).toBeGreaterThan(0);
      for (const resource of config.resources) {
        const endpoint =
          typeof resource.endpoint === "string"
            ? resource.endpoint
            : resource.endpoint("acceptance-org");
        expect(endpoint).toBeTruthy();
        expect(endpoint).toMatch(/^\//);
      }
    }
  });

  it("provides guided create and lifecycle actions for core operational flows", () => {
    const requiredResources: Record<string, string[]> = {
      school: ["students", "admissions", "fee-reconciliation", "fee-payments"],
      hospital: ["patients", "appointments", "encounters", "admissions", "billing"],
      pharmacy: ["medicines", "prescriptions", "batches", "dispensing"],
      laboratory: ["catalogue", "orders", "specimens", "results"],
      sacco: ["members", "loans", "repayments"],
      property: ["properties", "tenants", "leases", "rent"],
      hotel: ["rooms", "reservations", "folios", "housekeeping"],
      restaurant: ["menu", "orders", "kitchen", "shifts"],
      services: [
        "service-catalog",
        "bookings",
        "job-cards",
        "technicians",
        "quotations",
        "contracts",
        "recurring-billing",
      ],
      industry: ["work-orders", "assets", "quality", "field-activity"],
    };

    for (const [moduleKey, resourceIds] of Object.entries(requiredResources)) {
      const config = modules[moduleKey];
      expect(config, `missing workspace: ${moduleKey}`).toBeDefined();
      if (!config) throw new Error(`missing workspace: ${moduleKey}`);
      const resources = config.resources;
      for (const resourceId of resourceIds) {
        expect(
          resources.some((resource) => resource.id === resourceId),
          `missing ${moduleKey} resource: ${resourceId}`,
        ).toBe(true);
      }
    }
  });

  it("keeps industry lifecycle actions routed through the tenant API", () => {
    for (const moduleKey of ["property", "hotel", "restaurant", "industry"]) {
      const config = modules[moduleKey];
      expect(config, `missing workspace: ${moduleKey}`).toBeDefined();
      if (!config) throw new Error(`missing workspace: ${moduleKey}`);
      for (const resource of config.resources) {
        if (resource.actions?.length) {
          for (const action of resource.actions) {
            expect(action.path).toMatch(/^\//);
          }
        }
      }
    }
  });
});
