import { useQuery } from "@tanstack/react-query";
import { api, getAccessToken, getActiveOrganizationId, describeApiError } from "@/lib/api";

const moduleLabels: Record<string, string> = {
  crm: "CRM & Sales",
  billing: "Billing & Invoices",
  finance: "Finance & Accounting",
  hr: "HR & Payroll",
  inventory: "Inventory",
  procurement: "Procurement",
  pos: "Point of Sale",
  education: "University Management",
  school: "School Management",
  hospital: "Hospital Operations",
  pharmacy: "Pharmacy",
  laboratory: "Laboratory",
  sacco: "SACCO Operations",
  property: "Property Management",
  hotel: "Hotel Operations",
  restaurant: "Restaurant Operations",
  industry: "Industry Operations",
  documents: "Documents",
  developer: "Developer APIs",
  reports: "Reports & Analytics",
  workflows: "Approval Workflows",
  ai: "AI Assistant",
  "customer-admin": "Organization Administration",
  website: "Website & Digital Presence",
  permissions: "Permissions",
  support: "Support",
};

function moduleLabel(slug: string) {
  return (
    moduleLabels[slug] ??
    slug
      .split(/[-_]/)
      .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
      .join(" ")
  );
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
  const entitledModules = [...new Set(access.data?.modules ?? [])]
    .filter((slug) => /^[a-z0-9][a-z0-9-]{0,63}$/.test(slug) && slug !== "platform-admin")
    .sort((a, b) => moduleLabel(a).localeCompare(moduleLabel(b)));

  return (
    <nav
      aria-label="Workspace navigation"
      className="rounded-2xl border border-border/80 bg-card/95 p-3 shadow-elevated"
    >
      <a
        href="/app"
        className="block rounded-xl px-3 py-3 text-sm font-semibold transition-colors hover:bg-muted"
      >
        Workspace overview
      </a>
      {!organizationId ? (
        <p className="px-3 py-2 text-xs text-muted-foreground">
          Select an organization to load its assigned modules.
        </p>
      ) : access.isPending ? (
        <p className="px-3 py-2 text-xs text-muted-foreground">Loading assigned modules…</p>
      ) : access.isError ? (
        <p role="alert" className="px-3 py-2 text-xs text-destructive">
          {describeApiError(access.error)}
        </p>
      ) : (
        <details className="group mt-2 overflow-hidden rounded-xl border border-border/80 bg-background/60">
          <summary className="flex cursor-pointer list-none items-center justify-between gap-2 rounded-xl px-3 py-3 text-sm font-semibold transition-colors hover:bg-muted focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary">
            <span>Assigned modules</span>
            <span className="text-xs font-normal text-muted-foreground">
              {entitledModules.length} available
            </span>
          </summary>
          <div className="grid gap-1 border-t p-2">
            {entitledModules.map((slug) => (
              <a
                key={slug}
                href={
                  slug === "support"
                    ? "/support"
                    : slug === "crm"
                      ? "/app/crm"
                      : slug === "hr"
                        ? "/app/hr-workforce"
                        : slug === "developer"
                          ? "/developers/portal"
                          : `/app/${slug}`
                }
                className="block rounded-lg px-3 py-2.5 text-sm font-medium text-muted-foreground transition-colors hover:bg-muted hover:text-foreground focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary"
              >
                {moduleLabel(slug)}
              </a>
            ))}
            {entitledModules.length === 0 && (
              <p className="px-2 py-2 text-xs text-muted-foreground">
                No modules are assigned to this organization.
              </p>
            )}
          </div>
        </details>
      )}
    </nav>
  );
}
