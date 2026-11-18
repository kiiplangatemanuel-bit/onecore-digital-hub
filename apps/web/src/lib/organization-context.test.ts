import { describe, expect, it } from "vitest";
import { resolveActiveOrganizationId, type Organization } from "@/lib/api";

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
