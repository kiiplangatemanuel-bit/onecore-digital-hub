import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, createRouter, RouterProvider } from "@tanstack/react-router";
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { SuperadminRouteError } from "@/routes/superadmin";
import { routeTree } from "@/routeTree.gen";

describe("administrator nested routes", () => {
  it("renders the direct administrator login child through the admin layout outlet", async () => {
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });
    const router = createRouter({
      routeTree,
      history: createMemoryHistory({ initialEntries: ["/admin/login"] }),
      context: { queryClient },
    });

    render(
      <QueryClientProvider client={queryClient}>
        <RouterProvider router={router} />
      </QueryClientProvider>,
    );

    expect(await screen.findByRole("heading", { name: /administrator sign in/i })).toBeInTheDocument();
    expect(screen.getByLabelText("Work email")).toBeInTheDocument();
    expect(screen.getByLabelText("Password")).toBeInTheDocument();
  });
});


describe("Superadmin route recovery", () => {
  it("renders a standalone recovery screen instead of a blank administration page", () => {
    render(<SuperadminRouteError error={new Error("dashboard render failed")} reset={vi.fn()} />);

    expect(screen.getByRole("alert")).toBeInTheDocument();
    expect(screen.getByText(/Superadmin page could not be displayed/i)).toBeInTheDocument();
    expect(screen.getByText("dashboard render failed")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Administrator sign-in" })).toBeInTheDocument();
  });
});
