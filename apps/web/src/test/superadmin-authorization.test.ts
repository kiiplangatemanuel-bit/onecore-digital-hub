import { describe, expect, it } from "vitest";
import { isPlatformAdministratorRole, isRootSuperadminRole } from "@/routes/superadmin";

describe("Superadmin route role gating", () => {
  it("recognizes only explicitly assigned platform administrator roles", () => {
    expect(isPlatformAdministratorRole("root_superadmin")).toBe(true);
    expect(isPlatformAdministratorRole("platform_admin")).toBe(true);
    expect(isPlatformAdministratorRole("org_admin")).toBe(false);
    expect(isPlatformAdministratorRole("customer")).toBe(false);
    expect(isPlatformAdministratorRole(undefined)).toBe(false);
    expect(isPlatformAdministratorRole(null)).toBe(false);
  });

  it("reserves root-only routing for the root_superadmin role", () => {
    expect(isRootSuperadminRole("root_superadmin")).toBe(true);
    expect(isRootSuperadminRole("platform_admin")).toBe(false);
    expect(isRootSuperadminRole("org_admin")).toBe(false);
  });
});
