export function toggleBranchScope(currentScope: string, branchId: string, checked: boolean): string {
  if (currentScope === "*") return "*";
  const ids = new Set(currentScope.split(",").map(value => value.trim()).filter(Boolean));
  if (checked) ids.add(branchId); else ids.delete(branchId);
  return ids.size ? [...ids].sort().join(",") : currentScope;
}

export function toggleAllBranches(checked: boolean, activeBranchIds: string[]): string {
  return checked || activeBranchIds.length === 0 ? "*" : activeBranchIds[0];
}

// Preserve the organization-admin helper names used by the customer-admin route.
export {
  toggleBranchScope as toggleMemberBranchScope,
  toggleAllBranches as toggleAllMemberBranches,
};
