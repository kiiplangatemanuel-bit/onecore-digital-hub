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

function renderRegistration() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(<QueryClientProvider client={client}><Register /></QueryClientProvider>);
}

const catalogue = {
  products: [{
    product_key: "business",
    name: "Business",
    description: "Business tools",
    modules: [{
      module_key: "finance",
      name: "Finance",
      description: "Finance tools",
      product_key: "business",
      product_name: "Business",
      currency: "KES",
      monthly_amount: "1500",
      annual_amount: "15000",
      dependencies: [],
    }],
  }],
  solutions: [{
    key: "finance",
    name: "Finance",
    available: true,
    modules: ["finance"],
    settings: { enabled: true },
  }],
  plans: [
    {
      code: "starter",
      name: "Starter",
      description: "Essential tools",
      discount_percent: 0,
      module_keys: ["finance"],
      monthly_amount: "1500",
      annual_amount: "15000",
      currency: "KES",
      category_names: ["Finance"],
    },
    {
      code: "custom",
      name: "Custom",
      description: "Choose your solutions",
      discount_percent: 0,
      module_keys: ["finance"],
      monthly_amount: "1500",
      annual_amount: "15000",
      currency: "KES",
    },
    {
      code: "enterprise",
      name: "Enterprise",
      description: "Complete portfolio",
      discount_percent: 15,
      module_keys: ["finance"],
      monthly_amount: "1275",
      annual_amount: "12750",
      currency: "KES",
    },
  ],
};

const registrationResult = {
  status: "payment_required",
  message: "Registration request received.",
  payment_url: "https://payments.example.test/checkout",
  organization: { name: "Example Limited", slug: "example-limited" },
  amount: "1500.00",
  currency: "KES",
  billing_interval: "monthly",
};

describe("organization registration submission", () => {
  beforeEach(() => {
    vi.stubEnv("VITE_ONECORE_API_URL", "https://api.onecore.test");
    vi.spyOn(api, "registrationOptions").mockResolvedValue(catalogue);
    vi.spyOn(api, "register").mockResolvedValue(registrationResult);
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllEnvs();
  });

  async function completeDetails() {
    await screen.findByLabelText("Full name");
    fireEvent.change(screen.getByLabelText("Full name"), { target: { value: "Jane Doe" } });
    fireEvent.change(screen.getByLabelText("Legal or trading name"), { target: { value: "Example Limited" } });
    fireEvent.change(screen.getByLabelText("Company / business registration number"), { target: { value: "C-123456" } });
    fireEvent.change(screen.getByLabelText("Work email"), { target: { value: "jane@example.test" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "strong-password-123" } });
    fireEvent.change(screen.getByLabelText("Mobile number (used for M-Pesa)"), { target: { value: "+254712345678" } });
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Create organisation and continue" })).not.toBeDisabled(),
    );
  }

  const expectedPayload = (overrides: Record<string, unknown> = {}) => ({
    name: "Jane Doe",
    organization: "Example Limited",
    email: "jane@example.test",
    password: "strong-password-123",
    phone: "+254712345678",
    companyRegistrationNumber: "C-123456",
    planCode: "starter",
    solutionCategories: [],
    billingInterval: "monthly",
    industry: "general",
    country: "KE",
    timezone: "Africa/Nairobi",
    ...overrides,
  });

  it("handles registration through the hydrated form submit event without browser navigation", async () => {
    renderRegistration();
    await completeDetails();

    const form = screen.getByRole("form", { name: "Create organisation account" });
    expect(form.tagName).toBe("FORM");
    expect(screen.getByRole("button", { name: "Create organisation and continue" })).toHaveAttribute("type", "submit");

    const event = new Event("submit", { bubbles: true, cancelable: true });
    form.dispatchEvent(event);
    expect(event.defaultPrevented).toBe(true);
    await waitFor(() => expect(api.register).toHaveBeenCalledWith(expectedPayload()));
  });

  it("submits the fixed Starter plan using the server-defined plan code", async () => {
    renderRegistration();
    await completeDetails();
    fireEvent.click(screen.getByRole("button", { name: "Create organisation and continue" }));

    await waitFor(() => expect(api.register).toHaveBeenCalledWith(expectedPayload()));
    expect(await screen.findByText("Organisation application created")).toBeInTheDocument();
    expect(screen.getByText("Registration request received.")).toBeInTheDocument();
  });

  it("submits selected Custom solution categories rather than client-invented module keys", async () => {
    renderRegistration();
    await completeDetails();
    fireEvent.click(screen.getByRole("button", { name: /Custom/ }));
    fireEvent.click(await screen.findByRole("checkbox", { name: /Finance/ }));
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Create organisation and continue" })).toBeEnabled(),
    );
    fireEvent.click(screen.getByRole("button", { name: "Create organisation and continue" }));

    await waitFor(() => expect(api.register).toHaveBeenCalledWith(expectedPayload({
      planCode: "custom",
      solutionCategories: ["finance"],
    })));
  });

  it("submits the form when the browser dispatches Enter's form-submit event", async () => {
    renderRegistration();
    await completeDetails();
    fireEvent.submit(screen.getByRole("form", { name: "Create organisation account" }));
    await waitFor(() => expect(api.register).toHaveBeenCalledTimes(1));
  });

  it("ignores repeated form submissions while the registration request is pending", async () => {
    let finish!: (value: Awaited<ReturnType<typeof api.register>>) => void;
    const pending = new Promise<Awaited<ReturnType<typeof api.register>>>((resolve) => {
      finish = resolve;
    });
    vi.spyOn(api, "register").mockReturnValue(pending);
    renderRegistration();
    await completeDetails();

    const form = screen.getByRole("form", { name: "Create organisation account" });
    fireEvent.submit(form);
    await waitFor(() => expect(screen.getByRole("button", { name: "Submitting application…" })).toBeDisabled());
    fireEvent.submit(form);
    expect(api.register).toHaveBeenCalledTimes(1);

    finish(registrationResult);
    await screen.findByText("Organisation application created");
  });

  it("uses the Enterprise plan code returned by the server catalogue", async () => {
    renderRegistration();
    await completeDetails();
    fireEvent.click(await screen.findByRole("button", { name: /Enterprise/ }));
    fireEvent.click(screen.getByRole("button", { name: "Create organisation and continue" }));

    await waitFor(() => expect(api.register).toHaveBeenCalledWith(expectedPayload({
      planCode: "enterprise",
    })));
  });
});
