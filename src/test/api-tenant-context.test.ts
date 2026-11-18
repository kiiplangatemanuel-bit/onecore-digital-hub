import { afterEach, describe, expect, it } from "vitest";
import { setActiveOrganizationId } from "@/lib/api";

describe("tenant and branch context isolation", () => {
  afterEach(() => window.sessionStorage.clear());

  it("clears the previous branch when switching organizations", () => {
    window.sessionStorage.setItem("onecore_active_organization_id", "org-a");
    window.sessionStorage.setItem("onecore_active_branch_id", "branch-a");
    setActiveOrganizationId("org-b");
    expect(window.sessionStorage.getItem("onecore_active_organization_id")).toBe("org-b");
    expect(window.sessionStorage.getItem("onecore_active_branch_id")).toBeNull();
  });

  it("clears branch context when organization selection is removed", () => {
    window.sessionStorage.setItem("onecore_active_organization_id", "org-a");
    window.sessionStorage.setItem("onecore_active_branch_id", "branch-a");
    setActiveOrganizationId(null);
    expect(window.sessionStorage.getItem("onecore_active_organization_id")).toBeNull();
    expect(window.sessionStorage.getItem("onecore_active_branch_id")).toBeNull();
  });
});
