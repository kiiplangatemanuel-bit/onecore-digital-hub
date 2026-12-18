import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { apiDownload, apiDownloadCsv, ApiError, setAuthToken, setActiveOrganizationId, setActiveBranchId, resetAuthSessionForTest } from "./api";

describe("authenticated file downloads", () => {
  beforeEach(() => {
    vi.stubEnv("VITE_ONECORE_API_URL", "https://api.onecore.test");
    resetAuthSessionForTest(true);
    setAuthToken("employee-session-token");
    setActiveOrganizationId("51");
    setActiveBranchId("branch-7");
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
    resetAuthSessionForTest(true);
    window.sessionStorage.clear();
  });

  it("sends authenticated tenant and branch context and returns a PDF blob", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response("%PDF-1.4 test", {
      status: 200, headers: { "Content-Type": "application/pdf" },
    }));
    vi.stubGlobal("fetch", fetchMock);

    const blob = await apiDownload("/api/v1/hr/self-service/payslips/71.pdf");

    expect(blob.type).toBe("application/pdf");
    expect(fetchMock).toHaveBeenCalledWith(
      "https://api.onecore.test/api/v1/hr/self-service/payslips/71.pdf",
      expect.objectContaining({ cache: "no-store" }),
    );
    const [, request] = fetchMock.mock.calls[0] as [string, RequestInit];
    const headers = new Headers(request.headers);
    expect(headers.get("Accept")).toBe("application/pdf");
    expect(headers.get("Authorization")).toBe("Bearer employee-session-token");
    expect(headers.get("X-Organization-ID")).toBe("51");
    expect(headers.get("X-Branch-ID")).toBe("branch-7");
  });

  it("rejects unexpected response content types", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("not a PDF", {
      status: 200, headers: { "Content-Type": "text/html" },
    })));
    await expect(apiDownload("/api/v1/hr/self-service/payslips/71.pdf"))
      .rejects.toBeInstanceOf(ApiError);
  });
});


describe("authenticated CSV downloads", () => {
  beforeEach(() => {
    vi.stubEnv("VITE_ONECORE_API_URL", "https://api.onecore.test");
    resetAuthSessionForTest(true);
    setAuthToken("employee-session-token");
    setActiveOrganizationId("51");
    setActiveBranchId("branch-7");
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
    window.sessionStorage.clear();
    resetAuthSessionForTest(true);
  });

  it("sends authenticated tenant and branch context and returns a CSV blob", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response("supplier_id,name\\n1,Example Ltd\\n", {
      status: 200, headers: { "Content-Type": "text/csv; charset=utf-8" },
    }));
    vi.stubGlobal("fetch", fetchMock);

    const blob = await apiDownloadCsv("/api/v1/procurement/suppliers/export.csv");

    expect(blob.type).toContain("text/csv");
    expect(fetchMock).toHaveBeenCalledWith(
      "https://api.onecore.test/api/v1/procurement/suppliers/export.csv",
      expect.objectContaining({ cache: "no-store" }),
    );
    const [, request] = fetchMock.mock.calls[0] as [string, RequestInit];
    const headers = new Headers(request.headers);
    expect(headers.get("Accept")).toBe("text/csv");
    expect(headers.get("Authorization")).toBe("Bearer employee-session-token");
    expect(headers.get("X-Organization-ID")).toBe("51");
    expect(headers.get("X-Branch-ID")).toBe("branch-7");
  });

  it("rejects unexpected response content types", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("not a CSV", {
      status: 200, headers: { "Content-Type": "text/html" },
    })));
    await expect(apiDownloadCsv("/api/v1/procurement/suppliers/export.csv"))
      .rejects.toBeInstanceOf(ApiError);
  });
});
