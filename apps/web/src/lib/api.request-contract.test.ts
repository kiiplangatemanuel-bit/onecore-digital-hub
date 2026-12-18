import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  ApiError,
  ApiNotConfiguredError,
  apiRequest,
  apiUpload,
  publicApiRequest,
  resetAuthSessionForTest,
  setAccessToken,
  setActiveOrganizationId,
  setActiveBranchId,
} from "./api";

describe("frontend API request contract", () => {
  beforeEach(() => {
    vi.stubEnv("VITE_ONECORE_API_URL", "https://api.onecore.test/");
    window.sessionStorage.clear();
    resetAuthSessionForTest(true);
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
    window.sessionStorage.clear();
    resetAuthSessionForTest(true);
  });

  it("sends bearer identity, organization and branch context on authenticated requests", async () => {
    setAccessToken("user-session-token");
    setActiveOrganizationId("52");
    setActiveBranchId("branch-9");
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ id: 7 }), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    }));
    vi.stubGlobal("fetch", fetchMock);

    await expect(apiRequest("/workspace/dashboard")).resolves.toEqual({ id: 7 });

    expect(fetchMock).toHaveBeenCalledWith(
      "https://api.onecore.test/api/v1/workspace/dashboard",
      expect.objectContaining({ method: "GET", cache: "no-store" }),
    );
    const [, request] = fetchMock.mock.calls[0] as [string, RequestInit];
    const headers = new Headers(request.headers);
    expect(headers.get("Authorization")).toBe("Bearer user-session-token");
    expect(headers.get("X-Organization-ID")).toBe("52");
    expect(headers.get("X-Branch-ID")).toBe("branch-9");
  });

  it("sends JSON mutations with the same verified browser context", async () => {
    window.sessionStorage.setItem("onecore_access_token", "user-session-token");
    window.sessionStorage.setItem("onecore_active_organization_id", "52");
    window.sessionStorage.setItem("onecore_active_branch_id", "branch-9");
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ status: "created" }), {
      status: 201,
      headers: { "Content-Type": "application/json" },
    }));
    vi.stubGlobal("fetch", fetchMock);
    const payload = { name: "Test department" };

    await expect(apiRequest("/departments", { method: "POST", body: payload }))
      .resolves.toEqual({ status: "created" });

    const [, request] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(request.method).toBe("POST");
    const headers = new Headers(request.headers);
    expect(headers.get("Authorization")).toBe("Bearer user-session-token");
    expect(headers.get("X-Organization-ID")).toBe("52");
    expect(headers.get("X-Branch-ID")).toBe("branch-9");
    expect(headers.get("Content-Type")).toBe("application/json");
    expect(request.body).toBe(JSON.stringify(payload));
  });

  it("does not send a stale branch when the browser has no branch selection", async () => {
    window.sessionStorage.setItem("onecore_access_token", "user-session-token");
    window.sessionStorage.setItem("onecore_active_organization_id", "52");
    const fetchMock = vi.fn().mockResolvedValue(new Response("{}", { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);

    await apiRequest("/organizations");

    const [, request] = fetchMock.mock.calls[0] as [string, RequestInit];
    const headers = new Headers(request.headers);
    expect(headers.get("X-Organization-ID")).toBe("52");
    expect(headers.has("X-Branch-ID")).toBe(false);
  });

  it("keeps public requests isolated from saved identity and tenant context", async () => {
    window.sessionStorage.setItem("onecore_access_token", "must-not-leak");
    window.sessionStorage.setItem("onecore_active_organization_id", "52");
    window.sessionStorage.setItem("onecore_active_branch_id", "branch-9");
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify([]), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    }));
    vi.stubGlobal("fetch", fetchMock);

    await expect(publicApiRequest("/catalog/products")).resolves.toEqual([]);

    expect(fetchMock).toHaveBeenCalledWith(
      "https://api.onecore.test/api/v1/catalog/products",
      expect.objectContaining({ credentials: "omit", cache: "no-store" }),
    );
    const [, request] = fetchMock.mock.calls[0] as [string, RequestInit];
    const headers = new Headers(request.headers);
    expect(headers.has("Authorization")).toBe(false);
    expect(headers.has("X-Organization-ID")).toBe(false);
    expect(headers.has("X-Branch-ID")).toBe(false);
  });

  it("uploads multipart files with auth and tenant context without overriding the boundary", async () => {
    window.sessionStorage.setItem("onecore_access_token", "user-session-token");
    window.sessionStorage.setItem("onecore_active_organization_id", "52");
    window.sessionStorage.setItem("onecore_active_branch_id", "branch-9");
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ id: 81 }), {
      status: 201,
      headers: { "Content-Type": "application/json" },
    }));
    vi.stubGlobal("fetch", fetchMock);
    const file = new File(["evidence"], "evidence.txt", { type: "text/plain" });

    await expect(apiUpload("/files", file, { category: "evidence" })).resolves.toEqual({ id: 81 });

    const [url, request] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("https://api.onecore.test/api/v1/files");
    const headers = new Headers(request.headers);
    expect(headers.get("Accept")).toBe("application/json");
    expect(headers.get("Authorization")).toBe("Bearer user-session-token");
    expect(headers.get("X-Organization-ID")).toBe("52");
    expect(headers.get("X-Branch-ID")).toBe("branch-9");
    expect(headers.has("Content-Type")).toBe(false);
    expect(request.body).toBeInstanceOf(FormData);
    expect((request.body as FormData).get("file")).toBe(file);
    expect((request.body as FormData).get("category")).toBe("evidence");
  });

  it("preserves structured API errors for the UI to display", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({
      detail: "Permission denied",
      code: "permission_denied",
    }), {
      status: 403,
      headers: { "Content-Type": "application/json" },
    })));

    try {
      await apiRequest("/finance/journals");
      throw new Error("Expected the API request to fail");
    } catch (error) {
      expect(error).toBeInstanceOf(ApiError);
      expect(error).toMatchObject({ message: "Permission denied", status: 403 });
      expect((error as ApiError).details).toEqual({
        detail: "Permission denied",
        code: "permission_denied",
      });
    }
  });

  it("fails explicitly when no API base URL is configured", async () => {
    vi.stubEnv("VITE_ONECORE_API_URL", "");
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    await expect(apiRequest("/auth/me")).rejects.toBeInstanceOf(ApiNotConfiguredError);
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
