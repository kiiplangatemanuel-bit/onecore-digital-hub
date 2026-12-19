import { describe, expect, it } from "vitest";
import {
  SUPERADMIN_TABS,
  canManagePlatformArea,
  getWorkspaceIdentity,
  isPlatformAdministratorRole,
  preferredSuperadminTab,
  visibleSuperadminTabs,
} from "@/components/superadmin/SuperadminWorkspace";

describe("OneCore administration role access", () => {
  it("recognises only platform administration roles", () => {
    expect(isPlatformAdministratorRole("root_superadmin")).toBe(true);
    expect(isPlatformAdministratorRole("ceo")).toBe(true);
    expect(isPlatformAdministratorRole("product_developer")).toBe(true);
    expect(isPlatformAdministratorRole("customer")).toBe(false);
    expect(isPlatformAdministratorRole(null)).toBe(false);
  });

  it("shows only tabs granted by the server permission snapshot", () => {
    expect(visibleSuperadminTabs(["internal_deliveries.assigned.read"]).map((tab) => tab.id))
      .toEqual(["myDeliveries"]);
    expect(visibleSuperadminTabs(["careers.read"]).map((tab) => tab.id))
      .toEqual(["recruitment"]);
    expect(visibleSuperadminTabs(["*"])).toEqual(SUPERADMIN_TABS);
    expect(visibleSuperadminTabs([])).toEqual([]);
  });

  it("does not treat a similar permission string as an exact grant", () => {
    expect(canManagePlatformArea(["identity.users.read"], "identity.users.manage")).toBe(false);
    expect(canManagePlatformArea(["identity.users.manage"], "identity.users.manage")).toBe(true);
    expect(canManagePlatformArea(["*"], "legal_documents.manage")).toBe(true);
  });

  it("lands product developers and client delivery managers in their assigned work areas", () => {
    const allowed = visibleSuperadminTabs([
      "dashboard.read",
      "internal_clients.read",
      "internal_deliveries.assigned.read",
    ]);
    expect(preferredSuperadminTab("product_developer", allowed)).toBe("myDeliveries");
    expect(preferredSuperadminTab("client_delivery_manager", allowed)).toBe("productCentre");
  });

  it("falls back to the first authorised tab and never selects a denied tab", () => {
    const allowed = visibleSuperadminTabs(["careers.read", "audit.read"]);
    expect(preferredSuperadminTab("ceo", allowed)).toBe("recruitment");
    expect(preferredSuperadminTab("product_developer", allowed)).toBe("recruitment");
    expect(preferredSuperadminTab("ceo", [])).toBeUndefined();
  });

  it("provides distinct workspace identities for executive and staff roles", () => {
    expect(getWorkspaceIdentity("ceo").title).toBe("CEO Executive Workspace");
    expect(getWorkspaceIdentity("product_developer").title).toBe("Staff Delivery Workspace");
    expect(getWorkspaceIdentity("recruitment_admin").title).toBe("Recruitment Workspace");
    expect(getWorkspaceIdentity("cms_admin").title).toBe("Website Publishing Workspace");
  });
});
