import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, ApiError } from "@/lib/api";

describe("frontend authentication API contract", () => {
  beforeEach(() => {
    vi.stubEnv("VITE_ONECORE_API_URL", "https://onecore-digital-hub.onrender.com");
    vi.stubGlobal("fetch", vi.fn());
    vi.stubGlobal("window", {
      sessionStorage: {
        getItem: vi.fn(() => null),
        setItem: vi.fn(),
        removeItem: vi.fn(),
      },
    });
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllEnvs();
    vi.unstubAllGlobals();
  });

  it.each(["customer", "admin", "developer"] as const)(
    "checks the existing Render API and sends the correct %s login scope",
    async (audience) => {
      vi.mocked(fetch)
        .mockResolvedValueOnce(new Response(JSON.stringify({ status: "ready" }), { status: 200, headers: { "Content-Type": "application/json" } }))
        .mockResolvedValueOnce(new Response(JSON.stringify({ access_token: "session-token" }), { status: 200, headers: { "Content-Type": "application/json" } }));
      const onStatus = vi.fn();

      await expect(api.login({
        email: "operator@example.test",
        password: "correct-password",
        audience,
        onStatus,
      })).resolves.toMatchObject({ access_token: "session-token" });

      expect(fetch).toHaveBeenNthCalledWith(1, "https://onecore-digital-hub.onrender.com/ready", expect.objectContaining({
        headers: { Accept: "application/json" },
        cache: "no-store",
      }));
      const [loginUrl, loginInit] = vi.mocked(fetch).mock.calls[1]!;
      const parsedUrl = new URL(String(loginUrl));
      expect(parsedUrl.origin).toBe("https://onecore-digital-hub.onrender.com");
      expect(parsedUrl.pathname).toBe("/api/v1/auth/login");
      expect(parsedUrl.search).toBe("");
      expect(new URLSearchParams(String(loginInit?.body)).get("scope")).toBe(audience);
      expect(loginInit?.method).toBe("POST");
      expect(new Headers(loginInit?.headers).get("Content-Type")).toContain("application/x-www-form-urlencoded");
      expect(String(loginInit?.body)).toContain(`scope=${audience}`);
      expect(String(loginInit?.body)).toContain("username=operator%40example.test");
      expect(onStatus).toHaveBeenCalledWith(expect.stringContaining("Waking up"));
      expect(onStatus).toHaveBeenCalledWith(expect.stringContaining("ready"));
    },
  );

  it("never sends credentials when the API readiness endpoint stays unavailable", async () => {
    vi.useFakeTimers();
    vi.mocked(fetch).mockRejectedValue(new TypeError("network unavailable"));
    const pending = api.login({
      email: "operator@example.test",
      password: "correct-password",
      audience: "customer",
    });
    const rejection = expect(pending).rejects.toBeInstanceOf(ApiError);
    await vi.runAllTimersAsync();
    await rejection;
    expect(fetch).toHaveBeenCalledTimes(6);
    expect(vi.mocked(fetch).mock.calls.every(([url]) => String(url).endsWith("/ready"))).toBe(true);
  });
});
