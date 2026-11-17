import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "@/lib/api";
import { LoginForm } from "@/routes/login";

vi.mock("@tanstack/react-router", () => ({
  createFileRoute: () => (options: unknown) => options,
  Link: ({ to, children, className }: { to: string; children: ReactNode; className?: string }) =>
    <a href={to} className={className}>{children}</a>,
}));

function renderLogin(adminMode = false) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <LoginForm adminMode={adminMode} />
    </QueryClientProvider>,
  );
}

async function completeMfaLogin(adminMode = false) {
  renderLogin(adminMode);
  fireEvent.change(screen.getByLabelText("Work email"), { target: { value: "operator@example.test" } });
  fireEvent.change(screen.getByLabelText("Password"), { target: { value: "correct-password" } });
  fireEvent.click(screen.getByRole("button", { name: "Log in" }));

  await screen.findByText(/Enter the six-digit code/i);
  fireEvent.change(screen.getByLabelText("Authenticator or recovery code"), { target: { value: "123456" } });
  fireEvent.click(screen.getByRole("button", { name: "Verify and continue" }));
}

describe("MFA login navigation", () => {
  beforeEach(() => {
    vi.stubEnv("VITE_ONECORE_API_URL", "https://api.onecore.test");
    navigateMock.mockReset();
    window.sessionStorage.clear();
    vi.spyOn(api, "login").mockResolvedValue({
      mfa_required: true,
      challenge_token: "test-challenge-token",
    });
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({
      access_token: "verified-access-token",
      token_type: "bearer",
    }), { status: 200, headers: { "Content-Type": "application/json" } })));
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
  });

  it("opens the customer workspace after the API accepts the MFA challenge", async () => {
    await completeMfaLogin(false);
    await waitFor(() => expect(fetch).toHaveBeenCalledWith(
      "https://api.onecore.test/api/v1/auth/me",
      expect.objectContaining({ method: "GET" }),
    ));
    expect(fetch).toHaveBeenCalledWith(
      "https://api.onecore.test/api/v1/auth/mfa/challenge",
      expect.objectContaining({ method: "POST" }),
    );
    expect(window.sessionStorage.getItem("onecore_access_token")).toBe("verified-access-token");
  });

  it("does not expose the administrator login link on the customer sign-in page", () => {
    renderLogin(false);
    expect(screen.queryByRole("link", { name: /administrator sign in/i })).not.toBeInTheDocument();
  });

  it("renders developer sign-in and requests the explicit developer audience", async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <LoginForm developerMode />
      </QueryClientProvider>,
    );
    expect(screen.getByRole("heading", { name: "Developer sign in" })).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Work email"), { target: { value: "developer@example.test" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "correct-password" } });
    fireEvent.click(screen.getByRole("button", { name: "Log in" }));
    await waitFor(() => expect(api.login).toHaveBeenCalledWith({
      email: "developer@example.test",
      password: "correct-password",
      audience: "developer",
    }));
  });

  it("does not send administrator MFA sessions to the customer workspace", async () => {
    vi.spyOn(api, "me").mockResolvedValue({
      id: 1,
      email: "operator@example.test",
      full_name: "Platform Operator",
      platform_role: "platform_admin",
    });
    await completeMfaLogin(true);
    const workspaceLink = await screen.findByRole("link", { name: /authorized platform workspace/i });
    expect(workspaceLink).toHaveAttribute("href", "/admin");
  });
});
