import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { apiDownload, apiDownloadCsv, ApiError } from "./api";

describe("authenticated file downloads", () => {
  beforeEach(() => {
    vi.stubEnv("VITE_ONECORE_API_URL", "https://api.onecore.test");
    window.sessionStorage.clear();
    window.sessionStorage.setItem("onecore_access_token", "employee-session-token");
    window.sessionStorage.setItem("onecore_active_organization_id", "51");
    window.sessionStorage.setItem("onecore_active_branch_id", "branch-7");
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
    window.sessionStorage.clear();
  });

  it("sends authenticated tenant and branch context and returns a PDF blob", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response("%PDF-1.4 test", {
        status: 200,
        headers: { "Content-Type": "application/pdf" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    const blob = await apiDownload("/api/v1/hr/self-service/payslips/71.pdf");

    expect(blob.type).toBe("application/pdf");
    expect(fetchMock).toHaveBeenCalledWith(
      "https://api.onecore.test/api/v1/hr/self-service/payslips/71.pdf",
      expect.objectContaining({
        cache: "no-store",
        headers: {
          Accept: "application/pdf",
          Authorization: "Bearer employee-session-token",
          "X-Organization-ID": "51",
          "X-Branch-ID": "branch-7",
        },
      }),
    );
  });

  it("rejects unexpected response content types", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response("not a PDF", {
          status: 200,
          headers: { "Content-Type": "text/html" },
        }),
      ),
    );
    await expect(apiDownload("/api/v1/hr/self-service/payslips/71.pdf")).rejects.toBeInstanceOf(
      ApiError,
    );
  });
});

describe("authenticated CSV downloads", () => {
  beforeEach(() => {
    vi.stubEnv("VITE_ONECORE_API_URL", "https://api.onecore.test");
    window.sessionStorage.clear();
    window.sessionStorage.setItem("onecore_access_token", "employee-session-token");
    window.sessionStorage.setItem("onecore_active_organization_id", "51");
    window.sessionStorage.setItem("onecore_active_branch_id", "branch-7");
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
    window.sessionStorage.clear();
  });

  it("sends authenticated tenant and branch context and returns a CSV blob", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response("supplier_id,name\\n1,Example Ltd\\n", {
        status: 200,
        headers: { "Content-Type": "text/csv; charset=utf-8" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    const blob = await apiDownloadCsv("/api/v1/procurement/suppliers/export.csv");

    expect(blob.type).toContain("text/csv");
    expect(fetchMock).toHaveBeenCalledWith(
      "https://api.onecore.test/api/v1/procurement/suppliers/export.csv",
      expect.objectContaining({
        cache: "no-store",
        headers: {
          Accept: "text/csv",
          Authorization: "Bearer employee-session-token",
          "X-Organization-ID": "51",
          "X-Branch-ID": "branch-7",
        },
      }),
    );
  });

  it("rejects unexpected response content types", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response("not a CSV", {
          status: 200,
          headers: { "Content-Type": "text/html" },
        }),
      ),
    );
    await expect(apiDownloadCsv("/api/v1/procurement/suppliers/export.csv")).rejects.toBeInstanceOf(
      ApiError,
    );
  });
});
