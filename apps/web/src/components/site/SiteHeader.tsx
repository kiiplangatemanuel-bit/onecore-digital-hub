import { useEffect, useMemo, useState } from "react";
import { Link, useLocation, useNavigate } from "@tanstack/react-router";
import {
  LogOut,
  Menu,
  Settings,
  LayoutDashboard,
  ShieldCheck,
  Bell,
  Search,
  ChevronDown,
} from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import {
  ApiError,
  api,
  apiRequest,
  getActiveOrganizationId,
  getApiBaseUrl,
  setActiveOrganizationId,
  useAuthSession,
} from "@/lib/api";
import { offerings, primaryNav } from "@/lib/site";
import { Logo } from "./Logo";
import {
  applyTenantBrand,
  isPlatformHostname,
  safeTenantLogoUrl,
  type TenantHostBrandResponse,
} from "@/lib/tenant-branding";
import { ThemeToggle } from "./ThemeToggle";

const linkBase =
  "rounded-md px-3 py-2 text-sm font-semibold text-muted-foreground transition-colors hover:bg-muted hover:text-foreground";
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
  documents: "Files & Documents",
  developer: "Developer APIs",
  reports: "Reports & Analytics",
  workflows: "Approval Workflows",
  ai: "AI Assistant",
  "customer-admin": "Organization Settings",
  permissions: "Permissions",
  support: "Support",
};
type SiteNotice = {
  id: number;
  title: string;
  message: string;
  severity: string;
  starts_at: string;
  expires_at?: string | null;
  created_at?: string;
  is_read?: boolean;
  read_at?: string | null;
};
const privilegedRoles = new Set([
  "root_superadmin",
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

export function SiteHeader() {
  const [open, setOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [searchTerm, setSearchTerm] = useState("");
  const [expandedMenu, setExpandedMenu] = useState<string | null>(null);
  const pathname = useLocation({ select: (location) => location.pathname });
  const navigate = useNavigate();
  const { token, ready } = useAuthSession();
  const [organizationId, setOrganizationId] = useState<string | null>(() =>
    getActiveOrganizationId(),
  );
  const hostname = typeof window === "undefined" ? "" : window.location.hostname.toLowerCase();
  const tenantHost = !!hostname && !isPlatformHostname(hostname);
  const publicAppearance = useQuery({
    queryKey: ["public-site-appearance"],
    queryFn: () => apiRequest<{ logo_url?: string | null }>("/public-site/appearance"),
    enabled: ready && !tenantHost,
    retry: false,
    staleTime: 5 * 60 * 1000,
  });
  const publicLogoUrl = publicAppearance.data?.logo_url && getApiBaseUrl()
    ? getApiBaseUrl() + publicAppearance.data.logo_url
    : null;
  const tenantBrandQuery = useQuery({
    queryKey: ["tenant-public-brand", hostname],
    queryFn: () =>
      apiRequest<TenantHostBrandResponse>(
        "/website/resolve-host?host=" + encodeURIComponent(hostname),
      ),
    enabled: ready && tenantHost,
    retry: false,
    staleTime: 5 * 60 * 1000,
  });
  const tenantBrand = tenantBrandQuery.data?.custom_domain
    ? tenantBrandQuery.data.brand
    : undefined;
  const tenantLogoUrl = safeTenantLogoUrl(tenantBrand?.logo_url);
  useEffect(() => {
    const restore = applyTenantBrand(tenantBrand);
    if (tenantHost && tenantBrand?.name) {
      const routeTitle = document.title.split(" — ")[0];
      document.title = `${routeTitle} — ${tenantBrand.name}`;
    }
    return restore;
  }, [tenantBrand, tenantHost, pathname]);
  const brandIdentity = tenantHost ? (
    <a
      href="/"
      className="inline-flex min-w-0 items-center gap-3 font-semibold text-lg"
      style={{ color: tenantBrand?.primary_color }}
    >
      {tenantLogoUrl ? (
        <img
          src={tenantLogoUrl}
          alt={tenantBrand?.name || "Organisation"}
          className="max-h-10 max-w-36 object-contain"
        />
      ) : null}
      <span className="truncate">{tenantBrand?.name || "Workspace"}</span>
    </a>
  ) : (
    publicLogoUrl ? <a href="/" aria-label="OneCore home" className="inline-flex max-w-44 items-center justify-end"><img src={publicLogoUrl} alt="OneCore" className="max-h-11 max-w-40 object-contain" /></a> : <Logo />
  );

  useEffect(() => {
    if (!token) {
      setOrganizationId(null);
    } else {
      setOrganizationId(getActiveOrganizationId());
    }
  }, [token]);

  const user = useQuery({
    queryKey: ["current-user", token],
    queryFn: api.me,
    enabled: ready && !!token,
    retry: false,
    staleTime: 30_000,
  });
  useEffect(() => {
    if (
      token &&
      user.error instanceof ApiError &&
      (user.error.status === 401 || user.error.status === 403)
    ) {
      void api.logout();
      setOrganizationId(null);
    }
  }, [token, user.error]);
  const organizations = useQuery({
    queryKey: ["organizations"],
    queryFn: api.organizations,
    enabled: ready && !!token && user.isSuccess,
    retry: false,
    staleTime: 30_000,
  });
  const [noticeView, setNoticeView] = useState<"unread" | "history">("unread");
  const [noticeHistoryFilter, setNoticeHistoryFilter] = useState<"all" | "read" | "unread">("all");
  const notices = useQuery({
    queryKey: ["site-notices"],
    queryFn: () => apiRequest<SiteNotice[]>("/notices"),
    enabled: ready && !!token && user.isSuccess,
    retry: false,
    refetchInterval: 60_000,
  });
  const noticeHistory = useQuery({
    queryKey: ["site-notice-history", noticeHistoryFilter],
    queryFn: () =>
      apiRequest<{ items: SiteNotice[] }>(
        `/notices/history?status=${noticeHistoryFilter}&limit=100`,
      ),
    enabled: ready && !!token && user.isSuccess && noticeView === "history",
    retry: false,
  });

  async function markNoticeRead(id: number) {
    try {
      await apiRequest(`/notices/${id}/read`, { method: "POST" });
      await notices.refetch();
      await noticeHistory.refetch();
    } catch {
      /* Keep the notice visible if the read state was not persisted. */
    }
  }
  async function markAllNoticesRead() {
    try {
      await apiRequest("/notices/read-all", { method: "POST" });
      await notices.refetch();
      await noticeHistory.refetch();
    } catch {
      /* Keep unread notices visible if the bulk read state was not persisted. */
    }
  }
  useEffect(() => {
    if (!organizations.data?.length) return;
    const valid = organizations.data.some((item) => String(item.id) === organizationId);
    if (!organizationId || !valid) {
      const first = String(organizations.data[0].id);
      setOrganizationId(first);
      setActiveOrganizationId(first);
    }
  }, [organizations.data, organizationId]);

  const access = useQuery({
    queryKey: ["workspace-access", organizationId],
    queryFn: api.workspaceAccess,
    enabled:
      ready &&
      !!token &&
      user.isSuccess &&
      !!organizationId &&
      !privilegedRoles.has(user.data.platform_role),
    retry: false,
    staleTime: 30_000,
  });
  const authenticated = !!token && user.isSuccess;
  const selectedOrganizationRole = Array.isArray(organizations.data)
    ? organizations.data.find((item) => String(item.id) === organizationId)?.role ?? ""
    : "";
  const isOrganizationAdmin = ["org_admin", "owner"].includes(selectedOrganizationRole);
  const role = user.data?.platform_role ?? "";
  const isPlatformAdmin = privilegedRoles.has(role);
  const platformPermissions = useQuery({
    queryKey: ["superadmin-platform-permissions"],
    queryFn: () => apiRequest<{ permissions?: string[] }>("/admin/platform/permissions/me"),
    enabled: ready && !!token && user.isSuccess && isPlatformAdmin,
    retry: false,
    staleTime: 15_000,
  });
  const grantedPlatformPermissions = platformPermissions.data?.permissions ?? [];
  const platformTabs = [
    { id: "overview", label: "Overview", permission: "dashboard.read" },
    { id: "access", label: "My permissions", permission: "dashboard.read" },
    { id: "security", label: "Security", permission: "security.read" },
    { id: "organizations", label: "Organizations", permission: "organizations.read" },
    { id: "users", label: "Users", permission: "identity.users.read" },
    { id: "roles", label: "Platform roles", permission: "identity.roles.read" },
    { id: "support", label: "Support tickets", permission: "support.read" },
    { id: "subscriptions", label: "Subscriptions", permission: "subscriptions.read" },
    { id: "payments", label: "Payments", permission: "payments.read" },
    { id: "plans", label: "Plans", permission: "subscriptions.manage" },
    { id: "notices", label: "Notices", permission: "notices.read" },
    { id: "products", label: "Products", permission: "products.read" },
    { id: "modules", label: "Modules", permission: "modules.read" },
    { id: "globalConfig", label: "Global configuration", permission: "global_config.read" },
    { id: "entitlements", label: "Tenant entitlements", permission: "tenant_entitlements.read" },
    { id: "partners", label: "Partner programme", permission: "partners.read" },
    { id: "featureFlags", label: "Feature flags", permission: "feature_flags.read" },
    { id: "maintenance", label: "Maintenance", permission: "maintenance.read" },
    { id: "incidents", label: "Incidents", permission: "incidents.read" },
    { id: "audit", label: "Audit log", permission: "audit.read" },
    { id: "integrations", label: "Integrations", permission: "integrations.read" },
    {
      id: "operations",
      label: "Platform operations",
      permission: "dashboard.read",
      permissions: ["maintenance.read", "incidents.read", "integrations.read", "security.read"],
    },
  ];
  const authorizedPlatformTabs = platformTabs.filter(
    (item) =>
      grantedPlatformPermissions.includes("*") ||
      grantedPlatformPermissions.includes(item.permission) ||
      ("permissions" in item &&
        item.permissions?.some((permission) => grantedPlatformPermissions.includes(permission))),
  );
  const adminBase = role === "root_superadmin" ? "/superadmin" : "/admin";
  const isApplicant =
    authenticated &&
    !isPlatformAdmin &&
    organizations.isSuccess &&
    (organizations.data?.length ?? 0) === 0;
  const modules = useMemo(
    () => (access.data?.modules ?? []).filter((key) => !!moduleLabels[key]),
    [access.data?.modules],
  );

  async function signOut() {
    await api.logout();
    setOrganizationId(null);
    setOpen(false);
    await navigate({ to: "/" });
  }

  const workspaceLinks = (
    <>
      <Link
        to="/app"
        onClick={() => setOpen(false)}
        className="flex min-h-11 items-center gap-2 rounded-lg px-3 py-2 text-sm font-medium hover:bg-muted"
      >
        <LayoutDashboard className="size-4" /> Dashboard
      </Link>
      {isOrganizationAdmin && (
        <>
          <Link to="/app/workflows" onClick={() => setOpen(false)} className="flex min-h-11 items-center rounded-lg px-3 py-2 text-sm font-medium hover:bg-muted">
            Tasks & approvals
          </Link>
          <Link to="/app/customer-admin" onClick={() => setOpen(false)} className="rounded-md px-3 py-2.5 text-sm font-medium hover:bg-muted">
            Users, roles & permissions
          </Link>
          <Link to="/app/permissions" onClick={() => setOpen(false)} className="rounded-md px-3 py-2.5 text-sm font-medium hover:bg-muted">
            Permissions matrix
          </Link>
          <Link to="/app/customer-admin" hash="branches" onClick={() => setOpen(false)} className="rounded-md px-3 py-2.5 text-sm font-medium hover:bg-muted">
            Branches & departments
          </Link>
          <Link to="/app/reports" onClick={() => setOpen(false)} className="rounded-md px-3 py-2.5 text-sm font-medium hover:bg-muted">
            Reports & analytics
          </Link>
          <Link to="/app/customer-admin" hash="settings" onClick={() => setOpen(false)} className="rounded-md px-3 py-2.5 text-sm font-medium hover:bg-muted">
            Organisation settings
          </Link>
          <Link to="/app/support" onClick={() => setOpen(false)} className="rounded-md px-3 py-2.5 text-sm font-medium hover:bg-muted">
            Support centre
          </Link>
        </>
      )}
      <Link
        to="/account/security"
        onClick={() => setOpen(false)}
        className="flex items-center gap-2 rounded-md px-3 py-2.5 text-sm font-medium hover:bg-muted"
      >
        <ShieldCheck className="size-4" /> Account security & devices
      </Link>
      {modules
        .filter((key) => !isOrganizationAdmin || !["customer-admin", "permissions", "support", "reports"].includes(key))
        .map((key) =>
          key === "support" ? (
            <Link
              key={key}
              to="/app/support"
              onClick={() => setOpen(false)}
              className="rounded-md px-3 py-2.5 text-sm font-medium hover:bg-muted"
            >
              {moduleLabels[key]}
            </Link>
          ) : (
            <Link
              key={key}
              to="/app/$module"
              params={{ module: key }} search={{ section: undefined }}
              onClick={() => setOpen(false)}
              className="rounded-md px-3 py-2.5 text-sm font-medium hover:bg-muted"
            >
              {moduleLabels[key]}
            </Link>
          ),
        )}
      <button
        type="button"
        onClick={() => void signOut()}
        className="flex min-h-11 w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-sm font-medium text-destructive hover:bg-muted"
      >
        <LogOut className="size-4" /> Log out
      </button>
    </>
  );

  const applicantLinks = (
    <>
      <Link
        to="/careers/portal"
        onClick={() => setOpen(false)}
        className="flex items-center gap-2 rounded-md px-3 py-2.5 text-sm font-medium hover:bg-muted"
      >
        <LayoutDashboard className="size-4" /> My applications
      </Link>
      <Link
        to="/careers"
        onClick={() => setOpen(false)}
        className="rounded-md px-3 py-2.5 text-sm font-medium hover:bg-muted"
      >
        Open positions
      </Link>
      <button
        type="button"
        onClick={() => void signOut()}
        className="flex w-full items-center gap-2 rounded-md px-3 py-2.5 text-left text-sm font-medium text-destructive hover:bg-muted"
      >
        <LogOut className="size-4" /> Log out
      </button>
    </>
  );

  const adminLinks = (
    <>
      <Link
        to={adminBase === "/superadmin" ? "/superadmin" : "/admin"}
        onClick={() => setOpen(false)}
        className="flex items-center gap-2 rounded-md px-3 py-2.5 text-sm font-medium hover:bg-muted"
      >
        <ShieldCheck className="size-4" /> Administration overview
      </Link>
      <p className="px-3 pt-3 pb-1 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
        {role === "root_superadmin" ? "Superadmin modules" : "Administration modules"}
      </p>
      {authorizedPlatformTabs.map((item) => (
        <a
          key={item.id}
          href={adminBase + "#" + item.id}
          onClick={() => setOpen(false)}
          className="rounded-md px-3 py-2.5 text-sm font-medium hover:bg-muted"
        >
          {item.label}
        </a>
      ))}
      {platformPermissions.isPending && (
        <p className="px-3 py-2 text-xs text-muted-foreground">Loading authorized modules…</p>
      )}
      {platformPermissions.isError && (
        <p role="alert" className="px-3 py-2 text-xs text-destructive">
          Could not load administration permissions.
        </p>
      )}
      <Link
        to="/account/security"
        onClick={() => setOpen(false)}
        className="mt-3 flex items-center gap-2 rounded-md px-3 py-2.5 text-sm font-medium hover:bg-muted"
      >
        <Settings className="size-4" /> Account security & devices
      </Link>
      <button
        type="button"
        onClick={() => void signOut()}
        className="flex w-full items-center gap-2 rounded-md px-3 py-2.5 text-left text-sm font-medium text-destructive hover:bg-muted"
      >
        <LogOut className="size-4" /> Log out
      </button>
    </>
  );

  return (
    <header data-onecore-public-header="true" className="sticky top-0 z-40 border-b border-border/80 bg-background/95 shadow-sm backdrop-blur-xl">
      <div className="container-page flex min-h-[3.75rem] items-center gap-3 py-2">
        <div className="mr-auto shrink-0">{brandIdentity}</div>
        {!tenantHost && !authenticated && !token && (
          <nav aria-label="Main" className="hidden items-center 2xl:flex">
            {primaryNav.map((item) => (
              <Link
                key={item.to}
                to={item.to}
                className={linkBase}
                activeProps={{ className: "text-foreground" }}
                activeOptions={{ exact: item.to === "/" }}
              >
                {item.label}
              </Link>
            ))}
          </nav>
        )}
        <div className="ml-auto flex items-center gap-2">
          {!tenantHost && !authenticated && !token && (
            <button type="button" aria-label="Search OneCore" onClick={() => setSearchOpen((value) => !value)} className="inline-flex size-11 items-center justify-center rounded-md hover:bg-muted">
              <Search className="size-5" />
            </button>
          )}
          {!authenticated &&
            !token &&
            ready &&
            (tenantHost ? (
              <>
                <ThemeToggle />
                <Button variant="hero" asChild className="hidden sm:inline-flex">
                  <Link to="/login">Sign in</Link>
                </Button>
              </>
            ) : (
              <>
                <ThemeToggle />
                <Button variant="hero" asChild className="hidden sm:inline-flex">
                  <Link to="/support">Request a quotation</Link>
                </Button>
              </>
            ))}
          {authenticated && (
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label={`Notifications, ${notices.data?.length ?? 0} unread`}
                  className="relative"
                >
                  <Bell className="size-4" />
                  {!!notices.data?.length && (
                    <span className="absolute -right-0.5 -top-0.5 min-w-4 rounded-full bg-destructive px-1 text-[10px] leading-4 text-destructive-foreground">
                      {notices.data.length > 99 ? "99+" : notices.data.length}
                    </span>
                  )}
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="w-[min(22rem,calc(100vw-2rem))] p-2">
                <div className="border-b px-2 pb-2">
                  <div className="flex items-center justify-between">
                    <p className="text-sm font-semibold">Notifications</p>
                    <span className="text-xs text-muted-foreground">
                      {notices.data?.length ?? 0} unread
                    </span>
                  </div>
                  <div className="mt-2 flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      onClick={() => setNoticeView("unread")}
                      aria-pressed={noticeView === "unread"}
                      className="rounded-md border px-2 py-1 text-[11px] font-medium aria-pressed:bg-muted"
                    >
                      Unread
                    </button>
                    <button
                      type="button"
                      onClick={() => setNoticeView("history")}
                      aria-pressed={noticeView === "history"}
                      className="rounded-md border px-2 py-1 text-[11px] font-medium aria-pressed:bg-muted"
                    >
                      History
                    </button>
                    {noticeView === "unread" && !!notices.data?.length && (
                      <button
                        type="button"
                        onClick={() => void markAllNoticesRead()}
                        className="ml-auto rounded-md border px-2 py-1 text-[11px] font-medium hover:bg-muted"
                      >
                        Mark all as read
                      </button>
                    )}
                  </div>
                </div>
                {noticeView === "unread" ? (
                  notices.isPending ? (
                    <p className="px-2 py-4 text-xs text-muted-foreground">
                      Loading notifications…
                    </p>
                  ) : notices.isError ? (
                    <p role="alert" className="px-2 py-4 text-xs text-destructive">
                      Notifications could not be loaded.
                    </p>
                  ) : !notices.data?.length ? (
                    <p className="px-2 py-4 text-xs text-muted-foreground">You’re all caught up.</p>
                  ) : (
                    <div className="max-h-96 space-y-2 overflow-y-auto pt-2">
                      {notices.data.map((notice) => (
                        <article key={notice.id} className="rounded-md bg-muted/60 p-2">
                          <div className="flex items-start gap-2">
                            <div className="min-w-0 flex-1">
                              <p className="text-xs font-semibold">{notice.title}</p>
                              <p className="mt-1 whitespace-pre-wrap text-xs text-muted-foreground">
                                {notice.message}
                              </p>
                              <p className="mt-1 text-[10px] uppercase tracking-wide text-muted-foreground">
                                {notice.severity} ·{" "}
                                {notice.starts_at
                                  ? new Date(notice.starts_at).toLocaleString()
                                  : ""}
                              </p>
                            </div>
                            <button
                              type="button"
                              aria-label={`Mark ${notice.title} as read`}
                              onClick={() => void markNoticeRead(notice.id)}
                              className="shrink-0 rounded-md border px-2 py-1 text-[10px] font-medium hover:bg-background"
                            >
                              Mark as read
                            </button>
                          </div>
                        </article>
                      ))}
                    </div>
                  )
                ) : (
                  <div className="pt-2">
                    <div className="flex gap-1 px-1 pb-2">
                      {(["all", "read", "unread"] as const).map((filter) => (
                        <button
                          key={filter}
                          type="button"
                          onClick={() => setNoticeHistoryFilter(filter)}
                          aria-pressed={noticeHistoryFilter === filter}
                          className="rounded-md border px-2 py-1 text-[10px] capitalize aria-pressed:bg-muted"
                        >
                          {filter}
                        </button>
                      ))}
                    </div>
                    {noticeHistory.isPending ? (
                      <p className="px-2 py-4 text-xs text-muted-foreground">
                        Loading notification history…
                      </p>
                    ) : noticeHistory.isError ? (
                      <p role="alert" className="px-2 py-4 text-xs text-destructive">
                        Notification history could not be loaded.
                      </p>
                    ) : !noticeHistory.data?.items?.length ? (
                      <p className="px-2 py-4 text-xs text-muted-foreground">
                        No notification history found.
                      </p>
                    ) : (
                      <div className="max-h-96 space-y-2 overflow-y-auto">
                        {noticeHistory.data.items.map((notice) => (
                          <article key={notice.id} className="rounded-md border p-2">
                            <div className="flex items-start gap-2">
                              <div className="min-w-0 flex-1">
                                <p className="text-xs font-semibold">{notice.title}</p>
                                <p className="mt-1 whitespace-pre-wrap text-xs text-muted-foreground">
                                  {notice.message}
                                </p>
                                <p className="mt-1 text-[10px] text-muted-foreground">
                                  {notice.severity} ·{" "}
                                  {notice.created_at
                                    ? new Date(notice.created_at).toLocaleString()
                                    : ""}
                                </p>
                              </div>
                              <span className="shrink-0 rounded-full bg-muted px-2 py-1 text-[10px]">
                                {notice.is_read ? "Read" : "Unread"}
                              </span>
                            </div>
                          </article>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </DropdownMenuContent>
            </DropdownMenu>
          )}
          {authenticated && (
            <div className="hidden items-center gap-2 sm:flex">
              {isPlatformAdmin ? (
                <>
                  <Button variant="outline" asChild>
                    <Link to="/admin">Administration</Link>
                  </Button>
                  <Button variant="ghost" asChild>
                    <Link to="/account/security">
                      <ShieldCheck className="mr-2 size-4" />
                      Security
                    </Link>
                  </Button>
                </>
              ) : (
                <>
                  <Button variant="ghost" asChild>
                    <Link to="/account/security">
                      <ShieldCheck className="mr-2 size-4" />
                      Security
                    </Link>
                  </Button>
                  <Button variant="outline" asChild>
                    <Link to="/app">Dashboard</Link>
                  </Button>
                  <DropdownMenu>
                    <DropdownMenuTrigger className={`${linkBase} inline-flex items-center gap-1`}>
                      Workspace <ChevronDown className="size-3.5" />
                    </DropdownMenuTrigger>
                    <DropdownMenuContent align="end" className="max-h-[70vh] w-80 overflow-y-auto p-2">
                      {workspaceLinks}
                    </DropdownMenuContent>
                  </DropdownMenu>
                </>
              )}
              <Button variant="ghost" onClick={() => void signOut()}>
                <LogOut className="mr-2 size-4" />
                Log out
              </Button>
            </div>
          )}
          {token && !authenticated && (
            <span role="status" className="hidden text-xs text-muted-foreground sm:inline">
              Verifying account…
            </span>
          )}
          {((!tenantHost && !authenticated && !token) || authenticated || tenantHost) && <Sheet open={open} onOpenChange={setOpen}>
            <SheetTrigger asChild>
              <Button variant="ghost" size="icon" className="2xl:hidden" aria-label={open ? "Close menu" : "Open menu"}>
                <Menu />
              </Button>
            </SheetTrigger>
            <SheetContent side="top" data-onecore-public-mobile-menu="true" className="inset-x-0 top-0 z-[70] h-auto max-h-[88dvh] w-full max-w-none overflow-y-auto rounded-none border-0 bg-white p-0 text-slate-900 shadow-xl sm:max-w-none [&>button]:right-5 [&>button]:top-5 [&>button]:z-50 [&>button]:size-10 [&>button]:rounded-none [&>button]:border-l [&>button]:border-slate-200 [&>button]:text-slate-800">
              <div className="min-h-[6.5rem] border-b border-slate-200 bg-white px-6 py-4 pr-20">
                <SheetHeader className="flex h-full flex-row items-center justify-between">
                  <SheetTitle className="text-left">{brandIdentity}</SheetTitle>
                  <button type="button" aria-label="Open search" onClick={() => { setOpen(false); setSearchOpen(true); }} className="mr-3 inline-flex size-10 items-center justify-center text-slate-800">
                    <Search className="size-5" />
                  </button>
                </SheetHeader>
              </div>
              <nav aria-label="Mobile" className="mx-auto flex w-full flex-col items-stretch gap-1 px-4 py-3 pb-6 text-left sm:max-w-2xl">
                {authenticated ? (
                  isPlatformAdmin ? (
                    adminLinks
                  ) : isApplicant ? (
                    applicantLinks
                  ) : (
                    workspaceLinks
                  )
                ) : token ? (
                  <p className="px-3 py-2 text-sm text-muted-foreground">Verifying your account…</p>
                ) : tenantHost ? (
                  <Link
                    to="/login"
                    onClick={() => setOpen(false)}
                    className="rounded-md px-3 py-2.5 text-base font-medium hover:bg-muted"
                  >
                    Sign in
                  </Link>
                ) : (
                  <>
                    <Link to="/" onClick={() => setOpen(false)} className="flex min-h-12 w-full items-center justify-center px-3 py-3 text-center text-xl font-semibold text-slate-800 hover:text-primary">Home</Link>
                    {([
                      { label: "About", to: "/about" as const, children: [{ label: "About OneCore", to: "/about" as const }, { label: "Careers", to: "/careers" as const }, { label: "Trust & Security", to: "/trust" as const }] },
                      { label: "Solutions", to: "/solutions" as const, children: [{ label: "Industry solutions", to: "/solutions" as const }, { label: "Technology services", to: "/services" as const }] },
                      { label: "Products", to: "/products" as const, children: [{ label: "All products & platforms", to: "/products" as const }, ...offerings.slice(0, 8).map((item) => ({ label: item.name, to: ("/products/" + item.slug) as any }))] },
                    ]).map((group) => (
                      <div key={group.label} className="border-b border-border/60">
                        <div className="relative flex min-h-12 w-full items-center justify-center gap-2">
                          <Link to={group.to} onClick={() => setOpen(false)} className="flex flex-1 items-center justify-center px-12 py-3 text-center text-xl font-semibold text-slate-800 hover:text-primary">{group.label}</Link>
                          <button type="button" aria-label={"Toggle " + group.label + " links"} aria-expanded={expandedMenu === group.label} onClick={() => setExpandedMenu(expandedMenu === group.label ? null : group.label)} className="absolute right-1 inline-flex size-10 items-center justify-center rounded-md bg-rose-100 text-slate-800">
                            <ChevronDown className={"size-5 transition-transform " + (expandedMenu === group.label ? "rotate-180" : "")} />
                          </button>
                        </div>
                        {expandedMenu === group.label && <div className="grid justify-items-center gap-1 pb-3 text-center">{group.children.map((child) => <Link key={child.label} to={child.to} onClick={() => setOpen(false)} className="w-full rounded-md px-3 py-2.5 text-center text-sm text-muted-foreground hover:bg-muted hover:text-foreground">{child.label}</Link>)}</div>}
                      </div>
                    ))}
                    <Link to="/news" onClick={() => setOpen(false)} className="flex min-h-12 w-full items-center justify-center px-3 py-3 text-center text-xl font-semibold text-slate-800 hover:text-primary">Blog</Link>
                    <Link to="/support" onClick={() => setOpen(false)} className="flex min-h-12 w-full items-center justify-center px-3 py-3 text-center text-xl font-semibold text-slate-800 hover:text-primary">Let's Talk</Link>
                    <Button className="mt-7 min-h-16 w-full rounded-xl bg-orange-600 text-base font-bold text-white hover:bg-orange-700" variant="hero" asChild>
                      <Link to="/support" onClick={() => setOpen(false)} className="flex w-full items-center justify-center gap-3 text-center">Request a Quote <span aria-hidden="true">→</span></Link>
                    </Button>
                  </>
                )}
              </nav>
            </SheetContent>
          </Sheet>}
        </div>
      </div>
      {searchOpen && !tenantHost && !authenticated && !token && (
        <form role="search" className="border-t bg-background px-5 py-3" onSubmit={(event) => { event.preventDefault(); const query = searchTerm.trim(); if (query) void navigate({ to: "/search", search: { q: query } }); setSearchOpen(false); }}>
          <div className="mx-auto flex max-w-3xl gap-2">
            <input autoFocus value={searchTerm} onChange={(event) => setSearchTerm(event.target.value)} aria-label="Search OneCore" placeholder="Search products, solutions and services…" className="min-h-11 min-w-0 flex-1 rounded-lg border bg-card px-4 text-sm" />
            <Button type="submit" variant="hero" disabled={!searchTerm.trim()}>Search</Button>
          </div>
        </form>
      )}
    </header>
  );
}
