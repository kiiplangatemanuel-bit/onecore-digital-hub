import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "@tanstack/react-router";
import { Activity, AlertTriangle, Building2, RefreshCw, ShieldCheck, Users } from "lucide-react";
import {
  ApiError,
  ApiNotConfiguredError,
  api,
  apiRequest,
  setActiveOrganizationId,
  useAuthSession,
} from "@/lib/api";
import type { CurrentUser } from "@/lib/api";
import { SuperadminWorkspaceShell } from "@/components/superadmin/SuperadminWorkspaceShell";
import { SuperadminDashboardOverview } from "@/components/superadmin/SuperadminDashboardOverview";
import {
  AuditPanel,
  RolesPanel,
  UsersPanel,
} from "@/components/superadmin/SuperadminManagement";
import { SupportInbox } from "@/components/superadmin/SupportInbox";
import { PublicWebsitePanel } from "@/components/superadmin/PublicWebsitePanel";
import { HomepageMediaPanel } from "@/components/superadmin/HomepageMediaPanel";
import { PublicAppearancePanel } from "@/components/superadmin/PublicAppearancePanel";
import { OneCoreDesignStudio } from "@/components/superadmin/OneCoreDesignStudio";
import { ReviewModerationPanel } from "@/components/superadmin/ReviewModerationPanel";
import { ProductClientCentrePanel } from "@/components/superadmin/ProductClientCentrePanel";
import { PlatformContactProfilePanel } from "@/components/superadmin/PlatformContactProfilePanel";
import { SuperadminDocumentsPanel } from "@/components/superadmin/SuperadminDocumentsPanel";
import { RecruitmentPanel } from "@/components/superadmin/RecruitmentPanel";
import { AssignedDeliveriesPanel } from "@/components/superadmin/AssignedDeliveriesPanel";
import { CatalogControls } from "@/components/superadmin/CatalogControls";
import { StaffInvitationsPanel } from "@/components/superadmin/StaffInvitationsPanel";
import { SolutionGroupsPanel } from "@/components/superadmin/SolutionGroupsPanel";
import { IntegrationRegistryPanel } from "@/components/integrations/IntegrationRegistryPanels";
import { PlatformSubscriptionsPanel, PlatformMaintenancePanel, PlatformIncidentsPanel, PlatformReleasePanel } from "@/components/superadmin/PlatformOperationsPanels";

type PermissionSnapshot = { platform_role: string; permissions: string[]; root: boolean };
type MfaSnapshot = {
  enabled: boolean;
  setup_pending: boolean;
  recovery_codes_remaining: number;
  session_management_available: boolean;
};
type Overview = {
  users?: number;
  active_users?: number;
  inactive_users?: number;
  organizations?: number;
  active_organizations?: number;
  memberships?: number;
  enabled_modules?: number;
  total_modules?: number;
  total_products?: number;
  recent_audit_events?: number;
  system_services?: Array<{ service: string; status: string; detail: string }>;
  [key: string]: unknown;
};
type Tab = { id: string; label: string; permission: string; endpoint: string };
export const SUPERADMIN_TABS: Tab[] = [
  { id: "overview", label: "Overview", permission: "dashboard.read", endpoint: "/admin/platform/overview" },
  { id: "productCentre", label: "Solutions & products", permission: "internal_clients.read", endpoint: "/admin/internal-delivery?kind=client" },
  { id: "myDeliveries", label: "Assigned deliveries", permission: "internal_deliveries.assigned.read", endpoint: "" },
  { id: "companyProfile", label: "Company profile", permission: "global_config.read", endpoint: "/admin/platform/global-config" },
  { id: "documents", label: "Official documents", permission: "legal_documents.manage", endpoint: "" },
  { id: "recruitment", label: "Recruitment & vacancies", permission: "careers.read", endpoint: "" },
  { id: "website", label: "Public website", permission: "notices.read", endpoint: "/admin/public-site/content" },
  { id: "users", label: "Staff accounts", permission: "identity.users.read", endpoint: "/admin/platform/users" },
  { id: "roles", label: "Roles & permissions", permission: "identity.roles.read", endpoint: "/admin/platform/roles" },
  { id: "subscriptions", label: "Subscriptions", permission: "subscriptions.read", endpoint: "/admin/platform/subscriptions" },
  { id: "integrations", label: "Integrations", permission: "integrations.read", endpoint: "/admin/platform/integrations/catalog" },
  { id: "productReleases", label: "Product releases", permission: "products.read", endpoint: "/admin/platform/products" },
  { id: "moduleReleases", label: "Module releases", permission: "modules.read", endpoint: "/admin/platform/modules" },
  { id: "maintenance", label: "Maintenance windows", permission: "maintenance.read", endpoint: "/admin/platform/maintenance-windows" },
  { id: "security", label: "Security & MFA", permission: "security.read", endpoint: "/admin/platform/security/overview" },
  { id: "support", label: "Support queue", permission: "support.read", endpoint: "/support/admin/tickets" },
  { id: "audit", label: "Audit trail", permission: "audit.read", endpoint: "/admin/platform/audit" },
  { id: "operations", label: "Incidents & operations", permission: "incidents.read", endpoint: "/admin/platform/incidents" },
];

