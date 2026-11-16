import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, api, describeApiError, type PublicPortalRecord } from "./api";

describe("public API content client", () => {
  beforeEach(() => {
    vi.stubEnv("VITE_ONECORE_API_URL", "https://api.onecore.test");
    vi.stubGlobal("fetch", vi.fn());
  });

  afterEach(() => {
    vi.unstubAllEnvs();
    vi.unstubAllGlobals();
  });

  it("loads only the requested public portal resource from the public endpoint", async () => {
    const record: PublicPortalRecord = {
      id: 17,
      portal: "events",
      record_type: "event",
      payload: { title: "Public briefing" },
      status: "published",
      created_at: "2026-11-01T10:00:00Z",
      updated_at: "2026-11-02T10:00:00Z",
    };
    vi.mocked(fetch).mockResolvedValueOnce(new Response(JSON.stringify([record]), { status: 200 }));
    await expect(api.listPublicPortalContent("events", "event")).resolves.toEqual([record]);
    expect(fetch).toHaveBeenCalledWith(
      "https://api.onecore.test/api/v1/portals/events/public/event",
      expect.objectContaining({ headers: { Accept: "application/json" }, cache: "no-store" }),
    );
  });

  it("loads the dedicated public product catalogue without sending tenant credentials", async () => {
    const products = [{ slug: "finance", name: "Finance", description: "Public summary", category: "business", version: "1.0.0", features: ["Reconciliation"], url: "" }];
    vi.mocked(fetch).mockResolvedValueOnce(new Response(JSON.stringify(products), { status: 200 }));
    await expect(api.listPublicProducts()).resolves.toEqual(products);
    expect(fetch).toHaveBeenCalledWith(
      "https://api.onecore.test/api/v1/catalog/products",
      expect.objectContaining({ headers: { Accept: "application/json" }, cache: "no-store" }),
    );
    const request = vi.mocked(fetch).mock.calls[0]?.[1] as RequestInit;
    expect(new Headers(request.headers).has("Authorization")).toBe(false);
    expect(new Headers(request.headers).has("X-Organization-ID")).toBe(false);
  });

  it("surfaces backend failures as typed API errors for retry/error UI", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(new Response(JSON.stringify({ detail: "Catalogue unavailable" }), { status: 503 }));
    await expect(api.listPublicProducts()).rejects.toMatchObject<ApiError>({ status: 503, message: "Catalogue unavailable" });
    expect(describeApiError(new ApiError("Catalogue unavailable", 503))).toBe("Catalogue unavailable");
  });

  it("passes query cancellation through to the public content request", async () => {
    const controller = new AbortController();
    vi.mocked(fetch).mockResolvedValueOnce(new Response("[]", { status: 200 }));
    await api.listPublicPortalContent("docs", "guide", controller.signal);
    expect((vi.mocked(fetch).mock.calls[0]?.[1] as RequestInit).signal).toBe(controller.signal);
  });
});
