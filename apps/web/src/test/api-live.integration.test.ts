import { describe, expect, it } from "vitest";
import {
  ApiNotConfiguredError,
  api,
  getApiBaseUrl,
  getAuthToken,
  isApiConfigured,
  resetAuthSessionForTest,
  restoreSession,
} from "@/lib/api";

const configuredBaseUrl = getApiBaseUrl();
const liveEmail = process.env.ONECORE_LIVE_TEST_EMAIL?.trim() ?? "";
const livePassword = process.env.ONECORE_LIVE_TEST_PASSWORD?.trim() ?? "";

function getSetCookieHeaders(res: Response): string[] {
  const anyHeaders = res.headers as Headers & { getSetCookie?: () => string[] };
  if (typeof anyHeaders.getSetCookie === "function") {
    return anyHeaders.getSetCookie();
  }
  const single = res.headers.get("set-cookie");
  return single ? [single] : [];
}

describe("live OneCore API integration", () => {
  it.skipIf(isApiConfigured())(
    "fails closed with ApiNotConfiguredError when VITE_ONECORE_API_URL is unset",
    async () => {
      await expect(api.me()).rejects.toBeInstanceOf(ApiNotConfiguredError);
    },
  );

  describe.runIf(isApiConfigured())("when VITE_ONECORE_API_URL points to live FastAPI", () => {
    it("verifies /health, /ready, anonymous 401 boundary, and CSRF/refresh protection", async () => {
      const health = await fetch(`${configuredBaseUrl}/health`);
      expect(health.status).toBe(200);
      expect(await health.json()).toMatchObject({ status: "ok", service: "onecore-api" });

      const ready = await fetch(`${configuredBaseUrl}/ready`);
      expect(ready.status).toBe(200);
      expect(await ready.json()).toMatchObject({ status: "ready", service: "onecore-api" });

      const unauthMe = await fetch(`${configuredBaseUrl}/api/v1/auth/me`);
      expect(unauthMe.status).toBe(401);

      const csrfRes = await fetch(`${configuredBaseUrl}/api/v1/auth/session/csrf`, {
        headers: { Origin: configuredBaseUrl },
      });
      expect(csrfRes.status).toBe(200);
      const csrfJson = (await csrfRes.json()) as {
        csrf_token: string;
        has_refresh_cookie: boolean;
      };
      expect(csrfJson.csrf_token.length).toBeGreaterThanOrEqual(16);
      expect(csrfJson.has_refresh_cookie).toBe(false);

      // Refresh without CSRF header/cookie must fail 403
      const noCsrfRefresh = await fetch(`${configuredBaseUrl}/api/v1/auth/refresh`, {
        method: "POST",
        headers: { Origin: configuredBaseUrl },
      });
      expect(noCsrfRefresh.status).toBe(403);

      // Refresh with valid CSRF double-submit but no refresh cookie must fail 401
      const noCookieRefresh = await fetch(`${configuredBaseUrl}/api/v1/auth/refresh`, {
        method: "POST",
        headers: {
          Origin: configuredBaseUrl,
          Cookie: `onecore_csrf_token=${csrfJson.csrf_token}`,
          "X-OneCore-CSRF": csrfJson.csrf_token,
        },
      });
      expect(noCookieRefresh.status).toBe(401);
    });

    it.runIf(Boolean(liveEmail && livePassword))(
      "exercises full login, browser-reload restoration, rotation, reuse detection, and logout against FastAPI",
      async () => {
        const cookieJar = new Map<string, string>();
        const origFetch = globalThis.fetch;

        const updateJar = (res: Response) => {
          for (const header of getSetCookieHeaders(res)) {
            const [first, ...attrs] = header.split(";").map((s) => s.trim());
            const eq = first.indexOf("=");
            if (eq <= 0) continue;
            const name = first.slice(0, eq);
            const value = first.slice(eq + 1);
            const isMaxAgeZero = attrs.some((a) => a.toLowerCase() === "max-age=0");
            if (!value || isMaxAgeZero) cookieJar.delete(name);
            else cookieJar.set(name, value);
          }
        };

        globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
          const headers = new Headers(init?.headers);
          headers.set("Origin", configuredBaseUrl);
          if (cookieJar.size > 0) {
            headers.set(
              "Cookie",
              Array.from(cookieJar.entries())
                .map(([k, v]) => `${k}=${v}`)
                .join("; "),
            );
          }
          const res = await origFetch(input, { ...init, headers });
          updateJar(res);
          return res;
        }) as typeof fetch;

        try {
          resetAuthSessionForTest(false);
          const loginPayload = await api.login(liveEmail, livePassword, "customer");
          expect(loginPayload.access_token).toBeTruthy();
          expect(getAuthToken()).toBe(loginPayload.access_token);
          expect(localStorage.length).toBe(0);
          expect(sessionStorage.length).toBe(0);

          const initialRefreshCookie = cookieJar.get("onecore_refresh_token");
          expect(initialRefreshCookie).toBeTruthy();

          const meBeforeReload = await api.me();
          expect(meBeforeReload.email).toBe(liveEmail);

          // Simulate full browser reload: drop JS memory state, keep cookieJar
          resetAuthSessionForTest(false);
          expect(getAuthToken()).toBeNull();

          const restoredToken = await restoreSession();
          expect(restoredToken).toBeTruthy();
          expect(getAuthToken()).toBe(restoredToken);

          const rotatedRefreshCookie = cookieJar.get("onecore_refresh_token");
          expect(rotatedRefreshCookie).toBeTruthy();
          expect(rotatedRefreshCookie).not.toBe(initialRefreshCookie);

          const meAfterReload = await api.me();
          expect(meAfterReload.email).toBe(liveEmail);

          // Replaying the already-rotated initial refresh cookie must trigger reuse detection (401)
          const currentCsrf = cookieJar.get("onecore_csrf_token") ?? "";
          const replayRes = await origFetch(`${configuredBaseUrl}/api/v1/auth/refresh`, {
            method: "POST",
            headers: {
              Origin: configuredBaseUrl,
              Cookie: `onecore_refresh_token=${initialRefreshCookie}; onecore_csrf_token=${currentCsrf}`,
              "X-OneCore-CSRF": currentCsrf,
            },
          });
          expect(replayRes.status).toBe(401);
          const replayJson = (await replayRes.json()) as { detail?: string };
          expect((replayJson.detail ?? "").toLowerCase()).toContain("reuse");

          // Because reuse revoked the session, api.me() and the rotated refresh token must fail 401
          await expect(api.me()).rejects.toMatchObject({ status: 401 });
          const postReuseRefresh = await origFetch(`${configuredBaseUrl}/api/v1/auth/refresh`, {
            method: "POST",
            headers: {
              Origin: configuredBaseUrl,
              Cookie: `onecore_refresh_token=${rotatedRefreshCookie}; onecore_csrf_token=${currentCsrf}`,
              "X-OneCore-CSRF": currentCsrf,
            },
          });
          expect(postReuseRefresh.status).toBe(401);

          // Log in cleanly again and verify explicit logout revokes and clears cookies
          resetAuthSessionForTest(false);
          await api.login(liveEmail, livePassword, "customer");
          const tok2 = getAuthToken();
          expect(tok2).toBeTruthy();
          await api.logout();
          expect(getAuthToken()).toBeNull();
          expect(cookieJar.has("onecore_refresh_token")).toBe(false);

          const postLogoutMe = await origFetch(`${configuredBaseUrl}/api/v1/auth/me`, {
            headers: { Authorization: `Bearer ${tok2}` },
          });
          expect(postLogoutMe.status).toBe(401);
        } finally {
          globalThis.fetch = origFetch;
          resetAuthSessionForTest(true);
        }
      },
    );
  });
});
