import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, api, describeApiError, type PublicMaintenanceNotice, type PublicPortalRecord } from "./api";

describe("public API content client", () => {
  beforeEach(() => {
    vi.stubEnv("VITE_ONECORE_API_URL", "https://api.onecore.test");
    vi.stubGlobal("fetch", vi.fn());
  });

  afterEach(() => {
    window.sessionStorage.clear();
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

  it("retrieves guest support tickets with the private token and no tenant credentials", async () => {
    const ticket = { ticket_number: "OCS-123456789ABC", subject: "Help", category: "general", status: "open", priority: "normal", contact_name: "Visitor", contact_email: "visitor@example.test", created_at: "2026-11-16T09:00:00Z", updated_at: "2026-11-16T09:00:00Z", messages: [] };
    vi.mocked(fetch).mockResolvedValueOnce(new Response(JSON.stringify(ticket), { status: 200 }));
    await expect(api.getPublicSupportTicket(ticket.ticket_number, "x".repeat(48))).resolves.toEqual(ticket);
    const [url, init] = vi.mocked(fetch).mock.calls[0] as [string, RequestInit];
    expect(url).toBe("https://api.onecore.test/api/v1/support/public/tickets/OCS-123456789ABC");
    const headers = new Headers(init.headers);
    expect(headers.get("X-Support-Access-Token")).toBe("x".repeat(48));
    expect(headers.has("Authorization")).toBe(false);
    expect(headers.has("X-Organization-ID")).toBe(false);
  });

  it("loads the public maintenance feed without authentication or tenant context", async () => {
    const maintenance = [{
      id: 8,
      title: "Planned service work",
      description: "A brief announcement.",
      mode: "announcement_only",
      status: "active",
      services: ["Portal"],
      timezone: "Africa/Nairobi",
      starts_at: "2026-11-20T08:00:00Z",
      ends_at: "2026-11-22T08:00:00Z",
      version: "2026-11-20T07:59:00+00:00",
    }];
    vi.mocked(fetch).mockResolvedValueOnce(new Response(JSON.stringify(maintenance), { status: 200 }));
    await expect(api.listPublicMaintenanceNotices()).resolves.toEqual(maintenance);
    const [url, init] = vi.mocked(fetch).mock.calls[0] as [string, RequestInit];
    expect(url).toBe("https://api.onecore.test/api/v1/admin/platform/public-maintenance-notices");
    expect(init.credentials).toBe("omit");
    const headers = new Headers(init.headers);
    expect(headers.has("Authorization")).toBe(false);
    expect(headers.has("X-Organization-ID")).toBe(false);
  });

  it("persists authenticated maintenance acknowledgements through the user-scoped API", async () => {
    window.sessionStorage.setItem("onecore_access_token", "signed-in-user-token");
    const acknowledgement = {
      notice_id: 8,
      version: "2026-11-20T07:59:00+00:00",
      acknowledged: true,
    };
    vi.mocked(fetch).mockResolvedValueOnce(
      new Response(JSON.stringify(acknowledgement), { status: 200 }),
    );
    await expect(
      api.acknowledgeMaintenanceNotice(8, acknowledgement.version),
    ).resolves.toEqual(acknowledgement);
    const [url, init] = vi.mocked(fetch).mock.calls[0] as [string, RequestInit];
    expect(url).toBe(
      "https://api.onecore.test/api/v1/admin/platform/maintenance-windows/8/acknowledge",
    );
    expect(init.method).toBe("POST");
    expect(JSON.parse(String(init.body))).toEqual({ version: acknowledgement.version });
    expect(new Headers(init.headers).get("Authorization")).toBe(
      "Bearer signed-in-user-token",
    );
  });

  it("loads only well-formed acknowledgement versions for the signed-in user", async () => {
    window.sessionStorage.setItem("onecore_access_token", "signed-in-user-token");
    const acknowledgements = [{ notice_id: 8, version: "2026-11-20T07:59:00+00:00" }];
    vi.mocked(fetch).mockResolvedValueOnce(
      new Response(JSON.stringify(acknowledgements), { status: 200 }),
    );
    await expect(api.listMyMaintenanceNoticeAcknowledgements()).resolves.toEqual(acknowledgements);
    const [url, init] = vi.mocked(fetch).mock.calls[0] as [string, RequestInit];
    expect(url).toBe(
      "https://api.onecore.test/api/v1/admin/platform/maintenance-notice-acknowledgements",
    );
    expect(new Headers(init.headers).get("Authorization")).toBe(
      "Bearer signed-in-user-token",
    );
  });

  it("rejects malformed maintenance-feed response bodies rather than treating them as empty", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(new Response(JSON.stringify({ notices: [] }), { status: 200 }));
    await expect(api.listPublicMaintenanceNotices()).rejects.toMatchObject<ApiError>({
      status: 502,
      message: "The OneCore service returned an invalid maintenance notice response.",
    });
  });

  it("rejects duplicate maintenance notice IDs from the public feed", async () => {
    const notice = {
      id: 8,
      title: "Planned service work",
      description: "A brief announcement.",
      mode: "announcement_only",
      status: "active",
      services: ["Portal"],
      timezone: "Africa/Nairobi",
      starts_at: "2026-11-20T08:00:00Z",
      ends_at: "2026-11-22T08:00:00Z",
      version: "2026-11-20T07:59:00+00:00",
    };
    vi.mocked(fetch).mockResolvedValueOnce(
      new Response(JSON.stringify([notice, notice]), { status: 200 }),
    );
    await expect(api.listPublicMaintenanceNotices()).rejects.toMatchObject<ApiError>({
      status: 502,
      message: "The OneCore service returned an invalid maintenance notice response.",
    });
  });

  it("sends guest replies with the support token and JSON body", async () => {
    const ticket = { ticket_number: "OCS-123456789ABC", subject: "Help", category: "general", status: "open", priority: "normal", contact_name: "Visitor", contact_email: "visitor@example.test", created_at: "2026-11-16T09:00:00Z", updated_at: "2026-11-16T09:05:00Z", messages: [] };
    vi.mocked(fetch).mockResolvedValueOnce(new Response(JSON.stringify(ticket), { status: 201 }));
    await expect(api.replyPublicSupportTicket(ticket.ticket_number, "y".repeat(48), "Please help")).resolves.toEqual(ticket);
    const [url, init] = vi.mocked(fetch).mock.calls[0] as [string, RequestInit];
    expect(url).toBe("https://api.onecore.test/api/v1/support/public/tickets/OCS-123456789ABC/messages");
    expect(init.method).toBe("POST");
    expect(JSON.parse(String(init.body))).toEqual({ body: "Please help" });
    const headers = new Headers(init.headers);
    expect(headers.get("X-Support-Access-Token")).toBe("y".repeat(48));
    expect(headers.has("Authorization")).toBe(false);
    expect(headers.has("X-Organization-ID")).toBe(false);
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

  it("retrieves public maintenance notices without credentials and validates their shape", async () => {
    const notice: PublicMaintenanceNotice = {
      id: 8,
      title: "Platform maintenance",
      description: "Scheduled maintenance.",
      mode: "announcement_only",
      status: "active",
      services: ["Portal"],
      timezone: "Africa/Nairobi",
      starts_at: "2026-11-20T08:00:00Z",
      ends_at: "2026-11-20T09:00:00Z",
      version: "2026-11-19T10:00:00Z",
    };
    vi.mocked(fetch).mockResolvedValueOnce(new Response(JSON.stringify([notice]), { status: 200 }));
    await expect(api.listPublicMaintenanceNotices()).resolves.toEqual([notice]);
    const [url, init] = vi.mocked(fetch).mock.calls[0] as [string, RequestInit];
    expect(url).toBe("https://api.onecore.test/api/v1/admin/platform/public-maintenance-notices");
    expect(init.credentials).toBe("omit");
    expect(new Headers(init.headers).has("Authorization")).toBe(false);
  });

  it("rejects malformed maintenance responses instead of treating them as no notices", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(new Response(JSON.stringify([{ id: 1, title: "Missing fields" }]), { status: 200 }));
    await expect(api.listPublicMaintenanceNotices()).rejects.toMatchObject<ApiError>({
      status: 502,
      message: "The OneCore service returned an invalid maintenance notice response.",
    });
  });

  it("surfaces public maintenance endpoint failures", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(new Response(JSON.stringify({ detail: "Unavailable" }), { status: 503 }));
    await expect(api.listPublicMaintenanceNotices()).rejects.toMatchObject<ApiError>({ status: 503 });
  });

  it("creates a guest support request without leaking signed-in tenant headers", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(new Response(JSON.stringify({
      ticket_number: "OCS-123456789ABC", status: "open", access_token: "z".repeat(48),
    }), { status: 201 }));
    await expect(api.createSupportRequest({
      name: "Visitor", email: "visitor@example.test", topic: "Technical issue", message: "The public portal is not loading.",
    })).resolves.toMatchObject({ ticket_number: "OCS-123456789ABC", status: "open" });
    const [url, init] = vi.mocked(fetch).mock.calls[0] as [string, RequestInit];
    expect(url).toBe("https://api.onecore.test/api/v1/support/public/tickets");
    expect(init.method).toBe("POST");
    expect(init.credentials).toBe("omit");
    const headers = new Headers(init.headers);
    expect(headers.has("Authorization")).toBe(false);
    expect(headers.has("X-Organization-ID")).toBe(false);
    expect(headers.has("X-Branch-ID")).toBe(false);
    expect(JSON.parse(String(init.body))).toMatchObject({
      subject: "Technical issue", category: "technical", contact_email: "visitor@example.test",
    });
  });

});