import { describe, expect, it } from "vitest";
import { getWorkspaceDashboardState } from "../routes/app";

describe("workspace dashboard state", () => {
  it("does not show an endless loading state when no organization is selected", () => {
    expect(getWorkspaceDashboardState("", true, false)).toBe("organization_required");
  });

  it("shows loading only after an organization is selected", () => {
    expect(getWorkspaceDashboardState("42", true, false)).toBe("loading");
  });

  it("surfaces dashboard request failures", () => {
    expect(getWorkspaceDashboardState("42", false, true)).toBe("error");
  });

  it("renders dashboard data after a successful request", () => {
    expect(getWorkspaceDashboardState("42", false, false)).toBe("ready");
  });

  it("does not load a dashboard for a stale or unauthorized organization selection", () => {
    expect(getWorkspaceDashboardState("999", false, false, false)).toBe("organization_required");
  });
});
