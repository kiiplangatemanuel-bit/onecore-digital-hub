import { describe, expect, it } from "vitest";
import { toggleAllBranches, toggleBranchScope } from "@/lib/branch-scope";

describe("deployed organization branch assignment controls", () => {
  it("supports multiple branch assignments in stable order", () => {
    expect(toggleBranchScope("branch-b", "branch-a", true)).toBe("branch-a,branch-b");
  });
  it("removes a single branch without disturbing the rest", () => {
    expect(toggleBranchScope("branch-a,branch-b", "branch-a", false)).toBe("branch-b");
  });
  it("does not create an empty branch scope from a checkbox change", () => {
    expect(toggleBranchScope("branch-a", "branch-a", false)).toBe("branch-a");
  });
  it("keeps organization-wide scope stable", () => {
    expect(toggleBranchScope("*", "branch-a", false)).toBe("*");
  });
  it("retains all-branch scope when no active branches exist", () => {
    expect(toggleAllBranches(false, [])).toBe("*");
    expect(toggleAllBranches(true, ["branch-a"])).toBe("*");
    expect(toggleAllBranches(false, ["branch-a", "branch-b"])).toBe("branch-a");
  });
});
