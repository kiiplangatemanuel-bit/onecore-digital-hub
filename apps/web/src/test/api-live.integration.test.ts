import { describe, expect, it } from "vitest";
import {
  ApiError,
  ApiNotConfiguredError,
  api,
  isApiConfigured,
  resetClientSessionStateForTest,
} from "@/lib/api";

describe("OneCore web API client integration", () => {
  it("fails closed with ApiNotConfiguredError when VITE_ONECORE_API_URL is not configured", async () => {
    if (isApiConfigured()) {
      expect(api).toBeDefined();
      return;
    }
    await expect(api.publicProducts()).rejects.toBeInstanceOf(ApiNotConfiguredError);
    await expect(api.me()).rejects.toBeInstanceOf(ApiNotConfiguredError);
  });

  it.skipIf(!isApiConfigured())(
    "verifies live backend catalog, CSRF cookie boundary, and unauthenticated fail-closed gates",
    async () => {
      resetClientSessionStateForTest();
      const base = import.meta.env.VITE_ONECORE_API_URL!.replace(/\/+$/, "");

      const healthResp = await fetch(`${base}/health`);
      expect(healthResp.status).toBe(200);
      const readyResp = await fetch(`${base}/ready`);
      expect(readyResp.status).toBe(200);

      const products = await api.publicProducts();
      expect(Array.isArray(products)).toBe(true);

      const solutions = await api.publicSolutions();
      expect(Array.isArray(solutions)).toBe(true);

      await expect(api.me()).rejects.toSatisfy(
        (err: unknown) => err instanceof ApiError && err.status === 401,
      );

      await expect(
        api.login({
          email: "nonexistent-ci-probe@onecore.co.ke",
          password: "Invalid!Password#2026",
        }),
      ).rejects.toSatisfy((err: unknown) => err instanceof ApiError && err.status === 401);

      const csrfResp = await fetch(`${base}/api/v1/auth/session/csrf`, {
        method: "GET",
        headers: { Origin: base, Accept: "application/json" },
        credentials: "include",
      });
      expect(csrfResp.status).toBe(200);
      const csrfJson = (await csrfResp.json()) as {
        csrf_token?: string;
        has_refresh_cookie?: boolean;
      };
      expect(typeof csrfJson.csrf_token).toBe("string");
      expect((csrfJson.csrf_token ?? "").length).toBeGreaterThanOrEqual(16);
      expect(csrfJson.has_refresh_cookie).toBe(false);

      // Unauthenticated refresh attempt must fail closed (401/403).
      const unauthRefresh = await fetch(`${base}/api/v1/auth/refresh`, {
        method: "POST",
        headers: {
          Origin: base,
          "X-OneCore-CSRF": csrfJson.csrf_token ?? "",
        },
        credentials: "include",
      });
      expect([401, 403]).toContain(unauthRefresh.status);
    },
  );
});
