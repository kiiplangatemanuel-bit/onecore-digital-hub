import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "@/lib/api";
import { LoginForm } from "@/routes/login";

const { navigateMock } = vi.hoisted(() => ({ navigateMock: vi.fn() }));

vi.mock("@tanstack/react-router", () => ({
  createFileRoute: () => (options: unknown) => options,
  Link: ({ to, children, ...props }: { to: string; children: React.ReactNode; [key: string]: unknown }) =>
    <a href={to} {...props}>{children}</a>,
  useNavigate: () => navigateMock,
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
    vi.spyOn(api, "login").mockResolvedValue({
      mfa_required: true,
      challenge_token: "test-challenge-token",
    });
    vi.spyOn(api, "completeMfaChallenge").mockResolvedValue({
      access_token: "verified-access-token",
      token_type: "bearer",
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllEnvs();
  });

  it("opens the customer workspace after the API accepts the MFA challenge", async () => {
    await completeMfaLogin(false);
    await waitFor(() => expect(navigateMock).toHaveBeenCalledWith({ to: "/app" }));
    expect(api.completeMfaChallenge).toHaveBeenCalledWith("test-challenge-token", "123456");
  });

  it("does not send administrator MFA sessions to the customer workspace", async () => {
    vi.spyOn(api, "me").mockResolvedValue({
      id: 1,
      email: "operator@example.test",
      full_name: "Platform Operator",
      platform_role: "platform_admin",
    });
    await completeMfaLogin(true);
    await screen.findByRole("link", { name: /authorized platform workspace/i });
    expect(navigateMock).not.toHaveBeenCalled();
  });
});