const PLATFORM_ROLES = new Set([
  "root_superadmin",
  "platform_admin",
  "ceo",
  "security_admin",
  "cms_admin",
  "support_admin",
  "developer_api_admin",
  "maintenance_admin",
  "incident_commander",
  "release_manager",
  "analytics_admin",
  "recruitment_admin",
  "product_developer",
  "client_delivery_manager",
]);
export function isPlatformAdministratorRole(role: unknown): boolean {
  return typeof role === "string" && PLATFORM_ROLES.has(role.trim().toLowerCase());
}

export function isRootSuperadminRole(role: unknown): boolean {
  return typeof role === "string" && role.trim().toLowerCase() === "root_superadmin";
}
export function visibleSuperadminTabs(permissions: string[]): Tab[] {
  const effective = new Set(permissions);
  return SUPERADMIN_TABS.filter((tab) => effective.has("*") || effective.has(tab.permission));
}
export function canManagePlatformArea(permissions: string[], permission: string): boolean {
  return permissions.includes("*") || permissions.includes(permission);
}

export function preferredSuperadminTab(role: string, allowedTabs: Tab[]): string | undefined {
  const normalizedRole = role.trim().toLowerCase();
  const roleLandingTabs: Record<string, string> = {
    root_superadmin: "overview",
    platform_admin: "overview",
    ceo: "overview",
    product_developer: "myDeliveries",
    client_delivery_manager: "productCentre",
    recruitment_admin: "recruitment",
    cms_admin: "website",
    support_admin: "support",
    security_admin: "security",
    developer_api_admin: "integrations",
    maintenance_admin: "maintenance",
    incident_commander: "operations",
    release_manager: "moduleReleases",
    analytics_admin: "overview",
  };
  const preferred = roleLandingTabs[normalizedRole] ?? "overview";
  return allowedTabs.find((tab) => tab.id === preferred)?.id ?? allowedTabs[0]?.id;
}

