/** Canonical helpers for the organization staff branch-scope editor. */
export function toggleMemberBranchScope(
  currentScope: string,
  branchId: string,
  checked: boolean,
): string {
  if (currentScope === "*") return "*";
  const ids = new Set(currentScope.split(",").map((value) => value.trim()).filter(Boolean));
  if (checked) ids.add(branchId);
  else ids.delete(branchId);
  // Never submit an empty branch scope from an ordinary checkbox toggle.
  // Keep the previous valid selection until another branch is selected.
  return ids.size ? [...ids].sort().join(",") : currentScope;
}

export function toggleAllMemberBranches(checked: boolean, activeBranchIds: string[]): string {
  if (checked) return "*";
  return activeBranchIds[0] ?? "";
}
