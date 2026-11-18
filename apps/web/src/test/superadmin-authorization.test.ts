import { describe, expect, it } from "vitest";
import { isPlatformAdministratorRole, isRootSuperadminRole, ORGANIZATION_INVITATION_ROLES } from "@/routes/superadmin";
import { INVITATION_ROLES, MEMBER_ROLES } from "@/routes/app.customer-admin";

describe("Superadmin route role gating", () => {
  it("recognizes only explicitly assigned platform administrator roles", () => {
    expect(isPlatformAdministratorRole("root_superadmin")).toBe(true);
    expect(isPlatformAdministratorRole("platform_admin")).toBe(true);
    expect(isPlatformAdministratorRole("org_admin")).toBe(false);
    expect(isPlatformAdministratorRole("customer")).toBe(false);
    expect(isPlatformAdministratorRole(undefined)).toBe(false);
    expect(isPlatformAdministratorRole(null)).toBe(false);
  });

  it("reserves root-only routing for the root_superadmin role", () => {
    expect(isRootSuperadminRole("root_superadmin")).toBe(true);
    expect(isRootSuperadminRole("platform_admin")).toBe(false);
    expect(isRootSuperadminRole("org_admin")).toBe(false);
  });
});

describe("Superadmin organization invitation role options", () => {
  it("matches the dedicated platform invitation API role contract", () => {
    expect(ORGANIZATION_INVITATION_ROLES).toEqual([
      "org_admin", "branch_admin", "manager", "accountant", "staff", "viewer",
      "hr_admin", "hr_manager", "payroll_manager", "payroll_approver",
      "payroll_payment", "payroll_accounting", "sacco_officer", "sacco_manager",
      "sacco_kyc_approver", "sacco_treasurer", "sacco_auditor",
      "sacco_credit_officer", "sacco_credit_approver", "sacco_guarantor_verifier",
    ]);
  });
});

describe("Organization Admin role option contracts", () => {
  it("keeps membership role changes aligned with the supported tenant roles", () => {
    expect(MEMBER_ROLES).toEqual([
      "org_admin", "branch_admin", "manager", "accountant", "staff", "viewer",
      "teacher", "guardian", "school_admin", "hr_admin", "hr_manager",
      "payroll_manager", "payroll_approver", "payroll_payment", "payroll_accounting", "developer",
    ]);
  });

  it("keeps staff invitations aligned with the invitation API role allow-list", () => {
    expect(INVITATION_ROLES).toEqual([
      "branch_admin", "manager", "accountant", "staff", "viewer",
      "hr_admin", "hr_manager", "payroll_manager", "payroll_approver",
      "payroll_payment", "payroll_accounting", "sacco_officer", "sacco_manager",
      "sacco_kyc_approver", "sacco_treasurer", "sacco_auditor",
    ]);
  });
});
