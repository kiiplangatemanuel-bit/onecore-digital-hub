import { useQuery } from "@tanstack/react-query";
import { api, getAccessToken, getActiveOrganizationId, describeApiError } from "@/lib/api";

const moduleLabels: Record<string, string> = {
  crm: "CRM & Sales", billing: "Billing & Invoices", finance: "Finance & Accounting",
  hr: "HR & Payroll", inventory: "Inventory", procurement: "Procurement", pos: "Point of Sale",
  education: "University Management", school: "School Management", hospital: "Hospital Operations",
  pharmacy: "Pharmacy", laboratory: "Laboratory", sacco: "SACCO Operations",
  property: "Property Management", hotel: "Hotel Operations", restaurant: "Restaurant Operations",
  industry: "Industry Operations", documents: "Documents", developer: "Developer APIs",
  reports: "Reports & Analytics", workflows: "Approval Workflows", ai: "AI Assistant",
  "customer-admin": "Organization Administration", website: "Website & Digital Presence",
  permissions: "Permissions", support: "Support",
};

function moduleLabel(slug: string) {
  return moduleLabels[slug] ?? slug.split(/[-_]/).map((part) => part.charAt(0).toUpperCase() + part.slice(1)).join(" ");
}

export type WorkspaceModuleGroup = { id: string; label: string; modules: string[] };

export function groupWorkspaceModules(modules: string[]): WorkspaceModuleGroup[] {
  const values = [...new Set(modules.map((item) => item.trim().toLowerCase()))]
    .filter((item) => item && item !== "superadmin");
  const definitions = [
    { id: "platform", label: "OneCore Platform", keys: ["ai"] },
    { id: "finance-hr", label: "Finance · HR & Payroll", keys: ["finance", "hr"] },
    { id: "inventory-pos", label: "Inventory · POS", keys: ["inventory", "pos"] },
    { id: "school-healthcare", label: "School · Healthcare", keys: ["school", "hospital"] },
    { id: "sacco-procurement", label: "SACCO · Procurement", keys: ["sacco", "procurement"] },
  ];
  const assigned = new Set<string>();
  const groups = definitions.map((definition) => {
    const selected = definition.keys.filter((key) => values.includes(key));
    selected.forEach((key) => assigned.add(key));
    return { id: definition.id, label: definition.label, modules: selected };
  }).filter((group) => group.modules.length > 0);
  const additional = values.filter((key) => !assigned.has(key));
  if (additional.length) groups.push({ id: "additional", label: "Additional services", modules: additional });
  return groups;
}

export function WorkspaceSidebar() {
  const token = getAccessToken();
  const organizationId = getActiveOrganizationId();
  const access = useQuery({
    queryKey: ["workspace-access", organizationId],
    queryFn: api.workspaceAccess,
    enabled: !!token && !!organizationId,
    retry: false,
    staleTime: 30_000,
  });
  const catalog = useQuery({
    queryKey: ["workspace-module-catalog", organizationId],
    queryFn: api.workspaceModuleCatalog,
    enabled: !!token && !!organizationId && !access.isError,
    retry: false,
    staleTime: 60_000,
  });
  const entitledModules = [...new Set(access.data?.modules ?? [])]
    .filter((slug) => /^[a-z0-9][a-z0-9-]{0,63}$/.test(slug) && slug !== "platform-admin" && slug !== "superadmin")
    .sort((a, b) => moduleLabel(a).localeCompare(moduleLabel(b)));

  const solutionGroups = (catalog.data?.solutions ?? []).map((solution) => ({
    id: solution.key,
    label: solution.name,
    modules: solution.capabilities
      .filter((capability) => entitledModules.includes(capability.key) && capability.available)
      .map((capability) => ({
        key: capability.key,
        label: capability.name,
        href: capability.workspace_path || `/app/${capability.key}`,
      })),
  })).filter((group) => group.modules.length > 0);
  const catalogKeys = new Set(solutionGroups.flatMap((group) => group.modules.map((item) => item.key)));
  const additionalModules = entitledModules.filter((slug) => !catalogKeys.has(slug));
  const additionalGroups = groupWorkspaceModules(additionalModules).map((group) => ({
    id: group.id,
    label: group.label,
    modules: group.modules.map((key) => ({
      key,
      label: moduleLabel(key),
      href: key === "support" ? "/support" : key === "crm" ? "/app/crm" : key === "hr" ? "/app/hr-workforce" : key === "developer" ? "/developers/portal" : `/app/${key}`,
    })),
  }));
  const groups = catalog.isSuccess ? [...solutionGroups, ...additionalGroups] : groupWorkspaceModules(entitledModules).map((group) => ({
    id: group.id,
    label: group.label,
    modules: group.modules.map((key) => ({
      key,
      label: moduleLabel(key),
      href: key === "support" ? "/support" : key === "crm" ? "/app/crm" : key === "hr" ? "/app/hr-workforce" : key === "developer" ? "/developers/portal" : `/app/${key}`,
    })),
  }));

  return (
    <nav aria-label="Workspace navigation" className="workspace-sidebar min-w-0 rounded-2xl border border-slate-200 bg-[#0d1b32] p-2.5 text-slate-100 shadow-lg sm:p-3">
      <a href="/app" className="flex min-h-11 items-center rounded-xl bg-blue-600 px-3 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-blue-700">Workspace overview</a>
      {!organizationId ? (
        <p className="px-3 py-2 text-xs text-slate-400">Select an organization to load its assigned modules.</p>
      ) : access.isPending ? (
        <p className="px-3 py-2 text-xs text-muted-foreground">Loading assigned modules…</p>
      ) : access.isError ? (
        <p role="alert" className="px-3 py-2 text-xs text-destructive">{describeApiError(access.error)}</p>
      ) : (
        <div className="mt-2 space-y-2">
          {catalog.isPending && <p className="px-3 py-2 text-xs text-muted-foreground">Loading module catalogue…</p>}
          {groups.map((group) => (
            <details key={group.id} className="group overflow-hidden rounded-xl border border-white/10 bg-white/5">
              <summary className="flex min-h-11 cursor-pointer list-none items-center justify-between gap-2 rounded-xl px-3 py-2.5 text-sm font-semibold text-slate-100 transition-colors hover:bg-white/10 focus-visible:outline focus-visible:outline-2 focus-visible:outline-blue-400">
                <span>{group.label}</span>
                <span className="text-xs font-normal text-slate-400">{group.modules.length} available</span>
              </summary>
              <div className="grid gap-1 border-t border-white/10 p-2">
                {group.modules.map((item) => (
                  <a key={item.key} href={item.href} className="flex min-h-10 items-center rounded-lg px-3 py-2 text-sm font-medium text-slate-300 transition-colors hover:bg-white/10 hover:text-white focus-visible:outline focus-visible:outline-2 focus-visible:outline-blue-400">
                    {item.label}
                  </a>
                ))}
              </div>
            </details>
          ))}
          {!groups.length && <p className="px-2 py-2 text-xs text-slate-400">No modules are assigned to this organization.</p>}
        </div>
      )}
    </nav>
  );
}
