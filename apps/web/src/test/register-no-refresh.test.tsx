import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "@/lib/api";
import { Register } from "@/routes/register";

vi.mock("@tanstack/react-router", () => ({
  createFileRoute: () => (options: unknown) => options,
  Link: ({ to, children, className }: { to: string; children: ReactNode; className?: string }) =>
    <a href={to} className={className}>{children}</a>,
}));

vi.mock("@/components/site/AuthShell", () => ({
  AuthShell: ({ children, title }: { children: ReactNode; title: string }) =>
    <main><h1>{title}</h1>{children}</main>,
}));

const catalogue: Awaited<ReturnType<typeof api.registrationOptions>> = {
  products: [],
  solutions: [{
    key: "education",
    name: "Education",
    available: true,
    settings: { enabled: true },
    modules: [{ module_key: "education", name: "Education", monthly_amount: "1500", annual_amount: "15000" }],
  }],
  plans: [
    { code: "starter", name: "Starter", description: "Essentials", monthly_amount: "1500", annual_amount: "15000", solution_categories: ["education"], category_names: ["Education"], module_keys: ["education"] },
    { code: "custom", name: "Custom", description: "Choose solutions", monthly_amount: "1500", annual_amount: "15000", solution_categories: [], category_names: [], module_keys: [] },
    { code: "enterprise", name: "Enterprise", description: "Full portfolio", monthly_amount: "5000", annual_amount: "50000", solution_categories: ["education"], category_names: ["Education"], module_keys: ["education"] },
  ],
};

function renderRegistration() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(<QueryClientProvider client={client}><Register /></QueryClientProvider>);
}

function fillOrganizationDetails() {
  fireEvent.change(screen.getByLabelText("Legal or trading name"), { target: { value: "Example Education Ltd" } });
  fireEvent.change(screen.getByLabelText("Industry / business type"), { target: { value: "Education" } });
  fireEvent.change(screen.getByLabelText("Company / business registration number"), { target: { value: "CPR-2026-001" } });
  fireEvent.change(screen.getByLabelText("Full name"), { target: { value: "Jane Doe" } });
  fireEvent.change(screen.getByLabelText("Work email"), { target: { value: "jane@example.com" } });
  fireEvent.change(screen.getByLabelText("Mobile number (used for M-Pesa)"), { target: { value: "+254712345678" } });
  fireEvent.change(screen.getByLabelText("Password"), { target: { value: "strong-password-123" } });
}

describe("organisation registration workflow", () => {
  beforeEach(() => {
    vi.stubEnv("VITE_ONECORE_API_URL", "https://api.onecore.test");
    vi.spyOn(api, "registrationOptions").mockResolvedValue(catalogue);
    vi.spyOn(api, "register").mockResolvedValue({
      status: "payment_required",
      message: "Registration request received.",
      payment_url: "https://payments.example.com/checkout",
      organization: { name: "Example Education Ltd", slug: "example-education" },
      amount: "1500.00",
      currency: "KES",
      billing_interval: "monthly",
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllEnvs();
  });

  it("loads the public package catalogue and keeps submission inside the application flow", async () => {
    renderRegistration();
    expect(await screen.findByRole("heading", { name: "Register your organisation" })).toBeInTheDocument();
    expect(api.registrationOptions).toHaveBeenCalled();
    fillOrganizationDetails();
    const form = screen.getByRole("button", { name: "Create organisation and continue" }).closest("form");
    expect(form).not.toBeNull();
    fireEvent.submit(form!);
    await waitFor(() => expect(api.register).toHaveBeenCalledTimes(1));
    expect(api.register).toHaveBeenCalledWith({
      name: "Jane Doe",
      organization: "Example Education Ltd",
      email: "jane@example.com",
      password: "strong-password-123",
      phone: "+254712345678",
      companyRegistrationNumber: "CPR-2026-001",
      planCode: "starter",
      solutionCategories: [],
      billingInterval: "monthly",
      industry: "Education",
      country: "KE",
      timezone: "Africa/Nairobi",
    });
    expect(await screen.findByText("Organisation application created")).toBeInTheDocument();
  });

  it("requires an Education category selection for the Custom package", async () => {
    renderRegistration();
    await screen.findByRole("heading", { name: "Register your organisation" });
    fillOrganizationDetails();
    fireEvent.click(screen.getByRole("button", { name: "Custom" }));
    fireEvent.click(await screen.findByRole("checkbox", { name: /Education/ }));
    fireEvent.click(screen.getByRole("button", { name: "Create organisation and continue" }));
    await waitFor(() => expect(api.register).toHaveBeenCalledWith(expect.objectContaining({
      planCode: "custom",
      solutionCategories: ["education"],
    })));
  });
});
