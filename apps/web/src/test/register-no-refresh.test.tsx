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
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(<QueryClientProvider client={client}><Register /></QueryClientProvider>);
}

const starterCatalogue = {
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
  plans: [{
    code: "starter" as const,
    name: "Starter",
    description: "Essential tools",
    discount_percent: 0,
    module_keys: ["finance"],
    monthly_amount: "1500",
    annual_amount: "15000",
    currency: "KES",
    modules: [{
      module_key: "finance",
      name: "Finance",
      description: "Finance tools",
      product_key: "business",
      product_name: "Business",
      currency: "KES",
      monthly_amount: "1500",
      annual_amount: "15000",
    }],
  }],
};
const catalogue = {
  ...starterCatalogue,
  plans: [
    starterCatalogue.plans[0],
    { ...starterCatalogue.plans[0], code: "custom", name: "Custom" },
    { ...starterCatalogue.plans[0], code: "business", name: "Business", discount_percent: 10, monthly_amount: "1350", annual_amount: "13500" },
    { ...starterCatalogue.plans[0], code: "enterprise", name: "Enterprise", discount_percent: 15, monthly_amount: "1275", annual_amount: "12750" },
  ],
};


describe("business registration submission", () => {
  beforeEach(() => {
    vi.stubEnv("VITE_ONECORE_API_URL", "https://api.onecore.test");
    vi.spyOn(api, "registrationOptions").mockResolvedValue(catalogue);
    vi.spyOn(api, "register").mockResolvedValue({
      status: "payment_required",
      message: "Registration request received.",
      payment_url: "",
      organization: { name: "Example Limited", slug: "example-limited" },
      amount: "1500.00",
      currency: "KES",
      billing_interval: "monthly",
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllEnvs();
  });

  async function completeDetails() {
    await screen.findByLabelText("Full name");
    fireEvent.change(screen.getByLabelText("Full name"), { target: { value: "Jane Doe" } });
    fireEvent.change(screen.getByLabelText("Organisation"), { target: { value: "Example Limited" } });
    fireEvent.change(screen.getByLabelText("Company / business registration number"), { target: { value: "C-123456" } });
    fireEvent.change(screen.getByLabelText("Work email"), { target: { value: "jane@example.test" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "strong-password-123" } });
    fireEvent.change(screen.getByLabelText("M-Pesa phone number"), { target: { value: "0712345678" } });
  }

  it("does not create a native browser form that can reload before hydration", async () => {
    renderRegistration();
    await completeDetails();
    const registrationPanel = screen.getByRole("form", { name: "Create a business account" });
    expect(registrationPanel.tagName).toBe("DIV");
    expect(registrationPanel.querySelector("form")).toBeNull();
    expect(screen.getByRole("button", { name: "Submit business account request" })).toHaveAttribute("type", "button");
  });

  it("submits the fixed Starter plan by plan code", async () => {
    renderRegistration();
    await completeDetails();
    fireEvent.click(screen.getByRole("button", { name: "Submit business account request" }));
    await waitFor(() => expect(api.register).toHaveBeenCalledTimes(1));
    expect(api.register).toHaveBeenCalledWith({
      name: "Jane Doe", organization: "Example Limited", email: "jane@example.test",
      phone: "0712345678", password: "strong-password-123",
      companyRegistrationNumber: "C-123456", planCode: "starter",
      solutionCategories: [], billingInterval: "monthly", industry: "general",
      country: "KE", timezone: "Africa/Nairobi",
    });
    expect(await screen.findByText("Your business account request has been received")).toBeInTheDocument();
  });

  it("submits selected Custom modules with module keys", async () => {
    renderRegistration();
    await completeDetails();
    fireEvent.click(screen.getByRole("button", { name: "Custom" }));
    fireEvent.click(await screen.findByRole("checkbox", { name: /Finance/ }));
    fireEvent.click(screen.getByRole("button", { name: "Submit business account request" }));
    await waitFor(() => expect(api.register).toHaveBeenCalledWith({
      name: "Jane Doe", organization: "Example Limited", email: "jane@example.test",
      phone: "0712345678", password: "strong-password-123",
      companyRegistrationNumber: "C-123456", planCode: "custom",
      solutionCategories: ["finance"], billingInterval: "monthly", industry: "general",
      country: "KE", timezone: "Africa/Nairobi",
    }));
  });

  it("submits when Enter is pressed in the password field", async () => {
    renderRegistration();
    await completeDetails();
    fireEvent.keyDown(screen.getByLabelText("Password"), { key: "Enter" });
    await waitFor(() => expect(api.register).toHaveBeenCalledTimes(1));
  });

  it("ignores repeated Enter submissions while the registration request is pending", async () => {
    let finish!: (value: Awaited<ReturnType<typeof api.register>>) => void;
    const pending = new Promise<Awaited<ReturnType<typeof api.register>>>((resolve) => { finish = resolve; });
    vi.spyOn(api, "register").mockReturnValue(pending);
    renderRegistration();
    await completeDetails();
    const password = screen.getByLabelText("Password");
    fireEvent.keyDown(password, { key: "Enter" });
    fireEvent.keyDown(password, { key: "Enter" });
    expect(api.register).toHaveBeenCalledTimes(1);
    finish({
      status: "payment_required", message: "Registration request received.", payment_url: "",
      organization: { name: "Example Limited", slug: "example-limited" },
      amount: "1500.00", currency: "KES", billing_interval: "monthly",
    });
    await screen.findByText("Your business account request has been received");
  });
 
  it("shows the Starter included modules and submits the selected Business or Enterprise plan code", async () => {
    renderRegistration();
    await completeDetails();
    expect((await screen.findAllByText("Finance")).length).toBeGreaterThan(0);
    expect(screen.getAllByText("Included modules (1)").length).toBe(3);
    fireEvent.click(screen.getByRole("button", { name: /Business/ }));
    fireEvent.click(screen.getByRole("button", { name: "Submit business account request" }));
    await waitFor(() => expect(api.register).toHaveBeenCalledWith(expect.objectContaining({ plan_code: "business" })));
  });

  it("submits Enterprise using its server-defined plan code", async () => {
    renderRegistration();
    await completeDetails();
    fireEvent.click(await screen.findByRole("button", { name: /Enterprise/ }));
    fireEvent.click(screen.getByRole("button", { name: "Submit business account request" }));
    await waitFor(() => expect(api.register).toHaveBeenCalledWith(expect.objectContaining({ plan_code: "enterprise" })));
  });
});
