import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, ApiError } from "./api";

describe("API sign-in readiness", () => {
  beforeEach(() => {
    vi.stubEnv("VITE_ONECORE_API_URL", "https://api.onecore.test");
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

  it("checks database readiness before sending the one-time login POST", async () => {
    vi.mocked(fetch)
      .mockResolvedValueOnce(new Response(JSON.stringify({ status: "ready" }), { status: 200, headers: { "Content-Type": "application/json" } }))
      .mockResolvedValueOnce(new Response(JSON.stringify({ access_token: "session-token" }), { status: 200, headers: { "Content-Type": "application/json" } }));
    const onStatus = vi.fn();

    await expect(api.login({
      email: "admin@example.test",
      password: "password",
      audience: "admin",
      onStatus,
    })).resolves.toMatchObject({ access_token: "session-token" });

    expect(fetch).toHaveBeenNthCalledWith(1, "https://api.onecore.test/ready", expect.objectContaining({
      headers: { Accept: "application/json" },
      cache: "no-store",
    }));
    expect(fetch).toHaveBeenCalledTimes(2);
    const loginCall = vi.mocked(fetch).mock.calls[1];
    const loginUrl = String(loginCall?.[0]);
    const loginInit = loginCall?.[1] as RequestInit;
    expect(loginUrl).toContain("/api/v1/auth/login");
    expect(loginUrl).not.toContain("admin@example.test");
    expect(loginUrl).not.toContain("password");
    expect(loginInit.method).toBe("POST");
    expect(String(loginInit.body)).toContain("username=admin%40example.test");
    expect(String(loginInit.body)).toContain("password=password");
    expect(String(loginInit.body)).toContain("scope=admin");
    expect(onStatus).toHaveBeenCalledWith(expect.stringContaining("Waking up"));
    expect(onStatus).toHaveBeenCalledWith(expect.stringContaining("ready"));
  });

  it("retries only the readiness GET and never sends credentials when API stays asleep", async () => {
    vi.useFakeTimers();
    vi.mocked(fetch).mockRejectedValue(new TypeError("network unavailable"));
    const onStatus = vi.fn();
    const pending = api.login({
      email: "admin@example.test",
      password: "password",
      audience: "admin",
      onStatus,
    });
    const rejection = expect(pending).rejects.toBeInstanceOf(ApiError);
    await vi.runAllTimersAsync();
    await rejection;
    expect(fetch).toHaveBeenCalledTimes(6);
    expect(vi.mocked(fetch).mock.calls.every(([url]) => String(url).endsWith("/ready"))).toBe(true);
  });
});
