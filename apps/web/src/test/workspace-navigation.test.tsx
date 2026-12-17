import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api, type WorkspaceModuleCatalog } from "@/lib/api";
import { SiteHeader } from "@/components/site/SiteHeader";
import { WorkspaceSidebar, groupWorkspaceModules } from "@/components/workspace/WorkspaceSidebar";

vi.mock("@tanstack/react-router", () => ({
  Link: ({ to, children, className }: { to: string; children: ReactNode; className?: string }) => (
    <a href={to} className={className}>
      {children}
    </a>
  ),
}));

function renderHeader() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <SiteHeader />
    </QueryClientProvider>,
  );
}

function renderSidebar() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <WorkspaceSidebar />
    </QueryClientProvider>,
  );
}

const testModuleCatalog: WorkspaceModuleCatalog = {
  groups: [
    {
      key: "business_core",
      name: "Business Core",
      description: "Core business modules",
      order: 10,
      modules: [
        {
          key: "finance",
          name: "Finance & Accounting",
          group: "business_core",
          description: "",
          order: 10,
          dependencies: [],
          platform_status: "active",
          entitled: true,
          organization_enabled: true,
          user_can_read: true,
          available: true,
        },
        {
          key: "hr",
          name: "HR & Payroll",
          group: "business_core",
          description: "",
          order: 20,
          dependencies: [],
          platform_status: "active",
          entitled: true,
          organization_enabled: true,
          user_can_read: true,
          available: true,
        },
      ],
    },
    {
      key: "industry",
      name: "Industry Solutions",
      description: "Industry modules",
      order: 40,
      modules: [
        {
          key: "school",
          name: "School Management",
          group: "industry",
          description: "",
          order: 10,
          dependencies: [],
          platform_status: "active",
          entitled: true,
          organization_enabled: true,
          user_can_read: true,
          available: true,
        },
      ],
    },
  ],
  solutions: [
    {
      key: "finance-accounting",
      name: "Finance & Accounting",
      available_capabilities: 1,
      capabilities: [
        {
          key: "finance",
          name: "Finance & Accounting",
          description: "Ledger and finance operations",
          workspace_path: "/app/finance",
          api_operations: [{ path: "/api/v1/accounting/journals", methods: ["GET", "POST"] }],
          entitled: true,
          organization_enabled: true,
          user_can_read: true,
          available: true,
        },
      ],
    },
    {
      key: "people-workforce",
      name: "People & Workforce",
      available_capabilities: 1,
      capabilities: [
        {
          key: "hr",
          name: "HR & Payroll",
          description: "Employee operations",
          workspace_path: "/app/hr",
          api_operations: [{ path: "/api/v1/hr/employees", methods: ["GET", "POST"] }],
          entitled: true,
          organization_enabled: true,
          user_can_read: true,
          available: true,
        },
      ],
    },
    {
      key: "education-management",
      name: "Education Management",
      available_capabilities: 1,
      capabilities: [
        {
          key: "school",
          name: "School Management",
          description: "School operations",
          workspace_path: "/app/school",
          api_operations: [{ path: "/api/v1/school/learners", methods: ["GET", "POST"] }],
          entitled: true,
          organization_enabled: true,
          user_can_read: true,
          available: true,
        },
      ],
    },
  ],
  access_model: {
    entitlement: "platform_subscription_or_superadmin_grant",
    organization_activation: "organization_admin_configuration",
    user_permission: "membership_role_and_individual_override",
    module_activation_grants_user_access: false,
  },
};

