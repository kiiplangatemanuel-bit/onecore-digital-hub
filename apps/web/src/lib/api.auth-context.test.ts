import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  api,
  getActiveBranchId,
  getActiveOrganizationId,
  getAuthToken,
  resetAuthSessionForTest,
  setActiveBranchId,
  setActiveOrganizationId,
  setAuthToken,
} from "./api";

describe("authentication tenant context", () => {
  beforeEach(() => {
    vi.stubEnv("VITE_ONECORE_API_URL", "https://api.onecore.test");
    resetAuthSessionForTest();
    vi.stubGlobal(
      "fetch",
      vi.fn()
        .mockResolvedValueOnce(new Response(JSON.stringify({ status: "ready" }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }))
        .mockResolvedValue(new Response(JSON.stringify({
          mfa_required: true,
          challenge_token: "challenge-token",
        }), { status: 200, headers: { "Content-Type": "application/json" } })),
    );
  });

  afterEach(() => {
    resetAuthSessionForTest();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
  });

  it("clears the previous organization's branch before password sign-in", async () => {
    setAuthToken("old-account-token");
    setActiveOrganizationId("41");
    setActiveBranchId("branch-from-org-41");

    await api.login({
      email: "new.user@example.test",
      password: "correct-password",
      audience: "customer",
    });

    expect(getAuthToken()).toBeNull();
    expect(getActiveOrganizationId()).toBeNull();
    expect(getActiveBranchId()).toBeNull();
  });

  it("clears branch context when switching organizations", () => {
    setActiveOrganizationId("41");
    setActiveBranchId("branch-from-org-41");

    setActiveOrganizationId("72");

    expect(getActiveOrganizationId()).toBe("72");
    expect(getActiveBranchId()).toBeNull();
  });

  it("clears a stale branch even when no organization is currently selected", async () => {
    setActiveBranchId("orphaned-branch");

    await api.login({
      email: "new.user@example.test",
      password: "correct-password",
      audience: "customer",
    });

    expect(getActiveBranchId()).toBeNull();
  });

  it("clears both organization and branch context on logout", async () => {
    setAuthToken("account-token");
    setActiveOrganizationId("41");
    setActiveBranchId("branch-from-org-41");

    await api.logout();

    expect(getAuthToken()).toBeNull();
    expect(getActiveOrganizationId()).toBeNull();
    expect(getActiveBranchId()).toBeNull();
  });
});
