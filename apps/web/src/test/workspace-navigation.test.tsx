import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "@/lib/api";
import { SiteHeader } from "@/components/site/SiteHeader";
import { WorkspaceSidebar } from "@/components/workspace/WorkspaceSidebar";

vi.mock("@tanstack/react-router", () => ({
  Link: ({ to, children, className }: { to: string; children: ReactNode; className?: string }) =>
    <a href={to} className={className}>{children}</a>,
}));

function renderHeader() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}><SiteHeader /></QueryClientProvider>);
}

function renderSidebar() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}><WorkspaceSidebar /></QueryClientProvider>);
}

describe("workspace navigation", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    window.sessionStorage.clear();
  });

  it("does not show Superadmin feature catalogues in the administrator menu", async () => {
    window.sessionStorage.setItem("onecore_access_token", "verified-admin-token");
    vi.spyOn(api, "me").mockResolvedValue({
      id: 1, email: "root@example.test", full_name: "Root", platform_role: "root_superadmin",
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
      id: 2, email: "owner@example.test", full_name: "Owner", platform_role: "customer",
    });
    vi.spyOn(api, "organizations").mockResolvedValue([
      { id: 10, name: "Example Organization", slug: "example", role: "org_admin" },
    ]);
    renderHeader();
    fireEvent.click(screen.getByRole("button", { name: "Open menu" }));
    await screen.findByRole("link", { name: "Dashboard" });
    expect(screen.queryByText(/Organization features/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Connected modules/i)).not.toBeInTheDocument();
  });

  it("shows every entitled module returned by the workspace API without a two-module cap", async () => {
    window.sessionStorage.setItem("onecore_access_token", "customer-token");
    window.sessionStorage.setItem("onecore_active_organization_id", "10");
    vi.spyOn(api, "workspaceAccess").mockResolvedValue({
      modules: ["finance", "hr", "inventory", "procurement", "school"],
      role: "org_admin", organization_id: 10,
    } as Awaited<ReturnType<typeof api.workspaceAccess>>);
    renderSidebar();
    for (const label of ["Finance & Accounting", "HR & Payroll", "Inventory", "Procurement", "School Management"]) {
      expect(await screen.findByRole("link", { name: label })).toBeInTheDocument();
    }
    expect(screen.getByText("5 available")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "OneCore AI" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Platform Administration" })).not.toBeInTheDocument();
  });

  it("fails closed while no organization is selected", () => {
    window.sessionStorage.setItem("onecore_access_token", "customer-token");
    vi.spyOn(api, "workspaceAccess");
    renderSidebar();
    expect(screen.getByText(/Select an organization/i)).toBeInTheDocument();
    expect(api.workspaceAccess).not.toHaveBeenCalled();
  });
});
