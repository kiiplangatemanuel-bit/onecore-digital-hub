import { afterEach, describe, expect, it, vi } from "vitest";
import {
  apiRequest,
  getActiveBranchId,
  getActiveOrganizationId,
  setActiveBranchId,
  setActiveOrganizationId,
} from "@/lib/api";

afterEach(() => {
  window.sessionStorage.clear();
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("frontend tenant and branch request context", () => {
  it("clears the previous tenant's branch when the organization changes", () => {
    setActiveOrganizationId("101");
    setActiveBranchId("branch-101-a");
    expect(getActiveBranchId()).toBe("branch-101-a");

    setActiveOrganizationId("202");

    expect(getActiveOrganizationId()).toBe("202");
    expect(getActiveBranchId()).toBeNull();
  });

  it("does not retain a branch from another organization in API request headers", async () => {
    vi.stubEnv("VITE_ONECORE_API_URL", "https://api.example.test");
    setActiveOrganizationId("101");
    setActiveBranchId("branch-101-a");
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    setActiveOrganizationId("202");
    await apiRequest("/workspace/dashboard");

    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    const headers = init.headers as Record<string, string>;
    expect(headers["X-Organization-ID"]).toBe("202");
    expect(headers["X-Branch-ID"]).toBeUndefined();
  });

  it("sends only the currently selected tenant and branch context", async () => {
    vi.stubEnv("VITE_ONECORE_API_URL", "https://api.example.test");
    setActiveOrganizationId("303");
    setActiveBranchId("branch-303-b");
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await apiRequest("/workspace/dashboard");

    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    const headers = init.headers as Record<string, string>;
    expect(headers["X-Organization-ID"]).toBe("303");
    expect(headers["X-Branch-ID"]).toBe("branch-303-b");
  });
});
