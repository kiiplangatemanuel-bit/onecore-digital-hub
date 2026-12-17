import { useEffect, useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  Bell,
  BookOpen,
  Boxes,
  Building2,
  ChartNoAxesCombined,
  Check,
  CheckCircle2,
  ChevronRight,
  ClipboardList,
  FileText,
  GitBranch,
  GraduationCap,
  HeartPulse,
  Headset,
  LayoutDashboard,
  LogOut,
  Mail,
  Package,
  Plug,
  Search,
  Settings,
  ShieldCheck,
  ShoppingCart,
  Users,
  Workflow,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { Section, EmptyNotice } from "@/components/site/blocks";
import {
  api,
  apiRequest,
  describeApiError,
  getAccessToken,
  getActiveOrganizationId,
} from "@/lib/api";
import { pageHead } from "@/lib/site";
import { toggleAllMemberBranches, toggleMemberBranchScope } from "@/lib/branch-scope";
import { toast } from "sonner";
import { OrganizationIntegrationsPanel } from "@/components/integrations/IntegrationRegistryPanels";

type Branch = { id: string; code: string; name: string; address?: string; is_active?: boolean };
type Invitation = {
  id: number;
  email: string;
  role: string;
  branch_scope: string;
  expires_at: string;
  accepted_at?: string | null;
  revoked_at?: string | null;
};
type Member = {
  id: number;
  user_id: number;
  email: string;
  full_name: string;
  role: string;
  branch_scope: string;
  is_active: boolean;
  user_is_active: boolean;
};
type MemberEdit = { role: string; branch_scope: string };

export function buildModuleActivationPayload(selectedModules: string[], entitledModules: string[]) {
  const selected = [
    ...new Set(selectedModules.map((module) => module.trim().toLowerCase())),
  ].sort();
  const entitled = new Set(entitledModules.map((module) => module.trim().toLowerCase()));
  const unsupported = selected.filter((module) => !entitled.has(module));
  if (unsupported.length)
    throw new Error(
      "Modules are not included in this organization's active subscription: " +
        unsupported.join(", "),
    );
  return { modules: selected };
}
type AuditEventRow = {
  id: number;
  actor_user_id: number | null;
  actor_name: string | null;
  actor_email: string | null;
  action: string;
  resource_type: string;
  resource_id: string;
  detail: string;
  created_at: string | null;
};
type AuditHistoryPage = {
  items: AuditEventRow[];
  has_more: boolean;
  next_before_id: number | null;
};
type WorkflowNotification = {
  id: number;
  title: string;
  message: string;
  notification_type: string;
  module_key: string;
  is_read: boolean;
  created_at: string;
  branch_id: string | null;
};
export const MEMBER_ROLE_OPTIONS = [
  "org_admin",
  "branch_admin",
  "manager",
  "accountant",
  "staff",
  "viewer",
  "teacher",
  "guardian",
  "school_admin",
  "hr_admin",
  "hr_manager",
  "payroll_manager",
  "payroll_approver",
  "payroll_payment",
  "payroll_accounting",
  "sacco_officer",
  "sacco_manager",
  "sacco_kyc_approver",
  "sacco_treasurer",
  "sacco_auditor",
  "sacco_credit_officer",
  "sacco_credit_approver",
  "sacco_guarantor_verifier",
  "developer",
  "hospital_clinician",
  "hospital_nurse",
  "hospital_receptionist",
  "pharmacist",
  "laboratory_technician",
  "hotel_receptionist",
  "hotel_manager",
  "property_officer",
  "property_manager",
  "finance_controller",
  "finance_approver",
] as const;
export const INVITABLE_MEMBER_ROLE_OPTIONS = [
  "branch_admin",
  "manager",
  "accountant",
  "staff",
  "viewer",
  "hr_admin",
  "hr_manager",
  "payroll_manager",
  "payroll_approver",
  "payroll_payment",
  "payroll_accounting",
  "sacco_officer",
  "sacco_manager",
  "sacco_kyc_approver",
  "sacco_treasurer",
  "sacco_auditor",
  "sacco_credit_officer",
  "sacco_credit_approver",
  "sacco_guarantor_verifier",
  "hospital_clinician",
  "hospital_nurse",
  "hospital_receptionist",
  "pharmacist",
  "laboratory_technician",
  "hotel_receptionist",
  "hotel_manager",
  "property_officer",
  "property_manager",
  "finance_controller",
  "finance_approver",
] as const;

export function hasOrganizationAdminPortalAccess(
  access: { role?: string; modules?: string[] } | null | undefined,
): boolean {
  return (
    (access?.role ?? "").toLowerCase() === "org_admin" &&
    (access?.modules ?? []).includes("customer-admin")
  );
}

export const Route = createFileRoute("/app/customer-admin")({
  head: () =>
    pageHead({
      title: "Organization setup and staff",
      description: "Set up your organization, branches and staff access.",
      path: "/app/customer-admin",
      noindex: true,
    }),
  component: OrganizationAdmin,
});

function OrganizationAdmin() {
  const token = getAccessToken();
  const orgId = getActiveOrganizationId();
  const client = useQueryClient();
  const workspaceAccess = useQuery({
    queryKey: ["org-admin-effective-access", orgId],
    queryFn: () => apiRequest<{ role: string; modules: string[] }>("/workspace/access"),
    enabled: !!token && !!orgId,
    retry: false,
  });

  const [branchCode, setBranchCode] = useState("");
  const [branchName, setBranchName] = useState("");
  const [branchAddress, setBranchAddress] = useState("");
  const [email, setEmail] = useState("");
  const [role, setRole] = useState("staff");
  const [branchScope, setBranchScope] = useState("*");
  const [memberEdits, setMemberEdits] = useState<Record<number, MemberEdit>>({});
  const [profileForm, setProfileForm] = useState({
    name: "",
    industry: "general",
    country: "KE",
    currency: "KES",
    timezone: "Africa/Nairobi",
    mfa_required: false,
  });
  const [enabledModules, setEnabledModules] = useState<string[]>([]);
  const [navSearch, setNavSearch] = useState("");
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [auditBeforeId, setAuditBeforeId] = useState<number | null>(null);
  const branches = useQuery({
    queryKey: ["org-admin-branches", orgId],
    queryFn: () => apiRequest<Branch[]>("/branches/admin"),
    enabled: !!token && !!orgId,
    retry: false,
  });
  const invitations = useQuery({
    queryKey: ["org-admin-invitations", orgId],
    queryFn: () => apiRequest<Invitation[]>("/invitations"),
    enabled: !!token && !!orgId,
    retry: false,
  });
  const members = useQuery({
    queryKey: ["org-admin-members", orgId],
    queryFn: () => apiRequest<Member[]>("/members"),
    enabled: !!token && !!orgId,
    retry: false,
  });
  const organization = useQuery({
    queryKey: ["org-admin-profile", orgId],
    queryFn: () =>
      apiRequest<{
        name: string;
        industry: string;
        country: string;
        currency: string;
        timezone: string;
        mfa_required: boolean;
      }>("/workspace/organization"),
    enabled: !!token && !!orgId,
    retry: false,
  });
  const moduleAccess = useQuery({
    queryKey: ["org-admin-modules", orgId],
    queryFn: () =>
      apiRequest<{
        entitled_modules: string[];
        enabled_modules: string[];
        available_to_activate: string[];
        not_entitled: string[];
        subscription_status: string;
        plan_code: string | null;
      }>("/workspace/modules"),
    enabled: !!token && !!orgId,
    retry: false,
  });
  const auditHistory = useQuery({
    queryKey: ["org-admin-audit-history", orgId, auditBeforeId],
    queryFn: () =>
      apiRequest<AuditHistoryPage>(
        `/audit-history?limit=50${auditBeforeId ? `&before_id=${auditBeforeId}` : ""}`,
      ),
    enabled: !!token && !!orgId,
    retry: false,
  });
  const notifications = useQuery({
    queryKey: ["org-admin-notifications", orgId],
    queryFn: () => apiRequest<WorkflowNotification[]>("/workflows/notifications"),
    enabled: !!token && !!orgId,
    retry: false,
  });
  const assignableBranches = branches.data?.filter((branch) => branch.is_active !== false) ?? [];
  const refresh = () => {
    void client.invalidateQueries({ queryKey: ["org-admin-branches", orgId] });
    void client.invalidateQueries({ queryKey: ["org-admin-invitations", orgId] });
    void client.invalidateQueries({ queryKey: ["org-admin-members", orgId] });
    void client.invalidateQueries({ queryKey: ["organizations"] });
  };
  const markNotificationRead = useMutation({
    mutationFn: (id: number) =>
      apiRequest(`/workflows/notifications/${id}/read`, { method: "POST" }),
    onSuccess: () =>
      void client.invalidateQueries({ queryKey: ["org-admin-notifications", orgId] }),
    onError: (e) => toast.error(describeApiError(e)),
  });
  useEffect(() => {
    setAuditBeforeId(null);
  }, [orgId]);
  useEffect(() => {
    if (organization.data)
      setProfileForm({
        name: organization.data.name,
        industry: organization.data.industry,
        country: organization.data.country,
        currency: organization.data.currency,
        timezone: organization.data.timezone,
        mfa_required: organization.data.mfa_required,
      });
  }, [organization.data]);
  useEffect(() => {
    if (moduleAccess.data) setEnabledModules(moduleAccess.data.enabled_modules);
  }, [moduleAccess.data]);
  const saveProfile = useMutation({
    mutationFn: () => apiRequest("/workspace/organization", { method: "PUT", body: profileForm }),
    onSuccess: () => {
      toast.success("Organization settings updated");
      void client.invalidateQueries({ queryKey: ["org-admin-profile", orgId] });
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const saveModules = useMutation({
    mutationFn: () =>
      apiRequest("/workspace/modules", {
        method: "PUT",
        body: buildModuleActivationPayload(
          enabledModules,
          moduleAccess.data?.entitled_modules ?? [],
        ),
      }),
    onSuccess: () => {
      toast.success("Assigned module access updated");
      void client.invalidateQueries({ queryKey: ["org-admin-modules", orgId] });
      void client.invalidateQueries({ queryKey: ["workspace-access", orgId] });
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const addBranch = useMutation({
    mutationFn: () =>
      apiRequest<Branch>("/branches", {
        method: "POST",
        body: {
          code: branchCode.trim().toUpperCase(),
          name: branchName.trim(),
          address: branchAddress.trim(),
        },
      }),
    onSuccess: () => {
      toast.success("Branch created");
      setBranchCode("");
      setBranchName("");
      setBranchAddress("");
      refresh();
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const setBranchStatus = useMutation({
    mutationFn: (input: { id: string; is_active: boolean }) =>
      apiRequest(`/branches/${input.id}/status`, {
        method: "PATCH",
        body: {
          is_active: input.is_active,
          reason: "Organization administrator branch lifecycle update",
        },
      }),
    onSuccess: () => {
      toast.success("Branch status updated");
      refresh();
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const invite = useMutation({
    mutationFn: () =>
      apiRequest<Invitation>("/invitations", {
        method: "POST",
        body: { email: email.trim().toLowerCase(), role, branch_scope: branchScope },
      }),
    onSuccess: () => {
      toast.success("Invitation email queued");
      setEmail("");
      refresh();
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const revoke = useMutation({
    mutationFn: (id: number) => apiRequest<void>(`/invitations/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      toast.success("Invitation revoked");
      refresh();
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const updateMember = useMutation({
    mutationFn: (input: { id: number; role: string; branch_scope: string; is_active: boolean }) =>
      apiRequest<Member>(`/members/${input.id}`, {
        method: "PATCH",
        body: { role: input.role, branch_scope: input.branch_scope, is_active: input.is_active },
      }),
    onSuccess: () => {
      toast.success("Staff access updated");
      refresh();
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  if (!token)
    return (
      <SiteLayout>
        <Section>
          <EmptyNotice
            title="Sign in required"
            body="Sign in to manage your organization."
            action={
              <Link className="text-primary underline" to="/login">
                Sign in
              </Link>
            }
          />
        </Section>
      </SiteLayout>
    );
  if (!orgId)
    return (
      <SiteLayout>
        <Section>
          <EmptyNotice
            title="Choose an organization"
            body="Return to your workspace and select the organization you want to configure."
            action={
              <Link className="text-primary underline" to="/app">
                Open workspace
              </Link>
            }
          />
        </Section>
      </SiteLayout>
    );
  if (workspaceAccess.isPending)
    return (
      <SiteLayout>
        <Section>
          <p className="rounded-xl border bg-card p-5 text-sm text-muted-foreground">
            Verifying organization administration access…
          </p>
        </Section>
      </SiteLayout>
    );
  if (workspaceAccess.isError)
    return (
      <SiteLayout>
        <Section>
          <EmptyNotice
            title="Organization access could not be verified"
            body={describeApiError(workspaceAccess.error)}
            action={
              <Link className="text-primary underline" to="/app">
                Return to workspace
              </Link>
            }
          />
        </Section>
      </SiteLayout>
    );
  if (!hasOrganizationAdminPortalAccess(workspaceAccess.data))
    return (
      <SiteLayout>
        <Section>
          <EmptyNotice
            title="Organization administrator access required"
            body="Only an organization administrator can manage organization-wide settings, members, permissions, invitations and audit history."
            action={
              <Link className="text-primary underline" to="/app">
                Return to workspace
              </Link>
            }
          />
        </Section>
      </SiteLayout>
    );
  const activeInvites = invitations.data?.filter((x) => !x.accepted_at && !x.revoked_at) ?? [];
  const activeMembers =
    members.data?.filter((member) => member.is_active && member.user_is_active) ?? [];
  const roleAccessibleModules = enabledModules.filter(
    (module) =>
      workspaceAccess.data?.modules.includes(module) &&
      !["customer-admin", "permissions"].includes(module),
  );
  const moduleLabels: Record<string, string> = {
    crm: "CRM & Sales",
    billing: "Billing & Invoices",
    finance: "Finance & Accounting",
    hr: "HR & Payroll",
    inventory: "Inventory",
    pos: "POS & Retail",
    procurement: "Procurement",
    school: "School Management",
    hospital: "Hospital Operations",
    healthcare: "Healthcare",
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
    website: "Website & Digital Presence",
  };
  const moduleIcons: Record<string, typeof Boxes> = {
    crm: Users,
    billing: ClipboardList,
    finance: ChartNoAxesCombined,
    hr: Users,
    inventory: Package,
    pos: ShoppingCart,
    procurement: Boxes,
    school: GraduationCap,
    hospital: HeartPulse,
    healthcare: HeartPulse,
    pharmacy: HeartPulse,
    laboratory: Activity,
    sacco: Building2,
    property: Building2,
    hotel: Building2,
    restaurant: ShoppingCart,
    industry: Settings,
    documents: FileText,
    developer: Plug,
    reports: ChartNoAxesCombined,
    website: Building2,
  };
  const navGroups = [
    {
      title: "Organization Administration",
      items: [
        { label: "Organization Profile", href: "#org-profile", icon: Building2 },
        { label: "Module Management", href: "#org-modules-settings", icon: Boxes },
        { label: "Users & Roles", href: "#org-members", icon: Users },
        { label: "Roles & Permissions", href: "#org-permissions", icon: ShieldCheck },
        { label: "Branches & Departments", href: "#org-branches", icon: GitBranch },
        { label: "Approval Workflows", href: "/app/workflows", icon: Workflow },
        { label: "Audit Logs", href: "#org-audit-history", icon: FileText },
      ],
    },
    {
      title: "Business Modules",
      items: roleAccessibleModules.map((key) => ({
        label: moduleLabels[key] ?? key.replaceAll("-", " ").replaceAll("_", " "),
        href: "/app/" + key,
        icon: moduleIcons[key] ?? Package,
      })),
    },
    {
      title: "Operations",
      items: [
        {
          label: "Reports & Analytics",
          href: roleAccessibleModules.includes("reports")
            ? "/app/reports"
            : roleAccessibleModules.includes("finance")
              ? "/app/finance"
              : "/app",
          icon: ChartNoAxesCombined,
        },
        { label: "Subscriptions & Billing", href: "#org-billing", icon: ClipboardList },
        { label: "Integrations", href: "#org-integrations", icon: Plug },
        { label: "Notifications", href: "#org-notifications", icon: Bell },
        { label: "System Settings", href: "#org-profile-settings", icon: Settings },
      ],
    },
    {
      title: "Support",
      items: [
        { label: "Help & Support", href: "/app/support", icon: Headset },
        { label: "Knowledge Base", href: "/app/knowledge-base", icon: BookOpen },
      ],
    },
  ];
  const recentActivity = (auditHistory.data?.items ?? []).slice(0, 4);
  const unreadNotifications = (notifications.data ?? []).filter((item) => !item.is_read).length;
  const dashboardErrors = [
    { label: "Employees", error: members.isError ? members.error : null },
    { label: "Branches", error: branches.isError ? branches.error : null },
    { label: "Invitations", error: invitations.isError ? invitations.error : null },
    { label: "Organization profile", error: organization.isError ? organization.error : null },
    { label: "Modules", error: moduleAccess.isError ? moduleAccess.error : null },
    { label: "Audit history", error: auditHistory.isError ? auditHistory.error : null },
    { label: "Notifications", error: notifications.isError ? notifications.error : null },
  ].filter((item): item is { label: string; error: unknown } => item.error !== null);
  const navItemVisible = (label: string) =>
    !navSearch.trim() || label.toLowerCase().includes(navSearch.trim().toLowerCase());
  return (
    <div className="min-h-screen bg-white text-slate-900">
      <div className="flex min-h-screen">
        <aside
          className={`fixed inset-y-0 left-0 z-40 flex w-64 shrink-0 flex-col border-r border-slate-200 bg-white text-slate-900 shadow-xl transition-transform lg:sticky lg:top-0 lg:h-screen lg:translate-x-0 ${sidebarOpen ? "translate-x-0" : "-translate-x-full"}`}
        >
          <div className="flex h-[76px] items-center gap-3 border-b border-slate-200 px-5">
            <div className="grid size-10 place-items-center rounded-xl bg-rose-500 shadow-lg">
              <Boxes className="size-6 text-white" />
            </div>
            <div>
              <p className="text-lg font-bold leading-tight">OneCore</p>
              <p className="text-[11px] text-slate-500">Digital Hub</p>
            </div>
            <button
              type="button"
              aria-label="Close navigation"
              onClick={() => setSidebarOpen(false)}
              className="ml-auto rounded-md p-2 text-slate-700 hover:bg-slate-100 lg:hidden"
            >
              ×
            </button>
          </div>
          <div className="border-b border-slate-200 p-3">
            <div className="flex items-center gap-2 rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-700">
              <ShieldCheck className="size-4 text-emerald-300" /> Organization workspace
            </div>
          </div>
          <nav
            aria-label="Organization administration"
            className="min-h-0 flex-1 space-y-5 overflow-y-auto px-3 py-4"
          >
            <div>
              <p className="mb-2 px-2 text-[10px] font-bold uppercase tracking-[.14em] text-slate-400">
                Main
              </p>
              <a
                href="#org-dashboard"
                onClick={() => setSidebarOpen(false)}
                className="flex items-center gap-3 rounded-lg bg-[#d92332] px-3 py-2.5 text-sm font-semibold text-white shadow"
              >
                <LayoutDashboard className="size-4" />
                Dashboard
              </a>
            </div>
            {navGroups.map((group) => {
              const items = group.items.filter((item) => navItemVisible(item.label));
              return items.length ? (
                <div key={group.title}>
                  <p className="mb-2 px-2 text-[10px] font-bold uppercase tracking-[.12em] text-slate-400">
                    {group.title}
                  </p>
                  <div className="space-y-1">
                    {items.map((item) => (
                      <a
                        key={item.label}
                        href={item.href}
                        onClick={() => setSidebarOpen(false)}
                        className="flex items-center gap-3 rounded-lg px-3 py-2 text-[13px] text-slate-700 transition hover:bg-slate-100"
                      >
                        <span className="grid size-5 shrink-0 place-items-center">
                          <item.icon className="size-4" />
                        </span>
                        <span className="min-w-0 flex-1 truncate">{item.label}</span>
                      </a>
                    ))}
                  </div>
                </div>
              ) : null;
            })}
          </nav>
          <div className="border-t border-slate-200 px-4 py-3">
            <p className="text-[10px] text-slate-500">Secure · Scalable · Reliable</p>
          </div>
        </aside>
        {sidebarOpen && (
          <button
            type="button"
            aria-label="Close navigation overlay"
            onClick={() => setSidebarOpen(false)}
            className="fixed inset-0 z-30 bg-slate-950/50 lg:hidden"
          />
        )}
        <div className="min-w-0 flex-1">
          <header className="sticky top-0 z-20 flex min-h-[76px] flex-wrap items-center gap-3 border-b border-slate-200 bg-white/95 px-4 py-3 shadow-sm backdrop-blur sm:px-6">
            <button
              type="button"
              aria-label="Open navigation"
              onClick={() => setSidebarOpen(true)}
              className="rounded-lg border p-2 text-slate-600 hover:bg-slate-50 lg:hidden"
            >
              <LayoutDashboard className="size-4" />
            </button>
            <div className="min-w-0 flex-1">
              <p className="text-[10px] font-semibold uppercase tracking-[.14em] text-[#d92332]">
                OneCore Digital Hub
              </p>
              <h1 className="truncate text-xl font-bold tracking-tight text-slate-900 sm:text-2xl">
                Organization Admin
              </h1>
              <p className="hidden text-xs text-slate-500 sm:block">
                Manage your organization, people, modules and operations.
              </p>
            </div>
            <div className="relative hidden w-56 md:block">
              <Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-slate-400" />
              <input
                aria-label="Search dashboard navigation"
                placeholder="Search sections…"
                value={navSearch}
                onChange={(event) => setNavSearch(event.target.value)}
                className="h-10 w-full rounded-full border border-slate-200 bg-slate-50 pl-9 pr-3 text-xs outline-none focus:border-[#d92332]"
              />
            </div>
            <span className="inline-flex items-center gap-2 rounded-full bg-emerald-50 px-3 py-2 text-xs font-semibold text-emerald-700">
              <span className="size-2 rounded-full bg-emerald-500" />
              {workspaceAccess.isSuccess ? "Workspace connected" : "Checking access"}
            </span>
            <a
              href="#org-notifications"
              aria-label={"Notifications, " + unreadNotifications + " unread"}
              className="relative grid size-10 place-items-center rounded-full border border-slate-200 bg-white text-slate-600 hover:bg-rose-50"
            >
              <Bell className="size-4" />
              {unreadNotifications > 0 && (
                <span className="absolute right-1 top-1 size-2 rounded-full bg-[#d92332]" />
              )}
            </a>
            <div className="hidden items-center gap-2 rounded-full border border-slate-200 px-3 py-2 text-xs text-slate-600 sm:flex">
              <span className="grid size-7 place-items-center rounded-full bg-rose-100 font-bold text-[#b91c2b]">
                {String(organization.data?.name ?? "O")
                  .slice(0, 1)
                  .toUpperCase()}
              </span>
              <span className="max-w-32 truncate">
                {organization.data?.name ?? "Organization Admin"}
              </span>
            </div>
            <button
              type="button"
              onClick={() => {
                api.logout();
                window.location.assign("/login");
              }}
              className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-[#b91c2b] transition hover:bg-rose-50"
              aria-label="Log out"
            >
              <LogOut className="size-4" />
              Log out
            </button>
          </header>
          <main className="min-w-0 px-3 py-5 sm:px-5 lg:px-7">
            <div id="org-dashboard" className="flex flex-wrap items-end justify-between gap-3">
              <div>
                <h1 className="text-2xl font-bold tracking-tight text-slate-900">Welcome back!</h1>
                <p className="mt-1 text-sm text-slate-600">
                  Manage your organization, modules and operations efficiently.
                </p>
              </div>
              <span className="rounded-lg border bg-white px-3 py-2 text-xs text-slate-600">
                Organization ID: {orgId}
              </span>
            </div>
            {dashboardErrors.length > 0 && (
              <div
                role="alert"
                className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900"
              >
                <p className="font-semibold">Some organization data could not be loaded.</p>
                <ul className="mt-1 list-inside list-disc">
                  {dashboardErrors.map((item) => (
                    <li key={item.label}>
                      {item.label}: {describeApiError(item.error)}
                    </li>
                  ))}
                </ul>
              </div>
            )}
            <section className="grid gap-3 sm:grid-cols-2 2xl:grid-cols-4">
              <DashboardMetric
                icon={<Users className="size-6" />}
                label="Total Employees"
                value={activeMembers.length}
                detail="Manage users and roles"
                href="#org-members"
                tone="blue"
              />
              <DashboardMetric
                icon={<Boxes className="size-6" />}
                label="Active Modules"
                value={
                  moduleAccess.data
                    ? enabledModules.length + " / " + moduleAccess.data.entitled_modules.length
                    : "—"
                }
                detail="Configure modules"
                href="#org-modules-settings"
                tone="green"
              />
              <DashboardMetric
                icon={<GitBranch className="size-6" />}
                label="Branches"
                value={branches.data?.length ?? "—"}
                detail="Manage branches"
                href="#org-branches"
                tone="purple"
              />
              <DashboardMetric
                icon={<ClipboardList className="size-6" />}
                label="Pending Invitations"
                value={activeInvites.length}
                detail="Review invitations"
                href="#org-members"
                tone="orange"
              />
            </section>
            <section className="grid gap-4 xl:grid-cols-[minmax(0,1.5fr)_minmax(280px,.8fr)]">
              <div className="rounded-xl border bg-white p-5 shadow-sm">
                <div className="flex items-center justify-between gap-3">
                  <div>
                    <h2 className="font-semibold text-slate-900">Organization Overview</h2>
                    <p className="mt-1 text-xs text-slate-500">
                      Live membership and module configuration from your organization.
                    </p>
                  </div>
                  <ChartNoAxesCombined className="size-5 text-[#d92332]" />
                </div>
                <div className="mt-5 grid gap-3 sm:grid-cols-3">
                  <Insight label="Active employees" value={activeMembers.length.toLocaleString()} />
                  <Insight
                    label="Configured branches"
                    value={(
                      branches.data?.filter((branch) => branch.is_active !== false).length ?? 0
                    ).toLocaleString()}
                  />
                  <Insight
                    label="Pending invitations"
                    value={activeInvites.length.toLocaleString()}
                  />
                </div>
                <div className="mt-5 border-t pt-4">
                  <h3 className="text-sm font-semibold">Key insights</h3>
                  <div className="mt-3 grid gap-2 sm:grid-cols-2">
                    <p className="rounded-lg bg-emerald-50 p-3 text-sm text-emerald-800">
                      <CheckCircle2 className="mr-2 inline size-4" /> {enabledModules.length}{" "}
                      modules currently activated
                    </p>
                    <p className="rounded-lg bg-rose-50 p-3 text-sm text-[#b91c2b]">
                      <ShieldCheck className="mr-2 inline size-4" /> Access governed by roles and
                      branch scope
                    </p>
                  </div>
                </div>
              </div>
              <div className="rounded-xl border bg-white p-5 shadow-sm" id="org-profile">
                <div className="flex items-center justify-between">
                  <h2 className="font-semibold text-slate-900">Organization Information</h2>
                  <Building2 className="size-5 text-[#d92332]" />
                </div>
                <p className="mt-4 text-lg font-bold text-slate-900">
                  {organization.data?.name ?? "Loading organization…"}
                </p>
                <span className="mt-1 inline-flex rounded-full bg-emerald-50 px-2 py-1 text-xs font-semibold text-emerald-700">
                  ● Active workspace
                </span>
                <dl className="mt-4 space-y-2 text-sm text-slate-600">
                  <div className="flex justify-between gap-2">
                    <dt>Organization ID</dt>
                    <dd className="font-medium">{orgId}</dd>
                  </div>
                  <div className="flex justify-between gap-2">
                    <dt>Industry</dt>
                    <dd className="font-medium">{organization.data?.industry ?? "—"}</dd>
                  </div>
                  <div className="flex justify-between gap-2">
                    <dt>Subscription</dt>
                    <dd className="font-medium">{moduleAccess.data?.plan_code ?? "—"}</dd>
                  </div>
                  <div className="flex justify-between gap-2">
                    <dt>MFA policy</dt>
                    <dd className="font-medium">
                      {organization.data?.mfa_required ? "Required" : "Not required"}
                    </dd>
                  </div>
                </dl>
                <a
                  href="#org-profile-settings"
                  className="mt-4 inline-flex items-center gap-1 text-sm font-semibold text-[#d92332]"
                >
                  View profile <ChevronRight className="size-4" />
                </a>
              </div>
            </section>
            <section className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(260px,.8fr)_minmax(240px,.75fr)]">
              <div id="org-modules" className="rounded-xl border bg-white p-5 shadow-sm">
                <div className="flex items-center justify-between gap-2">
                  <h2 className="font-semibold text-slate-900">Modules Status</h2>
                  <a href="#org-modules-settings" className="text-xs font-semibold text-[#d92332]">
                    View all →
                  </a>
                </div>
                <div className="mt-3 grid grid-cols-2 gap-2">
                  {(moduleAccess.data?.entitled_modules ?? []).map((module) => {
                    const Icon = moduleIcons[module] ?? Package;
                    const active = enabledModules.includes(module);
                    return (
                      <div key={module} className="rounded-lg border p-3 text-center">
                        <Icon className="mx-auto size-6 text-[#d92332]" />
                        <p className="mt-2 text-xs font-semibold text-slate-800">
                          {moduleLabels[module] ?? module.replaceAll("-", " ")}
                        </p>
                        <p
                          className={
                            "mt-1 text-xs font-semibold " +
                            (active ? "text-emerald-600" : "text-slate-500")
                          }
                        >
                          ● {active ? "Active" : "Not active"}
                        </p>
                      </div>
                    );
                  })}
                </div>
                {moduleAccess.isError && (
                  <p role="alert" className="mt-2 text-xs text-destructive">
                    {describeApiError(moduleAccess.error)}
                  </p>
                )}
              </div>
              <div id="org-audit" className="rounded-xl border bg-white p-5 shadow-sm">
                <div className="flex items-center justify-between gap-2">
                  <h2 className="font-semibold text-slate-900">Recent Activity</h2>
                  <span className="text-xs text-[#d92332]">Audit history</span>
                </div>
                <div className="mt-3 space-y-3">
                  {recentActivity.map((event) => (
                    <div key={event.id} className="flex gap-3 border-b pb-3 last:border-0">
                      <span className="mt-1 size-2 rounded-full bg-[#d92332]" />
                      <div className="min-w-0">
                        <p className="text-sm font-medium text-slate-800">
                          {event.action.replaceAll("_", " ")}
                        </p>
                        <p className="text-xs text-slate-500">
                          {event.actor_name ?? event.actor_email ?? "Member"} ·{" "}
                          {event.resource_type} ·{" "}
                          {event.created_at ? new Date(event.created_at).toLocaleString() : "—"}
                        </p>
                      </div>
                    </div>
                  ))}
                  {!recentActivity.length && (
                    <p className="text-sm text-slate-500">
                      {auditHistory.isPending
                        ? "Loading activity…"
                        : auditHistory.isError
                          ? describeApiError(auditHistory.error)
                          : "No recent activity has been recorded."}
                    </p>
                  )}
                </div>
                <a
                  href="#org-audit-history"
                  className="mt-3 inline-block text-xs font-semibold text-[#d92332]"
                >
                  View audit history →
                </a>
              </div>
              <div className="rounded-xl border bg-white p-5 shadow-sm">
                <h2 className="font-semibold text-slate-900">Quick Actions</h2>
                <div className="mt-3 space-y-2">
                  {[
                    { label: "Manage Users & Roles", href: "#org-members", icon: Users },
                    { label: "Configure Modules", href: "#org-modules-settings", icon: Boxes },
                    {
                      label: "View Reports",
                      href: roleAccessibleModules.includes("reports")
                        ? "/app/reports"
                        : roleAccessibleModules.includes("finance")
                          ? "/app/finance"
                          : "/app",
                      icon: ChartNoAxesCombined,
                    },
                    { label: "Manage Branches", href: "#org-branches", icon: Building2 },
                    { label: "Submit Support Ticket", href: "/app/support", icon: Headset },
                  ].map((item) => (
                    <a
                      key={item.label}
                      href={item.href}
                      className="flex items-center justify-between rounded-lg border bg-rose-50/70 px-3 py-2.5 text-sm font-semibold text-[#b91c2b] transition hover:bg-rose-100"
                    >
                      <span className="flex items-center gap-2">
                        <item.icon className="size-4" />
                        {item.label}
                      </span>
                      <ChevronRight className="size-4" />
                    </a>
                  ))}
                </div>
              </div>
            </section>
            <section className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-emerald-900">
              <div className="flex items-center gap-3">
                <CheckCircle2 className="size-6" />
                <div>
                  <p className="text-sm font-semibold">Your organization configuration</p>
                  <p className="text-xs">
                    {enabledModules.length} of {moduleAccess.data?.entitled_modules.length ?? 0}{" "}
                    entitled modules activated. Employee access remains controlled separately by
                    role permissions.
                  </p>
                </div>
              </div>
              <a href="#org-modules-settings" className="text-sm font-semibold">
                View details →
              </a>
            </section>
            <Section>
              <div className="grid gap-6 lg:grid-cols-2 mb-8">
                <section
                  id="org-profile-settings"
                  className="scroll-mt-24 rounded-xl border bg-card p-5"
                >
                  <h2 className="text-lg font-semibold">Organization profile and settings</h2>
                  <p className="mt-1 text-sm text-muted-foreground">
                    Update organization details within the selected tenant. The API records profile
                    changes in the organization audit history.
                  </p>
                  {organization.isError ? (
                    <p role="alert" className="mt-3 text-sm text-destructive">
                      {describeApiError(organization.error)}
                    </p>
                  ) : (
                    <form
                      className="mt-4 grid gap-3 sm:grid-cols-2"
                      onSubmit={(event) => {
                        event.preventDefault();
                        if (
                          profileForm.mfa_required &&
                          !organization.data?.mfa_required &&
                          !window.confirm(
                            "Enable organization MFA now? Existing non-MFA sessions will be blocked on their next request, and every member must enroll before continuing.",
                          )
                        )
                          return;
                        saveProfile.mutate();
                      }}
                    >
                      <label className="text-sm">
                        Organization name
                        <input
                          required
                          minLength={2}
                          value={profileForm.name}
                          onChange={(event) =>
                            setProfileForm({ ...profileForm, name: event.target.value })
                          }
                          className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                        />
                      </label>
                      <label className="text-sm">
                        Industry
                        <input
                          required
                          minLength={2}
                          value={profileForm.industry}
                          onChange={(event) =>
                            setProfileForm({ ...profileForm, industry: event.target.value })
                          }
                          className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                        />
                      </label>
                      <label className="text-sm">
                        Country (ISO-2)
                        <input
                          required
                          pattern="[A-Z]{2}"
                          value={profileForm.country}
                          onChange={(event) =>
                            setProfileForm({
                              ...profileForm,
                              country: event.target.value.toUpperCase(),
                            })
                          }
                          className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                        />
                      </label>
                      <label className="text-sm">
                        Currency (ISO-4217)
                        <input
                          required
                          pattern="[A-Z]{3}"
                          value={profileForm.currency}
                          onChange={(event) =>
                            setProfileForm({
                              ...profileForm,
                              currency: event.target.value.toUpperCase(),
                            })
                          }
                          className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                        />
                      </label>
                      <label className="text-sm sm:col-span-2">
                        IANA timezone
                        <input
                          required
                          value={profileForm.timezone}
                          onChange={(event) =>
                            setProfileForm({ ...profileForm, timezone: event.target.value })
                          }
                          className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                        />
                      </label>
                      <label className="sm:col-span-2 flex items-start gap-3 rounded-lg border p-3 text-sm">
                        <input
                          type="checkbox"
                          checked={profileForm.mfa_required}
                          onChange={(event) =>
                            setProfileForm({ ...profileForm, mfa_required: event.target.checked })
                          }
                          className="mt-1"
                        />
                        <span>
                          <strong>
                            Require multi-factor authentication for organization members
                          </strong>
                          <span className="mt-1 block text-muted-foreground">
                            When enabled, members without an enrolled authenticator must enroll
                            before accessing the organization. Existing non-MFA sessions are denied
                            on their next request. If a user belongs to multiple organizations, a
                            requirement from any active organization applies to that account.
                            Personal MFA remains enabled, and this setting does not change
                            Superadmin authentication.
                          </span>
                        </span>
                      </label>
                      <Button type="submit" disabled={saveProfile.isPending}>
                        {saveProfile.isPending ? "Saving…" : "Save organization settings"}
                      </Button>
                    </form>
                  )}
                </section>
                <section id="org-modules-settings" className="rounded-xl border bg-card p-5">
                  <h2 className="text-lg font-semibold">Assigned module access</h2>
                  <p className="mt-1 text-sm text-muted-foreground">
                    Activate only modules granted to this organization by Superadmin. Subscription
                    entitlements are enforced by the API.
                  </p>
                  {moduleAccess.data && (
                    <p className="mt-2 text-xs text-muted-foreground">
                      Plan: {moduleAccess.data.plan_code ?? "No active plan"} · Subscription:{" "}
                      {moduleAccess.data.subscription_status} · {enabledModules.length} enabled
                    </p>
                  )}
                  {moduleAccess.isError ? (
                    <p role="alert" className="mt-3 text-sm text-destructive">
                      {describeApiError(moduleAccess.error)}
                    </p>
                  ) : moduleAccess.isPending ? (
                    <p className="mt-3 text-sm text-muted-foreground">
                      Loading module entitlements…
                    </p>
                  ) : (
                    <>
                      <div className="mt-4 max-h-72 space-y-2 overflow-y-auto">
                        {moduleAccess.data?.entitled_modules.map((module) => (
                          <label
                            key={module}
                            className="flex items-center justify-between gap-3 rounded-lg border p-2 text-sm"
                          >
                            <span>{module.replaceAll("-", " ").replaceAll("_", " ")}</span>
                            <input
                              type="checkbox"
                              checked={enabledModules.includes(module)}
                              onChange={(event) =>
                                setEnabledModules((current) =>
                                  event.target.checked
                                    ? [...new Set([...current, module])]
                                    : current.filter((item) => item !== module),
                                )
                              }
                            />
                          </label>
                        ))}
                      </div>
                      <p className="mt-2 text-xs text-muted-foreground">
                        {moduleAccess.data?.not_entitled.length ?? 0} modules are not included in
                        the active subscription and cannot be activated here.
                      </p>
                      <Button
                        className="mt-3"
                        disabled={saveModules.isPending}
                        onClick={() => saveModules.mutate()}
                      >
                        {saveModules.isPending ? "Saving…" : "Save module access"}
                      </Button>
                    </>
                  )}
                </section>
              </div>
              <div id="org-integrations" className="mb-8">
                <OrganizationIntegrationsPanel />
              </div>
              <div className="grid gap-4 sm:grid-cols-3 mb-8">
                <div className="rounded-xl border bg-card p-5">
                  <GitBranch className="size-5 text-primary" />
                  <p className="mt-3 text-2xl font-semibold">{branches.data?.length ?? "—"}</p>
                  <p className="text-sm text-muted-foreground">Branches configured</p>
                </div>
                <div className="rounded-xl border bg-card p-5">
                  <Users className="size-5 text-primary" />
                  <p className="mt-3 text-2xl font-semibold">{members.data?.length ?? "—"}</p>
                  <p className="text-sm text-muted-foreground">Organisation members</p>
                </div>
                <div className="rounded-xl border bg-card p-5">
                  <Mail className="size-5 text-primary" />
                  <p className="mt-3 text-2xl font-semibold">{activeInvites.length}</p>
                  <p className="text-sm text-muted-foreground">Pending invitations</p>
                </div>
              </div>
              <div className="grid gap-6 lg:grid-cols-2">
                <section id="org-branches" className="scroll-mt-24 rounded-xl border bg-card p-5">
                  <h2 className="flex items-center gap-2 text-lg font-semibold">
                    <Building2 className="size-5 text-primary" /> Add a branch
                  </h2>
                  <p className="mt-1 text-sm text-muted-foreground">
                    Branches belong only to the selected organization.
                  </p>
                  <form
                    className="mt-4 space-y-3"
                    onSubmit={(e) => {
                      e.preventDefault();
                      addBranch.mutate();
                    }}
                  >
                    <label className="block text-sm font-medium">
                      Branch code
                      <input
                        required
                        minLength={2}
                        maxLength={40}
                        value={branchCode}
                        onChange={(e) => setBranchCode(e.target.value)}
                        className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                      />
                    </label>
                    <label className="block text-sm font-medium">
                      Branch name
                      <input
                        required
                        minLength={2}
                        value={branchName}
                        onChange={(e) => setBranchName(e.target.value)}
                        className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                      />
                    </label>
                    <label className="block text-sm font-medium">
                      Address (optional)
                      <input
                        value={branchAddress}
                        onChange={(e) => setBranchAddress(e.target.value)}
                        className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                      />
                    </label>
                    <Button type="submit" disabled={addBranch.isPending}>
                      {addBranch.isPending ? "Creating…" : "Create branch"}
                    </Button>
                  </form>
                  <div className="mt-5 space-y-2">
                    {branches.isError ? (
                      <p role="alert" className="text-sm text-destructive">
                        {describeApiError(branches.error)}
                      </p>
                    ) : (
                      branches.data?.map((b) => (
                        <div
                          key={b.id}
                          className="flex items-center justify-between gap-3 rounded-lg border p-3"
                        >
                          <div>
                            <p className="font-medium">
                              {b.name}{" "}
                              <span className="text-xs text-muted-foreground">
                                ({b.is_active ? "active" : "inactive"})
                              </span>
                            </p>
                            <p className="text-xs text-muted-foreground">
                              {b.code} · {b.address || "No address"}
                            </p>
                          </div>
                          <Button
                            size="sm"
                            variant="outline"
                            disabled={setBranchStatus.isPending}
                            onClick={() =>
                              setBranchStatus.mutate({ id: b.id, is_active: !b.is_active })
                            }
                          >
                            {b.is_active ? "Deactivate" : "Reactivate"}
                          </Button>
                        </div>
                      ))
                    )}
                  </div>
                </section>
                <section className="rounded-xl border bg-card p-5">
                  <h2 className="flex items-center gap-2 text-lg font-semibold">
                    <Mail className="size-5 text-primary" /> Invite staff by email
                  </h2>
                  <p className="mt-1 text-sm text-muted-foreground">
                    Each invitation is single-use, expires after seven days and is restricted to
                    this organization.
                  </p>
                  <form
                    className="mt-4 space-y-3"
                    onSubmit={(e) => {
                      e.preventDefault();
                      invite.mutate();
                    }}
                  >
                    <label className="block text-sm font-medium">
                      Staff email
                      <input
                        required
                        type="email"
                        value={email}
                        onChange={(e) => setEmail(e.target.value)}
                        placeholder="staff@example.com"
                        className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                      />
                    </label>
                    <label className="block text-sm font-medium">
                      Role
                      <select
                        value={role}
                        onChange={(e) => setRole(e.target.value)}
                        className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                      >
                        {INVITABLE_MEMBER_ROLE_OPTIONS.map((r) => (
                          <option key={r} value={r}>
                            {r.replaceAll("_", " ")}
                          </option>
                        ))}
                      </select>
                    </label>
                    <fieldset className="rounded-lg border p-3">
                      <legend className="px-1 text-sm font-medium">Branch access</legend>
                      <label className="flex items-center gap-2 text-sm">
                        <input
                          type="checkbox"
                          checked={branchScope === "*"}
                          onChange={(e) =>
                            setBranchScope(
                              toggleAllMemberBranches(
                                e.target.checked,
                                assignableBranches.map((b) => b.id),
                              ),
                            )
                          }
                        />{" "}
                        All organization branches
                      </label>
                      <div className="mt-2 grid gap-2 sm:grid-cols-2">
                        {assignableBranches.map((b) => (
                          <label key={b.id} className="flex items-center gap-2 text-sm">
                            <input
                              type="checkbox"
                              checked={branchScope === "*" || branchScope.split(",").includes(b.id)}
                              disabled={branchScope === "*"}
                              onChange={(e) =>
                                setBranchScope(
                                  toggleMemberBranchScope(branchScope, b.id, e.target.checked),
                                )
                              }
                            />
                            {b.name}
                          </label>
                        ))}
                      </div>
                      <p className="mt-2 text-xs text-muted-foreground">
                        Select one or more active branches, or choose all branches.
                      </p>
                    </fieldset>
                    <Button type="submit" disabled={invite.isPending}>
                      {invite.isPending ? "Sending invitation…" : "Send invitation email"}
                    </Button>
                  </form>
                  <div className="mt-5 space-y-2">
                    {invitations.isError ? (
                      <p role="alert" className="text-sm text-destructive">
                        {describeApiError(invitations.error)}
                      </p>
                    ) : (
                      invitations.data?.map((x) => (
                        <div
                          key={x.id}
                          className="flex items-center justify-between gap-3 rounded-lg border p-3"
                        >
                          <div className="min-w-0">
                            <p className="truncate text-sm font-medium">{x.email}</p>
                            <p className="text-xs text-muted-foreground">
                              {x.role.replaceAll("_", " ")} ·{" "}
                              {x.accepted_at
                                ? "Accepted"
                                : x.revoked_at
                                  ? "Revoked"
                                  : new Date(x.expires_at).toLocaleDateString()}
                            </p>
                          </div>
                          {!x.accepted_at && !x.revoked_at ? (
                            <Button
                              size="sm"
                              variant="outline"
                              disabled={revoke.isPending}
                              onClick={() => revoke.mutate(x.id)}
                            >
                              Revoke
                            </Button>
                          ) : null}
                        </div>
                      ))
                    )}
                  </div>
                </section>
              </div>
              <section id="org-members" className="mt-6 rounded-xl border bg-card p-5">
                <h2 className="flex items-center gap-2 text-lg font-semibold">
                  <ShieldCheck className="size-5 text-primary" /> Staff and access
                </h2>
                <p className="mt-1 text-sm text-muted-foreground">
                  Manage each member’s organization role and branch scope. All changes are checked
                  by the API against organization ownership, branch isolation and last-administrator
                  safeguards.
                </p>
                {members.isError ? (
                  <p role="alert" className="mt-3 text-sm text-destructive">
                    {describeApiError(members.error)}
                  </p>
                ) : (
                  <div className="mt-4 overflow-x-auto">
                    <table className="w-full min-w-[760px] text-left text-sm">
                      <thead>
                        <tr className="border-b text-muted-foreground">
                          <th className="p-2">Name</th>
                          <th className="p-2">Email</th>
                          <th className="p-2">Role</th>
                          <th className="p-2">Branch access</th>
                          <th className="p-2">Status</th>
                          <th className="p-2">Actions</th>
                        </tr>
                      </thead>
                      <tbody>
                        {members.data?.map((m) => {
                          const edit = memberEdits[m.id] ?? {
                            role: m.role,
                            branch_scope: m.branch_scope,
                          };
                          const active = m.is_active && m.user_is_active;
                          return (
                            <tr key={m.id} className="border-b">
                              <td className="p-2">{m.full_name || "—"}</td>
                              <td className="p-2">{m.email}</td>
                              <td className="p-2">
                                <select
                                  aria-label={`Role for ${m.email}`}
                                  disabled={m.role === "org_admin"}
                                  value={edit.role}
                                  onChange={(e) =>
                                    setMemberEdits((current) => ({
                                      ...current,
                                      [m.id]: { ...edit, role: e.target.value },
                                    }))
                                  }
                                  className="h-9 rounded-md border bg-background px-2"
                                >
                                  {[
                                    ...new Set([
                                      ...MEMBER_ROLE_OPTIONS.filter(
                                        (value) => value !== "org_admin",
                                      ),
                                      m.role,
                                    ]),
                                  ].map((value) => (
                                    <option key={value} value={value}>
                                      {value.replaceAll("_", " ")}
                                    </option>
                                  ))}
                                </select>
                              </td>
                              <td className="p-2">
                                <fieldset
                                  disabled={m.role === "org_admin"}
                                  className="min-w-44 space-y-1"
                                  aria-label={`Branch access for ${m.email}`}
                                >
                                  <legend className="sr-only">{`Branch access for ${m.email}`}</legend>
                                  <label className="flex items-center gap-2 text-xs">
                                    <input
                                      type="checkbox"
                                      checked={edit.branch_scope === "*"}
                                      onChange={(e) =>
                                        setMemberEdits((current) => ({
                                          ...current,
                                          [m.id]: {
                                            ...edit,
                                            branch_scope: toggleAllMemberBranches(
                                              e.target.checked,
                                              assignableBranches.map((branch) => branch.id),
                                            ),
                                          },
                                        }))
                                      }
                                    />{" "}
                                    All branches
                                  </label>
                                  {assignableBranches.map((branch) => {
                                    const selected =
                                      edit.branch_scope === "*" ||
                                      edit.branch_scope.split(",").includes(branch.id);
                                    return (
                                      <label
                                        key={branch.id}
                                        className="flex items-center gap-2 text-xs"
                                      >
                                        <input
                                          type="checkbox"
                                          checked={selected}
                                          disabled={edit.branch_scope === "*"}
                                          onChange={(e) => {
                                            const nextScope = toggleMemberBranchScope(
                                              edit.branch_scope,
                                              branch.id,
                                              e.target.checked,
                                            );
                                            if (nextScope !== edit.branch_scope)
                                              setMemberEdits((current) => ({
                                                ...current,
                                                [m.id]: { ...edit, branch_scope: nextScope },
                                              }));
                                          }}
                                        />{" "}
                                        {branch.name}
                                      </label>
                                    );
                                  })}
                                </fieldset>
                              </td>
                              <td className="p-2">{active ? "Active" : "Inactive"}</td>
                              <td className="p-2">
                                <div className="flex flex-wrap gap-2">
                                  <Button
                                    size="sm"
                                    disabled={updateMember.isPending || m.role === "org_admin"}
                                    onClick={() =>
                                      updateMember.mutate({
                                        id: m.id,
                                        role: edit.role,
                                        branch_scope: edit.branch_scope,
                                        is_active: m.is_active,
                                      })
                                    }
                                  >
                                    Save
                                  </Button>
                                  <Button
                                    size="sm"
                                    variant="outline"
                                    disabled={updateMember.isPending || m.role === "org_admin"}
                                    onClick={() =>
                                      updateMember.mutate({
                                        id: m.id,
                                        role: edit.role,
                                        branch_scope: edit.branch_scope,
                                        is_active: !m.is_active,
                                      })
                                    }
                                  >
                                    {m.is_active ? "Deactivate" : "Reactivate"}
                                  </Button>
                                </div>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>
              <section id="org-notifications" className="mt-6 rounded-xl border bg-card p-5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h2 className="flex items-center gap-2 text-lg font-semibold">
                      <Bell className="size-5 text-primary" /> In-app notifications
                    </h2>
                    <p className="mt-1 text-sm text-muted-foreground">
                      Workflow assignments, approval decisions and escalations addressed to your
                      organization account.
                    </p>
                  </div>
                  <span className="rounded-full bg-muted px-3 py-1 text-xs font-medium">
                    {(notifications.data ?? []).filter((item) => !item.is_read).length} unread
                  </span>
                </div>
                {notifications.isPending ? (
                  <p className="mt-4 text-sm text-muted-foreground">Loading notifications…</p>
                ) : notifications.isError ? (
                  <div className="mt-3">
                    <p role="alert" className="text-sm text-destructive">
                      {describeApiError(notifications.error)}
                    </p>
                    <Button
                      className="mt-2"
                      variant="outline"
                      onClick={() => void notifications.refetch()}
                    >
                      Retry
                    </Button>
                  </div>
                ) : !notifications.data?.length ? (
                  <p className="mt-4 text-sm text-muted-foreground">You have no notifications.</p>
                ) : (
                  <div className="mt-4 divide-y">
                    {notifications.data.map((item) => (
                      <article
                        key={item.id}
                        className="flex flex-wrap items-start justify-between gap-3 py-3"
                      >
                        <div className="min-w-0 flex-1">
                          <div className="flex flex-wrap items-center gap-2">
                            <h3 className="font-medium">{item.title || "Workflow notification"}</h3>
                            {!item.is_read && (
                              <span className="rounded-full bg-primary/10 px-2 py-0.5 text-xs text-primary">
                                Unread
                              </span>
                            )}
                          </div>
                          <p className="mt-1 whitespace-pre-wrap text-sm text-muted-foreground">
                            {item.message}
                          </p>
                          <p className="mt-1 text-xs text-muted-foreground">
                            {item.module_key || "workflow"} ·{" "}
                            {new Date(item.created_at).toLocaleString()}
                          </p>
                        </div>
                        {!item.is_read && (
                          <Button
                            size="sm"
                            variant="outline"
                            disabled={markNotificationRead.isPending}
                            onClick={() => markNotificationRead.mutate(item.id)}
                          >
                            <Check className="mr-1 size-4" /> Mark read
                          </Button>
                        )}
                      </article>
                    ))}
                  </div>
                )}
              </section>
              <section id="org-audit-history" className="mt-6 rounded-xl border bg-card p-5">
                <h2 className="flex items-center gap-2 text-lg font-semibold">
                  <ClipboardList className="size-5 text-primary" /> Organization audit history
                </h2>
                <p className="mt-1 text-sm text-muted-foreground">
                  Read-only record of organization administration and operational changes. Entries
                  are scoped to this organization and cannot be edited or deleted here.
                </p>
                {auditHistory.isPending ? (
                  <p className="mt-4 text-sm text-muted-foreground">Loading audit history…</p>
                ) : auditHistory.isError ? (
                  <div className="mt-3">
                    <p role="alert" className="text-sm text-destructive">
                      {describeApiError(auditHistory.error)}
                    </p>
                    <Button
                      className="mt-2"
                      variant="outline"
                      onClick={() => void auditHistory.refetch()}
                    >
                      Retry
                    </Button>
                  </div>
                ) : !auditHistory.data?.items.length ? (
                  <p className="mt-4 text-sm text-muted-foreground">
                    No audit events are available for this organization.
                  </p>
                ) : (
                  <div className="mt-4 overflow-x-auto">
                    <table className="w-full min-w-[760px] text-left text-sm">
                      <thead>
                        <tr className="border-b text-muted-foreground">
                          <th className="p-2">Date</th>
                          <th className="p-2">Actor</th>
                          <th className="p-2">Action</th>
                          <th className="p-2">Resource</th>
                          <th className="p-2">Details</th>
                        </tr>
                      </thead>
                      <tbody>
                        {auditHistory.data.items.map((event) => (
                          <tr key={event.id} className="border-b align-top">
                            <td className="p-2 whitespace-nowrap">
                              {event.created_at ? new Date(event.created_at).toLocaleString() : "—"}
                            </td>
                            <td className="p-2">
                              {event.actor_name || event.actor_email || "System"}
                            </td>
                            <td className="p-2 font-medium">{event.action}</td>
                            <td className="p-2">
                              {event.resource_type || "—"}{" "}
                              {event.resource_id ? "#" + event.resource_id : ""}
                            </td>
                            <td className="p-2 max-w-md whitespace-pre-wrap break-words">
                              {event.detail || "—"}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
                {auditHistory.data?.has_more && (
                  <Button
                    className="mt-4"
                    variant="outline"
                    disabled={auditHistory.isFetching}
                    onClick={() => setAuditBeforeId(auditHistory.data?.next_before_id ?? null)}
                  >
                    Load older audit events
                  </Button>
                )}
              </section>
              <div id="org-notice-publishing">
                <OrganizationNotifications members={members.data ?? []} />
              </div>
              <div id="org-billing">
                <OrganizationBillingAdmin />
              </div>
              <div id="org-integration-admin">
                <OrganizationIntegrationAdmin />
              </div>
              <div id="org-departments">
                <OrganizationDepartmentAdmin
                  branches={branches.data ?? []}
                  members={members.data ?? []}
                />
              </div>
              <div id="org-permissions">
                <OrganizationPermissionControls members={members.data ?? []} />
              </div>
              <p className="mt-5 text-xs text-muted-foreground">
                Invitation delivery uses the encrypted OneCore email outbox and the configured
                Resend worker. Invitees must sign in with the exact invited email address before
                accepting.
              </p>
            </Section>
          </main>
        </div>
      </div>
    </div>
  );
}

function DashboardMetric({
  icon,
  label,
  value,
  detail,
  href,
  tone,
}: {
  icon: React.ReactNode;
  label: string;
  value: React.ReactNode;
  detail: string;
  href: string;
  tone: "blue" | "green" | "purple" | "orange";
}) {
  const tones = {
    blue: "bg-rose-50 text-[#d92332] border-slate-200",
    green: "bg-emerald-50 text-emerald-700 border-emerald-100",
    purple: "bg-violet-50 text-violet-700 border-violet-100",
    orange: "bg-orange-50 text-orange-700 border-orange-100",
  };
  return (
    <a
      href={href}
      className={
        "flex min-w-0 items-center gap-3 rounded-xl border p-4 shadow-sm transition hover:-translate-y-0.5 hover:shadow-md " +
        tones[tone]
      }
    >
      <span className="grid size-14 shrink-0 place-items-center rounded-xl bg-white/80">
        {icon}
      </span>
      <span className="min-w-0">
        <span className="block truncate text-xs font-medium opacity-80">{label}</span>
        <strong className="mt-1 block text-2xl font-bold tracking-tight">{value}</strong>
        <span className="mt-1 block text-xs font-semibold">{detail} →</span>
      </span>
    </a>
  );
}
function Insight({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border bg-slate-50 p-3">
      <p className="text-xs text-slate-500">{label}</p>
      <p className="mt-1 text-xl font-bold text-slate-900">{value}</p>
    </div>
  );
}

type OrganizationIntegration = {
  id: number;
  key: string;
  name: string;
  status: string;
  config: Record<string, unknown>;
  created_at: string;
  version: number;
};
function OrganizationIntegrationAdmin() {
  const client = useQueryClient();
  const orgId = getActiveOrganizationId() ?? "";
  const integrations = useQuery({
    queryKey: ["org-admin-integrations", orgId],
    queryFn: () =>
      apiRequest<OrganizationIntegration[]>("/platform/programme/subscriptions/integration"),
    enabled: !!orgId,
    retry: false,
  });
  const [key, setKey] = useState("");
  const [name, setName] = useState("");
  const [provider, setProvider] = useState("mpesa");
  const [secretRef, setSecretRef] = useState("");
  const [environment, setEnvironment] = useState("sandbox");
  const [certificationReference, setCertificationReference] = useState("");
  const refresh = () => client.invalidateQueries({ queryKey: ["org-admin-integrations", orgId] });
  const create = useMutation({
    mutationFn: () =>
      apiRequest("/platform/programme/subscriptions/integration", {
        method: "POST",
        body: {
          key: key.trim(),
          name: name.trim(),
          config: {
            provider,
            environment,
            secret_manager_ref: secretRef.trim(),
            certification_reference: certificationReference.trim(),
          },
          metadata: { scope: "organization" },
        },
      }),
    onSuccess: () => {
      toast.success(
        "Integration configuration record created; provider connectivity has not been tested",
      );
      setKey("");
      setName("");
      setSecretRef("");
      setCertificationReference("");
      void refresh();
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  const transition = useMutation({
    mutationFn: (item: OrganizationIntegration) =>
      apiRequest("/platform/programme/subscriptions/integration/" + item.id + "/transition", {
        method: "POST",
        body: {
          status: item.status === "draft" || item.status === "disabled" ? "sandbox" : "disabled",
          reason: "Organization administrator integration lifecycle update",
        },
      }),
    onSuccess: () => {
      toast.success("Integration lifecycle state updated");
      void refresh();
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  return (
    <section className="mt-6 rounded-xl border bg-card p-5 space-y-4">
      <div>
        <h2 className="text-lg font-semibold">Organisation integrations</h2>
        <p className="mt-1 text-sm text-muted-foreground">
          Register organisation-scoped provider configuration using a secret-manager reference.
          Never enter an API secret here. Saving a record does not establish a live connection.
        </p>
      </div>
      <form
        className="grid gap-3 sm:grid-cols-2"
        onSubmit={(event) => {
          event.preventDefault();
          create.mutate();
        }}
      >
        <label className="text-sm">
          Integration key
          <input
            required
            minLength={2}
            maxLength={100}
            pattern="[A-Za-z0-9][A-Za-z0-9._:-]*"
            value={key}
            onChange={(event) => setKey(event.target.value)}
            className="mt-1 h-10 w-full rounded-md border bg-background px-3"
          />
        </label>
        <label className="text-sm">
          Display name
          <input
            required
            minLength={2}
            maxLength={180}
            value={name}
            onChange={(event) => setName(event.target.value)}
            className="mt-1 h-10 w-full rounded-md border bg-background px-3"
          />
        </label>
        <label className="text-sm">
          Provider
          <select
            value={provider}
            onChange={(event) => setProvider(event.target.value)}
            className="mt-1 h-10 w-full rounded-md border bg-background px-3"
          >
            <option value="mpesa">M-Pesa</option>
            <option value="bank">Bank</option>
            <option value="card_terminal">Card terminal</option>
            <option value="email">Email</option>
            <option value="sms">SMS</option>
            <option value="whatsapp">WhatsApp</option>
            <option value="etims">KRA eTIMS</option>
            <option value="sha">SHA</option>
            <option value="external_api">External API</option>
          </select>
        </label>
        <label className="text-sm">
          Environment
          <select
            value={environment}
            onChange={(event) => setEnvironment(event.target.value)}
            className="mt-1 h-10 w-full rounded-md border bg-background px-3"
          >
            <option value="sandbox">Sandbox</option>
            <option value="production">Production (certification required)</option>
          </select>
        </label>
        <label className="text-sm sm:col-span-2">
          Secret-manager reference
          <input
            required
            minLength={3}
            maxLength={500}
            value={secretRef}
            onChange={(event) => setSecretRef(event.target.value)}
            placeholder="vault://organisation/provider/credential-version"
            className="mt-1 h-10 w-full rounded-md border bg-background px-3"
          />
        </label>
        {environment === "production" && (
          <label className="text-sm sm:col-span-2">
            Provider certification reference
            <input
              required
              minLength={3}
              maxLength={200}
              value={certificationReference}
              onChange={(event) => setCertificationReference(event.target.value)}
              className="mt-1 h-10 w-full rounded-md border bg-background px-3"
            />
          </label>
        )}
        <Button
          type="submit"
          disabled={
            create.isPending ||
            key.trim().length < 2 ||
            name.trim().length < 2 ||
            secretRef.trim().length < 3 ||
            (environment === "production" && certificationReference.trim().length < 3)
          }
        >
          {create.isPending ? "Saving…" : "Register integration"}
        </Button>
      </form>
      <div className="border-t pt-4">
        <h3 className="font-semibold">Registered integrations</h3>
        {integrations.isPending ? (
          <p className="mt-2 text-sm text-muted-foreground">Loading integrations…</p>
        ) : integrations.isError ? (
          <p role="alert" className="mt-2 text-sm text-destructive">
            {describeApiError(integrations.error)}
          </p>
        ) : !integrations.data?.length ? (
          <p className="mt-2 text-sm text-muted-foreground">
            No organisation integration records found. The integration registry requires the
            existing platform-programme entitlement.
          </p>
        ) : (
          <div className="mt-3 space-y-2">
            {integrations.data.map((item) => (
              <article
                key={item.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-lg border p-3"
              >
                <div>
                  <p className="font-medium">
                    {item.name} <span className="text-xs text-muted-foreground">· {item.key}</span>
                  </p>
                  <p className="text-xs text-muted-foreground">
                    Provider: {String(item.config?.provider ?? "unknown")} · Environment:{" "}
                    {String(item.config?.environment ?? "unknown")} · State: {item.status} · Version{" "}
                    {item.version}
                  </p>
                  <p className="text-xs text-muted-foreground">
                    Credential reference stored; connectivity not verified.
                  </p>
                </div>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={transition.isPending}
                  onClick={() => transition.mutate(item)}
                >
                  {item.status === "draft" || item.status === "disabled"
                    ? "Enable sandbox"
                    : "Disable"}
                </Button>
              </article>
            ))}
          </div>
        )}
      </div>
    </section>
  );
}

function OrganizationBillingAdmin() {
  const client = useQueryClient();
  const orgId = getActiveOrganizationId() ?? "";
  const plans = useQuery({
    queryKey: ["org-billing-plans", orgId],
    queryFn: () => apiRequest<OrganizationPlan[]>("/subscription-plans"),
    enabled: !!orgId,
    retry: false,
  });
  const subscriptions = useQuery({
    queryKey: ["org-billing-subscriptions", orgId],
    queryFn: () => apiRequest<OrganizationSubscription[]>("/subscriptions/current"),
    enabled: !!orgId,
    retry: false,
  });
  const payments = useQuery({
    queryKey: ["org-billing-payments", orgId],
    queryFn: () => apiRequest<OrganizationSubscriptionPayment[]>("/subscriptions/payments"),
    enabled: !!orgId,
    retry: false,
  });
  const changeRequests = useQuery({
    queryKey: ["org-billing-change-requests", orgId],
    queryFn: () => apiRequest<Array<Record<string, unknown>>>("/subscriptions/change-requests"),
    enabled: !!orgId,
    retry: false,
  });
  const [selectedPlan, setSelectedPlan] = useState("");
  const [changePlan, setChangePlan] = useState("");
  const [changeReason, setChangeReason] = useState("Organisation plan change request");
  const [method, setMethod] = useState("mpesa");
  const [reference, setReference] = useState("");
  const refresh = () =>
    Promise.all([
      client.invalidateQueries({ queryKey: ["org-billing-plans", orgId] }),
      client.invalidateQueries({ queryKey: ["org-billing-subscriptions", orgId] }),
      client.invalidateQueries({ queryKey: ["org-billing-payments", orgId] }),
      client.invalidateQueries({ queryKey: ["org-billing-change-requests", orgId] }),
    ]);
  const start = useMutation({
    mutationFn: () =>
      apiRequest("/subscriptions", {
        method: "POST",
        body: { plan_id: Number(selectedPlan), auto_renew: false },
      }),
    onSuccess: async () => {
      toast.success("Subscription request created; payment is not yet confirmed");
      setSelectedPlan("");
      await refresh();
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  const current = subscriptions.data?.find((item) =>
    ["pending_payment", "active", "trialing", "past_due", "expired"].includes(item.status),
  );
  const cancelSubscription = useMutation({
    mutationFn: () =>
      apiRequest("/subscriptions/" + current?.id + "/cancel", { method: "POST", body: {} }),
    onSuccess: async () => {
      toast.success("Subscription cancellation recorded");
      await refresh();
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  const requestChange = useMutation({
    mutationFn: () =>
      apiRequest("/subscriptions/" + current?.id + "/change-requests", {
        method: "POST",
        body: { requested_plan_id: Number(changePlan), reason: changeReason.trim() },
      }),
    onSuccess: async () => {
      toast.success(
        "Plan change request submitted for Superadmin review; current access is unchanged",
      );
      setChangePlan("");
      await refresh();
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  const submitPayment = useMutation({
    mutationFn: () =>
      apiRequest("/subscriptions/" + current?.id + "/payments", {
        method: "POST",
        body: {
          method,
          external_reference: reference.trim(),
          idempotency_key: crypto.randomUUID(),
        },
      }),
    onSuccess: async () => {
      toast.success(
        "Payment evidence submitted for verification; subscription access changes only after verification",
      );
      setReference("");
      await refresh();
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  return (
    <section className="mt-6 rounded-xl border bg-card p-5 space-y-4">
      <div>
        <h2 className="text-lg font-semibold">Subscription and billing</h2>
        <p className="mt-1 text-sm text-muted-foreground">
          View the organisation's actual subscription and payment records. Payment evidence remains
          pending until independently reviewed; this screen never marks a payment as successful.
        </p>
      </div>
      {subscriptions.isPending ? (
        <p className="text-sm text-muted-foreground">Loading subscription…</p>
      ) : subscriptions.isError ? (
        <p role="alert" className="text-sm text-destructive">
          {describeApiError(subscriptions.error)}
        </p>
      ) : current ? (
        <div className="rounded-lg border p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="font-semibold">
              {current.plan?.name || "Subscription"} · {current.currency}{" "}
              {Number(current.amount).toLocaleString()}
            </h3>
            <span className="rounded-full bg-muted px-2 py-1 text-xs capitalize">
              {current.status.replaceAll("_", " ")}
            </span>
          </div>
          <p className="mt-1 text-sm text-muted-foreground">
            Billing interval: {current.billing_interval} · Starts:{" "}
            {current.starts_at ? new Date(current.starts_at).toLocaleDateString() : "Pending"} ·
            Ends:{" "}
            {current.ends_at ? new Date(current.ends_at).toLocaleDateString() : "Not yet active"}
          </p>
          {current.status !== "canceled" && (
            <Button
              className="mt-3"
              size="sm"
              variant="outline"
              disabled={cancelSubscription.isPending}
              onClick={() => {
                if (
                  window.confirm(
                    "Cancel this organisation subscription? Existing access follows the current subscription policy.",
                  )
                )
                  cancelSubscription.mutate();
              }}
            >
              {cancelSubscription.isPending ? "Cancelling…" : "Request cancellation"}
            </Button>
          )}
        </div>
      ) : (
        <p className="rounded-lg border p-3 text-sm text-muted-foreground">
          No active or pending subscription was found for this organisation.
        </p>
      )}
      {current && ["active", "trialing", "past_due"].includes(current.status) && (
        <div className="rounded-lg border p-4">
          <h3 className="font-semibold">Request an upgrade or downgrade</h3>
          <p className="mt-1 text-sm text-muted-foreground">
            Choose a different plan and explain the business reason. The existing subscription and
            entitlements remain unchanged until Superadmin reviews and approves the request.
          </p>
          {plans.isPending ? (
            <p className="mt-2 text-sm text-muted-foreground">Loading available plans…</p>
          ) : plans.isError ? (
            <p role="alert" className="mt-2 text-sm text-destructive">
              {describeApiError(plans.error)}
            </p>
          ) : (
            <form
              className="mt-3 grid gap-3 sm:grid-cols-2"
              onSubmit={(event) => {
                event.preventDefault();
                requestChange.mutate();
              }}
            >
              <label className="text-sm">
                Requested plan
                <select
                  required
                  value={changePlan}
                  onChange={(event) => setChangePlan(event.target.value)}
                  className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                >
                  <option value="">Select a plan</option>
                  {plans.data
                    ?.filter((plan) => plan.id !== current.plan_id)
                    .map((plan) => (
                      <option key={plan.id} value={plan.id}>
                        {plan.name} · {plan.currency} {Number(plan.amount).toLocaleString()} /{" "}
                        {plan.interval}
                      </option>
                    ))}
                </select>
              </label>
              <label className="text-sm">
                Reason
                <textarea
                  required
                  minLength={3}
                  maxLength={500}
                  value={changeReason}
                  onChange={(event) => setChangeReason(event.target.value)}
                  className="mt-1 min-h-10 w-full rounded-md border bg-background p-2"
                />
              </label>
              <Button
                type="submit"
                disabled={!changePlan || changeReason.trim().length < 3 || requestChange.isPending}
              >
                {requestChange.isPending ? "Submitting…" : "Submit plan change request"}
              </Button>
            </form>
          )}
        </div>
      )}
      <div className="rounded-lg border p-4">
        <h3 className="font-semibold">Plan change request history</h3>
        {changeRequests.isPending ? (
          <p className="mt-2 text-sm text-muted-foreground">Loading requests…</p>
        ) : changeRequests.isError ? (
          <p role="alert" className="mt-2 text-sm text-destructive">
            {describeApiError(changeRequests.error)}
          </p>
        ) : !changeRequests.data?.length ? (
          <p className="mt-2 text-sm text-muted-foreground">No plan change requests submitted.</p>
        ) : (
          <div className="mt-3 space-y-2">
            {changeRequests.data.map((item) => (
              <article key={String(item.id)} className="rounded-md border p-3 text-sm">
                <div className="flex flex-wrap justify-between gap-2">
                  <strong>
                    {String(item.current_plan_name ?? "Current plan")} →{" "}
                    {String(item.requested_plan_name ?? "Requested plan")}
                  </strong>
                  <span className="capitalize">{String(item.status).replaceAll("_", " ")}</span>
                </div>
                <p className="mt-1 text-muted-foreground">
                  {String(item.change_type)} · {String(item.request_reason ?? "")}
                </p>
                {Boolean(item.decision_note) && (
                  <p className="mt-1">Review: {String(item.decision_note)}</p>
                )}
              </article>
            ))}
          </div>
        )}
      </div>
      {!current && (
        <div className="rounded-lg border p-4">
          <h3 className="font-semibold">Available subscription plans</h3>
          {plans.isPending ? (
            <p className="mt-2 text-sm text-muted-foreground">Loading plans…</p>
          ) : plans.isError ? (
            <p role="alert" className="mt-2 text-sm text-destructive">
              {describeApiError(plans.error)}
            </p>
          ) : (
            <>
              <div className="mt-3 grid gap-3 sm:grid-cols-2">
                {plans.data?.map((plan) => (
                  <label
                    key={plan.id}
                    className={
                      "cursor-pointer rounded-lg border p-3 " +
                      (selectedPlan === String(plan.id) ? "border-primary" : "")
                    }
                  >
                    <span className="flex items-center gap-2">
                      <input
                        type="radio"
                        name="org-subscription-plan"
                        checked={selectedPlan === String(plan.id)}
                        onChange={() => setSelectedPlan(String(plan.id))}
                      />
                      <strong>{plan.name}</strong>
                    </span>
                    <p className="mt-2 text-lg font-semibold">
                      {plan.currency} {Number(plan.amount).toLocaleString()}{" "}
                      <span className="text-xs font-normal text-muted-foreground">
                        / {plan.interval}
                      </span>
                    </p>
                    <p className="text-sm text-muted-foreground">{plan.description}</p>
                  </label>
                ))}
              </div>
              <Button
                className="mt-3"
                disabled={!selectedPlan || start.isPending}
                onClick={() => start.mutate()}
              >
                {start.isPending ? "Submitting…" : "Request subscription"}
              </Button>
            </>
          )}
        </div>
      )}
      {current && ["pending_payment", "expired"].includes(current.status) && (
        <div className="rounded-lg border p-4">
          <h3 className="font-semibold">
            {current.status === "expired"
              ? "Renew expired subscription"
              : "Submit payment evidence"}
          </h3>
          <p className="mt-1 text-sm text-muted-foreground">
            Enter the provider reference from your completed payment. The payment remains pending
            until a permitted reviewer verifies it against authoritative records.
          </p>
          <form
            className="mt-3 grid gap-3 sm:grid-cols-2"
            onSubmit={(event) => {
              event.preventDefault();
              submitPayment.mutate();
            }}
          >
            <label className="text-sm">
              Payment method
              <select
                value={method}
                onChange={(event) => setMethod(event.target.value)}
                className="mt-1 h-10 w-full rounded-md border bg-background px-3"
              >
                <option value="mpesa">M-Pesa</option>
                <option value="bank_transfer">Bank transfer</option>
                <option value="card">Card</option>
                <option value="cash">Cash</option>
              </select>
            </label>
            <label className="text-sm">
              External payment reference
              <input
                required
                minLength={4}
                maxLength={120}
                value={reference}
                onChange={(event) => setReference(event.target.value)}
                className="mt-1 h-10 w-full rounded-md border bg-background px-3"
              />
            </label>
            <Button type="submit" disabled={submitPayment.isPending || reference.trim().length < 4}>
              {submitPayment.isPending ? "Submitting…" : "Submit for verification"}
            </Button>
          </form>
        </div>
      )}
      <div className="border-t pt-4">
        <h3 className="font-semibold">Payment history</h3>
        {payments.isPending ? (
          <p className="mt-2 text-sm text-muted-foreground">Loading payment history…</p>
        ) : payments.isError ? (
          <p role="alert" className="mt-2 text-sm text-destructive">
            {describeApiError(payments.error)}
          </p>
        ) : !payments.data?.length ? (
          <p className="mt-2 text-sm text-muted-foreground">No subscription payments recorded.</p>
        ) : (
          <div className="mt-3 overflow-x-auto">
            <table className="w-full min-w-[600px] text-left text-sm">
              <thead>
                <tr className="border-b text-muted-foreground">
                  <th className="p-2">Date</th>
                  <th className="p-2">Method</th>
                  <th className="p-2">Reference</th>
                  <th className="p-2">Amount</th>
                  <th className="p-2">Status</th>
                </tr>
              </thead>
              <tbody>
                {payments.data.map((payment) => (
                  <tr key={payment.id} className="border-b">
                    <td className="p-2 whitespace-nowrap">
                      {new Date(payment.created_at).toLocaleString()}
                    </td>
                    <td className="p-2">{payment.method}</td>
                    <td className="p-2">{payment.external_reference}</td>
                    <td className="p-2">
                      {payment.currency} {Number(payment.amount).toLocaleString()}
                    </td>
                    <td className="p-2 capitalize">{payment.status.replaceAll("_", " ")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}

type OrganizationDepartment = {
  id: number;
  name: string;
  code: string;
  description?: string;
  branch_id: string | null;
  manager_user_ids: number[];
  is_active: boolean;
  created_at: string;
};
function OrganizationDepartmentAdmin({
  branches,
  members,
}: {
  branches: Branch[];
  members: Member[];
}) {
  const client = useQueryClient();
  const orgId = getActiveOrganizationId() ?? "";
  const departments = useQuery({
    queryKey: ["org-admin-departments", orgId],
    queryFn: () =>
      apiRequest<OrganizationDepartment[]>("/workflows/departments?include_inactive=true"),
    enabled: !!orgId,
    retry: false,
  });
  const [name, setName] = useState("");
  const [code, setCode] = useState("");
  const [description, setDescription] = useState("");
  const [branchId, setBranchId] = useState("");
  const [managerIds, setManagerIds] = useState<number[]>([]);
  const eligibleManagers = members.filter(
    (member) =>
      member.is_active &&
      member.user_is_active &&
      ["org_admin", "branch_admin", "manager", "hr_admin", "hr_manager"].includes(member.role),
  );
  const refresh = () => client.invalidateQueries({ queryKey: ["org-admin-departments", orgId] });
  const create = useMutation({
    mutationFn: () =>
      apiRequest<OrganizationDepartment>("/workflows/departments", {
        method: "POST",
        body: {
          name: name.trim(),
          code: code.trim().toUpperCase(),
          description: description.trim(),
          branch_id: branchId || null,
          manager_user_ids: managerIds,
        },
      }),
    onSuccess: () => {
      toast.success("Department created");
      setName("");
      setCode("");
      setDescription("");
      setBranchId("");
      setManagerIds([]);
      void refresh();
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  const lifecycle = useMutation({
    mutationFn: (item: OrganizationDepartment) =>
      item.is_active
        ? apiRequest("/workflows/departments/" + item.id, {
            method: "PATCH",
            body: { is_active: false },
          })
        : apiRequest("/workflows/departments/" + item.id + "/restore", {
            method: "POST",
            body: {},
          }),
    onSuccess: () => {
      toast.success("Department status updated");
      void refresh();
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  return (
    <section className="mt-6 rounded-xl border bg-card p-5 space-y-4">
      <div>
        <h2 className="text-lg font-semibold">Departments and department managers</h2>
        <p className="mt-1 text-sm text-muted-foreground">
          Create departments within this organisation, optionally assign them to a branch, and
          appoint active organisation managers. The API enforces tenant and branch access.
        </p>
      </div>
      <form
        className="grid gap-3 sm:grid-cols-2"
        onSubmit={(event) => {
          event.preventDefault();
          create.mutate();
        }}
      >
        <label className="text-sm">
          Department name
          <input
            required
            minLength={2}
            maxLength={120}
            value={name}
            onChange={(event) => setName(event.target.value)}
            className="mt-1 h-10 w-full rounded-md border bg-background px-3"
          />
        </label>
        <label className="text-sm">
          Department code
          <input
            required
            minLength={2}
            maxLength={30}
            pattern="[A-Za-z0-9_-]+"
            value={code}
            onChange={(event) => setCode(event.target.value)}
            className="mt-1 h-10 w-full rounded-md border bg-background px-3"
          />
        </label>
        <label className="text-sm sm:col-span-2">
          Description
          <textarea
            maxLength={1000}
            rows={2}
            value={description}
            onChange={(event) => setDescription(event.target.value)}
            className="mt-1 w-full rounded-md border bg-background p-3"
          />
        </label>
        <label className="text-sm">
          Branch
          <select
            value={branchId}
            onChange={(event) => setBranchId(event.target.value)}
            className="mt-1 h-10 w-full rounded-md border bg-background px-3"
          >
            <option value="">Organisation-wide</option>
            {branches
              .filter((item) => item.is_active !== false)
              .map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name} ({item.code})
                </option>
              ))}
          </select>
        </label>
        <div className="sm:col-span-2">
          <p className="text-sm font-medium">Department managers (required)</p>
          <p className="text-xs text-muted-foreground">
            Only active members with an eligible manager or HR role are selectable.
          </p>
          <div className="mt-2 grid gap-2 sm:grid-cols-2">
            {eligibleManagers.map((member) => (
              <label
                key={member.user_id}
                className="flex items-center gap-2 rounded-lg border p-2 text-sm"
              >
                <input
                  type="checkbox"
                  checked={managerIds.includes(member.user_id)}
                  onChange={(event) =>
                    setManagerIds((current) =>
                      event.target.checked
                        ? [...new Set([...current, member.user_id])]
                        : current.filter((id) => id !== member.user_id),
                    )
                  }
                />
                <span>
                  {member.full_name || member.email}
                  <span className="block text-xs text-muted-foreground">{member.role}</span>
                </span>
              </label>
            ))}
          </div>
          {eligibleManagers.length === 0 && (
            <p className="mt-2 text-sm text-muted-foreground">
              Invite or assign an eligible manager before creating a department.
            </p>
          )}
        </div>
        <Button
          type="submit"
          disabled={
            create.isPending ||
            name.trim().length < 2 ||
            code.trim().length < 2 ||
            managerIds.length === 0
          }
        >
          {create.isPending ? "Creating…" : "Create department"}
        </Button>
      </form>
      <div className="border-t pt-4">
        <h3 className="font-semibold">Department directory</h3>
        {departments.isPending ? (
          <p className="mt-2 text-sm text-muted-foreground">Loading departments…</p>
        ) : departments.isError ? (
          <p role="alert" className="mt-2 text-sm text-destructive">
            {describeApiError(departments.error)}
          </p>
        ) : !departments.data?.length ? (
          <p className="mt-2 text-sm text-muted-foreground">No departments have been configured.</p>
        ) : (
          <div className="mt-3 space-y-2">
            {departments.data.map((item) => (
              <article
                key={item.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-lg border p-3"
              >
                <div className="min-w-0">
                  <p className="font-medium">
                    {item.name}{" "}
                    <span className="text-xs text-muted-foreground">
                      · {item.code} · {item.is_active ? "Active" : "Inactive"}
                    </span>
                  </p>
                  <p className="text-sm text-muted-foreground">
                    {item.description || "No description"} ·{" "}
                    {item.branch_id
                      ? branches.find((branch) => branch.id === item.branch_id)?.name ||
                        "Branch scoped"
                      : "Organisation-wide"}
                  </p>
                  <p className="text-xs text-muted-foreground">
                    Managers:{" "}
                    {(item.manager_user_ids || [])
                      .map(
                        (id) =>
                          members.find((member) => member.user_id === id)?.full_name ||
                          "User " + id,
                      )
                      .join(", ") || "None"}
                  </p>
                </div>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={lifecycle.isPending}
                  onClick={() => lifecycle.mutate(item)}
                >
                  {item.is_active ? "Deactivate" : "Restore"}
                </Button>
              </article>
            ))}
          </div>
        )}
      </div>
    </section>
  );
}

type OrganizationNoticeHistoryItem = {
  id: number;
  title: string;
  message: string;
  severity: string;
  created_at: string;
  is_read: boolean;
  organization_id: number | null;
};
function OrganizationNotifications({ members }: { members: Member[] }) {
  const client = useQueryClient();
  const orgId = getActiveOrganizationId() ?? "";
  const history = useQuery({
    queryKey: ["org-admin-notice-history", orgId],
    queryFn: () =>
      apiRequest<{ items: OrganizationNoticeHistoryItem[] }>(
        "/notices/history?status=all&limit=100",
      ),
    enabled: !!orgId,
    retry: false,
  });
  const [title, setTitle] = useState("");
  const [message, setMessage] = useState("");
  const [severity, setSeverity] = useState("info");
  const [recipientIds, setRecipientIds] = useState<string[]>([]);
  const publish = useMutation({
    mutationFn: () =>
      apiRequest("/workspace/notices", {
        method: "POST",
        body: {
          title: title.trim(),
          message: message.trim(),
          severity,
          user_ids: recipientIds.map(Number),
        },
      }),
    onSuccess: async () => {
      toast.success("Organization notification published");
      setTitle("");
      setMessage("");
      setSeverity("info");
      setRecipientIds([]);
      await Promise.all([
        client.invalidateQueries({ queryKey: ["org-admin-notice-history", orgId] }),
        client.invalidateQueries({ queryKey: ["site-notices"] }),
      ]);
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  const toggleRecipient = (id: number, checked: boolean) =>
    setRecipientIds((current) =>
      checked
        ? [...new Set([...current, String(id)])]
        : current.filter((value) => value !== String(id)),
    );
  return (
    <section className="mt-6 space-y-4 rounded-xl border bg-card p-5">
      <div>
        <h2 className="text-lg font-semibold">Organisation notifications</h2>
        <p className="mt-1 text-sm text-muted-foreground">
          Publish an in-app announcement to all active organisation members, or select specific
          members. Recipients can mark notifications as read in the shared notification centre.
        </p>
      </div>
      <form
        className="space-y-3"
        onSubmit={(event) => {
          event.preventDefault();
          publish.mutate();
        }}
      >
        <label className="block text-sm font-medium">
          Title
          <input
            required
            minLength={3}
            maxLength={180}
            value={title}
            onChange={(event) => setTitle(event.target.value)}
            className="mt-1 h-10 w-full rounded-md border bg-background px-3"
          />
        </label>
        <label className="block text-sm font-medium">
          Message
          <textarea
            required
            minLength={1}
            maxLength={5000}
            rows={3}
            value={message}
            onChange={(event) => setMessage(event.target.value)}
            className="mt-1 w-full rounded-md border bg-background p-3"
          />
        </label>
        <label className="block text-sm font-medium">
          Priority
          <select
            value={severity}
            onChange={(event) => setSeverity(event.target.value)}
            className="mt-1 h-10 w-full rounded-md border bg-background px-3"
          >
            <option value="info">Information</option>
            <option value="success">Success</option>
            <option value="warning">Important</option>
            <option value="critical">Critical</option>
          </select>
        </label>
        <details className="rounded-lg border p-3">
          <summary className="cursor-pointer text-sm font-medium">
            Choose specific recipients (optional)
          </summary>
          <p className="mt-2 text-xs text-muted-foreground">
            Leave all unchecked to notify every active member. Only members of this organisation are
            accepted by the API.
          </p>
          <div className="mt-2 grid gap-2 sm:grid-cols-2">
            {members
              .filter((member) => member.is_active && member.user_is_active)
              .map((member) => (
                <label key={member.id} className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={recipientIds.includes(String(member.user_id))}
                    onChange={(event) => toggleRecipient(member.user_id, event.target.checked)}
                  />
                  <span>
                    {member.full_name || member.email}{" "}
                    <span className="text-xs text-muted-foreground">· {member.role}</span>
                  </span>
                </label>
              ))}
          </div>
          <p className="mt-2 text-xs text-muted-foreground">
            {recipientIds.length ? recipientIds.length + " selected" : "All active members"}
          </p>
        </details>
        <Button
          type="submit"
          disabled={publish.isPending || title.trim().length < 3 || !message.trim()}
        >
          {publish.isPending ? "Publishing…" : "Publish organisation notification"}
        </Button>
      </form>
      <div className="border-t pt-4">
        <h3 className="font-semibold">Notification history</h3>
        {history.isPending ? (
          <p className="mt-2 text-sm text-muted-foreground">Loading notification history…</p>
        ) : history.isError ? (
          <p role="alert" className="mt-2 text-sm text-destructive">
            {describeApiError(history.error)}
          </p>
        ) : !history.data?.items?.length ? (
          <p className="mt-2 text-sm text-muted-foreground">
            No notifications have been published for this workspace.
          </p>
        ) : (
          <div className="mt-2 space-y-2">
            {history.data.items.slice(0, 30).map((item) => (
              <article key={item.id} className="rounded-lg border p-3">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="text-sm font-medium">{item.title}</p>
                    <p className="mt-1 whitespace-pre-wrap text-sm text-muted-foreground">
                      {item.message}
                    </p>
                    <p className="mt-1 text-xs text-muted-foreground">
                      {new Date(item.created_at).toLocaleString()} · {item.severity} ·{" "}
                      {item.organization_id === null ? "Platform notice" : "Organisation notice"}
                    </p>
                  </div>
                  <span className="shrink-0 rounded-full bg-muted px-2 py-1 text-xs">
                    {item.is_read ? "Read" : "Unread"}
                  </span>
                </div>
              </article>
            ))}
          </div>
        )}
      </div>
    </section>
  );
}

function OrganizationPermissionControls({ members }: { members: Member[] }) {
  const client = useQueryClient();
  const orgId = getActiveOrganizationId() ?? "";
  const roles = useQuery({
    queryKey: ["org-admin-role-permissions", orgId],
    queryFn: () =>
      apiRequest<Array<{ role: string; permissions: Record<string, boolean> }>>(
        "/workspace/permissions/roles",
      ),
    enabled: !!orgId,
    retry: false,
  });
  const overrides = useQuery({
    queryKey: ["org-admin-member-overrides", orgId],
    queryFn: () =>
      apiRequest<
        Array<{
          membership_id: number;
          user_id: number;
          role: string;
          permission_key: string;
          allowed: boolean;
          reason: string;
        }>
      >("/workspace/permissions/overrides"),
    enabled: !!orgId,
    retry: false,
  });
  const [selectedRole, setSelectedRole] = useState("staff");
  const [selectedModule, setSelectedModule] = useState("finance");
  const [roleEdits, setRoleEdits] = useState<Record<string, boolean>>({});
  const [memberId, setMemberId] = useState("");
  const [permissionKey, setPermissionKey] = useState("finance.read");
  const [overrideAllowed, setOverrideAllowed] = useState(true);
  const [overrideReason, setOverrideReason] = useState("Approved individual access adjustment");
  const roleRow = roles.data?.find((row) => row.role === selectedRole);
  const permissionKeys = Object.keys(roleRow?.permissions ?? {});
  const modules = [...new Set(permissionKeys.map((key) => key.split(".")[0]))].sort();
  const memberChoices = members.filter(
    (member) => member.is_active && member.user_is_active && member.role !== "org_admin",
  );
  const saveRole = useMutation({
    mutationFn: () =>
      apiRequest(`/workspace/permissions/roles/${selectedRole}`, {
        method: "PUT",
        body: {
          permissions: permissionKeys.map((permission_key) => ({
            permission_key,
            allowed: roleEdits[permission_key] ?? false,
          })),
        },
      }),
    onSuccess: async () => {
      toast.success("Role permission matrix saved");
      await client.invalidateQueries({ queryKey: ["org-admin-role-permissions", orgId] });
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  const saveOverride = useMutation({
    mutationFn: () =>
      apiRequest(
        `/workspace/permissions/memberships/${memberId}/overrides/${encodeURIComponent(permissionKey)}`,
        { method: "PUT", body: { allowed: overrideAllowed, reason: overrideReason } },
      ),
    onSuccess: async () => {
      toast.success("Individual permission override saved");
      await client.invalidateQueries({ queryKey: ["org-admin-member-overrides", orgId] });
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  async function removeOverride(row: { membership_id: number; permission_key: string }) {
    if (!window.confirm(`Remove the ${row.permission_key} override for this member?`)) return;
    try {
      await apiRequest(
        `/workspace/permissions/memberships/${row.membership_id}/overrides/${encodeURIComponent(row.permission_key)}`,
        { method: "DELETE" },
      );
      toast.success("Permission override removed");
      await client.invalidateQueries({ queryKey: ["org-admin-member-overrides", orgId] });
    } catch (error) {
      toast.error(describeApiError(error));
    }
  }
  useEffect(() => {
    if (roleRow) {
      setRoleEdits({ ...roleRow.permissions });
      const first = Object.keys(roleRow.permissions)[0];
      if (first) setSelectedModule(first.split(".")[0]);
    }
  }, [roleRow?.role, roleRow?.permissions]);
  useEffect(() => {
    if (!memberId && memberChoices.length) setMemberId(String(memberChoices[0].id));
  }, [memberId, memberChoices.length]);
  const moduleKeys = permissionKeys.filter((key) => key.startsWith(selectedModule + "."));
  return (
    <section className="mt-6 space-y-5 rounded-xl border bg-card p-5">
      <div>
        <h2 className="text-lg font-semibold">Roles and granular permissions</h2>
        <p className="mt-1 text-sm text-muted-foreground">
          Configure tenant roles and individual member exceptions. The API enforces organization
          scope and protects administrator accounts.
        </p>
      </div>
      {roles.isError ? (
        <p role="alert" className="text-sm text-destructive">
          {describeApiError(roles.error)}
        </p>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          <div className="space-y-3">
            <label className="block text-sm font-medium">
              Role
              <select
                className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                value={selectedRole}
                onChange={(event) => setSelectedRole(event.target.value)}
              >
                {(roles.data ?? [])
                  .filter((row) => row.role !== "org_admin")
                  .map((row) => (
                    <option key={row.role} value={row.role}>
                      {row.role.replaceAll("_", " ")}
                    </option>
                  ))}
              </select>
            </label>
            <label className="block text-sm font-medium">
              Module
              <select
                className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                value={selectedModule}
                onChange={(event) => setSelectedModule(event.target.value)}
              >
                {modules.map((module) => (
                  <option key={module} value={module}>
                    {module.replaceAll("_", " ")}
                  </option>
                ))}
              </select>
            </label>
            <div className="space-y-2 rounded-lg border p-3">
              {moduleKeys.map((key) => (
                <label key={key} className="flex items-center justify-between gap-3 text-sm">
                  <span>{key.split(".")[1]}</span>
                  <input
                    type="checkbox"
                    checked={roleEdits[key] ?? false}
                    onChange={(event) =>
                      setRoleEdits((current) => ({ ...current, [key]: event.target.checked }))
                    }
                  />
                </label>
              ))}
            </div>
            <Button disabled={saveRole.isPending || !roleRow} onClick={() => saveRole.mutate()}>
              {saveRole.isPending ? "Saving…" : "Save role permissions"}
            </Button>
          </div>
          <div className="space-y-3 rounded-lg border p-4">
            <h3 className="font-semibold">Individual member override</h3>
            <label className="block text-sm">
              Member
              <select
                className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                value={memberId}
                onChange={(event) => setMemberId(event.target.value)}
              >
                {memberChoices.map((member) => (
                  <option key={member.id} value={member.id}>
                    {member.full_name || member.email} · {member.role}
                  </option>
                ))}
              </select>
            </label>
            <label className="block text-sm">
              Permission
              <select
                className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                value={permissionKey}
                onChange={(event) => setPermissionKey(event.target.value)}
              >
                {Object.keys(roles.data?.[0]?.permissions ?? {}).map((key) => (
                  <option key={key} value={key}>
                    {key}
                  </option>
                ))}
              </select>
            </label>
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={overrideAllowed}
                onChange={(event) => setOverrideAllowed(event.target.checked)}
              />{" "}
              Allow this permission
            </label>
            <label className="block text-sm">
              Reason
              <input
                minLength={3}
                required
                value={overrideReason}
                onChange={(event) => setOverrideReason(event.target.value)}
                className="mt-1 h-10 w-full rounded-md border bg-background px-3"
              />
            </label>
            <Button
              disabled={
                saveOverride.isPending ||
                !memberId ||
                !permissionKey ||
                overrideReason.trim().length < 3
              }
              onClick={() => saveOverride.mutate()}
            >
              {saveOverride.isPending ? "Saving…" : "Save member override"}
            </Button>
          </div>
        </div>
      )}
      <div>
        <h3 className="font-semibold">Existing individual overrides</h3>
        {overrides.isError ? (
          <p role="alert" className="mt-2 text-sm text-destructive">
            {describeApiError(overrides.error)}
          </p>
        ) : !overrides.data?.length ? (
          <p className="mt-2 text-sm text-muted-foreground">No individual overrides configured.</p>
        ) : (
          <div className="mt-2 overflow-x-auto">
            <table className="w-full min-w-[620px] text-left text-sm">
              <thead>
                <tr className="border-b">
                  <th className="p-2">Member</th>
                  <th className="p-2">Permission</th>
                  <th className="p-2">Decision</th>
                  <th className="p-2">Reason</th>
                  <th className="p-2">Action</th>
                </tr>
              </thead>
              <tbody>
                {overrides.data.map((row) => (
                  <tr key={row.membership_id + "-" + row.permission_key} className="border-b">
                    <td className="p-2">
                      {members.find((member) => member.id === row.membership_id)?.email ??
                        `Membership #${row.membership_id}`}
                    </td>
                    <td className="p-2">{row.permission_key}</td>
                    <td className="p-2">{row.allowed ? "Allowed" : "Denied"}</td>
                    <td className="p-2">{row.reason}</td>
                    <td className="p-2">
                      <Button size="sm" variant="outline" onClick={() => removeOverride(row)}>
                        Remove
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}
