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
import {
  AuditPanel,
  OrganizationsPanel,
  RolesPanel,
  UsersPanel,
} from "@/components/superadmin/SuperadminManagement";
import { SupportInbox } from "@/components/superadmin/SupportInbox";
import { PublicWebsitePanel } from "@/components/superadmin/PublicWebsitePanel";
import { HomepageMediaPanel } from "@/components/superadmin/HomepageMediaPanel";
import { PublicAppearancePanel } from "@/components/superadmin/PublicAppearancePanel";
import { ReviewModerationPanel } from "@/components/superadmin/ReviewModerationPanel";
import { ProductClientCentrePanel } from "@/components/superadmin/ProductClientCentrePanel";
import { PlatformContactProfilePanel } from "@/components/superadmin/PlatformContactProfilePanel";
import { ClientImplementationPanel } from "@/components/superadmin/ClientImplementationPanel";
import { SuperadminDocumentsPanel } from "@/components/superadmin/SuperadminDocumentsPanel";
import { LegalDocumentsPanel } from "@/components/superadmin/LegalDocumentsPanel";
import { StaffInvitationsPanel } from "@/components/superadmin/StaffInvitationsPanel";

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
  {
    id: "overview",
    label: "Dashboard",
    permission: "dashboard.read",
    endpoint: "/admin/platform/overview",
  },
  {
    id: "productCentre",
    label: "Product & Client Centre",
    permission: "organizations.read",
    endpoint: "/admin/platform/product-centre/catalog",
  },
  {
    id: "companyProfile",
    label: "Company Profile & Contacts",
    permission: "global_config.read",
    endpoint: "/admin/platform/global-config",
  },
  {
    id: "clientImplementation",
    label: "Client Implementation",
    permission: "organizations.read",
    endpoint: "/admin/platform/product-centre/clients",
  },
  {
    id: "legalDocuments",
    label: "Legal & Compliance",
    permission: "legal_documents.manage",
    endpoint: "/admin/legal-documents",
  },
  {
    id: "documents",
    label: "Documents & Master Plans",
    permission: "organizations.read",
    endpoint: "",
  },
  {
    id: "organizations",
    label: "Organizations",
    permission: "organizations.read",
    endpoint: "/admin/platform/organizations",
  },
  {
    id: "staff",
    label: "Staff Invitations",
    permission: "root.staff.manage",
    endpoint: "/admin/platform/staff-invitations",
  },
  {
    id: "users",
    label: "Users",
    permission: "identity.users.read",
    endpoint: "/admin/platform/users",
  },
  {
    id: "roles",
    label: "Roles & Permissions",
    permission: "identity.roles.read",
    endpoint: "/admin/platform/roles",
  },
  {
    id: "security",
    label: "Security & MFA",
    permission: "security.read",
    endpoint: "/admin/platform/security/overview",
  },
  {
    id: "subscriptions",
    label: "Subscriptions",
    permission: "subscriptions.read",
    endpoint: "/admin/platform/subscriptions",
  },
  {
    id: "integrations",
    label: "Integrations",
    permission: "integrations.read",
    endpoint: "/admin/platform/integrations/overview",
  },
  { id: "audit", label: "Audit Logs", permission: "audit.read", endpoint: "/admin/platform/audit" },
  {
    id: "operations",
    label: "Incidents & Operations",
    permission: "incidents.read",
    endpoint: "/admin/platform/incidents",
  },
  {
    id: "support",
    label: "Support Queue",
    permission: "support.read",
    endpoint: "/support/admin/tickets",
  },
  {
    id: "website",
    label: "Public Website CMS",
    permission: "notices.read",
    endpoint: "/admin/public-site/content",
  },
];

