import { afterEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const { apiRequest } = vi.hoisted(() => ({ apiRequest: vi.fn() }));

vi.mock("@/lib/api", () => ({
  apiRequest,
  describeApiError: (error: unknown) => String(error),
}));

import { PlatformContactProfilePanel } from "@/components/superadmin/PlatformContactProfilePanel";

afterEach(() => {
  cleanup();
  vi.resetAllMocks();
});

it("loads and saves OneCore phone, email and office details through the platform profile API", async () => {
  apiRequest.mockImplementation(
    async (path: string, options?: { method?: string; body?: unknown }) => {
      if (path === "/admin/public-site/profile" && options?.method === "PUT") {
        return { profile: options.body, version: 1, updated_at: null };
      }
      return {
        profile: { phone: "+254 700 000 000", email: "hello@onecore.co.ke", offices: [] },
        version: 0,
        updated_at: null,
      };
    },
  );
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });

  render(
    <QueryClientProvider client={queryClient}>
      <PlatformContactProfilePanel canRead canManage />
    </QueryClientProvider>,
  );

  expect(await screen.findByDisplayValue("+254 700 000 000")).toBeInTheDocument();
  expect(screen.getByDisplayValue("hello@onecore.co.ke")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: /add location/i }));
  fireEvent.change(screen.getByLabelText("Location name"), { target: { value: "Head office" } });
  fireEvent.change(screen.getByLabelText("Street / postal address"), {
    target: { value: "OneCore House, Main Street" },
  });
  fireEvent.change(screen.getByLabelText("City / town"), { target: { value: "Nairobi" } });
  fireEvent.click(screen.getByRole("button", { name: "Save public contacts" }));

  await waitFor(() => {
    expect(apiRequest).toHaveBeenCalledWith(
      "/admin/public-site/profile",
      expect.objectContaining({ method: "PUT" }),
    );
  });
  const saveCall = apiRequest.mock.calls.find(
    ([path, options]) => path === "/admin/public-site/profile" && options?.method === "PUT",
  );
  expect(saveCall?.[1].body).toMatchObject({
    phone: "+254 700 000 000",
    email: "hello@onecore.co.ke",
    offices: [
      {
        name: "Head office",
        address: "OneCore House, Main Street",
        city: "Nairobi",
        country: "Kenya",
      },
    ],
  });
});
