import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  api,
  getAuthToken,
  getCsrfToken,
  getMfaSetupToken,
  resetAuthSessionForTest,
  restoreSession,
} from "@/lib/api";

describe("browser session persistence (in-memory token + HttpOnly refresh + CSRF)", () => {
  const originalFetch = globalThis.fetch;

  beforeEach(() => {
    vi.stubEnv("VITE_ONECORE_API_URL", "http://127.0.0.1:8000");
    localStorage.clear();
    sessionStorage.clear();
    resetAuthSessionForTest(false);
  });

  afterEach(() => {
    globalThis.fetch = originalFetch;
    vi.unstubAllEnvs();
    localStorage.clear();
    sessionStorage.clear();
    resetAuthSessionForTest(true);
  });

  it("stores access tokens strictly in memory and never writes localStorage or sessionStorage", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      if (String(input).endsWith("/ready")) {
        return new Response(JSON.stringify({ status: "ready" }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      return new Response(
        JSON.stringify({
          access_token: "mem-jwt-token-1",
          csrf_token: "csrf-token-value-1234567890",
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    });
    globalThis.fetch = fetchMock as unknown as typeof fetch;

    await api.login("user@example.com", "StrongPass!2026");

    expect(getAuthToken()).toBe("mem-jwt-token-1");
    expect(getCsrfToken()).toBe("csrf-token-value-1234567890");
    expect(localStorage.length).toBe(0);
    expect(sessionStorage.length).toBe(0);
    expect(fetchMock).toHaveBeenCalledWith(
      "http://127.0.0.1:8000/api/v1/auth/login",
      expect.objectContaining({ method: "POST", credentials: "include" }),
    );
  });

  it("restores the restricted first-login MFA token after a same-tab reload", async () => {
    const claims = btoa(JSON.stringify({
      typ: "mfa_setup",
      mfa_setup_only: true,
      exp: Math.floor(Date.now() / 1000) + 300,
    })).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/g, "");
    const setupToken = `header.${claims}.signature`;
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/ready") || url.endsWith("/health")) {
        return new Response(JSON.stringify({ status: "ready" }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      if (url.endsWith("/api/v1/auth/login")) {
        return new Response(JSON.stringify({
          mfa_enrollment_required: true,
          access_token: setupToken,
          token_type: "bearer",
        }), { status: 200, headers: { "Content-Type": "application/json" } });
      }
      if (url.endsWith("/api/v1/auth/mfa/enroll")) {
        const headers = new Headers(init?.headers);
        expect(headers.get("Authorization")).toBe(`Bearer ${setupToken}`);
        return new Response(JSON.stringify({
          status: "pending",
          secret: "TESTSECRET",
          otpauth_uri: "otpauth://totp/OneCore:test",
          expires_in: 600,
        }), { status: 200, headers: { "Content-Type": "application/json" } });
      }
      throw new Error(`Unexpected URL: ${url}`);
    });
    globalThis.fetch = fetchMock as unknown as typeof fetch;

    const loginResult = await api.login("superadmin@example.test", "StrongPass!2026", "admin");
    expect(loginResult.mfa_enrollment_required).toBe(true);
    expect(getAuthToken()).toBeNull();
    expect(getMfaSetupToken()).toBe(setupToken);
    expect(sessionStorage.getItem("onecore_mfa_setup_token")).toBe(setupToken);
    expect(localStorage.length).toBe(0);

    // A new module instance models a full page reload in the same browser tab.
    vi.resetModules();
    const reloadedClient = await import("@/lib/api");
    expect(reloadedClient.getAuthToken()).toBeNull();
    expect(reloadedClient.getMfaSetupToken()).toBe(setupToken);

    await reloadedClient.api.startMfaEnrollment("StrongPass!2026");
    reloadedClient.setMfaSetupToken(null);
    expect(fetchMock).toHaveBeenCalledWith(
      "http://127.0.0.1:8000/api/v1/auth/mfa/enroll",
      expect.objectContaining({ method: "POST" }),
    );
  });

  it("restores an authenticated session on reload via /auth/session/csrf and /auth/refresh", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/api/v1/auth/session/csrf")) {
        expect(init?.credentials).toBe("include");
        return new Response(
          JSON.stringify({ csrf_token: "csrf-reload-1234567890", has_refresh_cookie: true }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }
      if (url.endsWith("/api/v1/auth/refresh")) {
        expect(init?.credentials).toBe("include");
        const headers = new Headers(init?.headers);
        expect(headers.get("X-OneCore-CSRF")).toBe("csrf-reload-1234567890");
        return new Response(
          JSON.stringify({
            access_token: "restored-mem-jwt-2",
            csrf_token: "csrf-rotated-1234567890",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }
      throw new Error(`Unexpected URL: ${url}`);
    });
    globalThis.fetch = fetchMock as unknown as typeof fetch;

    const restored = await restoreSession();
    expect(restored).toBe("restored-mem-jwt-2");
    expect(getAuthToken()).toBe("restored-mem-jwt-2");
    expect(getCsrfToken()).toBe("csrf-rotated-1234567890");
    expect(localStorage.length).toBe(0);
    expect(sessionStorage.length).toBe(0);
  });

  it("clears memory and forwards X-OneCore-CSRF on logout", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/ready")) {
        return new Response(JSON.stringify({ status: "ready" }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      if (url.endsWith("/api/v1/auth/login")) {
        return new Response(
          JSON.stringify({
            access_token: "jwt-before-logout",
            csrf_token: "csrf-before-logout-12345",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }
      if (url.endsWith("/api/v1/auth/logout")) {
        const headers = new Headers(init?.headers);
        expect(headers.get("Authorization")).toBe("Bearer jwt-before-logout");
        expect(headers.get("X-OneCore-CSRF")).toBe("csrf-before-logout-12345");
        expect(init?.credentials).toBe("include");
        return new Response(JSON.stringify({ status: "logged_out" }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      throw new Error(`Unexpected URL: ${url}`);
    });
    globalThis.fetch = fetchMock as unknown as typeof fetch;

    await api.login("user@example.com", "StrongPass!2026");
    await api.logout();

    expect(getAuthToken()).toBeNull();
    expect(getCsrfToken()).toBeNull();
  });

  it("returns unauthenticated without calling /auth/refresh when no refresh cookie exists", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValue(
        new Response(
          JSON.stringify({ csrf_token: "csrf-anon-1234567890", has_refresh_cookie: false }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      );
    globalThis.fetch = fetchMock as unknown as typeof fetch;

    const restored = await restoreSession();
    expect(restored).toBeNull();
    expect(getAuthToken()).toBeNull();
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
});
