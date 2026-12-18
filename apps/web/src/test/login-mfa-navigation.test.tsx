import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, api, getAuthToken, resetClientSessionStateForTest } from "@/lib/api";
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
    resetClientSessionStateForTest();
    navigateMock.mockReset();
    window.sessionStorage.clear();
    vi.spyOn(api, "login").mockResolvedValue({
      mfa_required: true,
      challenge_token: "test-challenge-token",
    });
    vi.stubGlobal("fetch", vi.fn().mockImplementation(() => new Response(JSON.stringify({
      access_token: "verified-access-token",
      token_type: "bearer",
    }), { status: 200, headers: { "Content-Type": "application/json" } })));
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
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
    expect(getAuthToken()).toBe("verified-access-token");
  });

  it("requires a student to change an institution-issued temporary password", async () => {
    vi.spyOn(api, "login").mockResolvedValueOnce({ password_change_required: true });
    const changePassword = vi.spyOn(api, "changeStudentTemporaryPassword").mockResolvedValueOnce({
      status: "password_updated",
    });
    renderLogin();
    fireEvent.click(screen.getByRole("button", { name: "University or college student sign in" }));
    fireEvent.change(screen.getByLabelText("Institution slug"), { target: { value: "north-university" } });
    fireEvent.change(screen.getByLabelText("Registration number"), { target: { value: "REG-1001" } });
    fireEvent.change(screen.getByLabelText("Password or temporary password"), {
      target: { value: "institution-temporary-password" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Log in" }));

    await screen.findByLabelText("New password");
    fireEvent.change(screen.getByLabelText("New password"), {
      target: { value: "secure-new-student-pass-1" },
    });
    fireEvent.change(screen.getByLabelText("Confirm new password"), {
      target: { value: "secure-new-student-pass-1" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Change password" }));

    await waitFor(() => {
      expect(changePassword).toHaveBeenCalledWith(
        expect.objectContaining({
          institution_slug: "north-university",
          student_number: "REG-1001",
          temporary_password: "institution-temporary-password",
          new_password: "secure-new-student-pass-1",
        }),
        expect.any(Object),
      );
    });
    await screen.findByText(/Password updated/);
    expect(screen.getByLabelText("Institution slug")).toBeInTheDocument();
    expect(window.sessionStorage.getItem("onecore_access_token")).toBeNull();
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
    const verifyButton = screen.getByRole("button", { name: "Verify and continue" });
    fireEvent.click(verifyButton);
    fireEvent.click(verifyButton);
    await waitFor(() => expect(completeChallenge).toHaveBeenCalledTimes(1));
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
