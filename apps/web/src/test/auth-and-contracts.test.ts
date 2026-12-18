import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  api,
  apiRequest,
  bootstrapAuthSession,
  getActiveOrganizationId,
  getCsrfToken,
  resetAuthClientState,
  reviewsApi,
  setActiveOrganizationId,
  setAuthToken,
} from "@/lib/api";

function jsonResponse(payload: unknown, status = 200) {
  return new Response(JSON.stringify(payload), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("OneCore frontend-to-backend auth, CSRF, and API contracts", () => {
  const fetchMock = vi.fn<typeof fetch>();

  beforeEach(() => {
    vi.stubEnv("VITE_ONECORE_API_URL", "https://api.onecore.test");
    vi.stubGlobal("fetch", fetchMock);
    fetchMock.mockReset();
    resetAuthClientState();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
    resetAuthClientState();
  });

  it("sends OAuth2 form-urlencoded login with explicit audience scope and stores token + CSRF", async () => {
    fetchMock
      .mockResolvedValueOnce(jsonResponse({ status: "ready" }))
      .mockResolvedValueOnce(
      jsonResponse({
        access_token: "jwt-admin-token",
        token_type: "bearer",
        csrf_token: "csrf-token-value-123456",
      }),
    );

    const res = await api.login("admin@onecore.co.ke", "CorrectHorseBattery123!", {
      audience: "admin",
    });

    expect(res.access_token).toBe("jwt-admin-token");
    expect(getCsrfToken()).toBe("csrf-token-value-123456");

    const [url, init] = fetchMock.mock.calls[1];
    expect(url).toBe("https://api.onecore.test/api/v1/auth/login");
    expect(init?.method).toBe("POST");
    expect(init?.credentials).toBe("include");
    const headers = init?.headers as Record<string, string>;
    expect(headers["Content-Type"]).toContain("application/x-www-form-urlencoded");
    const body = new URLSearchParams(String(init?.body ?? ""));
    expect(body.get("username")).toBe("admin@onecore.co.ke");
    expect(body.get("password")).toBe("CorrectHorseBattery123!");
    expect(body.get("scope")).toBe("admin");
  });

  it("handles two-step MFA challenge without prematurely authenticating before challenge verification", async () => {
    fetchMock
      .mockResolvedValueOnce(jsonResponse({ status: "ready" }))
      .mockResolvedValueOnce(
      jsonResponse({
        mfa_required: true,
        challenge_token: "challenge-token-0123456789abcdef0123456789",
        expires_in: 300,
        methods: ["totp", "recovery_code"],
      }),
    );

    const step1 = await api.login("user@onecore.co.ke", "StrongPassword123!");
    expect(step1.mfa_required).toBe(true);
    expect(step1.access_token).toBeUndefined();

    fetchMock.mockResolvedValueOnce(
      jsonResponse({
        access_token: "mfa-verified-jwt",
        token_type: "bearer",
        csrf_token: "csrf-after-mfa-12345678",
      }),
    );

    const step2 = await api.verifyMfaChallenge(step1.challenge_token!, "654321");
    expect(step2.access_token).toBe("mfa-verified-jwt");
    expect(getCsrfToken()).toBe("csrf-after-mfa-12345678");

    const [url, init] = fetchMock.mock.calls[2];
    expect(url).toBe("https://api.onecore.test/api/v1/auth/mfa/challenge");
    expect(init?.credentials).toBe("include");
    expect(JSON.parse(String(init?.body))).toEqual({
      challenge_token: "challenge-token-0123456789abcdef0123456789",
      code: "654321",
    });
  });

  it("bootstraps CSRF cookie and refreshes session when HttpOnly refresh cookie exists", async () => {
    fetchMock
      .mockResolvedValueOnce(
        jsonResponse({
          csrf_token: "bootstrap-csrf-token-9999",
          has_refresh_cookie: true,
        }),
      )
      .mockResolvedValueOnce(
        jsonResponse({
          access_token: "restored-access-jwt",
          csrf_token: "rotated-csrf-token-0001",
        }),
      );

    await bootstrapAuthSession();

    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(fetchMock.mock.calls[0][0]).toBe("https://api.onecore.test/api/v1/auth/session/csrf");
    expect(fetchMock.mock.calls[1][0]).toBe("https://api.onecore.test/api/v1/auth/refresh");
    const refreshHeaders = fetchMock.mock.calls[1][1]?.headers as Record<string, string>;
    expect(refreshHeaders["X-OneCore-CSRF"]).toBe("bootstrap-csrf-token-9999");
    expect(getCsrfToken()).toBe("rotated-csrf-token-0001");
  });

  it("performs single-flight refresh with X-OneCore-CSRF and retries a 401 request once", async () => {
    setAuthToken("expired-jwt");
    fetchMock
      .mockResolvedValueOnce(jsonResponse({ detail: "Expired token" }, 401))
      .mockResolvedValueOnce(
        jsonResponse({
          csrf_token: "csrf-for-401-retry-12345",
          has_refresh_cookie: true,
        }),
      )
      .mockResolvedValueOnce(
        jsonResponse({
          access_token: "fresh-jwt-after-401",
          csrf_token: "fresh-csrf-after-401",
        }),
      )
      .mockResolvedValueOnce(jsonResponse({ id: 7, email: "me@onecore.co.ke" }));

    const profile = await apiRequest<{ id: number; email: string }>("/auth/me");
    expect(profile).toEqual({ id: 7, email: "me@onecore.co.ke" });
    expect(fetchMock.mock.calls[2][0]).toBe("https://api.onecore.test/api/v1/auth/refresh");
    const retryHeaders = fetchMock.mock.calls[3][1]?.headers as Record<string, string>;
    expect(retryHeaders.Authorization).toBe("Bearer fresh-jwt-after-401");
  });

  it("sends X-OneCore-CSRF on logout and clears local token, csrf, and active organization", async () => {
    fetchMock
      .mockResolvedValueOnce(jsonResponse({ status: "ready" }))
      .mockResolvedValueOnce(
        jsonResponse({
          access_token: "jwt-token",
          csrf_token: "csrf-logout-token-12345",
        }),
      )
      .mockResolvedValueOnce(jsonResponse({ status: "logged_out" }));

    await api.login("member@onecore.co.ke", "StrongPassword123!");
    setActiveOrganizationId("42");

    await api.logout();

    const [logoutUrl, logoutInit] = fetchMock.mock.calls[2];
    expect(logoutUrl).toBe("https://api.onecore.test/api/v1/auth/logout");
    const logoutHeaders = logoutInit?.headers as Record<string, string>;
    expect(logoutHeaders["X-OneCore-CSRF"]).toBe("csrf-logout-token-12345");
    expect(getCsrfToken()).toBeNull();
    expect(getActiveOrganizationId()).toBeNull();
  });

  it("attaches Bearer auth only for authenticated review reports and keeps public listing unauthenticated", async () => {
    fetchMock
      .mockResolvedValueOnce(jsonResponse({ items: [], total: 0, has_more: false }))
      .mockResolvedValueOnce(jsonResponse({ reported: true }))
      .mockResolvedValueOnce(jsonResponse({ reported: true }));

    await reviewsApi.listPublic({ category: "erp_implementations", limit: 4, offset: 0 });
    const listInit = fetchMock.mock.calls[0][1];
    expect((listInit?.headers as Record<string, string>).Authorization).toBeUndefined();

    await reviewsApi.report(99, "spam", "Unsolicited promotional link");
    const anonReportHeaders = fetchMock.mock.calls[1][1]?.headers as Record<string, string>;
    expect(anonReportHeaders.Authorization).toBeUndefined();

    setAuthToken("reviewer-jwt-123");
    await reviewsApi.report(99, "inaccurate_claim", "Misrepresented deployment scope");
    const authReportHeaders = fetchMock.mock.calls[2][1]?.headers as Record<string, string>;
    expect(authReportHeaders.Authorization).toBe("Bearer reviewer-jwt-123");
  });

  it("queries /catalog/registration-options rather than non-existent /catalog/plans", async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse({ products: [], solutions: [], plans: [], legacy_plans: [] }),
    );
    await api.registrationOptions(["erp", "commerce"]);
    expect(fetchMock.mock.calls[0][0]).toBe(
      "https://api.onecore.test/api/v1/catalog/registration-options?solution_categories=erp%2Ccommerce",
    );
  });
});