export function getWorkspaceIdentity(role: string): { title: string; description: string } {
  const identities: Record<string, { title: string; description: string }> = {
    root_superadmin: {
      title: "Root Superadmin Control Centre",
      description: "Platform authority, staff governance, security and complete operational oversight.",
    },
    platform_admin: {
      title: "Superadmin Control Centre",
      description: "Manage OneCore platform operations, staff access, services and governance.",
    },
    ceo: {
      title: "CEO Executive Workspace",
      description: "Executive operations, company publishing, recruitment and official documents.",
    },
    product_developer: {
      title: "Staff Delivery Workspace",
      description: "Your assigned client product deliveries, milestones and release evidence.",
    },
    client_delivery_manager: {
      title: "Client Delivery Workspace",
      description: "Manage manually recorded clients, submitted quotations, product catalogue and assignments.",
    },
    recruitment_admin: {
      title: "Recruitment Workspace",
      description: "Manage vacancies, applications, candidate reviews and recruitment activity.",
    },
    cms_admin: {
      title: "Website Publishing Workspace",
      description: "Manage OneCore public pages, notices, media and published company information.",
    },
    support_admin: {
      title: "Support Operations Workspace",
      description: "Coordinate support requests, responses and service follow-up.",
    },
    security_admin: {
      title: "Security Operations Workspace",
      description: "Review access controls, MFA posture, security events and platform safeguards.",
    },
    developer_api_admin: {
      title: "Developer Platform Workspace",
      description: "Manage developer access, API operations and product delivery infrastructure.",
    },
    maintenance_admin: {
      title: "Maintenance Workspace",
      description: "Coordinate platform maintenance and operational readiness.",
    },
    incident_commander: {
      title: "Incident Operations Workspace",
      description: "Coordinate incidents, response actions and operational recovery.",
    },
    release_manager: {
      title: "Release Management Workspace",
      description: "Coordinate release readiness, deployment approvals and release evidence.",
    },
    analytics_admin: {
      title: "Analytics Workspace",
      description: "Review platform reporting, usage trends and operational performance.",
    },
  };
  return identities[role.trim().toLowerCase()] ?? identities.platform_admin;
}

function errorMessage(error: unknown): string {
  if (error instanceof ApiNotConfiguredError)
    return "The OneCore API is not connected. Configure VITE_ONECORE_API_URL to enable administration.";
  if (error instanceof ApiError) return error.message;
  return error instanceof Error
    ? error.message
    : "The administration request could not be completed.";
}

function Metric({
  label,
  value,
  icon: Icon,
}: {
  label: string;
  value: unknown;
  icon: typeof Users;
}) {
  return (
    <article className="rounded-xl border bg-card p-4">
      <div className="flex items-center justify-between gap-3">
        <p className="text-sm text-muted-foreground">{label}</p>
        <Icon className="size-4 text-muted-foreground" aria-hidden="true" />
      </div>
      <p className="mt-2 text-2xl font-semibold tabular-nums">
        {typeof value === "number" ? value.toLocaleString() : "—"}
      </p>
    </article>
  );
}

