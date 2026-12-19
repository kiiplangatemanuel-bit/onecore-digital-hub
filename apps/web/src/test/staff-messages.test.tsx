import { afterEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StaffMessagesWorkspace } from "@/components/staff/StaffMessagesWorkspace";
import { api, apiRequest } from "@/lib/api";

vi.mock("@/lib/api", () => ({
  api: { me: vi.fn() },
  apiRequest: vi.fn(),
}));

afterEach(() => { cleanup(); vi.clearAllMocks(); });

function mount() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}><StaffMessagesWorkspace /></QueryClientProvider>);
}

it("shows the staff inbox and allows selecting multiple recipients for a group", async () => {
  vi.mocked(api.me).mockResolvedValue({
    id: 1, email: "alice@example.test", full_name: "Alice", platform_role: "client_delivery_manager",
  });
  vi.mocked(apiRequest).mockImplementation(async (path) => {
    if (path === "/platform/messages/staff") return [
      { id: 1, full_name: "Alice", email: "alice@example.test", platform_role: "client_delivery_manager" },
      { id: 2, full_name: "Bob", email: "bob@example.test", platform_role: "product_developer" },
      { id: 3, full_name: "Carol", email: "carol@example.test", platform_role: "client_delivery_manager" },
    ] as never;
    if (path === "/platform/messages/conversations") return [] as never;
    if (path === "/platform/messages/notifications") return { unread_count: 0, mentions: [] } as never;
    return [] as never;
  });
  mount();
  expect(await screen.findByRole("heading", { name: "Messages" })).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: /New message/i }));
  fireEvent.click(await screen.findByLabelText(/Bob/));
  fireEvent.click(screen.getByLabelText(/Carol/));
  expect(screen.getByText("2 recipient(s) selected. The server independently validates every recipient.")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Create group conversation" })).toBeEnabled();
});

it("renders visible mention controls for other members in an active conversation", async () => {
  vi.mocked(api.me).mockResolvedValue({
    id: 1, email: "alice@example.test", full_name: "Alice", platform_role: "client_delivery_manager",
  });
  vi.mocked(apiRequest).mockImplementation(async (path) => {
    if (path === "/platform/messages/staff") return [] as never;
    if (path === "/platform/messages/conversations") return [{
      id: 8, title: "Delivery team", is_group: true,
      members: [{ id: 1, full_name: "Alice", platform_role: "client_delivery_manager" }, { id: 2, full_name: "Bob", platform_role: "product_developer" }],
      last_message: null, unread_count: 0, updated_at: new Date().toISOString(),
    }] as never;
    if (path === "/platform/messages/notifications") return { unread_count: 0, mentions: [] } as never;
    if (path.endsWith("/messages")) return [] as never;
    return {} as never;
  });
  mount();
  fireEvent.click(await screen.findByRole("button", { name: /Delivery team/ }));
  expect(await screen.findByRole("button", { name: "@Bob" })).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "@Bob" }));
  expect(screen.getByRole("button", { name: "@Bob ✓" })).toBeInTheDocument();
});
