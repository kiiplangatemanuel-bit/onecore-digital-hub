import { describe, expect, it } from "vitest";
import {
  SUPERADMIN_TABS,
  canManagePlatformArea,
  getWorkspaceIdentity,
  isPlatformAdministratorRole,
  preferredSuperadminTab,
  visibleSuperadminTabs,
} from "@/components/superadmin/SuperadminWorkspace";

const rolePermissions: Record<string, string[]> = {
  root_superadmin: ["*"],
  platform_admin: ["dashboard.read", "identity.users.read", "identity.users.manage", "identity.roles.read", "organizations.read", "organizations.manage", "subscriptions.read", "subscriptions.manage", "payments.read", "payments.review", "internal_clients.read", "internal_clients.manage", "notices.read", "notices.create", "notices.publish", "audit.read", "integrations.read", "integrations.manage", "operations.read", "analytics.read", "feature_flags.read", "feature_flags.manage", "maintenance.read", "maintenance.manage", "incidents.read", "incidents.manage", "products.read", "products.create", "products.edit", "products.publish", "modules.read", "modules.create", "modules.edit", "modules.publish", "global_config.read", "global_config.manage", "tenant_entitlements.read", "tenant_entitlements.manage"],
  ceo: ["dashboard.read", "identity.users.read", "internal_clients.read", "internal_clients.manage", "careers.read", "careers.manage", "global_config.read", "global_config.manage", "notices.read", "notices.create", "notices.publish", "legal_documents.manage", "audit.read"],
  product_developer: ["internal_deliveries.assigned.read", "internal_deliveries.assigned.manage"],
  client_delivery_manager: ["internal_clients.read", "internal_clients.manage"],
  recruitment_admin: ["dashboard.read", "careers.read", "careers.manage"],
  cms_admin: ["dashboard.read", "notices.read", "notices.publish"],
  support_admin: ["dashboard.read", "support.read", "support.manage"],
  security_admin: ["dashboard.read", "identity.users.read", "identity.users.manage", "identity.roles.read", "security.read", "security.manage", "audit.read"],
  developer_api_admin: ["dashboard.read", "developers.read", "developers.manage", "integrations.read", "integrations.manage"],
  maintenance_admin: ["dashboard.read", "maintenance.read", "maintenance.manage", "services.read"],
  incident_commander: ["dashboard.read", "incidents.read", "incidents.manage", "status.read"],
  release_manager: ["dashboard.read", "releases.read", "releases.manage", "services.read", "feature_flags.read", "feature_flags.manage", "products.read", "modules.read", "products.approve", "modules.approve"],
  analytics_admin: ["dashboard.read", "analytics.read", "audit.read"],
};

const expectedLanding: Record<string, string> = {
  root_superadmin: "overview",
  platform_admin: "overview",
  ceo: "overview",
  product_developer: "myDeliveries",
  client_delivery_manager: "productCentre",
  recruitment_admin: "recruitment",
  cms_admin: "website",
  support_admin: "support",
  security_admin: "security",
  developer_api_admin: "integrations",
  maintenance_admin: "maintenance",
  incident_commander: "operations",
  release_manager: "products",
  analytics_admin: "overview",
};

describe("OneCore administration role access", () => {
  it("recognises every configured platform role and rejects customer or unknown roles", () => {
    for (const role of Object.keys(rolePermissions)) {
      expect(isPlatformAdministratorRole(role), role).toBe(true);
    }
    expect(isPlatformAdministratorRole("customer")).toBe(false);
    expect(isPlatformAdministratorRole("unknown_role")).toBe(false);
    expect(isPlatformAdministratorRole(null)).toBe(false);
  });

  it("shows only tabs granted by the server permission snapshot for every role", () => {
    for (const [role, permissions] of Object.entries(rolePermissions)) {
      const allowed = visibleSuperadminTabs(permissions);
      expect(allowed.length, role).toBeGreaterThan(0);
      expect(allowed.every((tab) => permissions.includes("*") || permissions.includes(tab.permission)), role).toBe(true);
      expect(preferredSuperadminTab(role, allowed), role).toBe(expectedLanding[role]);
    }
    expect(visibleSuperadminTabs([])).toEqual([]);
  });

  it("keeps delivery, client, publishing and support roles least-privileged", () => {
    expect(visibleSuperadminTabs(rolePermissions.product_developer).map((tab) => tab.id))
      .toEqual(["myDeliveries"]);
    expect(visibleSuperadminTabs(rolePermissions.client_delivery_manager).map((tab) => tab.id))
      .toEqual(["productCentre"]);
    expect(visibleSuperadminTabs(rolePermissions.cms_admin).map((tab) => tab.id))
      .toEqual(["overview", "website"]);
    expect(visibleSuperadminTabs(rolePermissions.support_admin).map((tab) => tab.id))
      .toEqual(["overview", "support"]);
    expect(visibleSuperadminTabs(rolePermissions.release_manager).map((tab) => tab.id))
      .toEqual(["overview", "products", "modules"]);
  });

  it("does not treat a similar permission string as an exact grant", () => {
    expect(canManagePlatformArea(["identity.users.read"], "identity.users.manage")).toBe(false);
    expect(canManagePlatformArea(["identity.users.manage"], "identity.users.manage")).toBe(true);
    expect(canManagePlatformArea(["*"], "legal_documents.manage")).toBe(true);
  });

  it("never selects a denied tab when a role's preferred tab is unavailable", () => {
    const allowed = visibleSuperadminTabs(["careers.read", "audit.read"]);
    expect(preferredSuperadminTab("ceo", allowed)).toBe("recruitment");
    expect(preferredSuperadminTab("product_developer", allowed)).toBe("recruitment");
    expect(preferredSuperadminTab("ceo", [])).toBeUndefined();
  });

  it("provides distinct workspace identities for every platform role", () => {
    const identities = Object.fromEntries(
      Object.keys(rolePermissions).map((role) => [role, getWorkspaceIdentity(role).title]),
    );
    expect(new Set(Object.values(identities)).size).toBe(Object.keys(rolePermissions).length);
    expect(identities.ceo).toBe("CEO Executive Workspace");
    expect(identities.product_developer).toBe("Staff Delivery Workspace");
    expect(identities.recruitment_admin).toBe("Recruitment Workspace");
    expect(identities.cms_admin).toBe("Website Publishing Workspace");
  });

  it("includes the dedicated maintenance and release workspaces", () => {
    expect(SUPERADMIN_TABS.map((tab) => tab.id)).toEqual(
      expect.arrayContaining(["maintenance", "products", "modules"]),
    );
  });
});
