import { useEffect, useMemo, useState } from "react";
import { Link, useLocation, useNavigate } from "@tanstack/react-router";
import {
  ChevronDown,
  LogOut,
  Menu,
  Settings,
  LayoutDashboard,
  ShieldCheck,
  Bell,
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
  setActiveOrganizationId,
  useAuthSession,
} from "@/lib/api";
import { companyNav, primaryNav } from "@/lib/site";
import { Logo } from "./Logo";
import {
  applyTenantBrand,
  isPlatformHostname,
  safeTenantLogoUrl,
  type TenantHostBrandResponse,
} from "@/lib/tenant-branding";
import { ThemeToggle } from "./ThemeToggle";

const linkBase =
  "rounded-lg px-3 py-2.5 text-sm font-medium text-muted-foreground transition-colors hover:bg-muted hover:text-foreground";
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
  const pathname = useLocation({ select: (location) => location.pathname });
  const navigate = useNavigate();
  const { token, ready } = useAuthSession();
  const [organizationId, setOrganizationId] = useState<string | null>(() =>
    getActiveOrganizationId(),
  );
  const hostname = typeof window === "undefined" ? "" : window.location.hostname.toLowerCase();
  const tenantHost = !!hostname && !isPlatformHostname(hostname);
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
    <Logo />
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
        className="flex items-center gap-2 rounded-md px-3 py-2.5 text-sm font-medium hover:bg-muted"
      >
        <LayoutDashboard className="size-4" /> Dashboard
      </Link>
      <Link
        to="/account/security"
        onClick={() => setOpen(false)}
        className="flex items-center gap-2 rounded-md px-3 py-2.5 text-sm font-medium hover:bg-muted"
      >
        <ShieldCheck className="size-4" /> Account security & devices
      </Link>
      {modules.map((key) =>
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
            params={{ module: key }}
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
        className="flex w-full items-center gap-2 rounded-md px-3 py-2.5 text-left text-sm font-medium text-destructive hover:bg-muted"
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
    <header className="sticky top-0 z-40 border-b border-border/80 bg-background/90 shadow-[0_8px_30px_-24px_rgba(15,23,42,0.45)] backdrop-blur-xl">
      <div className="container-page flex h-[4.5rem] items-center gap-4">
        {brandIdentity}
        {!tenantHost && !authenticated && !token && (
          <nav aria-label="Main" className="ml-4 hidden items-center xl:flex">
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
            <DropdownMenu>
              <DropdownMenuTrigger className={`${linkBase} inline-flex items-center gap-1`}>
                Company <ChevronDown className="size-3.5" />
              </DropdownMenuTrigger>
              <DropdownMenuContent align="start" className="w-72 p-1.5">
                {companyNav.map((item) => (
                  <DropdownMenuItem
                    key={item.to}
                    asChild
                    className="cursor-pointer flex-col items-start gap-0.5 px-3 py-2"
                  >
                    <Link to={item.to}>
                      <span className="text-sm font-medium text-foreground">{item.label}</span>
                      <span className="text-xs text-muted-foreground">{item.description}</span>
                    </Link>
                  </DropdownMenuItem>
                ))}
              </DropdownMenuContent>
            </DropdownMenu>
          </nav>
        )}
        <div className="ml-auto flex items-center gap-2">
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
                <Button variant="ghost" asChild className="hidden sm:inline-flex">
                  <Link to="/login">Customer login</Link>
                </Button>
                <Button variant="hero" asChild className="hidden sm:inline-flex">
                  <Link to="/register">Get Started</Link>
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
                  {
                    <DropdownMenu>
                      <DropdownMenuTrigger
                        className={`${linkBase} inline-flex items-center gap-1`}
                        aria-label="Open assigned workspace features"
                      >
                        My features <ChevronDown className="size-3.5" />
                      </DropdownMenuTrigger>
                      <DropdownMenuContent
                        align="end"
                        className="max-h-[70vh] w-72 overflow-y-auto"
                      >
                        {modules.filter((key) => key !== "customer-admin" && key !== "permissions")
                          .length ? (
                          modules
                            .filter((key) => key !== "customer-admin" && key !== "permissions")
                            .map((key) => (
                              <DropdownMenuItem key={key} asChild>
                                {key === "support" ? (
                                  <Link to="/app/support">{moduleLabels[key]}</Link>
                                ) : (
                                  <Link to="/app/$module" params={{ module: key }}>
                                    {moduleLabels[key]}
                                  </Link>
                                )}
                              </DropdownMenuItem>
                            ))
                        ) : (
                          <div className="px-3 py-3 text-xs text-muted-foreground">
                            {access.isPending
                              ? "Loading your assigned features…"
                              : access.isError
                                ? "Could not load features. Open your dashboard and retry."
                                : "No business modules are currently assigned to this organization."}
                            <Link
                              to="/app"
                              className="mt-2 block font-semibold text-primary underline"
                            >
                              Open workspace dashboard
                            </Link>
                          </div>
                        )}
                      </DropdownMenuContent>
                    </DropdownMenu>
                  }
                  {modules.includes("customer-admin") && (
                    <Button variant="ghost" asChild>
                      <Link to="/app/$module" params={{ module: "customer-admin" }}>
                        <Settings className="mr-2 size-4" />
                        Settings
                      </Link>
                    </Button>
                  )}
                  {modules.includes("permissions") && (
                    <Button variant="ghost" asChild>
                      <Link to="/app/$module" params={{ module: "permissions" }}>
                        <ShieldCheck className="mr-2 size-4" />
                        Permissions
                      </Link>
                    </Button>
                  )}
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
          <Sheet open={open} onOpenChange={setOpen}>
            <SheetTrigger asChild>
              <Button variant="ghost" size="icon" className="xl:hidden" aria-label="Open menu">
                <Menu />
              </Button>
            </SheetTrigger>
            <SheetContent side="right" className="w-full max-w-sm overflow-y-auto">
              <SheetHeader>
                <SheetTitle className="text-left">{brandIdentity}</SheetTitle>
              </SheetHeader>
              <nav aria-label="Mobile" className="mt-6 flex flex-col gap-1 px-4 pb-8">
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
                    {primaryNav.map((item) => (
                      <Link
                        key={item.to}
                        to={item.to}
                        onClick={() => setOpen(false)}
                        className="rounded-md px-3 py-2.5 text-base font-medium hover:bg-muted"
                      >
                        {item.label}
                      </Link>
                    ))}
                    <p className="eyebrow mt-5 px-3 pb-1 text-muted-foreground">Company</p>
                    {companyNav.map((item) => (
                      <Link
                        key={item.to}
                        to={item.to}
                        onClick={() => setOpen(false)}
                        className="rounded-md px-3 py-2.5 text-base font-medium hover:bg-muted"
                      >
                        {item.label}
                      </Link>
                    ))}
                    <div className="mt-6 grid grid-cols-2 gap-2">
                      <Button variant="outline" asChild>
                        <Link to="/login" onClick={() => setOpen(false)}>
                          Customer login
                        </Link>
                      </Button>
                      <Button variant="hero" asChild>
                        <Link to="/register" onClick={() => setOpen(false)}>
                          Get Started
                        </Link>
                      </Button>
                    </div>
                    <Link
                      to="/developers/login"
                      onClick={() => setOpen(false)}
                      className="rounded-md px-3 py-2 text-sm text-muted-foreground underline"
                    >
                      Developer sign in
                    </Link>
                  </>
                )}
              </nav>
            </SheetContent>
          </Sheet>
        </div>
      </div>
    </header>
  );
}
