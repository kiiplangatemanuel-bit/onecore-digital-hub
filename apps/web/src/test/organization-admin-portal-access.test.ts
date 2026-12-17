import { describe, expect, it } from "vitest";
import { hasOrganizationAdminPortalAccess } from "@/routes/app.customer-admin";

describe("organization administration portal authorization", () => {
  it("requires both the organization administrator role and customer-admin access", () => {
    expect(
      hasOrganizationAdminPortalAccess({ role: "org_admin", modules: ["customer-admin"] }),
    ).toBe(true);
    expect(
      hasOrganizationAdminPortalAccess({ role: "branch_admin", modules: ["customer-admin"] }),
    ).toBe(false);
    expect(hasOrganizationAdminPortalAccess({ role: "staff", modules: ["customer-admin"] })).toBe(
      false,
    );
    expect(hasOrganizationAdminPortalAccess({ role: "org_admin", modules: ["finance"] })).toBe(
      false,
    );
    expect(hasOrganizationAdminPortalAccess(undefined)).toBe(false);
  });
});
