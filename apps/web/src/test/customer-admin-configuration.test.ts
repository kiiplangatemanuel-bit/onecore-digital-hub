import { describe, expect, it } from "vitest";
import { buildModuleActivationPayload } from "@/routes/app.customer-admin";

describe("Organization Admin module assignment", () => {
  it("keeps every selected entitled module without imposing a two-module cap", () => {
    const entitled = [
      "crm",
      "billing",
      "finance",
      "hr",
      "inventory",
      "procurement",
      "pos",
      "school",
      "hospital",
      "pharmacy",
      "laboratory",
      "sacco",
    ];
    const result = buildModuleActivationPayload(entitled, entitled);
    expect(result.modules).toHaveLength(12);
    expect(result.modules).toEqual([...entitled].sort());
  });

  it("deduplicates selections and rejects modules outside the active subscription", () => {
    expect(buildModuleActivationPayload(["hr", "finance", "hr"], ["hr", "finance"])).toEqual({
      modules: ["finance", "hr"],
    });
    expect(() => buildModuleActivationPayload(["hr", "ai"], ["hr"])).toThrow(
      "Modules are not included in this organization's active subscription: ai",
    );
  });
});
