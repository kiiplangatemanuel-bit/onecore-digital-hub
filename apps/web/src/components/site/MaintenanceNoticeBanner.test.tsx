import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, type PublicMaintenanceNotice } from "@/lib/api";
import { MaintenanceNoticeBanner } from "./MaintenanceNoticeBanner";

vi.mock("@/lib/api", () => ({
  api: { listPublicMaintenanceNotices: vi.fn() },
}));

const future = new Date(Date.now() + 60 * 60 * 1000).toISOString();
const later = new Date(Date.now() + 2 * 60 * 60 * 1000).toISOString();
const past = new Date(Date.now() - 60 * 60 * 1000).toISOString();

function notice(overrides: Partial<PublicMaintenanceNotice> = {}): PublicMaintenanceNotice {
  return {
    id: 1,
    title: "Maintenance notice",
    description: "OneCore will perform maintenance.",
    mode: "announcement_only",
    status: "active",
    services: ["Portal"],
    timezone: "Africa/Nairobi",
    starts_at: past,
    ends_at: later,
    updated_at: "2026-11-20T08:00:00Z",
    ...overrides,
  };
}

function renderBanner() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { gcTime: 0 } },
  });
  const result = render(
    <QueryClientProvider client={queryClient}>
      <MaintenanceNoticeBanner />
    </QueryClientProvider>,
  );
  return { ...result, queryClient };
}

describe("MaintenanceNoticeBanner", () => {
  beforeEach(() => {
    sessionStorage.clear();
    vi.mocked(api.listPublicMaintenanceNotices).mockReset();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("shows a published active notice immediately and advances through multiple notices without duplicates", async () => {
    vi.mocked(api.listPublicMaintenanceNotices).mockResolvedValue([
      notice({ id: 1, title: "First notice" }),
      notice({ id: 2, title: "Second notice" }),
    ]);
    renderBanner();

    expect(await screen.findByText("First notice")).toBeInTheDocument();
    expect(screen.getAllByLabelText("Scheduled maintenance announcement")).toHaveLength(1);
    fireEvent.click(screen.getByRole("button", { name: "Dismiss maintenance announcement" }));
    expect(await screen.findByText("Second notice")).toBeInTheDocument();
    expect(screen.getAllByLabelText("Scheduled maintenance announcement")).toHaveLength(1);
  });

  it("hides future scheduled and expired notices", async () => {
    vi.mocked(api.listPublicMaintenanceNotices).mockResolvedValue([
      notice({
        id: 1,
        title: "Future scheduled",
        status: "scheduled",
        starts_at: future,
        ends_at: later,
      }),
      notice({ id: 2, title: "Expired", starts_at: past, ends_at: past }),
    ]);
    renderBanner();

    await waitFor(() => expect(api.listPublicMaintenanceNotices).toHaveBeenCalled());
    expect(screen.queryByText("Future scheduled")).not.toBeInTheDocument();
    expect(screen.queryByText("Expired")).not.toBeInTheDocument();
  });

  it("shows an updated notice again after dismissal", async () => {
    vi.mocked(api.listPublicMaintenanceNotices).mockResolvedValue([notice()]);
    const { queryClient } = renderBanner();
    expect(await screen.findByText("Maintenance notice")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Dismiss maintenance announcement" }));
    expect(screen.queryByText("Maintenance notice")).not.toBeInTheDocument();

    queryClient.setQueryData(
      ["public-maintenance-notices"],
      [notice({ title: "Updated maintenance notice", updated_at: "2026-11-20T09:00:00Z" })],
    );
    expect(await screen.findByText("Updated maintenance notice")).toBeInTheDocument();
  });

  it("surfaces a failed request and lets the user retry", async () => {
    vi.mocked(api.listPublicMaintenanceNotices)
      .mockRejectedValueOnce(new Error("Service unavailable"))
      .mockRejectedValueOnce(new Error("Service unavailable"))
      .mockRejectedValueOnce(new Error("Service unavailable"))
      .mockResolvedValueOnce([notice()]);
    renderBanner();

    const retry = await screen.findByRole("button", { name: "Retry" }, { timeout: 5000 });
    fireEvent.click(retry);
    expect(await screen.findByText("Maintenance notice")).toBeInTheDocument();
  });
});
