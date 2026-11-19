import { describe, expect, it } from "vitest";
import { ApiError } from "@/lib/api";
import { buildAiTenantHeaders } from "@/lib/ai-api";

describe("OneCore AI tenant request context", () => {
  it("sends bearer authentication and the selected organization header", () => {
    expect(buildAiTenantHeaders("access-token", "5")).toEqual({
      Accept: "application/json",
      Authorization: "Bearer access-token",
      "X-Organization-ID": "5",
    });
  });

  it("fails locally when no organization is selected", () => {
    expect(() => buildAiTenantHeaders("access-token", null)).toThrow(ApiError);
    expect(() => buildAiTenantHeaders("access-token", null)).toThrow(/select Nexus Digital/i);
  });

  it("rejects non-numeric organization identifiers rather than guessing", () => {
    expect(() => buildAiTenantHeaders("access-token", "nexus-digital")).toThrow(ApiError);
  });

  it("requires authentication before constructing an AI tenant request", () => {
    expect(() => buildAiTenantHeaders(null, "5")).toThrow(ApiError);
  });
});
