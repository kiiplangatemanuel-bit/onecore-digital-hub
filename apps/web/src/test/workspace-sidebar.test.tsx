import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api, resetAuthSessionForTest, setAccessToken, setActiveOrganizationId } from "@/lib/api";
import { WorkspaceSidebar } from "@/components/workspace/WorkspaceSidebar";

describe("canonical workspace sidebar", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    window.sessionStorage.clear();
    resetAuthSessionForTest(true);
  });

  it("shows only the workspace overview before an organization is selected", () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><WorkspaceSidebar /></QueryClientProvider>);
    expect(screen.getByRole("link", { name: "Workspace overview" })).toHaveAttribute("href", "/app");
    expect(screen.queryByRole("link", { name: "Finance & Accounting" })).not.toBeInTheDocument();
  });

  it("renders all entitled modules returned for the selected organization", async () => {
    setAccessToken("tenant-token");
    setActiveOrganizationId("42");
    vi.spyOn(api, "workspaceAccess").mockResolvedValue({
      organization_id: 42, role: "org_admin", platform_role: "customer",
      subscription: { status: "active", plan_code: "enterprise", ends_at: null },
      modules: ["finance", "hr", "school", "custom-operations"], module_count: 4,
      branch_scope: "*", branches: [], actions: [],
    });
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><WorkspaceSidebar /></QueryClientProvider>);
    expect(await screen.findByRole("link", { name: "Finance & Accounting" })).toHaveAttribute("href", "/app/finance");
    expect(screen.getByRole("link", { name: "HR & Payroll" })).toHaveAttribute("href", "/app/hr-workforce");
    expect(screen.getByRole("link", { name: "School Management" })).toHaveAttribute("href", "/app/school");
    expect(screen.getByRole("link", { name: "Custom Operations" })).toHaveAttribute("href", "/app/custom-operations");
    expect(screen.queryByRole("link", { name: "Inventory" })).not.toBeInTheDocument();
  });
});
