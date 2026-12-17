import { describe, expect, it } from "vitest";
import { toggleAllMemberBranches, toggleMemberBranchScope } from "@/lib/branch-scope";

describe("organization member branch scope", () => {
  it("selects and canonicalizes multiple active branch identifiers", () => {
    expect(toggleMemberBranchScope("branch-b", "branch-a", true)).toBe("branch-a,branch-b");
  });

  it("removes one branch without removing other assigned branches", () => {
    expect(toggleMemberBranchScope("branch-a,branch-b", "branch-a", false)).toBe("branch-b");
  });

  it("does not allow a checkbox toggle to leave a member with no branches", () => {
    expect(toggleMemberBranchScope("branch-a", "branch-a", false)).toBe("branch-a");
  });

  it("preserves the all-branches scope while the all-branches option is active", () => {
    expect(toggleMemberBranchScope("*", "branch-a", false)).toBe("*");
  });

  it("switches between organization-wide and the first active branch scope", () => {
    expect(toggleAllMemberBranches(true, ["branch-a", "branch-b"])).toBe("*");
    expect(toggleAllMemberBranches(false, ["branch-a", "branch-b"])).toBe("branch-a");
    expect(toggleAllMemberBranches(false, [])).toBe("*");
  });
});
