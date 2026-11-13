import { describe, expect, it } from "vitest";
import { ApiError, api, isApiConfigured } from "../lib/api";

const hasLiveApi = isApiConfigured();

describe("live OneCore API integration", () => {
  it.skipIf(!hasLiveApi)("reads health and readiness from the real FastAPI service", async () => {
    const status = await api.status();
    expect(status.overall).toBe("operational");
    expect(status.components).toEqual(
      expect.arrayContaining([
        expect.objectContaining({ name: "OneCore API", status: "operational" }),
        expect.objectContaining({ name: "Database and security readiness", status: "operational" }),
      ]),
    );
  });

  it.skipIf(!hasLiveApi)("sends a versioned request and receives the API authentication boundary", async () => {
    try {
      await api.me();
      throw new Error("Unauthenticated /auth/me unexpectedly succeeded");
    } catch (error) {
      expect(error).toBeInstanceOf(ApiError);
      expect([401, 403]).toContain((error as ApiError).status);
    }
  });
});