describe("workspace navigation", () => {
  it("groups enabled modules without granting access to unassigned modules", () => {
    const groups = groupWorkspaceModules([
      "finance",
      "hr",
      "inventory",
      "pos",
      "school",
      "hospital",
      "sacco",
      "procurement",
      "ai",
      "custom-operations",
    ]);
    expect(groups.map((group) => group.label)).toEqual([
      "OneCore Platform",
      "Finance · HR & Payroll",
      "Inventory · POS",
      "School · Healthcare",
      "SACCO · Procurement",
      "Additional services",
    ]);
    expect(groups.find((group) => group.id === "platform")?.modules).toEqual(["ai"]);
    expect(groups.find((group) => group.id === "additional")?.modules).toEqual([
      "custom-operations",
    ]);
    expect(groups.flatMap((group) => group.modules)).not.toContain("superadmin");
  });

  afterEach(() => {
    vi.restoreAllMocks();
    window.sessionStorage.clear();
  });

  it("does not show Superadmin feature catalogues in the administrator menu", async () => {
    window.sessionStorage.setItem("onecore_access_token", "verified-admin-token");
    vi.spyOn(api, "me").mockResolvedValue({
      id: 1,
      email: "root@example.test",
      full_name: "Root",
      platform_role: "root_superadmin",
    });
    vi.spyOn(api, "organizations").mockResolvedValue([]);
    renderHeader();
    fireEvent.click(screen.getByRole("button", { name: "Open menu" }));
    await screen.findByRole("link", { name: "Superadmin console" });
    expect(screen.queryByText(/Superadmin features/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Connected modules/i)).not.toBeInTheDocument();
  });

  it("does not show organization feature catalogues in the customer menu", async () => {
    window.sessionStorage.setItem("onecore_access_token", "customer-token");
    vi.spyOn(api, "me").mockResolvedValue({
      id: 2,
      email: "owner@example.test",
      full_name: "Owner",
      platform_role: "customer",
    });
    vi.spyOn(api, "organizations").mockResolvedValue([
      { id: 10, name: "Example Organization", slug: "example", role: "org_admin" },
    ]);
    renderHeader();
    fireEvent.click(screen.getByRole("button", { name: "Open menu" }));
    await screen.findByRole("link", { name: "Dashboard" });
    expect(screen.queryByText(/Organization features/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Connected modules/i)).not.toBeInTheDocument();
    await waitFor(() =>
      expect(window.sessionStorage.getItem("onecore_active_organization_id")).toBe("10"),
    );
  });

  it("shows every module returned by the selected organization's entitlement API", async () => {
    window.sessionStorage.setItem("onecore_access_token", "tenant-token");
    window.sessionStorage.setItem("onecore_active_organization_id", "42");
    vi.spyOn(api, "workspaceAccess").mockResolvedValue({
      organization_id: 42,
      role: "org_admin",
      platform_role: "customer",
      subscription: { status: "active", plan_code: "enterprise", ends_at: null },
      modules: ["finance", "hr", "school", "custom-operations"],
      module_count: 4,
      branch_scope: "*",
      branches: [],
      actions: [],
    });
    vi.spyOn(api, "workspaceModuleCatalog").mockResolvedValue(testModuleCatalog);
    renderSidebar();
    expect(await screen.findByRole("link", { name: "Finance & Accounting" })).toHaveAttribute(
      "href",
      "/app/finance",
    );
    expect(screen.getByRole("link", { name: "HR & Payroll" })).toHaveAttribute("href", "/app/hr");
    expect(screen.getByRole("link", { name: "School Management" })).toHaveAttribute(
      "href",
      "/app/school",
    );
    expect(screen.getByRole("link", { name: "Custom Operations" })).toHaveAttribute(
      "href",
      "/app/custom-operations",
    );
    expect(screen.queryByRole("link", { name: "Inventory" })).not.toBeInTheDocument();
    expect(
      screen.getByText("Finance & Accounting", { selector: "summary span" }),
    ).toBeInTheDocument();
    expect(
      screen.getByText("People & Workforce", { selector: "summary span" }),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Education Management", { selector: "summary span" }),
    ).toBeInTheDocument();
    expect(screen.queryByText("Business Core")).not.toBeInTheDocument();
  });

  it("keeps the deployed workspace sidebar limited to the workspace overview", () => {
    renderSidebar();
    expect(screen.getByRole("link", { name: "Workspace overview" })).toHaveAttribute(
      "href",
      "/app",
    );
    expect(screen.queryByRole("link", { name: "Finance & Accounting" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Inventory" })).not.toBeInTheDocument();
    expect(screen.queryByText(/Workspace modules/i)).not.toBeInTheDocument();
  });

  it("fails closed while no organization is selected", () => {
    window.sessionStorage.setItem("onecore_access_token", "customer-token");
    vi.spyOn(api, "workspaceAccess");
    renderSidebar();
    expect(screen.getByText(/Select an organization/i)).toBeInTheDocument();
    expect(api.workspaceAccess).not.toHaveBeenCalled();
  });

  it("routes every organization workspace action to its dedicated page and hides duplicate business-module entries", async () => {
    window.sessionStorage.setItem("onecore_access_token", "tenant-token");
    window.sessionStorage.setItem("onecore_active_organization_id", "42");
    vi.spyOn(api, "me").mockResolvedValue({
      id: 42,
      email: "owner@example.test",
      full_name: "Owner",
      platform_role: "customer",
    });
    vi.spyOn(api, "organizations").mockResolvedValue([
      { id: 42, name: "Example Organization", slug: "example", role: "org_admin" },
    ]);
    vi.spyOn(api, "workspaceAccess").mockResolvedValue({
      organization_id: 42,
      role: "org_admin",
      platform_role: "customer",
      subscription: { status: "active", plan_code: "enterprise", ends_at: null },
      modules: ["finance", "reports", "customer-admin", "permissions", "support"],
      module_count: 5,
      branch_scope: "*",
      branches: [],
      actions: [],
    });

    renderHeader();
    fireEvent.click(screen.getByRole("button", { name: "Open menu" }));

    await screen.findByRole("link", { name: "Dashboard" });
    expect(
      screen
        .getAllByRole("link", { name: "Dashboard" })
        .some((link) => link.getAttribute("href") === "/app"),
    ).toBe(true);
    expect(screen.getByRole("link", { name: "Tasks & approvals" })).toHaveAttribute(
      "href",
      "/app/workflows",
    );
    expect(screen.getByRole("link", { name: "Users, roles & permissions" })).toHaveAttribute(
      "href",
      "/app/customer-admin",
    );
    expect(screen.getByRole("link", { name: "Permissions matrix" })).toHaveAttribute(
      "href",
      "/app/permissions",
    );
    expect(screen.getByRole("link", { name: "Branches & departments" })).toHaveAttribute(
      "href",
      "/app/customer-admin#branches",
    );
    expect(screen.getByRole("link", { name: "Reports & analytics" })).toHaveAttribute(
      "href",
      "/app/reports",
    );
    expect(screen.getByRole("link", { name: "Organisation settings" })).toHaveAttribute(
      "href",
      "/app/customer-admin#settings",
    );
    expect(screen.getByRole("link", { name: "Support centre" })).toHaveAttribute(
      "href",
      "/app/support",
    );
    expect(screen.getByRole("link", { name: "Account security & devices" })).toHaveAttribute(
      "href",
      "/account/security",
    );
    expect(await screen.findByRole("link", { name: "Finance & Accounting" })).toHaveAttribute(
      "href",
      "/app/finance",
    );
    expect(screen.queryByRole("link", { name: "Permissions" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Support" })).not.toBeInTheDocument();
  });

  it("exposes the same organization workspace destinations in the desktop Workspace menu", async () => {
    window.sessionStorage.setItem("onecore_access_token", "tenant-token");
    window.sessionStorage.setItem("onecore_active_organization_id", "42");
    vi.spyOn(api, "me").mockResolvedValue({
      id: 42,
      email: "owner@example.test",
      full_name: "Owner",
      platform_role: "customer",
    });
    vi.spyOn(api, "organizations").mockResolvedValue([
      { id: 42, name: "Example Organization", slug: "example", role: "org_admin" },
    ]);
    vi.spyOn(api, "workspaceAccess").mockResolvedValue({
      organization_id: 42,
      role: "org_admin",
      platform_role: "customer",
      subscription: { status: "active", plan_code: "enterprise", ends_at: null },
      modules: ["finance", "reports"],
      module_count: 2,
      branch_scope: "*",
      branches: [],
      actions: [],
    });

    renderHeader();
    fireEvent.keyDown(await screen.findByRole("button", { name: /Workspace/i }), { key: "Enter" });

    expect(await screen.findByRole("link", { name: "Tasks & approvals" })).toHaveAttribute(
      "href",
      "/app/workflows",
    );
    expect(screen.getByRole("link", { name: "Users, roles & permissions" })).toHaveAttribute(
      "href",
      "/app/customer-admin",
    );
    expect(screen.getByRole("link", { name: "Permissions matrix" })).toHaveAttribute(
      "href",
      "/app/permissions",
    );
    expect(screen.getByRole("link", { name: "Branches & departments" })).toHaveAttribute(
      "href",
      "/app/customer-admin#branches",
    );
    expect(screen.getByRole("link", { name: "Reports & analytics" })).toHaveAttribute(
      "href",
      "/app/reports",
    );
    expect(screen.getByRole("link", { name: "Organisation settings" })).toHaveAttribute(
      "href",
      "/app/customer-admin#settings",
    );
    expect(screen.getByRole("link", { name: "Support centre" })).toHaveAttribute(
      "href",
      "/app/support",
    );
    expect(screen.getByRole("link", { name: "Account security & devices" })).toHaveAttribute(
      "href",
      "/account/security",
    );
  });
});
