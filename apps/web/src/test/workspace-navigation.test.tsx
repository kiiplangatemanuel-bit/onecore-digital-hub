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

  it("shows only modules returned by the authenticated workspace access API", async () => {
    window.sessionStorage.setItem("onecore_access_token", "customer-token");
    window.sessionStorage.setItem("onecore_active_organization_id", "10");
    vi.spyOn(api, "workspaceAccess").mockResolvedValue({
      modules: ["finance", "hr"], role: "org_admin", organization_id: 10,
    } as Awaited<ReturnType<typeof api.workspaceAccess>>);
    renderSidebar();
    expect(await screen.findByRole("link", { name: "Finance & Accounting" })).toHaveAttribute("href", "/app/finance");
    expect(screen.getByRole("link", { name: "HR & Payroll" })).toHaveAttribute("href", "/app/hr");
    expect(screen.queryByRole("link", { name: "Inventory" })).not.toBeInTheDocument();
  });
});
