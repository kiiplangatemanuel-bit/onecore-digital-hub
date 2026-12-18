import { afterEach, describe, expect, it, vi } from "vitest";
import {
  publicApiRequest,
  resetAuthSessionForTest,
  setAccessToken,
  setActiveOrganizationId,
  setActiveBranchId,
} from "@/lib/api";

describe("public API request isolation", () => {
  afterEach(() => {
    window.sessionStorage.clear();
    resetAuthSessionForTest(true);
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
  });

  it("does not forward bearer, organization, or branch context", async () => {
    vi.stubEnv("VITE_ONECORE_API_URL", "https://api.onecore.test");
    setAccessToken("private-session-token");
    setActiveOrganizationId("org-private");
    setActiveBranchId("branch-private");
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ configured: true }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await publicApiRequest("/ai/public/status");

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    const headers = new Headers(init.headers);
    expect(url).toBe("https://api.onecore.test/api/v1/ai/public/status");
    expect(init.credentials).toBe("omit");
    expect(headers.has("authorization")).toBe(false);
    expect(headers.has("x-organization-id")).toBe(false);
    expect(headers.has("x-branch-id")).toBe(false);
  });

  it("sends a public JSON request without attaching a signed-in session", async () => {
    vi.stubEnv("VITE_ONECORE_API_URL", "https://api.onecore.test");
    setAccessToken("private-session-token");
    setActiveOrganizationId("org-private");
    setActiveBranchId("branch-private");
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ answer: "Public answer" }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await publicApiRequest("/ai/public/chat", {
      method: "POST",
      body: { prompt: "What is OneCore?", language: "en" },
    });

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    const headers = new Headers(init.headers);
    expect(url).toBe("https://api.onecore.test/api/v1/ai/public/chat");
    expect(init.method).toBe("POST");
    expect(headers.has("authorization")).toBe(false);
    expect(headers.get("content-type")).toBe("application/json");
  });
});
