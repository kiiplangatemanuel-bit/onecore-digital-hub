import { describe, expect, it } from "vitest";
import { INVITATION_ROLE_OPTIONS } from "@/routes/app.organization-admin";

describe("organization staff invitation roles", () => {
  it("offers every supported non-administrator invitation role", () => {
    expect(INVITATION_ROLE_OPTIONS).toEqual(
      expect.arrayContaining([
        "branch_admin",
        "manager",
        "accountant",
        "staff",
        "viewer",
        "hr_admin",
        "hr_manager",
        "payroll_manager",
        "payroll_approver",
        "payroll_payment",
        "payroll_accounting",
        "sacco_officer",
        "sacco_manager",
        "sacco_kyc_approver",
        "sacco_treasurer",
        "sacco_auditor",
      ]),
    );
    expect(INVITATION_ROLE_OPTIONS).toHaveLength(16);
    expect(INVITATION_ROLE_OPTIONS).not.toContain("org_admin");
    expect(new Set(INVITATION_ROLE_OPTIONS).size).toBe(INVITATION_ROLE_OPTIONS.length);
  });
});