function humanize(value: string): string {
  return value.split(/[\s._-]+/).filter(Boolean).map((part) => part.charAt(0).toUpperCase() + part.slice(1)).join(" ");
}
function displayValue(value: unknown, field = ""): string {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (typeof value === "number") return value.toLocaleString();
  if (typeof value === "string") {
    const parsed = Date.parse(value);
    if (/^\d{4}-\d{2}-\d{2}T/.test(value) && !Number.isNaN(parsed))
      return new Date(parsed).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
    if (/^https?:\/\//i.test(value) || /^[0-9a-f]{8}-[0-9a-f-]{27,}$/i.test(value)) return value;
    if (/severity/i.test(field)) return value.toUpperCase();
    return /status|role|action|mode|type|environment|scope|provider|category|permission|state|outcome|decision/i.test(field) || /[._]/.test(value) ? humanize(value) : value;
  }
  if (Array.isArray(value)) return value.length ? `${value.length} items` : "None";
  if (typeof value === "object") return "Details available";
  return String(value);
}
function DataView({ value }: { value: unknown }) {
  const records = Array.isArray(value) ? value : value && typeof value === "object" ? [value] : [];
  if (!records.length) return <p className="rounded-xl border border-dashed bg-white p-6 text-sm text-slate-500">No records are available in this section yet.</p>;
  return <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
    {records.map((record, index) => {
      const fields = record && typeof record === "object" ? Object.entries(record as Record<string, unknown>) : [["Details", record]];
      const titleField = fields.find(([key]) => /name|title|label|email|service|product/i.test(key));
      const title = titleField ? displayValue(titleField[1]) : `Record ${index + 1}`;
      return <article key={index} className="min-w-0 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
        <h3 className="break-words text-sm font-bold text-slate-900">{title}</h3>
        <dl className="mt-3 grid grid-cols-1 gap-2">
          {fields.filter(([key]) => !titleField || key !== titleField[0]).map(([key, item]) =>
            <div key={key} className="flex min-w-0 items-start justify-between gap-3 border-t border-slate-100 pt-2">
              <dt className="shrink-0 text-[11px] font-medium text-slate-500">{humanize(key)}</dt>
              <dd className="min-w-0 break-words text-right text-xs font-semibold text-slate-800">{displayValue(item, key)}</dd>
            </div>)}
        </dl>
      </article>;
    })}
  </div>;
}

export function SuperadminWorkspace() {
  const navigate = useNavigate();
  const { token, ready } = useAuthSession();
  const [user, setUser] = useState<CurrentUser | null>(null);
  const [permissions, setPermissions] = useState<PermissionSnapshot | null>(null);
  const [mfa, setMfa] = useState<MfaSnapshot | null>(null);
  const [activeTab, setActiveTab] = useState("overview");
  const [data, setData] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);
  const [dataLoading, setDataLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [dataError, setDataError] = useState<string | null>(null);

  const tabs = useMemo(() => visibleSuperadminTabs(permissions?.permissions ?? []), [permissions]);
  const currentTab = tabs.find((tab) => tab.id === activeTab) ?? tabs[0];

  useEffect(() => {
    let cancelled = false;
    if (!ready) {
      setLoading(true);
      return () => {
        cancelled = true;
      };
    }
    if (!token) {
      void navigate({ to: "/admin/login", replace: true });
      return () => {
        cancelled = true;
      };
    }
    // Platform requests must never inherit a previously selected tenant/branch.
    setActiveOrganizationId(null);
    setLoading(true);
    Promise.all([
      api.me(),
      apiRequest<PermissionSnapshot>("/admin/platform/permissions/me"),
      apiRequest<MfaSnapshot>("/auth/mfa/status"),
    ])
      .then(async ([identity, access, mfaStatus]) => {
        if (cancelled) return;
        if (!isPlatformAdministratorRole(identity.platform_role)) {
          await api.logout();
          await navigate({ to: "/", replace: true });
          return;
        }
        setUser(identity);
        setPermissions(access);
        setMfa(mfaStatus);
        const allowed = visibleSuperadminTabs(access.permissions);
        const initialTab = preferredSuperadminTab(identity.platform_role, allowed);
        if (initialTab) setActiveTab(initialTab);
        else setError("This administrator account has no Superadmin workspace permissions.");
      })
      .catch(async (cause: unknown) => {
        if (cancelled) return;
        if (cause instanceof ApiError && (cause.status === 401 || cause.status === 403)) {
          await api.logout();
          await navigate({ to: "/admin/login", replace: true });
          return;
        }
        setError(errorMessage(cause));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [ready, token, navigate]);

  const loadTab = useCallback(async (tab: Tab) => {
    if (!tab.endpoint) { setData(null); setDataError(null); setDataLoading(false); return; }
    setDataLoading(true);
    setDataError(null);
    try {
      const result = await apiRequest<unknown>(tab.endpoint);
      setData(result);
    } catch (cause) {
      setData(null);
      setDataError(errorMessage(cause));
    } finally {
      setDataLoading(false);
    }
  }, []);

  useEffect(() => {
    if (currentTab && user && permissions) void loadTab(currentTab);
  }, [currentTab, user, permissions, loadTab]);

  if (loading)
    return (
      <div className="mx-auto max-w-4xl p-8" role="status">
        Verifying administrator session and permissions…
      </div>
    );
  if (error)
    return (
      <main className="mx-auto max-w-2xl space-y-4 p-8">
        <div className="flex items-center gap-2 text-destructive">
          <AlertTriangle className="size-5" />
          <h1 className="text-xl font-semibold">Superadmin access unavailable</h1>
        </div>
        <p className="text-sm text-muted-foreground">{error}</p>
        <Link to="/admin/login" className="text-sm font-semibold underline">
          Return to administrator sign in
        </Link>
      </main>
    );
  if (!user || !permissions || !currentTab)
    return <main className="p-8">No authorized administration sections are available.</main>;

  const overview =
    activeTab === "overview" && data && typeof data === "object" ? (data as Overview) : null;
  const onRefresh = () => {
    if (currentTab) void loadTab(currentTab);
  };
  const workspaceIdentity = getWorkspaceIdentity(user.platform_role);

  return (
    <SuperadminWorkspaceShell
      activeTab={activeTab}
      onTabChange={setActiveTab}
      visibleTabs={tabs.map(({ id, label }) => ({ id, label }))}
      workspaceTitle={workspaceIdentity.title}
      workspaceDescription={workspaceIdentity.description}
    >
      <section className="space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="text-[10px] font-bold uppercase tracking-[.16em] text-blue-700">
              Restricted platform environment
            </p>
            <h2 className="mt-1 text-2xl font-bold tracking-tight text-slate-950">{currentTab.label}</h2>
            <p className="mt-1 text-sm text-slate-500">
              Signed in as {user.full_name} · {humanize(user.platform_role)}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            {user.platform_role === "ceo" && <Link to="/ceo" className="inline-flex items-center rounded-lg border border-blue-200 bg-blue-50 px-3 py-2 text-sm font-medium text-blue-800">Executive dashboard</Link>}
            <Link to="/admin/project-delivery" className="inline-flex items-center rounded-lg border px-3 py-2 text-sm font-medium">Client projects</Link>
            <button
              type="button"
              onClick={onRefresh}
              disabled={dataLoading}
              className="inline-flex items-center gap-2 rounded-lg border px-3 py-2 text-sm font-medium disabled:opacity-50"
            >
              <RefreshCw className={dataLoading ? "size-4 animate-spin" : "size-4"} /> Refresh
            </button>
          </div>
        </div>
        {mfa && (
          <div className="flex flex-wrap items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50/80 p-3 text-xs text-emerald-950">
            <ShieldCheck className="size-4 text-emerald-600" />
            <span>Privileged session verified by API</span>
            <span className="text-emerald-800">
              · MFA {mfa.enabled ? "enabled" : "enrollment required"} ·{" "}
              {mfa.recovery_codes_remaining} recovery codes remaining
            </span>
          </div>
        )}
        {activeTab === "overview" && overview && (
          <SuperadminDashboardOverview
            data={overview as Parameters<typeof SuperadminDashboardOverview>[0]["data"]}
          />
        )}
        {dataError && (
          <div
            role="alert"
            className="rounded-lg border border-destructive/40 bg-destructive/5 p-4 text-sm"
          >
            {dataError}
          </div>
        )}
        {activeTab === "documents" ? (
          <SuperadminDocumentsPanel
            canManageDocuments={canManagePlatformArea(permissions.permissions, "legal_documents.manage")}
            canManageSignature={permissions.root}
            canViewSignature={permissions.root || permissions.platform_role === "ceo"}
            canActivateSignature={permissions.platform_role === "ceo"}
            canSignDocuments={permissions.platform_role === "ceo"}
          />
        ) : activeTab === "myDeliveries" ? (
          <AssignedDeliveriesPanel />
        ) : activeTab === "productCentre" ? (
          <div className="space-y-6">
            {permissions.root && <SolutionGroupsPanel isRoot={permissions.root} />}
            {canManagePlatformArea(permissions.permissions, "products.read") && <>
              <CatalogControls
                tab="products"
                can={(permission) => canManagePlatformArea(permissions.permissions, permission)}
                isRoot={permissions.root}
              />
              <CatalogControls
                tab="modules"
                can={(permission) => canManagePlatformArea(permissions.permissions, permission)}
                isRoot={permissions.root}
              />
            </>}
            <ProductClientCentrePanel
              canManage={canManagePlatformArea(permissions.permissions, "internal_clients.manage")}
            />
          </div>
        ) : activeTab === "recruitment" ? (
          <RecruitmentPanel canManage={canManagePlatformArea(permissions.permissions, "careers.manage")} />
        ) : activeTab === "companyProfile" ? (
          <PlatformContactProfilePanel
            canRead={canManagePlatformArea(permissions.permissions, "global_config.read")}
            canManage={canManagePlatformArea(permissions.permissions, "global_config.manage")}
          />
        ) : activeTab === "users" ? (
          <div className="space-y-6">
            {permissions.root && <StaffInvitationsPanel isRoot={permissions.root} />}
            <UsersPanel
              canManage={canManagePlatformArea(permissions.permissions, "identity.users.manage")}
              isRoot={permissions.root}
              currentUserId={user.id}
            />
          </div>
        ) : activeTab === "roles" ? (
          <RolesPanel />
        ) : activeTab === "subscriptions" ? (
          <PlatformSubscriptionsPanel canManage={canManagePlatformArea(permissions.permissions, "subscriptions.manage")} />
        ) : activeTab === "integrations" ? (
          <IntegrationRegistryPanel canManage={canManagePlatformArea(permissions.permissions, "integrations.manage")} />
        ) : activeTab === "productReleases" ? (
          <PlatformReleasePanel kind="product" canRequest={canManagePlatformArea(permissions.permissions, "products.publish")} canApprove={canManagePlatformArea(permissions.permissions, "products.approve")} currentUserId={user.id} />
        ) : activeTab === "moduleReleases" ? (
          <PlatformReleasePanel kind="module" canRequest={canManagePlatformArea(permissions.permissions, "modules.publish")} canApprove={canManagePlatformArea(permissions.permissions, "modules.approve")} currentUserId={user.id} />
        ) : activeTab === "maintenance" ? (
          <PlatformMaintenancePanel canManage={canManagePlatformArea(permissions.permissions, "maintenance.manage")} />
        ) : activeTab === "operations" ? (
          <PlatformIncidentsPanel canManage={canManagePlatformArea(permissions.permissions, "incidents.manage")} />
        ) : activeTab === "audit" ? (
          <AuditPanel />
        ) : activeTab === "support" ? (
          <SupportInbox
            canManage={canManagePlatformArea(permissions.permissions, "support.manage")}
          />
        ) : activeTab === "website" ? (
          <div className="space-y-6">
            <PublicAppearancePanel canManage={canManagePlatformArea(permissions.permissions, "global_config.manage")} />
            <OneCoreDesignStudio canManage={canManagePlatformArea(permissions.permissions, "global_config.manage")} />
            <HomepageMediaPanel
              canManage={canManagePlatformArea(permissions.permissions, "global_config.manage")}
            />
            <PublicWebsitePanel />
            <ReviewModerationPanel
              canManage={canManagePlatformArea(permissions.permissions, "notices.publish")}
            />
          </div>
        ) : dataLoading ? (
          <div role="status" className="rounded-lg border p-6 text-sm text-muted-foreground">
            Loading live platform data…
          </div>
        ) : data !== null ? (
          <DataView value={data} />
        ) : !dataError ? (
          <div className="rounded-lg border border-dashed p-6 text-sm text-muted-foreground">
            No data returned.
          </div>
        ) : null}
      </section>
    </SuperadminWorkspaceShell>
  );
}
