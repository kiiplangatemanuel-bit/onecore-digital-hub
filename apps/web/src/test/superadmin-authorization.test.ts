import { describe, expect, it } from "vitest";
import { isPlatformAdministratorRole, isRootSuperadminRole, SUPERADMIN_TABS } from "@/components/superadmin/SuperadminWorkspace";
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
  it("keeps organization-owner assignment separate from staff invitation roles", () => {
    expect(MEMBER_ROLE_OPTIONS).toContain("org_admin");
    expect(INVITABLE_MEMBER_ROLE_OPTIONS).not.toContain("org_admin");
  });

  it("keeps organization membership options aligned with supported roles", () => {
    expect(MEMBER_ROLE_OPTIONS).toEqual([
      "org_admin", "branch_admin", "manager", "accountant", "staff", "viewer",
      "teacher", "guardian", "school_admin", "hr_admin", "hr_manager",
      "payroll_manager", "payroll_approver", "payroll_payment", "payroll_accounting",
      "sacco_officer", "sacco_manager", "sacco_kyc_approver", "sacco_treasurer", "sacco_auditor",
      "sacco_credit_officer", "sacco_credit_approver", "sacco_guarantor_verifier", "developer",
      "hospital_clinician", "hospital_nurse", "hospital_receptionist", "pharmacist",
      "laboratory_technician", "hotel_receptionist", "hotel_manager", "property_officer",
      "property_manager", "finance_controller", "finance_approver",
    ]);
  });

  it("keeps staff invitation options aligned with the invitation API", () => {
    expect(INVITABLE_MEMBER_ROLE_OPTIONS).toEqual([
      "branch_admin", "manager", "accountant", "staff", "viewer", "hr_admin", "hr_manager",
      "payroll_manager", "payroll_approver", "payroll_payment", "payroll_accounting",
      "sacco_officer", "sacco_manager", "sacco_kyc_approver", "sacco_treasurer", "sacco_auditor",
      "sacco_credit_officer", "sacco_credit_approver", "sacco_guarantor_verifier",
      "hospital_clinician", "hospital_nurse", "hospital_receptionist", "pharmacist",
      "laboratory_technician", "hotel_receptionist", "hotel_manager", "property_officer",
      "property_manager", "finance_controller", "finance_approver",
    ]);
  });
});

describe("Superadmin administration route registry", () => {
  it("registers each supported administration tab once with an explicit permission and API endpoint", () => {
    const ids = SUPERADMIN_TABS.map((tab) => tab.id);
    expect(new Set(ids).size).toBe(ids.length);
    expect(ids).toEqual([
      "overview", "productCentre", "myDeliveries", "companyProfile", "documents", "recruitment",
      "website", "users", "roles", "subscriptions", "integrations", "productReleases",
      "moduleReleases", "maintenance", "security", "support", "audit", "operations",
    ]);
    expect(SUPERADMIN_TABS.every((tab) => tab.permission.length > 0 && (tab.endpoint === "" || tab.endpoint.startsWith("/")))).toBe(true);
  });
});
