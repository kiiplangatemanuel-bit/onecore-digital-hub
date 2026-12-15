import { useQuery } from "@tanstack/react-query";
import { api, getAccessToken, getActiveOrganizationId, describeApiError } from "@/lib/api";

const moduleLabels: Record<string, string> = {
  crm: "CRM & Sales", billing: "Billing & Invoices", finance: "Finance & Accounting",
  hr: "HR & Payroll", inventory: "Inventory", procurement: "Procurement", pos: "Point of Sale",
  school: "Education Management", hospital: "Hospital Operations", pharmacy: "Pharmacy",
  laboratory: "Laboratory", sacco: "SACCO Operations", property: "Property Management",
  hotel: "Hotel Operations", restaurant: "Restaurant Operations", industry: "Industry Operations",
  documents: "Documents", developer: "Developer APIs", reports: "Reports & Analytics",
  workflows: "Approval Workflows", ai: "OneCore AI", "customer-admin": "Organization Administration",
  website: "Website & Digital Presence", permissions: "Permissions", support: "Support",
};

type ModuleGroup = { id: string; label: string; modules: string[] };
const legacyModuleGroups: ModuleGroup[] = [
  { id: "platform", label: "OneCore Platform", modules: ["customer-admin", "permissions", "ai"] },
  { id: "finance-people", label: "Finance · HR & Payroll", modules: ["finance", "billing", "hr"] },
  { id: "stock-sales", label: "Inventory · POS", modules: ["inventory", "pos"] },
  { id: "education-health", label: "School · Healthcare", modules: ["school", "hospital", "pharmacy", "laboratory"] },
  { id: "sacco-procurement", label: "SACCO · Procurement", modules: ["sacco", "procurement"] },
];

function moduleLabel(slug: string) {
  return moduleLabels[slug] ?? slug.split(/[-_]/).map(part => part.charAt(0).toUpperCase() + part.slice(1)).join(" ");
}

/** Backwards-compatible pure helper for consumers/tests that only have module keys. */
export function groupWorkspaceModules(modules: string[]) {
  const available = new Set(modules);
  const assigned = new Set<string>();
  const groups = legacyModuleGroups.map(group => {
    const items = group.modules.filter(slug => available.has(slug));
    items.forEach(slug => assigned.add(slug));
    return { ...group, modules: items };
  }).filter(group => group.modules.length > 0);
  const additional = [...available].filter(slug => !assigned.has(slug)).sort((a, b) => moduleLabel(a).localeCompare(moduleLabel(b)));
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
    enabled: !!token && !!organizationId && access.isSuccess,
    retry: false,
    staleTime: 30_000,
  });

  const solutionGroups = (catalog.data?.solutions ?? []).map(solution => ({
    id: solution.key,
    label: solution.name,
    capabilities: solution.capabilities.filter(capability => capability.available)
      .sort((a, b) => a.name.localeCompare(b.name)),
  })).filter(solution => solution.capabilities.length > 0);
  const catalogKeys = new Set((catalog.data?.groups ?? []).flatMap(group => group.modules.map(module => module.key)));
  const specialModules = [...new Set(access.data?.modules ?? [])]
    .filter(slug => /^[a-z0-9][a-z0-9-]{0,63}$/.test(slug) && slug !== "platform-admin" && !catalogKeys.has(slug));
  const additional = specialModules.sort((a, b) => moduleLabel(a).localeCompare(moduleLabel(b)));
  const visibleCount = solutionGroups.reduce((total, solution) => total + solution.capabilities.length, 0) + additional.length;

  return (
    <nav aria-label="OneCore workspace navigation" className="rounded-xl border bg-card p-3">
      <a href="/app" className="block rounded-lg px-3 py-2 text-sm font-semibold hover:bg-muted">Workspace overview</a>
      {!organizationId ? <p className="px-3 py-2 text-xs text-muted-foreground">Select an organization to load its assigned modules.</p> :
       access.isPending || catalog.isPending ? <p className="px-3 py-2 text-xs text-muted-foreground">Loading assigned modules…</p> :
       access.isError ? <p role="alert" className="px-3 py-2 text-xs text-destructive">{describeApiError(access.error)}</p> :
       catalog.isError ? <p role="alert" className="px-3 py-2 text-xs text-destructive">{describeApiError(catalog.error)}</p> :
       <div className="mt-2 grid gap-2">
         <p className="px-3 text-xs text-muted-foreground">{visibleCount} capabilities available across {solutionGroups.length} integrated solutions. Entitlements, organization activation and individual permissions are enforced separately.</p>
         {solutionGroups.map(solution => (
           <details key={solution.id} className="group rounded-lg border" open>
             <summary className="flex cursor-pointer list-none items-center justify-between gap-2 rounded-lg px-3 py-2.5 text-sm font-semibold hover:bg-muted focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary">
               <span>{solution.label}</span><span className="text-xs font-normal text-muted-foreground">{solution.capabilities.length}</span>
             </summary>
             <div className="grid gap-1 border-t p-2">
               {solution.capabilities.map(capability => (
                 <a key={capability.key} href={capability.workspace_path}
                   title={capability.description}
                   className="block rounded-lg px-3 py-2 text-sm font-medium hover:bg-muted focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary">
                   {capability.name}
                 </a>
               ))}
             </div>
           </details>
         ))}
         {additional.length > 0 && <details className="group rounded-lg border" open>
           <summary className="flex cursor-pointer list-none items-center justify-between gap-2 rounded-lg px-3 py-2.5 text-sm font-semibold hover:bg-muted">
             <span>Shared organisation services</span><span className="text-xs font-normal text-muted-foreground">{additional.length}</span>
           </summary>
           <div className="grid gap-1 border-t p-2">
             {additional.map(slug => <a key={slug} href={slug === "support" ? "/support" : `/app/${slug}`} className="block rounded-lg px-3 py-2 text-sm font-medium hover:bg-muted">{moduleLabel(slug)}</a>)}
           </div>
         </details>}
         {visibleCount === 0 && <p className="px-2 py-2 text-xs text-muted-foreground">No modules are currently available to your account.</p>}
       </div>}
    </nav>
  );
}
