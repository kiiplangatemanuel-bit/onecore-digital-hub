import { describe, expect, it } from "vitest";
import { ApiError, api, isApiConfigured } from "../lib/api";

describe("live OneCore API integration", () => {
  it("uses the configured API origin", () => {
    expect(isApiConfigured()).toBe(true);
  });

  it("reads health and readiness from the real FastAPI service", async () => {
    const status = await api.status();
    expect(status.overall).toBe("operational");
    expect(status.components).toEqual(
      expect.arrayContaining([
        expect.objectContaining({ name: "OneCore API", status: "operational" }),
        expect.objectContaining({ name: "Database and security readiness", status: "operational" }),
      ]),
    );
  });

  it("sends a versioned authenticated request and receives the API auth boundary", async () => {
    try {
      await api.me();
      throw new Error("Unauthenticated /auth/me unexpectedly succeeded");
    } catch (error) {
      expect(error).toBeInstanceOf(ApiError);
      expect([401, 403]).toContain((error as ApiError).status);
    }
  });
});
