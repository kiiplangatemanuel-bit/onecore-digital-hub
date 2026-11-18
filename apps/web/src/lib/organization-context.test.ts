import { describe, expect, it } from "vitest";
import { resolveActiveBranchId, resolveActiveOrganizationId, type Organization } from "@/lib/api";

const memberships: Organization[] = [
  { id: 12, name: "Current", slug: "current", role: "org_admin" },
  { id: 24, name: "Second", slug: "second", role: "manager" },
];

describe("active organization membership reconciliation", () => {
  it("preserves a selected organization while membership remains active", () => {
    expect(resolveActiveOrganizationId("24", memberships)).toBe("24");
  });

  it("moves a revoked organization selection to an authorized membership", () => {
    expect(resolveActiveOrganizationId("99", memberships)).toBe("12");
  });

  it("selects the first authorized organization when no selection exists", () => {
    expect(resolveActiveOrganizationId(null, memberships)).toBe("12");
  });

  it("clears tenant selection when no active memberships remain", () => {
    expect(resolveActiveOrganizationId("12", [])).toBeNull();
  });
});

describe("active branch membership reconciliation", () => {
  const branches = [{ id: "branch-a" }, { id: "branch-b" }];

  it("preserves a branch while it remains in the selected membership scope", () => {
    expect(resolveActiveBranchId("branch-b", branches)).toBe("branch-b");
  });

  it("clears a branch removed from the selected membership scope", () => {
    expect(resolveActiveBranchId("revoked-branch", branches)).toBeNull();
  });

  it("keeps organization-wide scope when no branch is selected", () => {
    expect(resolveActiveBranchId(null, branches)).toBeNull();
  });
});
