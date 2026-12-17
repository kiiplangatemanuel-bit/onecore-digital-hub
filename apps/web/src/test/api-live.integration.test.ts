import { describe, expect, it } from "vitest";
import { ApiError, api, getApiBaseUrl, isApiConfigured, publicApiRequest } from "@/lib/api";

const LIVE_API_BASE = getApiBaseUrl();

describe("OneCore API client configuration", () => {
  it("matches VITE_ONECORE_API_URL runtime environment presence", () => {
    expect(isApiConfigured()).toBe(Boolean(LIVE_API_BASE));
  });
});

describe.skipIf(!LIVE_API_BASE)("OneCore live FastAPI + PostgreSQL integration", () => {
  it("verifies /health, /ready, and security response headers on the live backend", async () => {
    const healthRes = await fetch(`${LIVE_API_BASE}/health`);
    expect(healthRes.status).toBe(200);
    expect(healthRes.headers.get("x-content-type-options")).toBe("nosniff");
    expect(healthRes.headers.get("x-frame-options")).toBe("DENY");
    expect(healthRes.headers.get("x-request-id")).toBeTruthy();
    expect(healthRes.headers.get("content-security-policy")).toBeTruthy();
    await expect(healthRes.json()).resolves.toMatchObject({
      status: "ok",
      service: "onecore-api",
    });

    const readyRes = await fetch(`${LIVE_API_BASE}/ready`);
    expect(readyRes.status).toBe(200);
    await expect(readyRes.json()).resolves.toMatchObject({
      status: "ready",
      service: "onecore-api",
    });
  });

  it("queries the live public catalog and rejects unauthenticated protected calls", async () => {
    const products = await publicApiRequest<unknown[]>("/catalog/products");
    expect(Array.isArray(products)).toBe(true);

    await expect(api.me()).rejects.toMatchObject({
      name: "ApiError",
      status: 401,
    } satisfies Partial<ApiError>);

    const unauthRes = await fetch(`${LIVE_API_BASE}/api/v1/auth/me`);
    expect(unauthRes.status).toBe(401);
    expect(unauthRes.headers.get("cache-control")).toContain("no-store");
  });

  it("serves CSRF session bootstrap and enforces credentialed CORS origin allow-listing", async () => {
    const csrfRes = await fetch(`${LIVE_API_BASE}/api/v1/auth/session/csrf`, {
      method: "GET",
      headers: { Origin: "http://localhost:3000" },
    });
    expect(csrfRes.status).toBe(200);
    const csrfPayload = (await csrfRes.json()) as {
      csrf_token?: string;
      has_refresh_cookie?: boolean;
    };
    expect(typeof csrfPayload.csrf_token).toBe("string");
    expect((csrfPayload.csrf_token || "").length).toBeGreaterThanOrEqual(16);
    expect(csrfPayload.has_refresh_cookie).toBe(false);

    const trustedCors = await fetch(`${LIVE_API_BASE}/api/v1/auth/refresh`, {
      method: "OPTIONS",
      headers: {
        Origin: "http://localhost:3000",
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "X-OneCore-CSRF,Content-Type",
      },
    });
    expect(trustedCors.status).toBe(200);
    expect(trustedCors.headers.get("access-control-allow-origin")).toBe("http://localhost:3000");
    expect(trustedCors.headers.get("access-control-allow-credentials")).toBe("true");

    const untrustedCors = await fetch(`${LIVE_API_BASE}/api/v1/auth/refresh`, {
      method: "OPTIONS",
      headers: {
        Origin: "https://evil.example",
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "X-OneCore-CSRF,Content-Type",
      },
    });
    expect(untrustedCors.headers.get("access-control-allow-origin")).not.toBe("https://evil.example");
    expect(untrustedCors.headers.get("access-control-allow-origin")).not.toBe("*");
  });
});
