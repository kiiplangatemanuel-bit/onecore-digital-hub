import { describe, expect, it } from "vitest";
import {
  isPlatformAdministratorRole,
  isRootSuperadminRole,
  SUPERADMIN_TABS,
  visibleSuperadminTabs,
} from "@/components/superadmin/SuperadminWorkspace";
import { INVITABLE_MEMBER_ROLE_OPTIONS, MEMBER_ROLE_OPTIONS } from "@/routes/app.customer-admin";

describe("Superadmin workspace authorization", () => {
  it("recognizes only explicit platform administrator roles", () => {
    expect(isPlatformAdministratorRole("root_superadmin")).toBe(true);
    expect(isPlatformAdministratorRole("platform_admin")).toBe(true);
    expect(isPlatformAdministratorRole("org_admin")).toBe(false);
    expect(isPlatformAdministratorRole("customer")).toBe(false);
    expect(isPlatformAdministratorRole(undefined)).toBe(false);
    expect(isPlatformAdministratorRole(null)).toBe(false);
  });

  it("reserves root-only access for the root_superadmin role", () => {
    expect(isRootSuperadminRole("root_superadmin")).toBe(true);
    expect(isRootSuperadminRole("platform_admin")).toBe(false);
    expect(isRootSuperadminRole("org_admin")).toBe(false);
  });

  it("binds each visible administration tab to one existing API route", () => {
    const ids = SUPERADMIN_TABS.map((tab) => tab.id);
    expect(new Set(ids).size).toBe(ids.length);
    expect(ids).toEqual(expect.arrayContaining([
      "overview", "organizations", "users", "roles", "security",
      "subscriptions", "integrations", "audit", "operations", "support", "website",
    ]));
    expect(SUPERADMIN_TABS.every((tab) => tab.endpoint.startsWith("/admin/platform/") || tab.endpoint.startsWith("/support/"))).toBe(true);
  });

  it("shows only tabs granted by the effective permission response", () => {
    expect(visibleSuperadminTabs(["dashboard.read", "organizations.read"]).map((tab) => tab.id))
      .toEqual(["overview", "organizations"]);
    expect(visibleSuperadminTabs(["support.read"]).map((tab) => tab.id)).toEqual(["support"]);
    expect(visibleSuperadminTabs(["*"])).toEqual(SUPERADMIN_TABS);
    expect(visibleSuperadminTabs([])).toEqual([]);
  });
});

describe("organization and staff invitation role catalogues", () => {
  it("retains the existing organization membership roles, including Education roles", () => {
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

  it("keeps staff invitation roles narrower than protected administrator roles", () => {
    expect(INVITABLE_MEMBER_ROLE_OPTIONS).toEqual([
      "branch_admin", "manager", "accountant", "staff", "viewer", "hr_admin", "hr_manager",
      "payroll_manager", "payroll_approver", "payroll_payment", "payroll_accounting",
      "sacco_officer", "sacco_manager", "sacco_kyc_approver", "sacco_treasurer", "sacco_auditor",
      "sacco_credit_officer", "sacco_credit_approver", "sacco_guarantor_verifier",
      "hospital_clinician", "hospital_nurse", "hospital_receptionist", "pharmacist",
      "laboratory_technician", "hotel_receptionist", "hotel_manager", "property_officer",
      "property_manager", "finance_controller", "finance_approver",
    ]);
    expect(INVITABLE_MEMBER_ROLE_OPTIONS).not.toContain("org_admin");
  });
});
