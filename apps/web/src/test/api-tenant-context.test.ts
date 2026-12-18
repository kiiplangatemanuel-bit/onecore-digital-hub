import { afterEach, describe, expect, it } from "vitest";
import {
  getActiveBranchId,
  getActiveOrganizationId,
  resetAuthSessionForTest,
  setActiveBranchId,
  setActiveOrganizationId,
} from "@/lib/api";

describe("tenant and branch context isolation", () => {
  afterEach(() => resetAuthSessionForTest(true));

  it("clears the previous branch when switching organizations", () => {
    setActiveOrganizationId("org-a");
    setActiveBranchId("branch-a");

    setActiveOrganizationId("org-b");

    expect(getActiveOrganizationId()).toBe("org-b");
    expect(getActiveBranchId()).toBeNull();
  });

  it("clears branch context when organization selection is removed", () => {
    setActiveOrganizationId("org-a");
    setActiveBranchId("branch-a");

    setActiveOrganizationId(null);

    expect(getActiveOrganizationId()).toBeNull();
    expect(getActiveBranchId()).toBeNull();
  });
});
