import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, getAccessToken, type PublicMaintenanceNotice } from "@/lib/api";
import { MaintenanceNoticeBanner } from "./MaintenanceNoticeBanner";

vi.mock("@/lib/api", () => ({
  api: {
    acknowledgeMaintenanceNotice: vi.fn(),
    listMyMaintenanceNoticeAcknowledgements: vi.fn(),
    listPublicMaintenanceNotices: vi.fn(),
    me: vi.fn(),
  },
  getAccessToken: vi.fn(),
}));

const start = new Date(Date.now() - 60 * 60 * 1000).toISOString();
const end = new Date(Date.now() + 60 * 60 * 1000).toISOString();
const version = "2026-11-20T08:00:00Z";

function notice(overrides: Partial<PublicMaintenanceNotice> = {}): PublicMaintenanceNotice {
  return {
    id: 1,
    title: "Maintenance notice",
    description: "OneCore will perform maintenance.",
    mode: "announcement_only",
    status: "active",
    services: ["Portal"],
    timezone: "Africa/Nairobi",
    starts_at: start,
    ends_at: end,
    version,
    ...overrides,
  };
}

function renderBanner() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { gcTime: 0, retry: false } },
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
    window.localStorage.clear();
    window.sessionStorage.clear();
    vi.mocked(getAccessToken).mockReturnValue(null);
    vi.mocked(api.listPublicMaintenanceNotices).mockResolvedValue([notice()]);
    vi.mocked(api.listMyMaintenanceNoticeAcknowledgements).mockResolvedValue([]);
    vi.mocked(api.acknowledgeMaintenanceNotice).mockResolvedValue({
      notice_id: 1,
      version,
      acknowledged: true,
    });
    vi.mocked(api.me).mockResolvedValue({
      id: 1,
      email: "person@example.test",
      full_name: "OneCore User",
      platform_role: "customer",
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("shows a compact non-blocking notice with the acknowledgement button", async () => {
    renderBanner();

    expect(await screen.findByText("Maintenance notice")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "OK, Understood" })).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("keeps anonymous acknowledgement in session storage rather than shared local storage", async () => {
    renderBanner();
    fireEvent.click(await screen.findByRole("button", { name: "OK, Understood" }));
    await waitFor(() => expect(screen.queryByText("Maintenance notice")).not.toBeInTheDocument());
    expect(window.sessionStorage.getItem("onecore:maintenance-notice-acknowledged:v3")).toContain('"1"');
    expect(window.localStorage.getItem("onecore:maintenance-notice-acknowledged:v3")).toBeNull();
    expect(window.sessionStorage.getItem("onecore:maintenance-notice-acknowledged:v3")).toBeNull();
  });

  it("persists anonymous acknowledgement across remounts and shows a changed version", async () => {
    const first = renderBanner();
    fireEvent.click(await screen.findByRole("button", { name: "OK, Understood" }));
    await waitFor(() => expect(screen.queryByText("Maintenance notice")).not.toBeInTheDocument());
    first.unmount();

    const second = renderBanner();
    await waitFor(() => expect(screen.queryByText("Maintenance notice")).not.toBeInTheDocument());

    second.queryClient.setQueryData(
      ["public-maintenance-notices"],
      [notice({ version: "2026-11-20T09:00:00Z", title: "Updated maintenance notice" })],
    );
    expect(await screen.findByText("Updated maintenance notice")).toBeInTheDocument();
  });

  it("stores authenticated acknowledgement through the user-scoped API", async () => {
    window.sessionStorage.setItem("onecore_access_token", "user-one-token");
    vi.mocked(getAccessToken).mockReturnValue("user-one-token");
    renderBanner();

    fireEvent.click(await screen.findByRole("button", { name: "OK, Understood" }));
    await waitFor(() => {
      expect(api.acknowledgeMaintenanceNotice).toHaveBeenCalledWith(1, version);
    });
    expect(window.localStorage.getItem("onecore:maintenance-notice-acknowledged:v3")).toBeNull();
    await waitFor(() => expect(screen.queryByText("Maintenance notice")).not.toBeInTheDocument());
  });


  it("keeps an authenticated acknowledgement isolated when a different user signs in", async () => {
    let activeToken: string | null = "user-one-token";
    vi.mocked(getAccessToken).mockImplementation(() => activeToken);
    vi.mocked(api.me)
      .mockResolvedValueOnce({
        id: 101,
        email: "user-one@example.test",
        full_name: "User One",
        platform_role: "customer",
      })
      .mockResolvedValue({
        id: 202,
        email: "user-two@example.test",
        full_name: "User Two",
        platform_role: "customer",
      });
    const view = renderBanner();

    fireEvent.click(await screen.findByRole("button", { name: "OK, Understood" }));
    await waitFor(() => expect(api.acknowledgeMaintenanceNotice).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(screen.queryByText("Maintenance notice")).not.toBeInTheDocument());

    act(() => {
      activeToken = "user-two-token";
      window.dispatchEvent(new Event("onecore:auth-changed"));
    });

    expect(await screen.findByText("Maintenance notice")).toBeInTheDocument();
    expect(api.acknowledgeMaintenanceNotice).toHaveBeenCalledTimes(1);
    expect(api.listMyMaintenanceNoticeAcknowledgements).toHaveBeenCalled();
    view.unmount();
  });

  it("hides future scheduled and expired notices", async () => {
    vi.mocked(api.listPublicMaintenanceNotices).mockResolvedValue([
      notice({
        id: 2,
        title: "Future scheduled",
        status: "scheduled",
        starts_at: end,
        ends_at: new Date(Date.now() + 2 * 60 * 60 * 1000).toISOString(),
      }),
      notice({
        id: 3,
        title: "Expired",
        starts_at: start,
        ends_at: start,
      }),
    ]);
    renderBanner();

    await waitFor(() => expect(api.listPublicMaintenanceNotices).toHaveBeenCalled());
    expect(screen.queryByText("Future scheduled")).not.toBeInTheDocument();
    expect(screen.queryByText("Expired")).not.toBeInTheDocument();
  });

  it("hides a notice as soon as the server marks it completed or deleted", async () => {
    const view = renderBanner();
    expect(await screen.findByText("Maintenance notice")).toBeInTheDocument();

    await act(async () => {
      view.queryClient.setQueryData(["public-maintenance-notices"], []);
    });
    await waitFor(() => expect(screen.queryByText("Maintenance notice")).not.toBeInTheDocument());
  });

  it("surfaces API failures and allows retry", async () => {
    vi.mocked(api.listPublicMaintenanceNotices)
      .mockRejectedValueOnce(new Error("Service unavailable"))
      .mockRejectedValueOnce(new Error("Service unavailable"))
      .mockRejectedValueOnce(new Error("Service unavailable"))
      .mockResolvedValueOnce([notice()]);
    renderBanner();

    fireEvent.click(await screen.findByRole("button", { name: "Retry" }, { timeout: 5000 }));
    expect(await screen.findByText("Maintenance notice")).toBeInTheDocument();
  });
});
