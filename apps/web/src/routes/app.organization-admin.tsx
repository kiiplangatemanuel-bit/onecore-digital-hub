import { useEffect, useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, Users, Mail, GitBranch, ShieldCheck, FileText } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section, EmptyNotice } from "@/components/site/blocks";
import {
  apiRequest,
  apiUpload,
  describeApiError,
  getAccessToken,
  getActiveOrganizationId,
} from "@/lib/api";
import { pageHead } from "@/lib/site";
import { toggleAllMemberBranches, toggleMemberBranchScope } from "@/lib/branch-scope";
import { toast } from "sonner";
import { OrganizationIntegrationsPanel } from "@/components/integrations/IntegrationRegistryPanels";
import { OrganizationCommunicationPanel } from "@/components/integrations/CommunicationSettingsPanels";
import { WebsiteBrandingPanel } from "@/components/workspace/WebsiteBrandingPanel";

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
const MEMBER_ROLE_OPTIONS = [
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
] as const;
export const INVITATION_ROLE_OPTIONS = [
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
] as const;

export const Route = createFileRoute("/app/organization-admin")({
  head: () =>
    pageHead({
      title: "Organization setup and staff",
      description: "Set up your organization, branches and staff access.",
      path: "/app/organization-admin",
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
    queryFn: () => apiRequest<{ modules: string[] }>("/workspace/access"),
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
      }>("/workspace/modules"),
    enabled: !!token && !!orgId,
    retry: false,
  });
  const audit = useQuery({
    queryKey: ["org-admin-audit", orgId],
    queryFn: () =>
      apiRequest<
        Array<{
          id: number;
          actor_user_id: number | null;
          action: string;
          resource_type: string;
          resource_id: string;
          detail: string;
          created_at: string;
        }>
      >("/operations/audit?limit=100"),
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
      apiRequest("/workspace/modules", { method: "PUT", body: { modules: enabledModules } }),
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
          <section className="mt-6 rounded-xl border bg-card p-5">
            <h2 className="flex items-center gap-2 text-lg font-semibold">
              <FileText className="size-5 text-primary" /> Organization audit history
            </h2>
            <p className="mt-1 text-sm text-muted-foreground">
              Read-only history of recorded changes within this organization. Audit entries cannot
              be edited or deleted from this workspace.
            </p>
            {audit.isPending ? (
              <p className="mt-3 text-sm text-muted-foreground">Loading audit history…</p>
            ) : audit.isError ? (
              <p role="alert" className="mt-3 text-sm text-destructive">
                {describeApiError(audit.error)}
              </p>
            ) : !audit.data?.length ? (
              <p className="mt-3 text-sm text-muted-foreground">
                No audit events have been recorded yet.
              </p>
            ) : (
              <div className="mt-4 overflow-x-auto">
                <table className="w-full min-w-[680px] text-left text-sm">
                  <thead>
                    <tr className="border-b text-muted-foreground">
                      <th className="p-2">Time</th>
                      <th className="p-2">Action</th>
                      <th className="p-2">Resource</th>
                      <th className="p-2">Actor ID</th>
                      <th className="p-2">Details</th>
                    </tr>
                  </thead>
                  <tbody>
                    {audit.data.map((event) => (
                      <tr key={event.id} className="border-b align-top">
                        <td className="whitespace-nowrap p-2">
                          {new Date(event.created_at).toLocaleString()}
                        </td>
                        <td className="p-2 font-medium">{event.action}</td>
                        <td className="p-2">
                          {event.resource_type || "—"}{" "}
                          {event.resource_id ? "#" + event.resource_id : ""}
                        </td>
                        <td className="p-2">{event.actor_user_id ?? "System"}</td>
                        <td className="max-w-md whitespace-pre-wrap break-words p-2">
                          {event.detail || "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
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
  if (!workspaceAccess.data?.modules.includes("customer-admin"))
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
  return (
    <SiteLayout>
      <PageHero
        eyebrow="Organization control centre"
        title="Manage your organization"
        intro="Configure branches, onboard your team and govern access from one secure workspace."
      />
      <Section>
        <div className="mb-6 flex flex-wrap gap-3">
          <Link to="/app" className="text-sm font-semibold text-primary underline">
            ← Workspace
          </Link>
          <span className="text-sm text-muted-foreground">Organization ID: {orgId}</span>
        </div>
        <div className="mb-8 grid gap-5 lg:grid-cols-2 xl:gap-6">
          <section className="rounded-2xl border border-border/80 bg-card p-5 shadow-elevated">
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
                      setProfileForm({ ...profileForm, country: event.target.value.toUpperCase() })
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
                      setProfileForm({ ...profileForm, currency: event.target.value.toUpperCase() })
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
                    <strong>Require multi-factor authentication for organization members</strong>
                    <span className="mt-1 block text-muted-foreground">
                      When enabled, members without an enrolled authenticator must enroll before
                      accessing the organization. Existing non-MFA sessions are denied on their next
                      request. If a user belongs to multiple organizations, a requirement from any
                      active organization applies to that account. Personal MFA remains enabled, and
                      this setting does not change Superadmin authentication.
                    </span>
                  </span>
                </label>
                <Button type="submit" disabled={saveProfile.isPending}>
                  {saveProfile.isPending ? "Saving…" : "Save organization settings"}
                </Button>
              </form>
            )}
          </section>
          <section className="rounded-xl border bg-card p-5">
            <h2 className="text-lg font-semibold">Assigned module access</h2>
            <p className="mt-1 text-sm text-muted-foreground">
              Activate only modules granted to this organization by Superadmin. Subscription
              entitlements are enforced by the API.
            </p>
            {moduleAccess.isError ? (
              <p role="alert" className="mt-3 text-sm text-destructive">
                {describeApiError(moduleAccess.error)}
              </p>
            ) : moduleAccess.isPending ? (
              <p className="mt-3 text-sm text-muted-foreground">Loading module entitlements…</p>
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
                  {moduleAccess.data?.not_entitled.length ?? 0} modules are not included in the
                  active subscription and cannot be activated here.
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
        <div className="mb-8 space-y-6">
          <OrganizationBrandPanel />
          <WebsiteBrandingPanel />
          <OrganizationIntegrationsPanel />
          <OrganizationCommunicationPanel />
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
          <section className="rounded-xl border bg-card p-5">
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
                      onClick={() => setBranchStatus.mutate({ id: b.id, is_active: !b.is_active })}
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
              Each invitation is single-use, expires after seven days and is restricted to this
              organization.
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
                  {INVITATION_ROLE_OPTIONS.map((r) => (
                    <option key={r} value={r}>
                      {r.replaceAll("_", " ")}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block text-sm font-medium">
                Branch access
                <select
                  value={branchScope}
                  onChange={(e) => setBranchScope(e.target.value)}
                  className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                >
                  <option value="*">All branches (within this organization)</option>
                  {assignableBranches.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.name}
                    </option>
                  ))}
                </select>
              </label>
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
        <section className="mt-6 rounded-xl border bg-card p-5">
          <h2 className="flex items-center gap-2 text-lg font-semibold">
            <ShieldCheck className="size-5 text-primary" /> Staff and access
          </h2>
          <p className="mt-1 text-sm text-muted-foreground">
            Manage each member’s organization role and branch scope. All changes are checked by the
            API against organization ownership, branch isolation and last-administrator safeguards.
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
                            value={edit.role}
                            onChange={(e) =>
                              setMemberEdits((current) => ({
                                ...current,
                                [m.id]: { ...edit, role: e.target.value },
                              }))
                            }
                            className="h-9 rounded-md border bg-background px-2"
                          >
                            {[...new Set([...MEMBER_ROLE_OPTIONS, m.role])].map((value) => (
                              <option key={value} value={value}>
                                {value.replaceAll("_", " ")}
                              </option>
                            ))}
                          </select>
                        </td>
                        <td className="p-2">
                          <fieldset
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
                                <label key={branch.id} className="flex items-center gap-2 text-xs">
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
                              disabled={updateMember.isPending}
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
                              disabled={updateMember.isPending}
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
        <OrganizationNotifications members={members.data ?? []} />
        <OrganizationBillingAdmin />
        <OrganizationIntegrationAdmin />
        <OrganizationDepartmentAdmin branches={branches.data ?? []} members={members.data ?? []} />
        <OrganizationPermissionControls members={members.data ?? []} />
        <p className="mt-5 text-xs text-muted-foreground">
          Invitation delivery uses the encrypted email outbox and configured delivery worker.
          Invitees must sign in with the exact invited email address before accepting.
        </p>
      </Section>
    </SiteLayout>
  );
}

type OrganizationPlan = {
  id: number;
  code: string;
  name: string;
  description: string;
  amount: string;
  currency: string;
  interval: string;
  entitlements: Record<string, unknown>;
  is_active: boolean;
};
type OrganizationSubscription = {
  id: number;
  plan_id: number;
  plan: OrganizationPlan | null;
  amount: string;
  currency: string;
  billing_interval: string;
  status: string;
  starts_at: string | null;
  ends_at: string | null;
  auto_renew: boolean;
  created_at: string;
};
type OrganizationSubscriptionPayment = {
  id: number;
  subscription_id: number;
  amount: string;
  currency: string;
  method: string;
  external_reference: string;
  status: string;
  review_note: string;
  created_at: string;
  verified_at: string | null;
};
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
  const orgId = getActiveOrganizationId();
  const queryKey = ["org-admin-integrations", orgId];
  const integrations = useQuery({
    queryKey,
    queryFn: () =>
      apiRequest<OrganizationIntegration[]>("/platform/programme/subscriptions/integration"),
    enabled: !!getAccessToken() && !!orgId,
    retry: false,
  });
  const [key, setKey] = useState("");
  const [name, setName] = useState("");
  const [provider, setProvider] = useState("mpesa");
  const [secretRef, setSecretRef] = useState("");
  const [environment, setEnvironment] = useState("sandbox");
  const [certificationReference, setCertificationReference] = useState("");
  const refresh = () => client.invalidateQueries({ queryKey });
  const create = useMutation({
    mutationFn: () =>
      apiRequest<OrganizationIntegration>("/platform/programme/subscriptions/integration", {
        method: "POST",
        body: {
          key: key.trim(),
          name: name.trim(),
          config: {
            provider,
            environment,
            secret_manager_ref: secretRef.trim(),
            ...(environment === "production"
              ? { certification_reference: certificationReference.trim() }
              : {}),
          },
          metadata: { scope: "organization" },
        },
      }),
    onSuccess: () => {
      toast.success(
        "Integration registered in this organisation; provider connectivity has not been tested",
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
    mutationFn: (input: { item: OrganizationIntegration; status: string }) =>
      apiRequest("/platform/programme/subscriptions/integration/" + input.item.id + "/transition", {
        method: "POST",
        body: {
          status: input.status,
          reason: "Organisation administrator integration lifecycle update",
        },
      }),
    onSuccess: () => {
      toast.success("Integration lifecycle state updated and audited");
      void refresh();
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  const nextStates: Record<string, string[]> = {
    draft: ["sandbox", "disabled"],
    sandbox: ["certified", "disabled"],
    certified: ["active", "disabled"],
    active: ["rotating", "disabled"],
    rotating: ["active", "disabled"],
    disabled: ["sandbox"],
  };
  const labels: Record<string, string> = {
    draft: "Draft",
    sandbox: "Sandbox",
    certified: "Certified",
    active: "Active",
    rotating: "Credential rotation",
    disabled: "Disabled",
  };
  const providerLabels: Record<string, string> = {
    mpesa: "M-Pesa",
    bank: "Bank",
    card_terminal: "Card terminal",
    email: "Email",
    sms: "SMS",
    whatsapp: "WhatsApp",
    etims: "KRA eTIMS",
    sha: "SHA / AfyaLink",
    external_api: "External API",
  };
  return (
    <section className="mt-6 rounded-xl border bg-card p-5 space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold">Organisation integration centre</h2>
          <p className="mt-1 text-sm text-muted-foreground">
            Register and govern provider connections for the currently selected organisation. All
            records are tenant-scoped by the authenticated API membership; lifecycle changes are
            audited.
          </p>
        </div>
        <Button
          type="button"
          size="sm"
          variant="outline"
          onClick={() => void integrations.refetch()}
          disabled={integrations.isFetching}
        >
          {integrations.isFetching ? "Refreshing…" : "Refresh integrations"}
        </Button>
      </div>
      <div className="rounded-lg border bg-muted/30 p-3 text-sm text-muted-foreground">
        <strong className="text-foreground">Credential safety:</strong> store credentials in the
        approved secret manager and enter only its reference. Secret values are not accepted or
        displayed. Registration and lifecycle changes do not prove a provider connection is live.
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
            placeholder="payments.mpesa.primary"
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
            placeholder="Primary M-Pesa collection"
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
            <option value="sha">SHA / AfyaLink</option>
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
          <span className="mt-1 block text-xs text-muted-foreground">
            Reference only; never paste an API key, password, token or private key.
          </span>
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
        <div className="sm:col-span-2">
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
            {create.isPending ? "Registering…" : "Register integration"}
          </Button>
        </div>
      </form>
      <div className="border-t pt-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="font-semibold">Registered organisation integrations</h3>
          <span className="text-xs text-muted-foreground">
            {integrations.data?.length ?? 0} records
          </span>
        </div>
        {integrations.isPending ? (
          <p className="mt-3 text-sm text-muted-foreground">
            Loading integrations for the selected organisation…
          </p>
        ) : integrations.isError ? (
          <div
            role="alert"
            className="mt-3 rounded-lg border border-destructive/30 p-3 text-sm text-destructive"
          >
            {describeApiError(integrations.error)}
            <Button
              className="ml-2"
              size="sm"
              variant="outline"
              onClick={() => void integrations.refetch()}
            >
              Retry
            </Button>
          </div>
        ) : !integrations.data?.length ? (
          <p className="mt-3 rounded-lg border border-dashed p-4 text-sm text-muted-foreground">
            No integration records exist for this organisation yet. Register a provider above to
            begin its controlled setup.
          </p>
        ) : (
          <div className="mt-3 grid gap-3 lg:grid-cols-2">
            {integrations.data.map((item) => {
              const config = item.config ?? {};
              const states = nextStates[item.status] ?? [];
              return (
                <article key={item.id} className="min-w-0 rounded-lg border p-4">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="break-words font-semibold">{item.name}</p>
                      <p className="break-all text-xs text-muted-foreground">{item.key}</p>
                    </div>
                    <span className="rounded-full border px-2 py-1 text-xs font-medium">
                      {labels[item.status] ?? item.status}
                    </span>
                  </div>
                  <dl className="mt-3 grid grid-cols-2 gap-2 text-xs">
                    <div className="rounded-md bg-muted/50 p-2">
                      <dt className="text-muted-foreground">Provider</dt>
                      <dd className="mt-1 font-medium">
                        {providerLabels[String(config.provider ?? "")] ??
                          String(config.provider ?? "Not specified")}
                      </dd>
                    </div>
                    <div className="rounded-md bg-muted/50 p-2">
                      <dt className="text-muted-foreground">Environment</dt>
                      <dd className="mt-1 font-medium">
                        {String(config.environment ?? "Not specified")}
                      </dd>
                    </div>
                    <div className="rounded-md bg-muted/50 p-2">
                      <dt className="text-muted-foreground">Credential reference</dt>
                      <dd className="mt-1 font-medium">
                        {config.secret_manager_ref ? "Stored (value hidden)" : "Not recorded"}
                      </dd>
                    </div>
                    <div className="rounded-md bg-muted/50 p-2">
                      <dt className="text-muted-foreground">Version</dt>
                      <dd className="mt-1 font-medium">{item.version}</dd>
                    </div>
                  </dl>
                  {config.environment === "production" && !config.certification_reference && (
                    <p className="mt-2 text-xs text-amber-700">
                      Production certification reference is missing. Production activation will be
                      rejected by the API.
                    </p>
                  )}
                  <p className="mt-2 text-xs text-muted-foreground">
                    Connection health: not verified by this registry. Provider-specific probes and
                    callback validation must be completed separately.
                  </p>
                  {states.length > 0 && (
                    <div className="mt-3 flex flex-wrap gap-2 border-t pt-3">
                      {states.map((status) => (
                        <Button
                          key={status}
                          size="sm"
                          variant={status === "disabled" ? "outline" : "default"}
                          disabled={transition.isPending}
                          onClick={() => transition.mutate({ item, status })}
                        >
                          {status === "sandbox"
                            ? "Enable sandbox"
                            : status === "certified"
                              ? "Mark certified"
                              : status === "active"
                                ? "Activate"
                                : status === "rotating"
                                  ? "Start credential rotation"
                                  : "Disable"}
                        </Button>
                      ))}
                    </div>
                  )}
                  {Array.isArray(
                    (item as OrganizationIntegration & { history?: unknown[] }).history,
                  ) &&
                    (item as OrganizationIntegration & { history?: unknown[] }).history!.length >
                      0 && (
                      <details className="mt-3 border-t pt-2">
                        <summary className="cursor-pointer text-xs font-medium">
                          Lifecycle history
                        </summary>
                        <ul className="mt-2 space-y-1 text-xs text-muted-foreground">
                          {(
                            item as OrganizationIntegration & {
                              history?: Array<{
                                from: string;
                                to: string;
                                actor_id: number;
                                reason: string;
                                at: string;
                              }>;
                            }
                          ).history!.map((entry, index) => (
                            <li key={index}>
                              {labels[entry.from] ?? entry.from} → {labels[entry.to] ?? entry.to} ·{" "}
                              {new Date(entry.at).toLocaleString()} · {entry.reason}
                            </li>
                          ))}
                        </ul>
                      </details>
                    )}
                </article>
              );
            })}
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

type OrganizationBrand = {
  organization_id: number;
  configured: boolean;
  display_name?: string;
  logo_file_id?: number | null;
  logo_url?: string;
  primary_color?: string;
  support_email?: string;
  support_phone?: string;
  website_url?: string;
};
type CompanyIdentity = {
  legal_name: string;
  trading_name: string;
  registration_number: string;
  tax_pin: string;
  address_line1: string;
  address_line2: string;
  city: string;
  postal_code: string;
  country: string;
  contact_email: string;
  contact_phone: string;
  website_url: string;
  currency: string;
  timezone: string;
};
function OrganizationBrandPanel() {
  const token = getAccessToken();
  const orgId = getActiveOrganizationId();
  const client = useQueryClient();
  const brand = useQuery({
    queryKey: ["organization-brand", orgId],
    queryFn: () => apiRequest<OrganizationBrand>("/workspace/communication/brand"),
    enabled: !!token && !!orgId,
    retry: false,
  });
  const identity = useQuery({
    queryKey: ["company-document-identity", orgId],
    queryFn: () => apiRequest<CompanyIdentity>("/workspace/documents/identity"),
    enabled: !!token && !!orgId,
    retry: false,
  });
  const [displayName, setDisplayName] = useState("");
  const [supportEmail, setSupportEmail] = useState("");
  const [supportPhone, setSupportPhone] = useState("");
  const [websiteUrl, setWebsiteUrl] = useState("");
  const [primaryColor, setPrimaryColor] = useState("#1F4B99");
  const [legalName, setLegalName] = useState("");
  const [tradingName, setTradingName] = useState("");
  const [registrationNumber, setRegistrationNumber] = useState("");
  const [taxPin, setTaxPin] = useState("");
  const [addressLine1, setAddressLine1] = useState("");
  const [addressLine2, setAddressLine2] = useState("");
  const [city, setCity] = useState("");
  const [postalCode, setPostalCode] = useState("");
  const [country, setCountry] = useState("Kenya");
  const [currency, setCurrency] = useState("KES");
  const [timezone, setTimezone] = useState("Africa/Nairobi");
  useEffect(() => {
    if (brand.data) {
      setDisplayName(brand.data.display_name ?? "");
      setSupportEmail(brand.data.support_email ?? "");
      setSupportPhone(brand.data.support_phone ?? "");
      setWebsiteUrl(brand.data.website_url ?? "");
      setPrimaryColor(brand.data.primary_color ?? "#1F4B99");
    }
  }, [brand.data]);
  useEffect(() => {
    if (identity.data) {
      setLegalName(identity.data.legal_name ?? "");
      setTradingName(identity.data.trading_name ?? "");
      setRegistrationNumber(identity.data.registration_number ?? "");
      setTaxPin(identity.data.tax_pin ?? "");
      setAddressLine1(identity.data.address_line1 ?? "");
      setAddressLine2(identity.data.address_line2 ?? "");
      setCity(identity.data.city ?? "");
      setPostalCode(identity.data.postal_code ?? "");
      setCountry(identity.data.country ?? "Kenya");
      setCurrency(identity.data.currency ?? "KES");
      setTimezone(identity.data.timezone ?? "Africa/Nairobi");
    }
  }, [identity.data]);
  const preview = useQuery({
    queryKey: ["organization-logo-preview", orgId, brand.data?.logo_file_id],
    queryFn: () => apiRequest<{ url: string }>("/workspace/communication/brand/logo"),
    enabled: !!token && !!brand.data?.logo_file_id,
    retry: false,
  });
  const upload = useMutation({
    mutationFn: (file: File) =>
      apiUpload<{ file_id: number }>("/workspace/communication/brand/logo", file),
    onSuccess: () => {
      toast.success("Company logo uploaded securely");
      void client.invalidateQueries({ queryKey: ["organization-brand", orgId] });
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const save = useMutation({
    mutationFn: () =>
      apiRequest("/workspace/communication/brand", {
        method: "PUT",
        body: {
          display_name: displayName.trim(),
          logo_url: brand.data?.logo_file_id
            ? "managed-file:" + brand.data.logo_file_id
            : (brand.data?.logo_url ?? ""),
          primary_color: primaryColor,
          support_email: supportEmail.trim(),
          support_phone: supportPhone.trim(),
          sender_name: displayName.trim(),
          sender_email: supportEmail.trim(),
          website_url: websiteUrl.trim(),
        },
      }),
    onSuccess: () => {
      toast.success("Company document identity saved");
      void client.invalidateQueries({ queryKey: ["organization-brand", orgId] });
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const saveIdentity = useMutation({
    mutationFn: () =>
      apiRequest("/workspace/documents/identity", {
        method: "PUT",
        body: {
          legal_name: legalName.trim(),
          trading_name: tradingName.trim(),
          registration_number: registrationNumber.trim(),
          tax_pin: taxPin.trim(),
          address_line1: addressLine1.trim(),
          address_line2: addressLine2.trim(),
          city: city.trim(),
          postal_code: postalCode.trim(),
          country: country.trim(),
          contact_email: supportEmail.trim(),
          contact_phone: supportPhone.trim(),
          website_url: websiteUrl.trim(),
          currency: currency.trim().toUpperCase(),
          timezone: timezone.trim(),
        },
      }),
    onSuccess: () => {
      toast.success("Legal company identity saved");
      void client.invalidateQueries({ queryKey: ["company-document-identity", orgId] });
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  return (
    <section className="rounded-xl border bg-card p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold">Company identity and document branding</h2>
          <p className="mt-1 text-sm text-muted-foreground">
            Upload a private company logo and set the identity used on official PDFs. Every
            organisation PDF includes the Powered by OneCore footer.
          </p>
        </div>
        <Link to="/app/document-center" className="text-sm font-medium text-primary underline">
          Open Document Centre
        </Link>
      </div>
      {brand.isError ? (
        <p role="alert" className="mt-3 text-sm text-destructive">
          {describeApiError(brand.error)}
        </p>
      ) : null}
      <div className="mt-4 grid gap-4 md:grid-cols-[180px_1fr]">
        <div className="rounded-lg border p-3">
          <div className="flex min-h-28 items-center justify-center rounded-md bg-muted/40">
            {preview.data?.url ? (
              <img
                src={preview.data.url}
                alt="Company logo"
                className="max-h-24 max-w-full object-contain"
              />
            ) : (
              <span className="text-xs text-muted-foreground">No logo uploaded</span>
            )}
          </div>
          <label className="mt-3 block text-sm font-medium">
            Upload PNG logo
            <input
              type="file"
              accept="image/png"
              className="mt-2 block w-full text-xs"
              disabled={upload.isPending}
              onChange={(event) => {
                const file = event.target.files?.[0];
                if (file) upload.mutate(file);
                event.currentTarget.value = "";
              }}
            />
          </label>
          <p className="mt-1 text-xs text-muted-foreground">
            PNG only, maximum 2 MB. Stored privately and malware-scanned.
          </p>
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="text-sm font-medium">
            Company display name
            <input
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              maxLength={180}
              className="mt-1 h-10 w-full rounded-md border bg-background px-3"
            />
          </label>
          <label className="text-sm font-medium">
            Primary brand colour
            <input
              type="color"
              value={primaryColor}
              onChange={(e) => setPrimaryColor(e.target.value)}
              className="mt-1 h-10 w-full rounded-md border bg-background px-2"
            />
          </label>
          <label className="text-sm font-medium">
            Support email
            <input
              type="email"
              value={supportEmail}
              onChange={(e) => setSupportEmail(e.target.value)}
              maxLength={320}
              className="mt-1 h-10 w-full rounded-md border bg-background px-3"
            />
          </label>
          <label className="text-sm font-medium">
            Telephone
            <input
              value={supportPhone}
              onChange={(e) => setSupportPhone(e.target.value)}
              maxLength={32}
              className="mt-1 h-10 w-full rounded-md border bg-background px-3"
            />
          </label>
          <label className="text-sm font-medium sm:col-span-2">
            Website
            <input
              type="url"
              value={websiteUrl}
              onChange={(e) => setWebsiteUrl(e.target.value)}
              maxLength={500}
              placeholder="https://"
              className="mt-1 h-10 w-full rounded-md border bg-background px-3"
            />
          </label>
          <div className="sm:col-span-2 mt-2 rounded-lg border p-3">
            <h3 className="font-semibold">Legal identity for contracts and official documents</h3>
            <p className="mt-1 text-xs text-muted-foreground">
              These details appear in the header of generated company PDFs.
            </p>
            <div className="mt-3 grid gap-3 sm:grid-cols-2">
              <label className="text-sm font-medium">
                Legal registered name
                <input
                  value={legalName}
                  onChange={(e) => setLegalName(e.target.value)}
                  maxLength={180}
                  className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                />
              </label>
              <label className="text-sm font-medium">
                Trading name
                <input
                  value={tradingName}
                  onChange={(e) => setTradingName(e.target.value)}
                  maxLength={180}
                  className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                />
              </label>
              <label className="text-sm font-medium">
                Company registration number
                <input
                  value={registrationNumber}
                  onChange={(e) => setRegistrationNumber(e.target.value)}
                  maxLength={100}
                  className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                />
              </label>
              <label className="text-sm font-medium">
                KRA PIN / tax reference
                <input
                  value={taxPin}
                  onChange={(e) => setTaxPin(e.target.value)}
                  maxLength={80}
                  className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                />
              </label>
              <label className="text-sm font-medium sm:col-span-2">
                Address line 1
                <input
                  value={addressLine1}
                  onChange={(e) => setAddressLine1(e.target.value)}
                  maxLength={180}
                  className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                />
              </label>
              <label className="text-sm font-medium sm:col-span-2">
                Address line 2
                <input
                  value={addressLine2}
                  onChange={(e) => setAddressLine2(e.target.value)}
                  maxLength={180}
                  className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                />
              </label>
              <label className="text-sm font-medium">
                City / town
                <input
                  value={city}
                  onChange={(e) => setCity(e.target.value)}
                  maxLength={100}
                  className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                />
              </label>
              <label className="text-sm font-medium">
                Postal code
                <input
                  value={postalCode}
                  onChange={(e) => setPostalCode(e.target.value)}
                  maxLength={32}
                  className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                />
              </label>
              <label className="text-sm font-medium">
                Country
                <input
                  value={country}
                  onChange={(e) => setCountry(e.target.value)}
                  maxLength={80}
                  className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                />
              </label>
              <label className="text-sm font-medium">
                Default currency
                <input
                  value={currency}
                  onChange={(e) => setCurrency(e.target.value.toUpperCase())}
                  maxLength={3}
                  className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                />
              </label>
              <label className="text-sm font-medium">
                Timezone
                <input
                  value={timezone}
                  onChange={(e) => setTimezone(e.target.value)}
                  maxLength={80}
                  className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                />
              </label>
            </div>
            <Button
              className="mt-3"
              disabled={saveIdentity.isPending || !identity.isSuccess}
              onClick={() => saveIdentity.mutate()}
            >
              {saveIdentity.isPending ? "Saving…" : "Save legal identity"}
            </Button>
          </div>
          <div className="sm:col-span-2">
            <Button
              disabled={save.isPending || !brand.isSuccess || displayName.trim().length < 2}
              onClick={() => save.mutate()}
            >
              {save.isPending ? "Saving…" : "Save company branding"}
            </Button>
          </div>
        </div>
      </div>
    </section>
  );
}
