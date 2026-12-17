import { describe, expect, it } from "vitest";
import { resolveOneCoreAiSurface } from "@/components/workspace/OneCoreAIFloatingAssistant";

describe("OneCore AI route and role boundaries", () => {
  it("keeps public information routes available to visitors", () => {
    expect(resolveOneCoreAiSurface("/", false)).toBe("public");
    expect(resolveOneCoreAiSurface("/support", false)).toBe("public");
    expect(resolveOneCoreAiSurface("/developers", false)).toBe("public");
  });

  it("does not overlay login, registration, verification or MFA screens", () => {
    for (const path of [
      "/login",
      "/register",
      "/admin/login",
      "/developers/login",
      "/developers/register",
      "/verify-email",
      "/forgot-password",
      "/reset-password",
      "/mfa",
    ]) {
      expect(resolveOneCoreAiSurface(path, true, "root_superadmin")).toBe("hidden");
    }
  });

  it("requires an authenticated session for the organisation workspace", () => {
    expect(resolveOneCoreAiSurface("/app", false)).toBe("hidden");
    expect(resolveOneCoreAiSurface("/app/ai", true)).toBe("organization");
  });

  it("exposes platform administration AI only to the root Superadmin", () => {
    expect(resolveOneCoreAiSurface("/admin", false, "root_superadmin")).toBe("hidden");
    expect(resolveOneCoreAiSurface("/admin", true, "platform_admin")).toBe("hidden");
    expect(resolveOneCoreAiSurface("/superadmin", true, "root_superadmin")).toBe("platform-admin");
  });
});
