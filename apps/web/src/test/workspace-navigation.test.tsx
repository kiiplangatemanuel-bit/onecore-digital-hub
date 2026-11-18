import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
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
  return render(
    <QueryClientProvider client={client}>
      <SiteHeader />
    </QueryClientProvider>,
  );
}

describe("workspace navigation keeps feature catalogues out of side menus", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    window.sessionStorage.clear();
  });

  it("does not show Superadmin feature links in the administrator menu", async () => {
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

  it("does not show organization features or connected modules in the customer menu", async () => {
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
    expect(screen.queryByText(/Your modules/i)).not.toBeInTheDocument();
  });

  it("keeps the in-page workspace sidebar to a single overview link", () => {
    render(<WorkspaceSidebar />);
    expect(screen.getByRole("navigation", { name: "Workspace navigation" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Workspace overview" })).toHaveAttribute("href", "/app");
    expect(screen.queryByText(/Your modules/i)).not.toBeInTheDocument();
  });
});
