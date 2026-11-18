import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, api } from "@/lib/api";
import { LoginForm } from "@/routes/login";

const { navigateMock } = vi.hoisted(() => ({ navigateMock: vi.fn() }));

vi.mock("@tanstack/react-router", () => ({
  createFileRoute: () => (options: unknown) => options,
  Link: ({ to, children, className }: { to: string; children: ReactNode; className?: string }) =>
    <a href={to} className={className}>{children}</a>,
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

  it("submits only after an explicit Log in button activation", () => {
    renderLogin(false);
    const button = screen.getByRole("button", { name: "Log in" });
    const form = button.closest("form");
    expect(button).toHaveAttribute("type", "button");
    expect(form).toBeNull();
    fireEvent.change(screen.getByLabelText("Work email"), { target: { value: "operator@example.test" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "correct-password" } });
    fireEvent.click(button);
    expect(api.login).toHaveBeenCalledTimes(1);
  });

  it("keeps MFA submission out of native browser form navigation", async () => {
    vi.spyOn(api, "login").mockResolvedValue({
      mfa_required: true,
      challenge_token: "test-challenge-token",
    });
    renderLogin(false);
    fireEvent.change(screen.getByLabelText("Work email"), { target: { value: "operator@example.test" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "correct-password" } });
    fireEvent.click(screen.getByRole("button", { name: "Log in" }));
    await screen.findByText(/Enter the six-digit code/i);
    const mfaPanel = screen.getByRole("form", { name: "Multi-factor authentication" });
    expect(mfaPanel.tagName).toBe("DIV");
    expect(mfaPanel.querySelector("form")).toBeNull();
  });

  it("submits credentials with Enter without creating a native form request", async () => {
    renderLogin(false);
    const emailField = screen.getByLabelText("Work email");
    fireEvent.change(emailField, { target: { value: "operator@example.test" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "correct-password" } });
    fireEvent.keyDown(emailField, { key: "Enter" });
    await waitFor(() => expect(api.login).toHaveBeenCalledTimes(1));
    expect(screen.getByRole("form", { name: "Customer sign in" }).querySelector("form")).toBeNull();
  });

  it("clears cached identity before a new account is routed", async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
    client.setQueryData(["current-user"], { platform_role: "root_superadmin" });
    client.setQueryData(["login-account-profile"], { platform_role: "root_superadmin" });
    render(
      <QueryClientProvider client={client}>
        <LoginForm />
      </QueryClientProvider>,
    );
    fireEvent.change(screen.getByLabelText("Work email"), { target: { value: "customer@example.test" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "correct-password" } });
    fireEvent.click(screen.getByRole("button", { name: "Log in" }));
    await waitFor(() => {
      expect(client.getQueryData(["current-user"])).toBeUndefined();
      expect(client.getQueryData(["login-account-profile"])).toBeUndefined();
    });
  });

  it("opens the customer workspace after the API accepts the MFA challenge", async () => {
    await completeMfaLogin(false);
    await waitFor(() => expect(navigateMock).toHaveBeenCalledWith({ to: "/app" }));
    expect(fetch).toHaveBeenCalledWith(
      "https://api.onecore.test/api/v1/auth/mfa/challenge",
      expect.objectContaining({ method: "POST" }),
    );
    expect(window.sessionStorage.getItem("onecore_access_token")).toBe("verified-access-token");
  });

  it("lets a customer retry a failed account profile check after MFA", async () => {
    const profile = vi.spyOn(api, "me")
      .mockRejectedValueOnce(new ApiError("Profile temporarily unavailable.", 503))
      .mockResolvedValue({ id: 7, email: "customer@example.test", full_name: "Customer", platform_role: "customer" });

    await completeMfaLogin(false);
    await screen.findByText("Profile temporarily unavailable.");
    fireEvent.click(screen.getByRole("button", { name: "Retry account check" }));
    await waitFor(() => expect(navigateMock).toHaveBeenCalledWith({ to: "/app" }));
    expect(profile).toHaveBeenCalledTimes(2);
  });

  it("lets an administrator retry a failed profile check before opening the console", async () => {
    const profile = vi.spyOn(api, "me")
      .mockRejectedValueOnce(new ApiError("Administrator profile temporarily unavailable.", 503))
      .mockResolvedValue({ id: 1, email: "root@example.test", full_name: "Root", platform_role: "root_superadmin" });

    await completeMfaLogin(true);
    await screen.findByText("Administrator profile temporarily unavailable.");
    fireEvent.click(screen.getByRole("button", { name: "Retry account check" }));
    await waitFor(() => expect(navigateMock).toHaveBeenCalledWith({ to: "/superadmin" }));
    expect(profile).toHaveBeenCalledTimes(2);
  });

  it("submits a one-time MFA challenge only once while verification is pending", async () => {
    let resolveChallenge: ((value: { access_token: string; token_type: string }) => void) | undefined;
    const completeChallenge = vi.spyOn(api, "completeMfaChallenge").mockImplementation(
      () => new Promise((resolve) => { resolveChallenge = resolve; }),
    );
    vi.spyOn(api, "me").mockResolvedValue({
      id: 1, email: "root@example.test", full_name: "Root Admin", platform_role: "root_superadmin",
    });
    renderLogin(true);
    fireEvent.change(screen.getByLabelText("Work email"), { target: { value: "root@example.test" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "correct-password" } });
    fireEvent.click(screen.getByRole("button", { name: "Log in" }));
    await screen.findByText(/Enter the six-digit code/i);
    fireEvent.change(screen.getByLabelText("Authenticator or recovery code"), { target: { value: "123456" } });
    const codeField = screen.getByLabelText("Authenticator or recovery code");
    fireEvent.keyDown(codeField, { key: "Enter" });
    fireEvent.keyDown(codeField, { key: "Enter" });
    expect(completeChallenge).toHaveBeenCalledTimes(1);
    resolveChallenge?.({ access_token: "verified-admin-access-token", token_type: "bearer" });
    await waitFor(() => expect(navigateMock).toHaveBeenCalledWith({ to: "/superadmin" }));
  });

  it("discards an already-consumed challenge and returns to password sign-in", async () => {
    vi.spyOn(api, "completeMfaChallenge").mockRejectedValue(
      new ApiError("MFA challenge has already been used. Sign in again to request a new challenge.", 401),
    );
    await completeMfaLogin(true);
    await screen.findByLabelText("Work email");
    expect(screen.queryByLabelText("Authenticator or recovery code")).not.toBeInTheDocument();
    expect(window.sessionStorage.getItem("onecore_access_token")).toBeNull();
  });

  it("routes support administrators to the restricted workspace after MFA", async () => {
    vi.spyOn(api, "completeMfaChallenge").mockResolvedValue({
      access_token: "verified-admin-access-token",
      token_type: "bearer",
    });
    vi.spyOn(api, "me").mockResolvedValue({
      id: 2,
      email: "support@example.test",
      full_name: "Support Operator",
      platform_role: "support_admin",
    });
    await completeMfaLogin(true);
    await waitFor(() => expect(navigateMock).toHaveBeenCalledWith({ to: "/admin" }));
  });

  it("routes platform administrators to the permission-scoped platform workspace", async () => {
    const completeChallenge = vi.spyOn(api, "completeMfaChallenge").mockResolvedValue({
      access_token: "verified-admin-access-token",
      token_type: "bearer",
    });
    const currentUser = vi.spyOn(api, "me").mockResolvedValue({
      id: 1,
      email: "operator@example.test",
      full_name: "Platform Operator",
      platform_role: "platform_admin",
    });
    await completeMfaLogin(true);
    await waitFor(() => expect(navigateMock).toHaveBeenCalledWith({ to: "/admin" }));
    expect(completeChallenge).toHaveBeenCalledWith("test-challenge-token", "123456");
    expect(currentUser).toHaveBeenCalled();
  });

  it("hides the administrator sign-in link on the public customer sign-in page", () => {
    renderLogin(false);
    expect(screen.queryByRole("link", { name: /administrator sign in/i })).not.toBeInTheDocument();
  });

});