const PLATFORM_ROLES = new Set([
  "root_superadmin",
  "ceo",
  "platform_admin",
  "security_admin",
  "cms_admin",
  "support_admin",
  "developer_api_admin",
  "maintenance_admin",
  "incident_commander",
  "release_manager",
  "analytics_admin",
  "recruitment_admin",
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

function DataView({ value }: { value: unknown }) {
  if (Array.isArray(value)) {
    if (!value.length)
      return (
        <p className="rounded-lg border border-dashed p-6 text-sm text-muted-foreground">
          No records were returned.
        </p>
      );
    return (
      <div className="space-y-3">
        {value.map((item, index) => (
          <article key={index} className="rounded-lg border p-3">
            <pre className="overflow-x-auto whitespace-pre-wrap break-words text-xs leading-relaxed">
              {JSON.stringify(item, null, 2)}
            </pre>
          </article>
        ))}
      </div>
    );
  }
  return (
    <pre className="overflow-x-auto rounded-lg border bg-muted/30 p-4 text-xs leading-relaxed">
      {JSON.stringify(value, null, 2)}
    </pre>
  );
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
        if (allowed.length) setActiveTab(allowed[0].id);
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

  return (
    <SuperadminWorkspaceShell
      activeTab={activeTab}
      onTabChange={setActiveTab}
      visibleTabs={tabs.map(({ id, label }) => ({ id, label }))}
    >
      <section className="space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-primary">
              Restricted platform environment
            </p>
            <h2 className="text-2xl font-bold">{currentTab.label}</h2>
            <p className="mt-1 text-sm text-muted-foreground">
              Signed in as {user.full_name} · {user.platform_role.replaceAll("_", " ")}
            </p>
          </div>
          <button
            type="button"
            onClick={onRefresh}
            disabled={dataLoading}
            className="inline-flex items-center gap-2 rounded-lg border px-3 py-2 text-sm font-medium disabled:opacity-50"
          >
            <RefreshCw className={dataLoading ? "size-4 animate-spin" : "size-4"} /> Refresh
          </button>
        </div>
        {mfa && (
          <div className="flex flex-wrap items-center gap-2 rounded-lg border p-3 text-xs">
            <ShieldCheck className="size-4 text-emerald-600" />
            <span>Privileged session verified by API</span>
            <span className="text-muted-foreground">
              · MFA {mfa.enabled ? "enabled" : "enrollment required"} ·{" "}
              {mfa.recovery_codes_remaining} recovery codes remaining
            </span>
          </div>
        )}
        {activeTab === "overview" && overview && (
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <Metric label="Registered users" value={overview.users} icon={Users} />
            <Metric label="Active users" value={overview.active_users} icon={Activity} />
            <Metric label="Organizations" value={overview.organizations} icon={Building2} />
            <Metric
              label="Active organizations"
              value={overview.active_organizations}
              icon={Building2}
            />
            <Metric label="Active memberships" value={overview.memberships} icon={Users} />
            <Metric label="Enabled modules" value={overview.enabled_modules} icon={Activity} />
            <Metric label="Products" value={overview.total_products} icon={Building2} />
            <Metric
              label="Audit events in range"
              value={overview.recent_audit_events}
              icon={ShieldCheck}
            />
          </div>
        )}
        {dataError && (
          <div
            role="alert"
            className="rounded-lg border border-destructive/40 bg-destructive/5 p-4 text-sm"
          >
            {dataError}
          </div>
        )}
        {activeTab === "legalDocuments" ? (
          <LegalDocumentsPanel isRootSuperadmin={permissions.root} />
        ) : activeTab === "documents" ? (
          <SuperadminDocumentsPanel />
        ) : activeTab === "productCentre" ? (
          <ProductClientCentrePanel
            canManage={canManagePlatformArea(permissions.permissions, "organizations.manage")}
          />
        ) : activeTab === "companyProfile" ? (
          <PlatformContactProfilePanel
            canRead={canManagePlatformArea(permissions.permissions, "global_config.read")}
            canManage={canManagePlatformArea(permissions.permissions, "global_config.manage")}
          />
        ) : activeTab === "clientImplementation" ? (
          <ClientImplementationPanel canManage={canManagePlatformArea(permissions.permissions, "organizations.manage")} />
        ) : activeTab === "organizations" ? (
          <OrganizationsPanel
            canManage={canManagePlatformArea(permissions.permissions, "organizations.manage")}
            isRoot={permissions.root}
          />
        ) : activeTab === "staff" ? (
          <StaffInvitationsPanel />
        ) : activeTab === "users" ? (
          <UsersPanel
            canManage={canManagePlatformArea(permissions.permissions, "identity.users.manage")}
            isRoot={permissions.root}
            currentUserId={user.id}
          />
        ) : activeTab === "roles" ? (
          <RolesPanel />
        ) : activeTab === "audit" ? (
          <AuditPanel />
        ) : activeTab === "support" ? (
          <SupportInbox
            canManage={canManagePlatformArea(permissions.permissions, "support.manage")}
          />
        ) : activeTab === "website" ? (
          <div className="space-y-6">
            <PublicAppearancePanel canManage={canManagePlatformArea(permissions.permissions, "global_config.manage")} />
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
