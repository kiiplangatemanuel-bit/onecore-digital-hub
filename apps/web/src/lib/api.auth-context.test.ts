import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, setActiveOrganizationId } from "./api";

describe("authentication tenant context", () => {
  beforeEach(() => {
    vi.stubEnv("VITE_ONECORE_API_URL", "https://api.onecore.test");
    window.sessionStorage.clear();
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            mfa_required: true,
            challenge_token: "challenge-token",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
    window.sessionStorage.clear();
  });

  it("clears the previous organization's branch before password sign-in", async () => {
    window.sessionStorage.setItem("onecore_access_token", "old-account-token");
    window.sessionStorage.setItem("onecore_active_organization_id", "41");
    window.sessionStorage.setItem("onecore_active_branch_id", "branch-from-org-41");

    await api.login({
      email: "new.user@example.test",
      password: "correct-password",
      audience: "customer",
    });

    expect(window.sessionStorage.getItem("onecore_access_token")).toBeNull();
    expect(window.sessionStorage.getItem("onecore_active_organization_id")).toBeNull();
    expect(window.sessionStorage.getItem("onecore_active_branch_id")).toBeNull();
  });

  it("clears branch context when switching organizations", () => {
    window.sessionStorage.setItem("onecore_active_organization_id", "41");
    window.sessionStorage.setItem("onecore_active_branch_id", "branch-from-org-41");

    setActiveOrganizationId("72");

    expect(window.sessionStorage.getItem("onecore_active_organization_id")).toBe("72");
    expect(window.sessionStorage.getItem("onecore_active_branch_id")).toBeNull();
  });

  it("clears a stale branch even when no organization is currently selected", async () => {
    window.sessionStorage.setItem("onecore_active_branch_id", "orphaned-branch");

    await api.login({
      email: "new.user@example.test",
      password: "correct-password",
      audience: "customer",
    });

    expect(window.sessionStorage.getItem("onecore_active_branch_id")).toBeNull();
  });

  it("clears both organization and branch context on logout", () => {
    window.sessionStorage.setItem("onecore_access_token", "account-token");
    window.sessionStorage.setItem("onecore_active_organization_id", "41");
    window.sessionStorage.setItem("onecore_active_branch_id", "branch-from-org-41");

    api.logout();

    expect(window.sessionStorage.getItem("onecore_access_token")).toBeNull();
    expect(window.sessionStorage.getItem("onecore_active_organization_id")).toBeNull();
    expect(window.sessionStorage.getItem("onecore_active_branch_id")).toBeNull();
  });
});
