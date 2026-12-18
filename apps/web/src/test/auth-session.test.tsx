import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import {
  api,
  apiRequest,
  getAccessToken,
  resetClientSessionStateForTest,
  restoreSession,
  setAccessToken,
  setCsrfToken,
} from "@/lib/api";
import { AccountSecurityPage, LoginPage, WorkspacePage } from "@/pages/AuthAndWorkspacePages";
import { AuthSessionBootstrap } from "@/components/auth/AuthSessionBootstrap";

const navigateMock = vi.fn().mockResolvedValue(undefined);

vi.mock("@/components/site/SiteLayout", () => ({
  SiteLayout: ({ children }: { children: ReactNode }) => <div>{children}</div>,
}));

vi.mock("@tanstack/react-router", () => ({
  Link: ({
    to,
    children,
    className,
    onClick,
  }: {
    to: string;
    children: ReactNode;
    className?: string;
    onClick?: () => void;
  }) => (
    <a href={to} className={className} onClick={onClick}>
      {children}
    </a>
  ),
  useNavigate: () => navigateMock,
  useLocation: () => "/app",
}));

function makeJwt(expOffsetSeconds: number): string {
  const header = btoa(JSON.stringify({ alg: "HS256", typ: "access" }))
    .replace(/=/g, "")
    .replace(/\+/g, "-")
    .replace(/\//g, "_");
  const exp = Math.floor(Date.now() / 1000) + expOffsetSeconds;
  const payload = btoa(JSON.stringify({ sub: "1", ver: 0, exp }))
    .replace(/=/g, "")
    .replace(/\+/g, "-")
    .replace(/\//g, "_");
  return `${header}.${payload}.sig`;
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function renderWithQuery(ui: ReactNode) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
}

describe("Phase 2 session persistence (in-memory bearer + HttpOnly cookie refresh)", () => {
  const originalFetch = globalThis.fetch;

  beforeEach(() => {
    vi.stubEnv("VITE_ONECORE_API_URL", "https://api.onecore.test");
    localStorage.clear();
    sessionStorage.clear();
    navigateMock.mockClear();
    resetClientSessionStateForTest();
  });

  afterEach(() => {
    globalThis.fetch = originalFetch;
    vi.unstubAllEnvs();
    resetClientSessionStateForTest();
  });

  it("never stores access tokens in localStorage or sessionStorage on login", async () => {
    const token = makeJwt(600);
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(jsonResponse({ status: "ready" }))
      .mockResolvedValueOnce(jsonResponse({
        access_token: token,
        token_type: "bearer",
        csrf_token: "csrf-login-token-123456",
      }));
    globalThis.fetch = fetchMock;

    localStorage.setItem("onecore_access_token", "stale-legacy-token");
    await api.login({
      email: "alice@example.com",
      password: "StrongPassword!2026",
      audience: "customer",
    });

    expect(getAccessToken()).toBe(token);
    expect(localStorage.getItem("onecore_access_token")).toBeNull();
    expect(sessionStorage.getItem("onecore_access_token")).toBeNull();

    const [url, init] = fetchMock.mock.calls[1] as [string, RequestInit];
    expect(url).toBe("https://api.onecore.test/api/v1/auth/login");
    expect(init.credentials).toBe("include");
    expect((init.headers as Record<string, string>)["Content-Type"]).toContain(
      "application/x-www-form-urlencoded",
    );
    expect(String(init.body)).toContain("username=alice%40example.com");
    expect(String(init.body)).toContain("scope=customer");
  });

  it("restores authenticated session after simulated page reload using HttpOnly refresh cookie + CSRF", async () => {
    const restoredToken = makeJwt(600);
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/auth/session/csrf")) {
        expect(init?.credentials).toBe("include");
        return jsonResponse({ csrf_token: "csrf-cookie-value-123456", has_refresh_cookie: true });
      }
      if (url.endsWith("/auth/refresh")) {
        expect(init?.credentials).toBe("include");
        expect((init?.headers as Record<string, string>)["X-OneCore-CSRF"]).toBe(
          "csrf-cookie-value-123456",
        );
        return jsonResponse({
          access_token: restoredToken,
          token_type: "bearer",
          csrf_token: "csrf-rotated-value-123456",
        });
      }
      if (url.endsWith("/auth/me")) {
        expect((init?.headers as Record<string, string>)["Authorization"]).toBe(
          `Bearer ${restoredToken}`,
        );
        return jsonResponse({
          id: 7,
          email: "alice@example.com",
          full_name: "Alice Admin",
          platform_role: "customer",
        });
      }
      if (url.endsWith("/organizations")) {
        return jsonResponse([{ id: 42, name: "Acme Corp", slug: "acme" }]);
      }
      if (url.endsWith("/workspace/access")) {
        return jsonResponse({ modules: ["crm", "billing"] });
      }
      if (url.endsWith("/public-site/profile")) {
        return jsonResponse({ phone: "", email: null, offices: [] });
      }
      if (url.includes("/website/resolve-host") || url.includes("/notices")) {
        return jsonResponse([]);
      }
      return jsonResponse([]);
    });
    globalThis.fetch = fetchMock as typeof fetch;

    // Simulate browser tab reload: in-memory token is wiped, only HttpOnly cookie remains on server
    resetClientSessionStateForTest();
    expect(getAccessToken()).toBeNull();

    renderWithQuery(<><AuthSessionBootstrap /><WorkspacePage /></>);

    await waitFor(() => {
      expect(screen.getByText("Alice Admin")).toBeInTheDocument();
    });
    expect(getAccessToken()).toBe(restoredToken);
    expect(localStorage.getItem("onecore_access_token")).toBeNull();
  });

  it("refreshes an expired in-memory access token transparently on 401 and retries once", async () => {
    const expiredJwt = makeJwt(600); // Simulate server-side expiry/clock skew -> 401 response
    const freshJwt = makeJwt(900);
    setAccessToken(expiredJwt);
    setCsrfToken("csrf-initial-value-123456");

    let meCalls = 0;
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) {
        meCalls += 1;
        if (meCalls === 1) {
          return jsonResponse({ detail: "Token expired" }, 401);
        }
        expect((init?.headers as Record<string, string>)["Authorization"]).toBe(
          `Bearer ${freshJwt}`,
        );
        return jsonResponse({
          id: 1,
          email: "alice@example.com",
          full_name: "Alice",
          platform_role: "customer",
        });
      }
      if (url.endsWith("/auth/refresh")) {
        expect((init?.headers as Record<string, string>)["X-OneCore-CSRF"]).toBe(
          "csrf-initial-value-123456",
        );
        return jsonResponse({ access_token: freshJwt, csrf_token: "csrf-rotated-2-123456" });
      }
      return jsonResponse({}, 404);
    });
    globalThis.fetch = fetchMock as typeof fetch;

    const me = await apiRequest<{ email: string }>("/auth/me");
    expect(me.email).toBe("alice@example.com");
    expect(getAccessToken()).toBe(freshJwt);
    expect(meCalls).toBe(2);
  });

  it("clears memory and calls /auth/logout with credentials and CSRF on logout", async () => {
    const token = makeJwt(600);
    setAccessToken(token);
    setCsrfToken("csrf-active-session-123456");
    const fetchMock = vi.fn().mockResolvedValueOnce(jsonResponse({ status: "logged_out" }));
    globalThis.fetch = fetchMock;

    await api.logout();

    expect(getAccessToken()).toBeNull();
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("https://api.onecore.test/api/v1/auth/logout");
    expect(init.method).toBe("POST");
    expect(init.credentials).toBe("include");
    expect((init.headers as Record<string, string>)["X-OneCore-CSRF"]).toBe(
      "csrf-active-session-123456",
    );
    expect((init.headers as Record<string, string>)["Authorization"]).toBe(`Bearer ${token}`);
  });

  it("completes MFA challenge login flow in LoginPage and navigates without localStorage persistence", async () => {
    const mfaToken = makeJwt(600);
    const challengeTok = "challenge-" + "x".repeat(32);
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/ready")) {
        return jsonResponse({ status: "ready" });
      }
      if (url.endsWith("/auth/login")) {
        return jsonResponse({
          mfa_required: true,
          challenge_token: challengeTok,
          methods: ["totp"],
        });
      }
      if (url.endsWith("/auth/mfa/challenge")) {
        expect(init?.credentials).toBe("include");
        expect(JSON.parse(String(init?.body))).toEqual({
          challenge_token: challengeTok,
          code: "123456",
        });
        return jsonResponse({ access_token: mfaToken, csrf_token: "csrf-mfa-123456" });
      }
      return jsonResponse({});
    });
    globalThis.fetch = fetchMock as typeof fetch;

    renderWithQuery(<LoginPage isAdmin />);

    fireEvent.change(screen.getByLabelText("Work email"), {
      target: { value: "admin@onecore.co.ke" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "AdminSecret!2026" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));

    const codeInput = await screen.findByLabelText("Authenticator or recovery code");
    fireEvent.change(codeInput, { target: { value: "123456" } });
    fireEvent.click(screen.getByRole("button", { name: "Verify & sign in" }));

    await waitFor(() => {
      expect(navigateMock).toHaveBeenCalledWith({ to: "/admin" });
    });
    expect(getAccessToken()).toBe(mfaToken);
    expect(localStorage.getItem("onecore_access_token")).toBeNull();
  });

  it("logs out and redirects when user revokes current session in AccountSecurityPage", async () => {
    const token = makeJwt(600);
    setAccessToken(token);
    setCsrfToken("csrf-sec-1234567890");
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/auth/mfa/status")) {
        return jsonResponse({
          enabled: true,
          setup_pending: false,
          recovery_codes_remaining: 8,
          session_management_available: true,
        });
      }
      if (url.endsWith("/auth/sessions")) {
        return jsonResponse({
          current_session_id: "sess-1",
          legacy_session: false,
          sessions: [
            {
              id: "sess-1",
              device_name: "Chrome Linux",
              user_agent: "Mozilla/5.0",
              auth_method: "totp",
              mfa_verified: true,
              created_at: new Date().toISOString(),
              last_seen_at: new Date().toISOString(),
              expires_at: new Date(Date.now() + 3600_000).toISOString(),
              revoked_at: null,
              revoked_reason: "",
              invalidated_by_auth_version: false,
              current: true,
            },
          ],
        });
      }
      if (url.endsWith("/auth/sessions/sess-1") && init?.method === "DELETE") {
        return jsonResponse({ status: "revoked", current_session: true });
      }
      if (url.endsWith("/auth/logout")) {
        return jsonResponse({ status: "logged_out" });
      }
      if (url.includes("/notices") || url.includes("/website/resolve-host")) {
        return jsonResponse([]);
      }
      return jsonResponse({});
    });
    globalThis.fetch = fetchMock as typeof fetch;

    renderWithQuery(<AccountSecurityPage />);

    const revokeBtn = await screen.findByRole("button", { name: "Revoke session sess-1" });
    fireEvent.click(revokeBtn);

    await waitFor(() => {
      expect(navigateMock).toHaveBeenCalledWith({ to: "/login" });
    });
    expect(getAccessToken()).toBeNull();
  });

  it("drops unauthenticated state when refresh cookie is absent on restoreSession", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        jsonResponse({ csrf_token: "csrf-anon-1234567890", has_refresh_cookie: false }),
      );
    globalThis.fetch = fetchMock;

    const restored = await restoreSession();
    expect(restored).toBeNull();
    expect(getAccessToken()).toBeNull();
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
});
