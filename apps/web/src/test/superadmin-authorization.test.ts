import { describe, expect, it } from "vitest";
import {
  isPlatformAdministratorRole,
  isRootSuperadminRole,
  ORGANIZATION_INVITATION_ROLES,
  SUPERADMIN_SIDEBAR_GROUPS,
} from "@/routes/superadmin";
import { INVITABLE_MEMBER_ROLE_OPTIONS, MEMBER_ROLE_OPTIONS } from "@/routes/app.customer-admin";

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

describe("Organization industry and specialist invitation roles", () => {
  it("matches the platform invitation role contract", () => {
    expect(ORGANIZATION_INVITATION_ROLES).toEqual([
      "org_admin",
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
      "sacco_credit_officer",
      "sacco_credit_approver",
      "sacco_guarantor_verifier",
      "hospital_clinician",
      "hospital_nurse",
      "hospital_receptionist",
      "pharmacist",
      "laboratory_technician",
      "hotel_receptionist",
      "hotel_manager",
      "property_officer",
      "property_manager",
      "finance_controller",
      "finance_approver",
    ]);
  });

  it("keeps organization membership options aligned with supported roles", () => {
    expect(MEMBER_ROLE_OPTIONS).toEqual([
      "org_admin",
      "branch_admin",
      "manager",
      "accountant",
      "staff",
      "viewer",
      "teacher",
      "guardian",
      "school_admin",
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
      "sacco_credit_officer",
      "sacco_credit_approver",
      "sacco_guarantor_verifier",
      "developer",
      "hospital_clinician",
      "hospital_nurse",
      "hospital_receptionist",
      "pharmacist",
      "laboratory_technician",
      "hotel_receptionist",
      "hotel_manager",
      "property_officer",
      "property_manager",
      "finance_controller",
      "finance_approver",
    ]);
  });

  it("keeps staff invitation options aligned with the invitation API", () => {
    expect(INVITABLE_MEMBER_ROLE_OPTIONS).toEqual([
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
      "sacco_credit_officer",
      "sacco_credit_approver",
      "sacco_guarantor_verifier",
      "hospital_clinician",
      "hospital_nurse",
      "hospital_receptionist",
      "pharmacist",
      "laboratory_technician",
      "hotel_receptionist",
      "hotel_manager",
      "property_officer",
      "property_manager",
      "finance_controller",
      "finance_approver",
    ]);
  });
});

describe("Superadmin sidebar information architecture", () => {
  it("groups every existing administration tab exactly once without inventing routes", () => {
    const ids = SUPERADMIN_SIDEBAR_GROUPS.flatMap((group) => group.items.map((item) => item.id));
    expect(new Set(ids).size).toBe(ids.length);
    expect(ids).toEqual(
      expect.arrayContaining([
        "organizations",
        "modules",
        "entitlements",
        "subscriptions",
        "payments",
        "plans",
        "products",
        "users",
        "roles",
        "access",
        "security",
        "integrations",
        "operations",
        "featureFlags",
        "globalConfig",
        "partners",
        "audit",
        "incidents",
        "support",
        "knowledge",
        "notices",
        "maintenance",
      ]),
    );
  });
});
