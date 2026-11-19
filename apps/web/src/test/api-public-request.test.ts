import { afterEach, describe, expect, it, vi } from "vitest";
import { publicApiRequest } from "@/lib/api";

describe("public API request isolation", () => {
  afterEach(() => {
    window.sessionStorage.clear();
    window.localStorage.clear();
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
  });

  it("does not forward bearer, organization, or branch context", async () => {
    vi.stubEnv("VITE_ONECORE_API_URL", "https://api.onecore.test");
    window.sessionStorage.setItem("onecore_access_token", "private-session-token");
    window.sessionStorage.setItem("onecore_active_organization_id", "org-private");
    window.sessionStorage.setItem("onecore_active_branch_id", "branch-private");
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
    window.sessionStorage.setItem("onecore_access_token", "private-session-token");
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


describe("public AI guest allowance persistence", () => {
  afterEach(() => {
    window.localStorage.clear();
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
  });

  it("stores the signed visitor token and sends it on later public AI requests", async () => {
    vi.stubEnv("VITE_ONECORE_API_URL", "https://api.onecore.test");
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(new Response(JSON.stringify({
        answer: "First reply", visitor_token: "signed-visitor-token", messages_remaining: 1,
      }), { status: 200, headers: { "Content-Type": "application/json" } }))
      .mockResolvedValueOnce(new Response(JSON.stringify({
        configured: true, messages_remaining: 1, message_limit: 2,
      }), { status: 200, headers: { "Content-Type": "application/json" } }));
    vi.stubGlobal("fetch", fetchMock);

    await publicApiRequest("/ai/public/chat", {
      method: "POST", body: { prompt: "First question", language: "en" },
    });
    expect(window.localStorage.getItem("onecore_public_ai_visitor")).toBe("signed-visitor-token");

    await publicApiRequest("/ai/public/status");
    const [, init] = fetchMock.mock.calls[1] as [string, RequestInit];
    expect(new Headers(init.headers).get("x-onecore-visitor")).toBe("signed-visitor-token");
    expect(init.credentials).toBe("omit");
  });
});
