import { describe, expect, it } from "vitest";
import { isPlatformAdministratorRole, SUPERADMIN_TABS, visibleSuperadminTabs } from "@/components/superadmin/SuperadminWorkspace";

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
    expect(visibleSuperadminTabs(["dashboard.read", "organizations.read"]).map((tab) => tab.id))
      .toEqual(["overview", "organizations"]);
    expect(visibleSuperadminTabs(["identity.users.read"]).map((tab) => tab.id))
      .toEqual(["users"]);
    expect(visibleSuperadminTabs(["support.read"]).map((tab) => tab.id))
      .toEqual(["support"]);
  });

  it("supports the root wildcard without broadening non-root permissions", () => {
    expect(visibleSuperadminTabs(["*"])).toEqual(SUPERADMIN_TABS);
    expect(visibleSuperadminTabs([])).toEqual([]);
    expect(visibleSuperadminTabs(["organizations.manage"])).toEqual([]);
  });

  it("keeps every navigation tab bound to a concrete existing platform API", () => {
    expect(SUPERADMIN_TABS.every((tab) => tab.endpoint.startsWith("/admin/platform/") || tab.endpoint.startsWith("/support/"))).toBe(true);
    expect(new Set(SUPERADMIN_TABS.map((tab) => tab.id)).size).toBe(SUPERADMIN_TABS.length);
  });
});
