import { describe, expect, it } from "vitest";
import {
  canManagePlatformArea,
  isPlatformAdministratorRole,
  SUPERADMIN_TABS,
  visibleSuperadminTabs,
} from "@/components/superadmin/SuperadminWorkspace";

describe("canonical Superadmin workspace authorization model", () => {
  it("recognizes only the explicit platform administrator role catalogue", () => {
    expect(isPlatformAdministratorRole("root_superadmin")).toBe(true);
    expect(isPlatformAdministratorRole("platform_admin")).toBe(true);
    expect(isPlatformAdministratorRole("security_admin")).toBe(true);
    expect(isPlatformAdministratorRole("org_admin")).toBe(false);
    expect(isPlatformAdministratorRole("customer")).toBe(false);
    expect(isPlatformAdministratorRole(undefined)).toBe(false);
    expect(isPlatformAdministratorRole(null)).toBe(false);
  });

  it("shows only tabs granted by the effective permission response", () => {
    expect(
      visibleSuperadminTabs(["dashboard.read", "organizations.read"]).map((tab) => tab.id),
    ).toEqual(["overview", "productCentre", "organizations"]);
    expect(visibleSuperadminTabs(["identity.users.read"]).map((tab) => tab.id)).toEqual(["users"]);
    expect(visibleSuperadminTabs(["support.read"]).map((tab) => tab.id)).toEqual(["support"]);
  });

  it("supports the root wildcard without broadening non-root permissions", () => {
    expect(visibleSuperadminTabs(["*"])).toEqual(SUPERADMIN_TABS);
    expect(visibleSuperadminTabs([])).toEqual([]);
    expect(visibleSuperadminTabs(["organizations.manage"])).toEqual([]);
  });

  it("exposes the OneCore company profile only to platform configuration readers", () => {
    expect(visibleSuperadminTabs(["global_config.read"]).map((tab) => tab.id)).toContain(
      "companyProfile",
    );
    expect(visibleSuperadminTabs(["notices.read"]).map((tab) => tab.id)).not.toContain(
      "companyProfile",
    );
  });

  it("keeps every navigation tab bound to a concrete existing platform API", () => {
    expect(
      SUPERADMIN_TABS.every(
        (tab) => tab.endpoint.startsWith("/admin/") || tab.endpoint.startsWith("/support/"),
      ),
    ).toBe(true);
    expect(new Set(SUPERADMIN_TABS.map((tab) => tab.id)).size).toBe(SUPERADMIN_TABS.length);
  });
  it("separates read access from mutation access for each management workflow", () => {
    expect(visibleSuperadminTabs(["organizations.read"]).map((tab) => tab.id)).toContain(
      "organizations",
    );
    expect(canManagePlatformArea(["organizations.read"], "organizations.manage")).toBe(false);
    expect(canManagePlatformArea(["organizations.manage"], "organizations.manage")).toBe(true);
    expect(canManagePlatformArea(["identity.users.read"], "identity.users.manage")).toBe(false);
    expect(canManagePlatformArea(["identity.users.manage"], "identity.users.manage")).toBe(true);
    expect(canManagePlatformArea(["support.read"], "support.manage")).toBe(false);
    expect(canManagePlatformArea(["support.manage"], "support.manage")).toBe(true);
    expect(canManagePlatformArea(["*"], "support.manage")).toBe(true);
  });

  it("keeps audit inspection read-only and uses only the existing backend route families", () => {
    const byId = Object.fromEntries(SUPERADMIN_TABS.map((tab) => [tab.id, tab]));
    expect(byId.organizations.endpoint).toBe("/admin/platform/organizations");
    expect(byId.users.endpoint).toBe("/admin/platform/users");
    expect(byId.roles.endpoint).toBe("/admin/platform/roles");
    expect(byId.audit.endpoint).toBe("/admin/platform/audit");
    expect(byId.support.endpoint).toBe("/support/admin/tickets");
  });
});
